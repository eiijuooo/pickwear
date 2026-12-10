"""Narrow follow-up release using the existing frontend-only deployment checks."""
from pathlib import Path
import argparse
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.login_home_v3 import release

release.OUT=ROOT/'output/login-home-selection-20261209'

def freeze():
    assert not (release.OUT/'predeploy.json').exists(),'Preserve existing baseline'
    previous=json.loads((ROOT/'output/login-home-v3-20261209/release-manifest.json').read_text())
    rows,volumes=release.inventory()
    assert rows['frontend']['status']=='SUCCESS'
    assert rows['frontend']['deployment']==previous['frontend']['deployment']
    public=release.public()
    assert public['assets']==previous['public']['assets']
    release.save('predeploy.json',{'at_kst':release.now(),'services':rows,'volumes':volumes,
        'settings':release.settings(rows),'public':public,'frontend_source':previous['source'],
        'frontend_only':True,'config_changes':False})
    print(json.dumps({'source':previous['source'],'deployment':rows['frontend']['deployment']}))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['freeze','stage','deploy','status','verify','rollback'])
    parser.add_argument('--source')
    args=parser.parse_args()
    if args.action=='freeze':freeze()
    elif args.action=='stage':release.stage(args.source)
    else:getattr(release,args.action)()
