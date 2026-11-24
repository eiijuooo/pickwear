"""Compare actual old/new HTTP bodies and prepare finite visual review sheets."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import sys
import httpx
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/v1-candidate-validation-20261124'
sys.path.insert(0,str(ROOT/'tools'))
from v1_candidate_measure import collector,seed_user
from time import sleep


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def write(path,value):
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)


def corrected_swap(label):
    # Prior quality run sent an unsupported anchor field to swap (422).
    # Keep that evidence; use the UI's actual swap contract in a supplement.
    old=read(OUT/f'quality-{label}/quality.json')
    folder=OUT/f'quality-{label}/swap-corrected';folder.mkdir(exist_ok=False)
    c=collector(folder,label+'-quality:')
    try:
        rows=old['outfits']['anchored']['body']['sets'][0]
        result=c.call('gateway','/api/outfit/swap',{'user_id':'quality-outfit-anchored',
            'budget':200000,'item_ids':[r['item_id'] for r in rows],
            'swap_slot':'top','target_audience':'men'},allow_failure=True)
        write(folder/'response.json',result)
        print(label,'corrected anchor swap',result['status'],flush=True)
    finally:c.close()


def compare():
    old=read(OUT/'quality-baseline/quality.json');new=read(OUT/'quality-fixed/quality.json')
    fields=['results','similarity_results','personalized_results','parsed_query','search_mode']
    cases=[]
    for a,b in zip(old['cases'],new['cases']):
        x,y=a['response']['body'],b['response']['body']
        cases.append({'case':a['case']['id'],'statuses':[a['response']['status'],b['response']['status']],
            'equal':{k:x.get(k)==y.get(k) for k in fields},
            'top10':[{'rank':i+1,**{k:r.get(k) for k in ('item_id','name','category_l1','color','fit','price','gender','discount_rate')}}
                     for i,r in enumerate(y['similarity_results'][:10])],
            'parsed':y['parsed_query'],'mode':y['search_mode'],
            'condition_trace':[t for t in y['trace'] if t.get('stage') in ('Q3','Q4','Q5')],
            'ai':y['ai'],'degraded':y.get('degraded',[])})
    tastes={}
    for taste in ('value','quality'):
        a=old['personalization'][taste]['body'];b=new['personalization'][taste]['body']
        tastes[taste]={'equal':{k:a.get(k)==b.get(k) for k in fields},
            'items':[{'rank':i+1,**{k:r.get(k) for k in ('item_id','price','discount_rate','fit','material','personal_components','combined_score')}}
                     for i,r in enumerate(b['personalized_results'])]}
    outfits={}
    for kind in ('general','anchored'):
        a=old['outfits'][kind]['body'];b=new['outfits'][kind]['body']
        outfits[kind]={'sets_equal':a['sets']==b['sets'],'sums':[{
            'ids':[r['item_id'] for r in rows],'actual_sum':sum(r['price'] for r in rows),
            'server_sum':rows[0]['set_total_price'],'within_budget':sum(r['price'] for r in rows)<=b['budget'],
            'anchor_maintained':kind=='general' or any(r['item_id']=='2383020' and r['locked'] for r in rows)} for rows in b['sets']]}
    for kind,path in [('general','quality.json'),('anchored','swap-corrected/response.json')]:
        rows=[]
        for label in ('baseline','fixed'):
            r=read(OUT/f'quality-{label}'/path)
            rows.append(r['outfits']['general-swap'] if kind=='general' else r)
        outfits[kind+'-swap']={'statuses':[r['status'] for r in rows],
             'alternatives_equal':rows[0]['body'].get('alternatives')==rows[1]['body'].get('alternatives')}
    result={'scope':'Different old/new backend containers, identical catalog/cached vectors/input and isolated state',
            'cases':cases,'personalization':tastes,'outfits':outfits,
            'supplier_counts':{'baseline':old['ai_after'],'fixed':new['ai_after']}}
    write(OUT/'quality-comparison.json',result)
    print('five search cases:',[(r['case'],all(r['equal'].values())) for r in cases])
    print('outfit comparison:',outfits)


def matched_outfit(label):
    folder=OUT/f'quality-{label}/matched-outfit';folder.mkdir(exist_ok=False)
    prefix=label+'-quality:';c=collector(folder,prefix);user='quality-anchor-matched'
    try:
        seed_user(c.redis,prefix,user)
        board=c.call('gateway','/api/budget-set',{'user_id':user,'budget':200000,
            'anchor_item_id':'2383020','target_audience':'men'},allow_failure=True)
        payload={'user_id':user,'budget':200000,'target_audience':'men',
            'item_ids':[r['item_id'] for r in board['body']['sets'][0]],'swap_slot':'top'}
        warm=c.call('gateway','/api/outfit/swap',payload,allow_failure=True)
        # Expire only this disposable user's pool, never production or whole DB.
        c.redis.expire(prefix+'cache:outfit_pool:'+user,1);sleep(1.1)
        cold=c.call('gateway','/api/outfit/swap',payload,allow_failure=True)
        write(folder/'response.json',{'board':board,'warm':warm,'expired_pool':cold,'ai_after':c.counters()})
        print(label,'matched outfit',board['status'],warm['status'],cold['status'])
    finally:c.close()


def final_compare():
    result=read(OUT/'quality-comparison.json')
    bodies={label:read(OUT/f'quality-{label}/quality.json') for label in ('baseline','fixed')}
    for i,row in enumerate(result['cases']):
        stages=[]
        for label in ('baseline','fixed'):
            t=next(t for t in bodies[label]['cases'][i]['response']['body']['trace'] if t['stage']=='Q6')
            stages.append({k:v for k,v in t.items() if k!='ms'})
        row['applied_conditions_equal']=stages[0]==stages[1];row['applied_conditions']=stages[1]
    a,b=[read(OUT/f'quality-{label}/matched-outfit/response.json') for label in ('baseline','fixed')]
    result['matched_anchor_followup']={}
    for phase in ('board','warm','expired_pool'):
        field='sets' if phase=='board' else 'alternatives'
        result['matched_anchor_followup'][phase]={'equal':a[phase]['body'][field]==b[phase]['body'][field],
            'statuses':[a[phase]['status'],b[phase]['status']],'reference_only_ms':[a[phase]['ms'],b[phase]['ms']]}
    result['earlier_unmatched_swap']='Kept separate: baseline pool expired and rebuilt, fixed pool hit. IDs/order same; scores differed. Matched hit/hit and miss/miss compare above.'
    write(OUT/'quality-final-comparison.json',result)
    print('same conditions',all(r['applied_conditions_equal'] for r in result['cases']))
    print('matched anchor',result['matched_anchor_followup'])


def gallery():
    quality=read(OUT/'quality-fixed/quality.json');folder=OUT/'visual-review';folder.mkdir(exist_ok=False)
    assets=folder/'assets';assets.mkdir();password=dotenv_values(OUT/'private.env')['SITE_PASSWORD']
    groups={c['case']['id']:c['response']['body']['similarity_results'][:10] for c in quality['cases']}
    for taste,r in quality['personalization'].items():groups['taste-'+taste]=r['body']['personalized_results'][:10]
    for kind in ('general','anchored'):
        rows=[]
        for n,items in enumerate(quality['outfits'][kind]['body']['sets']):
            rows.extend([{**r,'review_label':f'Set {n+1} / '+r['slot']} for r in items])
        groups['outfit-'+kind]=rows
    hashes={}
    with httpx.Client(base_url='http://127.0.0.1:19580',auth=('viewer',password),trust_env=False,timeout=15) as client:
        for rows in groups.values():
            for row in rows:
                identifier=row['item_id']
                if identifier in hashes:continue
                response=client.get('/api/images/'+identifier,params={'size':'thumb'});response.raise_for_status()
                body=response.content;(assets/(identifier+'.image')).write_bytes(body)
                hashes[identifier]={'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body),'content_type':response.headers.get('content-type')}
    style='body{font-family:Arial,Malgun Gothic,sans-serif;margin:24px;color:#222}h1{font-size:24px}section{display:grid;grid-template-columns:repeat(5,1fr);gap:12px}article{border:1px solid #bbb;padding:10px}img{width:100%;height:245px;object-fit:contain;background:#fafafa}p{font-size:14px;margin:5px 0;overflow-wrap:anywhere}'
    for name,rows in groups.items():
        cards=[]
        for i,row in enumerate(rows):
            details=' / '.join(str(row.get(k,'')) for k in ('category_l1','color','fit','gender'))
            text=html.escape(row.get('name',''));identifier=row['item_id']
            cards.append(f'<article><b>{i+1}. {identifier} {row.get("review_label","")}</b><img src="assets/{identifier}.image"><p>{text}</p><p>{html.escape(details)}</p><p>{row["price"]:,}원</p></article>')
        (folder/(name+'.html')).write_text('<!doctype html><meta charset="utf-8"><style>'+style+'</style><h1>Visual evidence — '+name+'</h1><p>Actual returned products / isolated backend / no supplier calls. Qualitative sample, not formal accuracy.</p><section>'+''.join(cards)+'</section>',encoding='utf-8')
    write(folder/'manifest.json',{'files':hashes,'groups':{k:[r['item_id'] for r in v] for k,v in groups.items()}})
    print('visual review assets',len(hashes))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['swap','matched','compare','final','gallery']);p.add_argument('--label');a=p.parse_args()
    if a.action=='swap':corrected_swap(a.label)
    elif a.action=='matched':matched_outfit(a.label)
    else:{'compare':compare,'final':final_compare,'gallery':gallery}[a.action]()
