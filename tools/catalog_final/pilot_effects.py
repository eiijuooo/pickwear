"""Narrow, unpaid counterfactual with real calculators/ASGI. Not release admission."""
import asyncio
import copy
import os
from unittest.mock import patch
from common.style_policy import StyleStore
from common.style_artifact import digest
from tools.catalog_cleanup import environment
from tools.thin_top_policy import harness
from tools.railway_quality.paths import guard
from .paths import ROOT,OUT,DATA,read,save


async def scenario(case,key,provisional,use_new):
    original=StyleStore.__init__
    def initialize(store,catalog):
        original(store,catalog)
        if use_new:
            assert not set(store.labels)&set(provisional['items'])
            store.labels={**store.labels,**copy.deepcopy(provisional['items'])}
            store.scope='provisional_counterfactual_not_published'
            store.label_version='pilot-first50-47@'+digest(provisional)[:12]
            store.artifact={**store.artifact,'publication_approved':False,'artifact_sha256':digest(provisional),
                'held_item_ids':sorted(set(store.artifact.get('held_item_ids',[]))|set(provisional['held']))}
    # Rec lazily creates its StyleStore on the first request, after create().
    # Keep this isolated injection active until all requests have finished.
    patcher=patch.object(StyleStore,'__init__',initialize);patcher.start()
    try:
        with patch.object(harness,'SNAPSHOT',DATA):svc,client,internal=await harness.create()
    except BaseException:patcher.stop();raise
    try:
        user='cafe0001-0000-4000-8000-000000000001'
        setting=await harness.select(svc,client,user,case['target'],[case['style']])
        ctx={'user_id':user,**guard(setting['applied_style'])}
        flow=read(OUT/'candidate'/key/'flow.json')
        search=next(r['body'] for r in flow['requests'] if r['name']=='photo-text')
        ranked=svc.styles.reorder(search['similarity_results'],[case['style']])
        request=next(r for r in flow['requests'] if r['path']=='/api/budget-set')
        payload={**request['input'],**ctx}
        response=await client.post('/api/budget-set',json=payload);assert response.status_code==200,response.text
        board=response.json();rows=board['sets'][0]
        assert any(r['item_id']==payload['anchor_item_id'] and r['locked'] for r in rows)
        assert sum(r['price'] for r in rows)==rows[0]['set_total_price']<=payload['budget']
        swap_request=next(r for r in flow['requests'] if r['path']=='/api/outfit/swap')
        swap={**swap_request['input'],**ctx,'outfit_request_id':board['request_id'],'item_ids':[r['item_id'] for r in rows]}
        response=await client.post('/api/outfit/swap',json=swap);assert response.status_code==200,response.text
        alternatives=response.json();old_top=next(r for r in rows if r['slot']=='top')
        for row in alternatives['alternatives']:
            assert row['set_total_price']==sum(r['price'] for r in rows)-old_top['price']+row['price']<=payload['budget']
            assert row['delta_price']==row['price']-old_top['price']
            if swap.get('top_requirement')=='thin_long_sleeve':assert row['sleeve']=='long' and row['thickness']=='thin'
        held_evidence={k:svc.styles.evidence(k,[case['style']]) for k in provisional['held']}
        if use_new:assert all(r['support']==0 and r['status']=='held' for r in held_evidence.values())
        return {'search_scope':'same saved real successful-cache candidates, actual StyleStore.reorder; no new search provider request',
            'search':ranked,'board':board,'swap':alternatives,'held_evidence':held_evidence,
            'baseline_first_set_matches_previous_rehearsal':[[i['item_id'] for i in s] for s in board['sets']]==[[i['item_id'] for i in s] for s in request['body']['sets']],
            'fixed_and_budget':True,'swap_prices_and_explicit_top':True,'published':False}
    finally:
        await client.aclose();await internal.client.aclose();patcher.stop()


async def run():
    provisional=read(OUT/'full-labeling/provisional-labels.json');cases=read(OUT/'cases.json');results=[]
    for key,case in cases.items():
        old=await scenario(case,key,provisional,False);new=await scenario(case,key,provisional,True)
        ids=lambda rows:[r['item_id'] for r in rows]
        results.append({'case':key,'input':case,'before':old,'provisional_after':new,
            'same_search_order':ids(old['search'])==ids(new['search']),
            'same_first_set':ids(old['board']['sets'][0])==ids(new['board']['sets'][0]),
            'same_swap_order':ids(old['swap']['alternatives'])==ids(new['swap']['alternatives'])})
    save(OUT/'full-labeling/connection-impact.json',{'scope':'actual ASGI gateway/search/rec, Memory Redis; in-memory provisional label injection, not artifact release or real network validation',
        'base_labels':24,'provisional_new':47,'content_holds':3,'new_provider_calls':0,'operating_changes':0,
        'new_human_judgments':0,'full_labeling_complete':False,'cases':results})
    print([{'case':r['case'],'same_search':r['same_search_order'],'same_first_set':r['same_first_set'],
        'same_swaps':r['same_swap_order'],'baseline_reproduced':r['before']['baseline_first_set_matches_previous_rehearsal']} for r in results])


if __name__=='__main__':
    environment.OUT=OUT
    with patch.dict(os.environ,environment.candidate_environment()):asyncio.run(run())
