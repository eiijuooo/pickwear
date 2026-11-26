"""Reconstruct historical request with empty isolated state; compare season only."""
import hashlib
import json
import socket
from choice_review_data import ROOT, DATA, SOURCE, read, denied
from choice_followup_analysis import OUT, BUDGET, SEASON, SET_COUNT, LIMIT


def main():
    socket.socket.connect=denied
    socket.create_connection=denied
    from rec_models.catalog import RecCatalog
    from rec_models.recommend_service import RecommendService
    from rec_models.bandit_store import Snapshot
    from rec_models.profile import persona_fit
    from common.schema import RecommendRequest
    from api_gateway.outfit import build_outfit_sets, swap_outfit
    from api_gateway.outfit_pool import eligible
    from search_engine.config import DEFAULT_MODES
    destination=OUT/'historical-season.json'
    if destination.exists():raise SystemExit('Preserve existing season evidence')
    old=read(SOURCE/'quality-rules/quality.json')['requests']['general']
    catalog=RecCatalog(DATA,ROOT/'persona/persona_registry.json')
    request=RecommendRequest(user_id=old['input']['user_id'],persona_scores={'value':100},top_n=50,
                             target_audience='men',record_impressions=False)
    ranked=RecommendService(catalog,None).recommend(request,snapshot_override=Snapshot({}))
    candidates=ranked['recommendations'];fits=persona_fit(catalog,{'value':1.0})
    output={'scope':'Reconstructed original request; offline production functions; empty test bandit/click state',
            'catalog':catalog.version,'provider_calls':0,'human_evaluators':0,'historical_request_id':old['body']['request_id'],
            'candidates':[{'item_id':r['item_id'],'score':r['score']} for r in candidates],'runs':{}}
    for label,season,mode in [('unspecified',None,'soft'),('fall_soft',SEASON,'soft'),('fall_filter_proposal',SEASON,'filter')]:
        params={**old['input'],'season':season,'include_outer':'auto'};modes={**DEFAULT_MODES,'SEASON':mode}
        ids=[r['item_id'] for r in candidates if eligible(catalog.items[r['item_id']],params,modes) and r['item_id'] in catalog.positions][:20]
        matrix={a:{b:float(catalog.matrix[catalog.positions[a]]@catalog.matrix[catalog.positions[b]]) for b in ids} for a in ids}
        board=build_outfit_sets(catalog.items,candidates,params,modes=modes,persona_fits=fits,similarities=matrix)
        pools=board.pop('_pools');swaps=[]
        for rows in board['sets']:
            assert sum(r['price'] for r in rows)==rows[0]['set_total_price']<=BUDGET
            swaps.append(swap_outfit(catalog.items,pools,{**params,'item_ids':[r['item_id'] for r in rows],'swap_slot':'top','limit':LIMIT},modes=modes,similarities=matrix) if any(r['slot']=='top' for r in rows) else None)
        output['runs'][label]={'params':params,'modes':modes,'board':board,'swaps':swaps,
          'summary':{'sets':len(board['sets']),'swappable_top_sets':sum(bool(s and s['alternatives']) for s in swaps),
             'all_items_include_fall':[all(SEASON in r.get('season',[]) for r in rows) for rows in board['sets']],
             'totals':[rows[0]['set_total_price'] for rows in board['sets']]}}
    signature=lambda board:[[(r['item_id'],r['price'],r['set_total_price']) for r in rows] for rows in board['sets']]
    output['historical_output_reproduced']=signature(output['runs']['unspecified']['board'])==signature(old['body'])
    destination.write_text(json.dumps(output,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'historical_output_reproduced':output['historical_output_reproduced'],'runs':{k:v['summary'] for k,v in output['runs'].items()},'calls':0}))


if __name__=='__main__':main()
