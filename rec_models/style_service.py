"""Independent style preference, neutral fallbacks, fixed explicit audience."""
from common.style_policy import StyleStore, enabled, audience_matches, validate_selection
from itertools import zip_longest
from common.catalog_stages import allowed as stage_allowed

POOL = 200
BASE_SCORE = .5


def recommend_style(service, request, rerank_only):
    if not enabled():raise ValueError('style_mode_unavailable')
    store=getattr(service,'styles',None)
    if store is None:
        store=StyleStore(service.catalog);service.styles=store
    if request.policy_version!=store.version or request.label_version!=store.label_version:
        raise ValueError('style_artifact_version_mismatch')
    ids=validate_selection(request.style_ids)
    allowed={k for k,i in service.catalog.items.items() if i['curation_status'] in ('approved','flagged')
             and stage_allowed(i, 'search' if rerank_only else 'recommend')
             and audience_matches(i,request.target_audience)}
    if rerank_only:
        rows=[{'item_id':c.item_id,'score':float(c.score or 0)} for c in request.candidates if c.item_id in allowed]
        discovery='input_candidates_only'
    else:
        # Cover all categories and add matching labeled items before truncation.
        # Partial-label selection is disclosed and never implies catalog absence.
        matches=[k for k in sorted(allowed) if store.evidence(k,ids)['support']>0]
        baseline=[]
        for category in ('top','pants','outer'):
            baseline.extend(k for k in sorted(allowed) if service.catalog.items[k]['category_l1']==category)
        by_cat={c:[k for k in baseline if service.catalog.items[k]['category_l1']==c] for c in ('top','pants','outer')}
        coverage=[key for group in zip_longest(*[values[:POOL] for values in by_cat.values()]) for key in group if key is not None]
        selected=list(dict.fromkeys(matches+coverage))[:POOL]
        rows=[{'item_id':k,'score':BASE_SCORE} for k in selected]
        discovery='catalog_labeled_matches_and_neutral_coverage'
    ranked=store.reorder(rows,ids)
    output=[]
    for row in ranked[:request.top_n]:
        item={k:v for k,v in service.catalog.items[row['item_id']].items() if k not in ('search_text','source_image_url')}
        output.append({**item,**row,'raw_score':row['combined_score'],'score':row['combined_score'],
            'image_url':f"/api/images/{row['item_id']}?size=thumb",'is_exploration':False,
            'score_components':{'base':row['style_base_score'],'style':row['style_bonus']},'persona_fit':0})
    return {'recommendations':output,'applied_weights':{},'model_type':'style_v2_rule','persona_scores':{},
        'style_coverage':{**store.coverage(output,ids),'scope':'returned_recommendations_only'},
        'session_interest':{},'trace':[{'stage':'R_style','source':'rule','status':'executed','in':len(rows),'out':len(output),'ms':0,
            'candidate_scope':discovery,'policy_version':store.version,'label_version':store.label_version,
            'label_scope':store.scope,'labeled_items':len(store.labels),'legacy_signals_applied':False}], 'degraded':[]}
