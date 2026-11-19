"""Tiny real HTTP smoke for a fresh rehearsal, never production."""
import argparse,hashlib,json,sys,tarfile
from pathlib import Path
import httpx
from dotenv import dotenv_values
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.object_store import ObjectStore
from smoke_test import check_meta,validate_sets

def run(target,bundle):
    config=dotenv_values(target/'.env');config['OBJECT_STORE_ENDPOINT']='http://127.0.0.1:19090'
    store=ObjectStore(config,attempts=1);store.ensure_bucket()
    client=httpx.Client(base_url='http://127.0.0.1:19300',timeout=20,trust_env=False)
    records=[];user='rehearsal-v11-user'
    def request(name,method,path,**kwargs):
        r=client.request(method,path,**kwargs);r.raise_for_status();body=r.json()
        check_meta(body,'v20261119-2200');records.append({'stage':name,'response':body})
        with (target/'smoke-http.jsonl').open('a',encoding='utf-8') as log:log.write(json.dumps(records[-1],ensure_ascii=False)+'\n')
        return body
    health=request('health','GET','/health');assert health['ai_configuration']['ai_disabled'] is True
    headers={'X-Admin-Token':config['ADMIN_TOKEN']}
    before=request('before','GET','/api/admin/stats',headers=headers)['ai_calls']
    on=request('onboarding','POST','/api/onboarding',json={'user_id':user,'fit_pref':'over','target_audience':'women'})
    assert request('select','POST','/api/onboarding/select',json={'user_id':user,'persona_scores':on['persona_scores']})['stored']
    features=request('features','GET','/api/features/'+user)
    rec=request('recommend','GET','/api/recommend',params={'user_id':user,'top_n':6});assert rec['recommendations']
    search=request('keyword','POST','/api/personalized-search',json={'user_id':user,'query':'검정 슬랙스','top_k':6});assert search['similarity_results']
    params={'user_id':user,'budget':300000,'set_count':2}
    general=request('outfit','POST','/api/budget-set',json=params);validate_sets(general,300000)
    anchor=general['sets'][0][0]['item_id'];params['anchor_item_id']=anchor
    fixed=request('fixed','POST','/api/budget-set',json=params);validate_sets(fixed,300000,anchor)
    rows=fixed['sets'][0];slot=next(r['slot'] for r in rows if r['item_id']!=anchor)
    swapped=request('swap','POST','/api/outfit/swap',json={'user_id':user,'budget':300000,'item_ids':[r['item_id'] for r in rows],'swap_slot':slot,'limit':3})
    assert swapped['alternatives'];assert all(r['set_total_price']<=300000 for r in swapped['alternatives'])
    # Seed only actual sample image pair + all runs metadata from verified archive.
    import pyarrow.parquet as pq
    assets=pq.read_table(target/'data/processed/assets.parquet').to_pylist()
    sample=next(row for row in assets if row['item_id']==anchor)
    keys={sample['object_key'],sample['thumb_key']};seeded=[]
    with tarfile.open(bundle) as tar:
        manifest=json.load(tar.extractfile('bundle-manifest.json'))
        for entry in manifest['objects']:
            if entry['key'] not in keys and not entry['key'].startswith('runs/'):continue
            data=tar.extractfile(entry['path']).read();assert hashlib.sha256(data).hexdigest()==entry['sha256']
            if store.head(entry['key']) is None:
                store.call('put_object',Key=entry['key'],Body=data,ContentType=entry['content_type'],Metadata=entry['metadata'],IfNoneMatch='*')
            assert hashlib.sha256(store.get(entry['key'])).hexdigest()==entry['sha256'];seeded.append(entry['key'])
        store.call('put_bucket_lifecycle_configuration',LifecycleConfiguration={'Rules':manifest['bucket']['lifecycle']})
    images=[]
    for size,key in [('original',sample['object_key']),('thumb',sample['thumb_key'])]:
        r=client.get(f'/api/images/{anchor}',params={'size':size});r.raise_for_status()
        assert r.content==store.get(key);images.append({'size':size,'sha256':hashlib.sha256(r.content).hexdigest()})
    after=request('after','GET','/api/admin/stats',headers=headers)['ai_calls'];assert before==after
    assert client.get('/api/not-an-endpoint').status_code==404
    assert client.get('/api/admin/stats').status_code==401
    assert client.get('/api/admin/stats',headers={'X-Admin-Token':'wrong'}).status_code==401
    assert httpx.get('http://127.0.0.1:19501/_stcore/health',trust_env=False).status_code==200
    result={'status':'passed','user_id':user,'features':features['features'],'anchor':anchor,'seeded':seeded,'images':images,
            'provider_before':before,'provider_after':after,'records':records,'ui_scope':'HTTP only, not browser'}
    (target/'smoke.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'passed','requests':len(records),'objects_restored':len(seeded)}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('target',type=Path);p.add_argument('bundle',type=Path);a=p.parse_args();run(a.target,a.bundle)
