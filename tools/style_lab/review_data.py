"""Read-only views of experiment outputs; human reviews remain separate."""
from collections import Counter
from .paths import OUT, ROOT, read
import json


def human_history():
    path=OUT/'review-history.jsonl'
    return [json.loads(line) for line in path.read_text('utf8').splitlines() if line.strip()] if path.exists() else []


def human_counts(reviews, history):
    actions=[x['new'] for x in history if x['new'].get('source')=='human']
    people={r['reviewer'] for r in list(reviews.values())+actions}
    counts=Counter(r['decision'] for r in reviews.values())
    return {'reviewers':len(people),'reviewed':len(reviews),'corrected':counts['correct'],
            'held':counts['hold'],'accepted':counts['accept'],'recorded_actions':len(actions),
            'counting':'reviewed/corrected/held are latest unique cases; reviewers include preserved history'}


def build(include_qa=False):
    samples=read(OUT/'samples.json');cases=[]
    reviews=read(OUT/'reviews.json') if (OUT/'reviews.json').exists() else {}
    displayed=read(OUT/'qa-reviews.json') if include_qa and (OUT/'qa-reviews.json').exists() else reviews
    observations=read(OUT/'assistant-observations.json') if (OUT/'assistant-observations.json').exists() else {'notes':[]}
    for case in samples['cases']:
        if case['split']=='repeat':continue
        path=OUT/'results'/(case['case_id']+'.json')
        retry=OUT/'results'/(case['case_id']+'-retry.json')
        result=read(retry if retry.exists() else path) if path.exists() else None
        if result and result.get('value'):
            result['proposed_labels']=[s['key'] for s in result['value']['styles'] if s['degree']>=read(OUT/'criteria.json')['label_threshold']]
        notes=[n for n in observations['notes'] if case['case_id'] in n['cases']]
        cases.append({**case,'result':result,'review':displayed.get(case['case_id']),'assistant_notes':notes})
    app_config=(ROOT/'frontend/src/config.ts').read_text('utf8')
    import re
    app_name=re.search(r'APP_NAME\s*=\s*"([^"]+)"',app_config).group(1)
    return {'app_name':app_name,'cases':cases,'products':samples['products'],'criteria':read(OUT/'criteria.json'),
            'catalog_version':samples['catalog_version'],'scope':'격리 AI 라벨 실험 · 고객 정책 미반영 · 상품 사진 나열, 실제 착장 아님',
            'usage':read(OUT/'usage.json') if (OUT/'usage.json').exists() else {},
            'human':human_counts(reviews,human_history()),
            'counts':{'products':samples['product_case_count'],'outfits':samples['outfit_cases'],'swaps':samples['swap_pairs'],'holdout':samples['holdout_count']},
            'analysis':read(OUT/'analysis.json') if (OUT/'analysis.json').exists() else None}
