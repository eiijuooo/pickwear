"""Add finite snapshots/assets; preserve all earlier preview data and raw evidence."""
import hashlib
import json
from pathlib import Path
import shutil
from choice_review_data import ROOT, DATA, VERSION, read
from choice_followup_analysis import OUT, PRIOR, BUDGET

PUBLIC=ROOT/'output/v1-choice-preview-20261125'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    from rec_models.catalog import RecCatalog
    from rec_models.profile import persona_fit
    from api_gateway.outfit import build_outfit_sets,swap_outfit
    from api_gateway.outfit_pool import eligible
    from search_engine.config import DEFAULT_MODES
    destination=PUBLIC/'followup.json'
    if destination.exists():raise SystemExit('Preserve completed follow-up materials')
    catalog=RecCatalog(DATA,ROOT/'persona/persona_registry.json')
    original=read(PUBLIC/'data.json');analysis=read(OUT/'analysis.json');season=read(OUT/'historical-season.json')
    controlled=read(PRIOR/'outfits.json')
    output={'catalog':VERSION,'provider_calls':0,'noOuterBoards':{},'boardExtras':{},'seasonReview':season,
            'missingTopFacts':{},'scope':'Existing no-outer option and missing-top swaps computed offline; not live API'}
    def snapshot(source,key):
        meta={'request_id':'offline-followup-'+key,'catalog_version':VERSION,'ai':{'provider_calls':0},'trace':[]}
        return {'board':{**meta,**source['board']},'swaps':[None if s is None else {**meta,**s} for s in source['swaps']]}
    for taste,pair in analysis['missing_top'].items():
        output['noOuterBoards'][taste]={'1734014':snapshot(pair['existing_no_outer_option'],taste+'-no-outer')}
        c=pair['current']
        output['missingTopFacts'][taste]={'anchor_id':'1734014','remaining':c['anchor_remaining'],
            'affordable_top_count':len(c['affordable_catalog_tops']),
            'cheapest_catalog_top':c['affordable_catalog_tops'][0],
            'O3_top_ids':[r['item_id'] for r in c['O3']['top']],
            'first_top_budget_attempts':[r for r in c['O5_budget_attempts'] if r['assembly_index']==0 and r['slot']=='top'],
            'summary':c['summary'],'no_outer_summary':pair['existing_no_outer_option']['summary']}
        output['boardExtras'][taste]={}
        candidates=controlled['cases']['pants'][taste]['ranked']['recommendations']
        for anchor,existing in original['boards'][taste].items():
            if not any(not any(r['slot']=='top' for r in rows) for rows in existing['board']['sets']):continue
            params={'user_id':'offline-preview','budget':BUDGET,'set_count':3,'target_audience':'men','season':None,'include_outer':'auto','anchor_item_id':anchor}
            ids=[r['item_id'] for r in candidates if eligible(catalog.items[r['item_id']],params,DEFAULT_MODES) and r['item_id'] in catalog.positions][:20]
            matrix={a:{b:float(catalog.matrix[catalog.positions[a]]@catalog.matrix[catalog.positions[b]]) for b in ids} for a in ids}
            matrix[anchor]=dict(zip(catalog.ids,map(float,catalog.matrix@catalog.matrix[catalog.positions[anchor]])))
            board=build_outfit_sets(catalog.items,candidates,params,modes=DEFAULT_MODES,persona_fits=persona_fit(catalog,{taste:1.0}),similarities=matrix)
            assert [[r['item_id'] for r in rows] for rows in board['sets']]==[[r['item_id'] for r in rows] for rows in existing['board']['sets']]
            extras=[]
            for i,rows in enumerate(board['sets']):
                extra={}
                if not any(r['slot']=='top' for r in rows):
                    swap=swap_outfit(catalog.items,board['_pools'],{**params,'item_ids':[r['item_id'] for r in rows],'swap_slot':'outer','limit':6},modes=DEFAULT_MODES,similarities=matrix)
                    extra['outer']={**swap,'request_id':f'offline-extra-{taste}-{anchor}-{i}','catalog_version':VERSION,'trace':[],'ai':{'provider_calls':0}}
                    kept=sum(r['price'] for r in rows if r['slot']!='outer')
                    assert all(kept+r['price']==r['set_total_price']<=BUDGET for r in swap['alternatives'])
                extras.append(extra)
            output['boardExtras'][taste][anchor]=extras
    ids=set()
    def collect(value):
        if isinstance(value,dict):
            if isinstance(value.get('item_id'),str) and 'price' in value:ids.add(value['item_id'])
            for v in value.values():collect(v)
        elif isinstance(value,list):
            for v in value:collect(v)
    collect(output)
    import pyarrow.parquet as pq
    assets={r['item_id']:r for r in pq.read_table(DATA/'index'/VERSION/'assets.snapshot.parquet').to_pylist()}
    added={};store=None
    for key in sorted(ids):
        target=PUBLIC/'images'/f'{key}.image'
        if target.exists():continue
        sources=[ROOT/'tmp/v1-price-stability-20261125/visual/assets'/f'{key}.webp',ROOT/'output/v1-design-preview-20261124/preview-assets'/f'{key}.image']
        prior=next((p for p in sources if p.exists()),None)
        if prior:shutil.copy2(prior,target)
        else:
            from common.object_store import ObjectStore
            store=store or ObjectStore();target.write_bytes(store.get(assets[key]['thumb_key']))
        added[key]={'sha256':sha(target),'source':str(prior.relative_to(ROOT)) if prior else 'Existing local MinIO read-only thumbnail'}
    destination.write_text(json.dumps(output,ensure_ascii=False,default=str)+'\n',encoding='utf-8',newline='\n')
    manifest={'source_hashes':{str(p.relative_to(ROOT)):sha(p) for p in [OUT/'analysis.json',OUT/'historical-season.json',PUBLIC/'data.json']},
              'followup_sha256':sha(destination),'new_assets':added,'provider_calls':0}
    (PUBLIC/'followup-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'new_assets':len(added),'extra_swap_anchors':{t:len(v) for t,v in output['boardExtras'].items()},'provider_calls':0}))


if __name__=='__main__':main()
