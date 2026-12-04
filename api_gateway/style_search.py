from api_gateway.transport import DependencyUnavailable


async def finish_search(service, params, result, features, upload_id, work):
    store=service.styles
    context=store.context(features['preferences'],features['feature_version'])
    parsed=result['parsed_query']
    if parsed.get('gender') and parsed['gender']!=params['target_audience']:
        from api_gateway.service import GatewayError
        raise GatewayError(409,'style_audience_conflict',{'applied_style':context})
    payload={'user_id':params['user_id'],'top_n':min(100,len(result['results']) or 1),
        'preference_mode':'style_v2','style_ids':context['effective_style_ids'],'policy_version':store.version,
        'label_version':store.label_version,'target_audience':context['target_audience'],'record_impressions':False,
        'candidates':[{'item_id':r['item_id'],'score':r['score']} for r in result['results']]}
    try:
        ranked=await service.internal('rec','/rerank-candidates',payload,work)
        lookup={r['item_id']:r for r in result['results']}
        rows=[{**lookup[r['item_id']],**{k:v for k,v in r.items() if k in
            ('combined_score','style_evidence','style_bonus','style_base_score','base_rank','rank')}}
            for r in ranked['recommendations'] if r['item_id'] in lookup]
    except DependencyUnavailable:
        work.degraded.add('rec')
        rows=store.reorder(result['results'],context['style_ids'])
    work.pipe.trace.append({'stage':'Q8','source':'rule','status':'executed','in':len(result['results']),
        'out':len(rows),'ms':0,'policy_version':store.version,'label_version':store.label_version,
        'style_combination':'OR_max','bonus':store.bonus,'legacy_signals_applied':False})
    evidence={r['item_id']:r.get('style_evidence') for r in rows}
    similarity=[{**r,'style_evidence':evidence.get(r['item_id']) or store.evidence(r['item_id'],context['style_ids'])} for r in result['results']]
    return {**result,'similarity_results':similarity,'personalized_results':rows,'upload_id':upload_id,
        'style_coverage':store.coverage(result['results'],context['style_ids']),
        'applied_style':context,'applied_persona_scores':{},'applied_weights':{},
        'persona_source':'style_v2','feature_version':features['feature_version']}
