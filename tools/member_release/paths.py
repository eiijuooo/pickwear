"""Explicit approved two-role release. Private values never enter evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import re
from dotenv import dotenv_values
from tools.railway_quality.paths import ROOT, CUSTOMER, CATALOG, read, save, sha, now, client, cli, remote, service_rows, PROJECT, ENVIRONMENT
from railway_control import api

OUT=ROOT/'output/member-release-20261203'
CANDIDATE=ROOT/'output/member-mentoring-20261203'
PRIVATE=ROOT/'data/runtime/member-release-20261203'
SOURCE='f545c7f7482579f99eacdf4e6afa2ee790aa6a43'
MANIFEST_SHA='591a243518cd4e789fb8c217afb4774d1f1b8732acf68114984f5ff4543316bf'
ROLES=('api-gateway','frontend')
ADDED={'api-gateway':{'ACCOUNT_AUTH_ENABLED':'1','ACCOUNT_DB_PATH':'/state/customer/accounts.sqlite3','ACCOUNT_ORIGIN':CUSTOMER},
       'frontend':{'VITE_ACCOUNT_AUTH':'1'}}
OUT.mkdir(parents=True,exist_ok=True)


def manifest():
    assert sha(CANDIDATE/'deployment-manifest.json')==MANIFEST_SHA
    m=read(CANDIDATE/'deployment-manifest.json');assert m['source_sha']==SOURCE
    assert m['outfit_selection_policy']=='complete-first-v1' and m['labels']==24
    for p,h in m['source_files'].items():assert sha(ROOT/p)==h,p
    for row in [m['source_archive'],*m['artifacts'].values()]:assert sha(ROOT/row['path'])==row['sha256']
    return m


def private_file(name,values):
    assert name.endswith('.env');PRIVATE.mkdir(parents=True,exist_ok=True)
    path=PRIVATE/name
    if path.exists():
        assert dict(dotenv_values(path,interpolate=False))==values
    else:
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w',encoding='utf8') as f:
            f.write(''.join(k+'='+json.dumps(v,ensure_ascii=False)+'\n' for k,v in values.items()))
    identity=subprocess.check_output(['whoami','/user','/fo','csv'])
    sid=re.search(rb'S-1-5-(?:\d+-)*\d+',identity).group().decode()
    subprocess.run(['icacls',str(path),'/inheritance:r','/grant:r','*'+sid+':F','*S-1-5-18:F'],capture_output=True,check=True)
    return path


def variables(role,rows):
    return json.loads(cli(['variables','--service',rows[role]['service'],'--environment',ENVIRONMENT,'--json']))


def frozen(role):return dict(dotenv_values(PRIVATE/(role+'.env'),interpolate=False))


def additions(role):
    private=dict(dotenv_values(PRIVATE/'release.env',interpolate=False))
    return {**ADDED[role],'ACCOUNT_PROXY_SECRET':private['ACCOUNT_PROXY_SECRET']}


def expected(role,active=False):return {**frozen(role),**(additions(role) if active else {})}


def protected(rows,volumes):
    before=read(OUT/'predeploy.json')
    assert volumes==before['volumes'],'volumes changed'
    for role in set(rows)-set(ROLES):assert rows[role]==before['services'][role],role
    for role in ROLES:
        active=(OUT/('configured-'+role+'.json')).exists()
        assert variables(role,rows)==expected(role,active),role+' settings differ'


def deployment(id):
    return api('query($id:String!){deployment(id:$id){id status meta canRedeploy canRollback}}',{'id':id})['deployment']
