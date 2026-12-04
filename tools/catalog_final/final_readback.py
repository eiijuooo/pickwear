"""Read current operating deployments, protected hashes and aggregate state only."""
import hashlib
import json
import re
from tools.railway_quality.paths import service_rows,remote,client,now
from tools.two_persona_release.paths import variables
from tools.two_persona_demo.baseline import CODE
from .paths import OUT,read,save


def main():
    before=read(OUT/'operating-baseline.json');rows,volumes=service_rows()
    services={}
    for role,prior in before['services'].items():
        settings=variables(role,rows)
        current_hash=hashlib.sha256(json.dumps(settings,sort_keys=True).encode()).hexdigest()
        services[role]={'deployment':rows[role]['deployment'],'image':rows[role]['image'],
            'same_deployment':rows[role]['deployment']==prior['row']['deployment'],
            'same_image':rows[role]['image']==prior['row']['image'],
            'settings_sha256':current_hash,'same_settings':current_hash==prior['settings_sha256']}
    runtime=remote(rows['api-gateway']['instance'],CODE)
    storage=remote(rows['api-gateway']['instance'],'''import sqlite3,os,json
c=sqlite3.connect('file:'+os.environ['ACCOUNT_DB_PATH']+'?mode=ro',uri=True)
tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'") if not r[0].startswith('sqlite_')]
print(json.dumps({'table_counts':{t:c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in tables},'journal_mode':c.execute('PRAGMA journal_mode').fetchone()[0]}))
c.close()
''')
    with client() as c:
        response=c.get('/');response.raise_for_status()
        assets={url:hashlib.sha256(c.get(url).content).hexdigest() for url in re.findall(r'(?:src|href)="(/assets/[^\"]+)"',response.text)}
    result={'at':now(),'services':services,'volumes_unchanged':volumes==before['volumes'],
        'runtime':runtime,'storage':storage,'aggregate_table_counts_unchanged':storage['table_counts']==before['storage']['table_counts'],
        'assets':assets,'frontend_assets_unchanged':assets==before['http']['assets'],
        'catalog_unchanged':runtime['catalog_sha256']==before['runtime']['api-gateway']['catalog_sha256'],
        'labels_unchanged':runtime['labels_sha256']==before['runtime']['api-gateway']['labels_sha256'],
        'ledger_before':before['runtime']['api-gateway']['used'],'ledger_after':runtime['used'],
        'task_provider_calls':0,'production_mutations':0,'individual_user_rows_read_or_exported':False}
    save(OUT/'operating-after.json',result)
    assert all(v['same_deployment'] and v['same_image'] and v['same_settings'] for v in services.values())
    assert result['catalog_unchanged'] and result['labels_unchanged'] and result['frontend_assets_unchanged']
    print({k:result[k] for k in ('catalog_unchanged','labels_unchanged','frontend_assets_unchanged','aggregate_table_counts_unchanged','ledger_before','ledger_after')})


if __name__=='__main__':main()
