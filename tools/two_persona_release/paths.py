from pathlib import Path
import hashlib,json,os,subprocess
from dotenv import dotenv_values
from tools.railway_quality.paths import ROOT,CUSTOMER,read,save,sha,now,client,cli,remote,service_rows,PROJECT,ENVIRONMENT
from tools.member_release.paths import deployment
from railway_control import api

OUT=ROOT/'output/two-persona-release-20261203'
PRIVATE=ROOT/'data/runtime/two-persona-release-20261203'
CANDIDATE=ROOT/'output/two-persona-demo-20261203'
CATALOG='v20261203-1800'
ROLES=('rec-models','search-engine','api-gateway','frontend')
APPROVAL='20261203-user: 하트 수정 포함, 기존 묶음 Railway 배포'
OUT.mkdir(exist_ok=True)

def variables(role,rows):
    return json.loads(cli(['variables','--service',rows[role]['service'],'--environment',ENVIRONMENT,'--json']))

def private_file(name,values):
    from tools.member_release import paths
    old=paths.PRIVATE
    try:
        paths.PRIVATE=PRIVATE
        return paths.private_file(name,values)
    finally:paths.PRIVATE=old

def frozen(role):return dict(dotenv_values(PRIVATE/(role+'.env'),interpolate=False))

def remote_stdin(instance,code):
    result=subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=12','-i',str(Path.home()/'.ssh/id_ed25519'),instance+'@ssh.railway.com','python -'],input=code,capture_output=True,text=True,encoding='utf8',timeout=45)
    if result.returncode:raise RuntimeError('Railway script failed; stdout/stderr withheld')
    return json.loads(result.stdout)

def protected(rows,volumes):
    before=read(OUT/'predeploy.json')
    assert before['volumes']==volumes,'volume identity changed'
    for role in set(rows)-set(ROLES):
        assert rows[role]==before['services'][role],role
