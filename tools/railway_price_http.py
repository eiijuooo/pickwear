"""Bounded external checks against the exact base/candidate price files. No AI budget."""
import argparse,json,time
from pathlib import Path
import httpx
import pyarrow.parquet as pq
from dotenv import dotenv_values
from railway_functional_price_release import ROOT,OUT,CUSTOMER,read,save


def sample(phase):
    base=ROOT/'tmp/v1-price-review-20261125/candidate-data/index/v20261119-2200'
    data=base if phase=='before' else Path(read('price-selection')['candidate'])
    items={r['item_id']:r for r in pq.read_table(data/'items.parquet').to_pylist()}
    scores={r['item_id']:r for r in pq.read_table(data/'item_persona_scores.parquet').to_pylist()}
    selected=json.loads((ROOT/'tmp/v1-price-review-20261125/input/observations.json').read_text(encoding='utf-8'))
    result={'phase':phase,'catalog_version':data.name,'requests':{},'checks':{}}
    password=dotenv_values(ROOT/'data/runtime/railway-20261123/demo-access.env',interpolate=False)['DEMO_PASSWORD']
    user='price-release-api-20261125'
    try:
        with httpx.Client(auth=('viewer',password),timeout=20,trust_env=False) as c:
            def call(name,path,payload=None):
                start=time.perf_counter();r=c.post(CUSTOMER+path,json=payload) if payload is not None else c.get(CUSTOMER+path)
                b=r.json();result['requests'][name]={'status':r.status_code,'ms':(time.perf_counter()-start)*1000,'input':payload,'body':b}
                assert r.status_code==200,(name,r.status_code)
                assert b['catalog_version']==data.name,(name,b['catalog_version']);return b
            call('save','/api/onboarding/select',{'user_id':user,'persona_scores':{'value':100.0}})
            filtered=call('filter','/api/personalized-search',{'user_id':user,'query':'유니폼브릿지 바지 6만원 이하','top_k':50,'target_audience':'men'})
            rec=call('recommend',f'/api/recommend?user_id={user}&top_n=50&target_audience=men')
            board=call('board','/api/budget-set',{'user_id':user,'budget':200000,'anchor_item_id':'2383020','target_audience':'men'})
            swap=call('swap','/api/outfit/swap',{'user_id':user,'budget':200000,'target_audience':'men',
                'item_ids':['5186941','2383020','7397184'],'swap_slot':'top'})
            for row in selected['observations']:
                key=row['item_id'];actual=call('item-'+key,'/api/items/'+key)['item'];expected=items[key]
                assert all(actual[k]==expected[k] for k in ('price','list_price','discount_rate','price_checked_at'))
        for rows in board['sets']:
            assert all(r['price']==items[r['item_id']]['price'] for r in rows)
            assert sum(r['price'] for r in rows)==rows[0]['set_total_price']<=200000
            assert any(r['item_id']=='2383020' and r['locked'] for r in rows)
        for r in swap['alternatives']:
            assert r['price']==items[r['item_id']]['price']
            assert r['set_total_price']==items['2383020']['price']+items['7397184']['price']+r['price']
            assert r['delta_price']==r['price']-items['5186941']['price']
        for r in rec['recommendations']:
            assert r['price']==items[r['item_id']]['price']
            assert abs(r['persona_fit']-scores[r['item_id']]['value'])<1e-9
        assert all(r['price']<=60000 for r in filtered['results'])
        present=any(r['item_id']=='2383006' for r in filtered['results'])
        assert present==(items['2383006']['price']<=60000)
        assert all(not r['body'].get('ai',{}).get('provider_calls',0) for r in result['requests'].values())
        result['checks']={'22_item_prices_and_dates':True,'recommend_price_and_fit':True,'outfit_and_swap_sums':True,
            'filter_max_60000':True,'wide_pants_in_filter':present,'no_provider_attempts':True}
        result['pass']=True
    except Exception as error:
        result['error_type']=type(error).__name__;result['pass']=False
        raise
    finally:
        save('external-price-'+phase,result)
        print(json.dumps({'phase':phase,'pass':result.get('pass'),'checks':result['checks']}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['before','after']);sample(p.parse_args().phase)
