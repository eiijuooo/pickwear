"""M8 actual nginx/API contract audit. Uses only published APIs; never AI ON."""
import base64,json,time,uuid
from pathlib import Path
from datetime import datetime,timezone
import httpx

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m8/http.json'
def main():
    if DEST.exists():raise RuntimeError('Evidence already exists')
    records=[];checks=[];user='m8-audit-'+uuid.uuid4().hex
    with httpx.Client(base_url='http://127.0.0.1:3000',timeout=20,trust_env=False) as client:
        def call(method,path,body=None,status=200):
            start=time.perf_counter();r=client.request(method,path,json=body) if body is not None else client.request(method,path)
            data=r.json() if 'application/json' in r.headers.get('content-type','') else None
            records.append({'at':datetime.now(timezone.utc).isoformat(),'path':path,'method':method,'status':r.status_code,'ms':(time.perf_counter()-start)*1000,'response':data,'content_type':r.headers.get('content-type')})
            with DEST.with_suffix('.jsonl').open('a',encoding='utf-8') as log:log.write(json.dumps(records[-1],ensure_ascii=False)+'\n')
            assert r.status_code==status,(path,r.status_code,data)
            if data:
                assert all(k in data for k in ('request_id','catalog_version','trace'))
                assert data['catalog_version']=='v20261116-0441'
                assert data.get('ai',{}).get('provider_calls',0)==0
            return data,r
        health,_=call('GET','/health')
        assert health['ai_configuration']['ai_disabled'] is True
        call('GET','/');call('GET','/customer/board')
        p,_=call('GET','/api/personas')
        rec,_=call('GET',f'/api/recommend?user_id={user}&top_n=12')
        assert len(rec['recommendations'])==12
        on,_=call('POST','/api/onboarding',{'user_id':user,'fit_pref':'over','color_pref':'neutral'})
        selected,_=call('POST','/api/onboarding/select',{'user_id':user,'persona_scores':on['persona_scores']})
        assert selected['stored']
        after,_=call('GET',f'/api/recommend?user_id={user}&top_n=12&price_weight=0&preferred_fit=over')
        assert after['applied_weights']['price']==0 and after['persona_source']!='default'
        search,_=call('POST','/api/personalized-search',{'user_id':user,'query':'검정 와이드 슬랙스','top_k':12,'personalization_weight':.7,'target_audience':'all'})
        assert search['similarity_results'] and search['personalized_results']
        checks.append({'name':'two_lists','counts':[len(search[k]) for k in ('similarity_results','personalized_results')]})
        outfit,_=call('POST','/api/budget-set',{'user_id':user,'budget':200000,'set_count':3})
        assert len(outfit['sets'])==3
        anchor=outfit['sets'][0][0]['item_id']
        event={'user_id':user,'event_type':'outfit_pick','item_id':anchor,'request_id':outfit['request_id'],'event_id':uuid.uuid4().hex}
        ev,_=call('POST','/api/events',event);duplicate,_=call('POST','/api/events',event)
        assert ev['stored'] and duplicate['duplicate']
        fixed,_=call('POST','/api/budget-set',{'user_id':user,'budget':200000,'set_count':3,'anchor_item_id':anchor})
        assert all(anchor in [i['item_id'] for i in s] for s in fixed['sets'])
        assert all(s[0]['set_total_price']<=200000 and 'item_mean_score' in s[0] for s in fixed['sets'])
        rows=fixed['sets'][0];slot=next(i['slot'] for i in rows if i['item_id']!=anchor)
        swap={'user_id':user,'budget':200000,'item_ids':[i['item_id'] for i in rows],'swap_slot':slot,'limit':6}
        first,_=call('POST','/api/outfit/swap',swap)
        assert first['alternatives'] and all(i['set_total_price']<=200000 for i in first['alternatives'])
        seen=[i['item_id'] for i in first['alternatives']]
        second,_=call('POST','/api/outfit/swap',{**swap,'exclude_item_ids':seen})
        assert not set(seen)&{i['item_id'] for i in second['alternatives']}
        short,_=call('POST','/api/budget-set',{'user_id':user,'budget':1,'anchor_item_id':anchor})
        assert short['budget_shortfall'] and not short['sets']
        exp,_=call('POST','/api/explain-results',{'user_id':user,'item_ids':[anchor]})
        assert exp['reason_source']=='template'
        call('GET',f'/api/items/{anchor}')
        _,image=call('GET',f'/api/images/{anchor}?size=original')
        assert image.headers.get('x-request-id') and image.headers.get('x-catalog-version')
        call('GET','/api/images/nonexistent?size=thumb',status=404)
        call('POST','/api/events',{'user_id':user,'event_type':'image_error','item_id':anchor,'request_id':fixed['request_id'],'event_id':uuid.uuid4().hex})
        b64=base64.b64encode(image.content).decode()
        call('POST','/api/personalized-search',{'user_id':user,'image_base64':b64},status=503)
        mixed,_=call('POST','/api/personalized-search',{'user_id':user,'image_base64':b64,'query':'검정 슬랙스','top_k':5})
        assert mixed['similarity_results']
        call('POST','/api/personalized-search',{'user_id':user,'image_base64':'not-an-image'},status=422)
        call('GET','/api/not-an-endpoint',status=404)
        checks.append({'name':'all_contract_checks','passed':True,'persona_count':len(p['personas']),'synthetic_user':user,'anchor':anchor})
    DEST.write_text(json.dumps({'records':records,'checks':checks},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'requests':len(records),'checks':checks},ensure_ascii=False))
if __name__=='__main__':main()
