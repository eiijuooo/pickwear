"""Compare immutable-catalog output against preserved pre-optimization source."""
import importlib.util
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from unittest.mock import MagicMock
from common.schema import RecommendRequest,RerankRequest
from rec_models.catalog import RecCatalog
from rec_models.recommend_service import RecommendService
from rec_models.bandit_store import Snapshot
from search_engine.retrieval import keyword_candidates
from search_engine.query_parser import parse_details
from search_engine.config import DEFAULT_MODES

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m4_followup'

def load(relative):
    spec=importlib.util.spec_from_file_location('legacy_'+Path(relative).stem,DEST/'baseline_code'/relative)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def main():
    catalog=RecCatalog(ROOT/'data',ROOT/'persona/persona_registry.json')
    store=MagicMock();store.snapshot.return_value=Snapshot({});store.record_impressions.return_value=True
    old=load('rec_models/recommend_service.py').RecommendService(catalog,store)
    new=RecommendService(catalog,store);retrieval=load('search_engine/retrieval.py')
    result={'version':catalog.version,'items':len(catalog.items),'vectors':len(catalog.ids),'snapshot':'fixed empty; no Redis mutation','checks':[]}
    for persona in (None,*catalog.registry):
        for clicked in (False,True):
            request=RecommendRequest(user_id='equivalence',persona_hint=persona,recent_clicks=list(catalog.items)[:3] if clicked else [],top_n=20,record_impressions=False)
            expected=old.recommend(request)['recommendations']
            for run in range(2):
                actual=new.recommend(request)['recommendations']
                result['checks'].append({'persona':persona,'clicks':clicked,'run':run,'equal':expected==actual})
                assert expected==actual
    for query in ('검정 와이드 슬랙스','여름 반팔 티셔츠','검정 후드','츄리닝 5만원 이하'):
        parsed,spans=parse_details(query)
        for mode in ('filter','soft','off'):
            modes={**DEFAULT_MODES,'COLOR_MAIN':mode}
            expected=retrieval.keyword_candidates(catalog,parsed,spans,modes)
            actual=keyword_candidates(catalog,parsed,spans,modes)
            assert expected==actual
            result['checks'].append({'query':query,'color_mode':mode,'equal':True,'candidates':len(actual)})
            request=RerankRequest(user_id='equivalence',top_n=20,record_impressions=False,candidates=[{'item_id':r['item_id'],'score':r['keyword_score']} for r in actual])
            assert old.recommend(request,True)['recommendations']==new.recommend(request,True)['recommendations']
    result['passed']=True
    (DEST/'equivalence.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passed':True,'checks':len(result['checks']),'rerank_cases':12}))

if __name__=='__main__':main()
