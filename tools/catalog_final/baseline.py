"""Read-only production freeze. No deployment, cache writes, or member DB writes."""
import hashlib,json,re,subprocess
from PIL import Image
from tools.railway_quality.paths import client,remote,service_rows,now
from tools.two_persona_demo.baseline import CODE
from tools.two_persona_release.paths import variables
from tools.member_release.paths import deployment
from .paths import *

def main():
    assert not (OUT/'operating-baseline.json').exists()
    rows,volumes=service_rows();services={};runtime={}
    for role in ('rec-models','search-engine','api-gateway','frontend'):
        value=variables(role,rows);dep=deployment(rows[role]['deployment'])
        services[role]={'row':rows[role],'settings_sha256':hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest(),
          'public_settings':{k:value.get(k) for k in ['DATA_DIR','STYLE_LABEL_PATH','STYLE_LABEL_SHA256','STYLE_LABEL_VERSION','SEARCH_COLOR_REVIEW_PATH','SEARCH_COLOR_SHA256','PRODUCT_PRESENTATION_PATH','PRODUCT_PRESENTATION_SHA256','OUTFIT_SELECTION_POLICY','STYLE_RANK_BONUS','ACCOUNT_DB_PATH','ACCOUNT_AUTH_ENABLED','RAILWAY_DOCKERFILE_PATH','VITE_STYLE_V2','VITE_ACCOUNT_AUTH']},'deployment':dep}
    for role in ('search-engine','api-gateway'):runtime[role]=remote(rows[role]['instance'],CODE)
    # Tables and aggregate counts only, no users, passwords, cookies or raw DB.
    storage=remote(rows['api-gateway']['instance'],'''import json,os,sqlite3
p=os.environ['ACCOUNT_DB_PATH'];c=sqlite3.connect('file:'+p+'?mode=ro',uri=True)
tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'") if not r[0].startswith('sqlite_')]
print(json.dumps({'path':p,'journal_mode':c.execute('PRAGMA journal_mode').fetchone()[0],'table_counts':{t:c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in tables}}))
c.close()
''')
    with client() as c:
        response=c.get('/');response.raise_for_status()
        http={'status':response.status_code,'html_sha256':hashlib.sha256(response.content).hexdigest(),'assets':{u:hashlib.sha256(c.get(u).content).hexdigest() for u in re.findall(r'(?:src|href)="(/assets/[^\"]+)"',response.text)}}
        images=[]
        for key in ('7389753','1100326','3579885','1882525'):
            r=c.get('/api/images/'+key+'?size=original');r.raise_for_status()
            p=OUT/'images'/(key+'.image');p.parent.mkdir(exist_ok=True);p.write_bytes(r.content)
            with Image.open(p) as im:im.load();images.append({'item_id':key,'path':str(p.relative_to(OUT)),'sha256':sha(p),'format':im.format,'size':list(im.size)})
    save(OUT/'operating-baseline.json',{'at':now(),'source_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'services':services,'volumes':volumes,'runtime':runtime,'http':http,'storage':storage,'production_mutations':0})
    save(OUT/'image-evidence.json',images)
    print(json.dumps({'catalog':runtime['api-gateway']['catalog'],'labels':runtime['api-gateway']['labels'],'used':runtime['search-engine']['used'],'frontend':rows['frontend']['deployment'],'images':len(images)}))

if __name__=='__main__':main()
