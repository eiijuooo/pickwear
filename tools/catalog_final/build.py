"""Reuse the verified builder with a new, unpublished, isolated output only."""
import json
from common.style_artifact import digest
from tools.catalog_cleanup import audit,build
from .paths import *

def main():
    assert not (OUT/'audit-summary.json').exists(),'preserve previous candidate; inspect before rebuilding'
    audit.OUT=OUT;audit.NEW_VERSION=VERSION;audit.BASE=BASE
    build.OUT=OUT;build.NEW_VERSION=VERSION;build.BASE=BASE;build.DATA=DATA;build.RELEASE=LIVE
    audit.main();build.main()
    folder=DATA/'index'/VERSION;m=read(folder/'manifest.json')
    m.update(previous_current='v20261203-1800',run_id='catalog-final-20261203')
    m['derivation']['operating_comparison_catalog']='v20261203-1800'
    save(folder/'manifest.json',m)
    for path in (OUT/'artifacts').glob('*-candidate.json'):
        value=read(path);value['catalog_manifest_sha256']=digest(m);save(path,value)
    print(json.dumps({'candidate':VERSION,'published':False,'manifest_sha256':sha(folder/'manifest.json')}))

if __name__=='__main__':main()
