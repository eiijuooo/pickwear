from datetime import datetime, timezone
from uuid import UUID
from .paths import OUT, OLD, POLICY, ROOT, read
from tools.style_lab.server import validate_review

PROFILE_FIELDS = {'user_id','target_audience','styles','expected_version'}


def validate_profile(value):
    if set(value)!=PROFILE_FIELDS:raise ValueError('preview_profile_fields_only')
    if not isinstance(value['user_id'],str):raise ValueError('uuid_required')
    uid=str(UUID(value['user_id']))
    if uid!=value['user_id']:raise ValueError('canonical_uuid_required')
    if value['target_audience'] not in ('men','women','unisex'):raise ValueError('audience_required')
    styles=value['styles'];policy=read(POLICY)
    if not isinstance(styles,list) or len(styles)>policy['selection']['maximum'] or len(set(styles))!=len(styles):
        raise ValueError('at_most_two_distinct_styles')
    if any(k not in policy['recommended'] for k in styles):raise ValueError('style_not_in_proposal_selection')
    if type(value['expected_version']) is not int or value['expected_version']<0:raise ValueError('invalid_version')
    return {'user_id':uid,'target_audience':value['target_audience'],'styles':styles,'mode':'isolated_style_preview',
            'policy_version':policy['version'],'legacy_applied':False,'version':value['expected_version']+1}


def validate_revision(value):
    samples=read(OUT/'samples.json');policy=read(POLICY)
    clean=validate_review(value,{c['case_id'] for c in samples['cases']},{s['key'] for s in policy['styles']})
    case=next(c for c in samples['cases'] if c['case_id']==value['case_id'])
    allowed=('before','after') if case['kind']=='swap' else ('item',)
    if value.get('side') not in allowed:raise ValueError('independent_side_required')
    clean.update(side=value['side'],criteria_version=policy['version'],review_version=policy['review_version'],
                 saved_at=datetime.now(timezone.utc).isoformat())
    return clean


def human_summary():
    current=read(OUT/'reviews.json') if (OUT/'reviews.json').exists() else {}
    history=[__import__('json').loads(s) for s in (OUT/'review-history.jsonl').read_text(encoding='utf8').splitlines()] if (OUT/'review-history.jsonl').exists() else []
    return {'reviewers':len({r['new']['reviewer'] for r in history}), 'reviewed_sides':len(current),
            'reviewed_cases':len({r['case_id'] for r in current.values()}),
            'corrected_sides':sum(r['decision']=='correct' for r in current.values()),
            'held_sides':sum(r['decision']=='hold' for r in current.values()), 'history_entries':len(history)}


def build(qa=False):
    samples=read(OUT/'samples.json');cases=[]
    path=OUT/('qa-reviews.json' if qa else 'reviews.json');reviews=read(path) if path.exists() else {}
    old_samples=read(OLD/'samples.json')
    for case in samples['cases']:
        results=[read(p) for p in (OUT/'results').glob(case['case_id']+'*.json') if read(p).get('case_id')==case['case_id']]
        results.sort(key=lambda r:r['started_at'])
        old=OLD/'results'/(case['case_id']+'.json')
        cases.append({**case,'results':results,'latest':results[-1] if results else None,
                      'previous':read(old) if old.exists() else None,
                      'reviews':{side:reviews.get(case['case_id']+':'+side) for side in ('item','before','after')}})
    contract3=[read(p) for p in (OUT/'contract3').glob('*.json')]
    return {'policy':read(POLICY),'sources':read(ROOT/'docs/proposals/style-sources-20261130.json'),
            'products':read(OUT/'catalog-probe.json')['products'],'cases':cases,
            'usage':read(OUT/'usage.json') if (OUT/'usage.json').exists() else {},'previous_usage':read(OLD/'usage.json'),
            'human':human_summary(),'contract3':contract3,'settings_scope':'isolated prototype only; no customer API writes',
            'app_name': '스타일 검수실'}
