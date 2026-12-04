"""Published snapshot summary, computed once; no raw access or pipeline rerun."""
from collections import Counter
import os
from api_gateway.human_verification import read_review
import pyarrow.parquet as pq

FLAGGED_LIMIT=200
PAGE_SIZE=20
COVERAGE_WARNING=0.5


def catalog_summary(catalog,data):
    rows=pq.read_table(data/'index'/catalog.version/'items.parquet').to_pylist()
    counts=Counter(r['curation_status'] for r in rows)
    reasons=Counter(reason for r in rows for reason in r['curation_reasons'])
    flagged=[r for r in rows if r['curation_status']=='flagged']
    representatives=Counter()
    for key in catalog.items:
        scores=catalog.persona_scores[key];maximum=max(scores.values())
        for persona,value in scores.items():
            if value==maximum:representatives[persona]+=1
    return {'manifest':catalog.manifest,'counts':catalog.counts,'curation_status':dict(counts),
            'reasons':dict(reasons),'reason_semantics':'multi-label; totals may exceed item count',
            'flagged_items':[{k:v for k,v in r.items() if k not in ('source_image_url','search_text')} for r in flagged[:FLAGGED_LIMIT]],
            '_flagged_all':[{k:v for k,v in r.items() if k not in ('source_image_url','search_text')} for r in flagged],
            'flagged_total':len(flagged),'flagged_limit':FLAGGED_LIMIT,
            'representatives':dict(representatives),'representative_definition':'max published persona score; ties count in each persona; service items only',
            'rule_hits':catalog.manifest['persona']['rule_hits'],'rule_hits_scope':'all source items; existing published manifest calculation',
            'human_error_rate':read_review(os.environ.get('HUMAN_VERIFICATION_FILE'),catalog.version),
            'vector_coverage':{'source':coverage(len(rows),sum(bool(r.get('has_embedding')) for r in rows),'all source items'),
                               'service':coverage(len(catalog.items),catalog.counts['index_items'],'service approved/flagged')},
            'stages':stage_rows(catalog.manifest['stages'])}


def coverage(items,vectors,scope):
    value=vectors/items if items else None
    return dict(item_count=items,vector_count=vectors,value=value,scope=scope,
                source='published catalog and validated vector flags',warning=value is not None and value<COVERAGE_WARNING)


def stage_rows(stages):
    units={'S1':'상품','S2':'상품별 이미지','S3':'유효 이미지','S4':'원천 전체 상품',
           'S5':'상태 부여 상품(제외 상품 포함)','S6':'원천 유효 벡터 행','S7':'서비스 색인 벡터 행','S8':'검증 색인 행'}
    return [{**r,'unit':units.get(r['stage'],'미확인'),'conversion':r['out']/r['in'] if r.get('in') and r.get('out') is not None else None,
             'conversion_scope':'within this stage only; not previous stage survival'} for r in stages]


def flagged_page(summary,page):
    if isinstance(page,bool) or page<1:raise ValueError('invalid_page')
    rows=summary.get('_flagged_all',summary['flagged_items'])
    rows=sorted(rows,key=lambda r:r['item_id'])
    size=PAGE_SIZE
    if page>max(1,(len(rows)+size-1)//size):raise ValueError('page_out_of_range')
    return {'page':page,'page_size':size,'total':len(rows),'sort':'item_id ascending lexical',
            'items':[{**r,'image_url':f"/api/images/{r['item_id']}?size=thumb"} for r in rows[(page-1)*size:page*size]]}
