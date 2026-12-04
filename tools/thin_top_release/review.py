"""Validate real exported judgments for the selected scope, never synthesize them."""
import shutil
from .paths import *

REQUIRED = ('women-winter-auto', 'women-street')
V2_ONLY = ('men-casual',)
ALLOWED = ('그대로 입을 만함', '한 벌 교체', '고를 안 없음')


def validate(value, cards):
    assert value['pack'] == 'thin-top-policy-20261201'
    assert value['source'] == 'human_browser_export'
    fingerprints = {c['id']: c['fingerprint'] for c in cards}
    judgments = value['judgments']
    assert len({j['case_id'] for j in judgments}) == len(judgments), 'duplicate judgment'
    for j in judgments:
        assert j['case_id'] in fingerprints
        assert j['fingerprint'] == fingerprints[j['case_id']], 'changed evidence'
        assert j['judgment'] in ALLOWED
    by_id = {j['case_id']: j for j in judgments}
    return {'required': [by_id[k] for k in REQUIRED if k in by_id],
            'missing': [k for k in REQUIRED if k not in by_id],
            'outside_deployment_scope': [by_id[k] for k in V2_ONLY if k in by_id],
            'needs_case_handling': [k for k in REQUIRED if k in by_id and
                                    by_id[k]['judgment'] != ALLOWED[0]]}


def main():
    assert sha(OUT/'deployment-manifest.json') == MANIFEST_SHA
    m = read(OUT/'deployment-manifest.json')
    assert m['source_sha'] == SOURCE
    checked = {}
    refs = [m['source_archive'], m['operating_baseline'], m['frontend']['html']]
    refs += list(m['artifacts'].values()) + m['frontend']['assets'] + list(m['evidence'].values())
    for ref in refs:
        actual = sha(ROOT/ref['path']); assert actual == ref['sha256'], ref['path']
        checked[ref['path']] = actual
    cards = read(OUT/'review-data.json')['cards']
    downloads = Path.home()/'Downloads'
    records = []
    for path in sorted(downloads.glob('thin-top-human-review-20261201*.json')):
        value = read(path); verdict = validate(value, cards)
        records.append({'original_path': str(path), 'sha256': sha(path),
                        'value': value, 'validation': verdict})
    assert records, 'no human export found; request only missing two female cards'
    records.sort(key=lambda r: r['value']['saved_at'])
    selected = records[-1]; verdict = selected['validation']
    assert not verdict['missing'], verdict['missing']
    # A negative/swap judgment must be handled explicitly, never counted as approval.
    assert not verdict['needs_case_handling'], verdict['needs_case_handling']
    for i, record in enumerate(records, 1):
        dest = OUT/f'human-export-{i}.json'
        if dest.exists(): assert sha(dest) == record['sha256']
        else: shutil.copyfile(record['original_path'], dest)
        record['preserved_path'] = dest.relative_to(ROOT).as_posix()
        record.pop('value')
    result = {'at': now(), 'scope': SCOPE, 'source_sha': SOURCE,
              'required_case_ids': list(REQUIRED), 'v2_only_case_ids': list(V2_ONLY),
              'records': records, 'selected_export': selected['preserved_path'],
              'required_judgments': verdict['required'],
              'outside_scope_judgments_preserved': verdict['outside_deployment_scope'],
              'deployment_condition_met': True, 'reviewers': 1, 'in_scope_count': 2,
              'in_scope_wear': 2, 'independent_product_selections': 0,
              'winter_applied_example': {'item_id': '4251981', 'returned_rank': 4,
                  'algorithm_first_id': '5840392', 'selected_by': 'agent_for_prior_check',
                  'human_action': 'judged shown combination wearable; no separate product ID selection'},
              'prior_six_judgments_reused': True, 'new_ai_calls': 0,
              'original_evidence_hash_checks': checked}
    save(OUT/'release-human-verification.json', result, exclusive=True)
    save(OUT/'authorization-v1.json', {'at': now(), 'source_sha': SOURCE,
        'candidate_manifest_sha256': MANIFEST_SHA, 'scope': SCOPE,
        'runtime_policy': 'complete-first-v1', 'allowed_roles': list(ROLES),
        'user_instruction': '상의 조건·후보 보충 반영＋complete-first-v1 유지; 실제 판단 처리 후 Railway 반영',
        'local_runtime_changes_allowed': False, 'new_AI_calls_allowed': 0,
        'style_V2_activation_allowed': False,
        'human_verification_sha256': sha(OUT/'release-human-verification.json')}, exclusive=True)
    print({'verified_required_judgments': 2, 'result': 'both wearable',
           'v2_judgment_preserved_not_deployed': len(verdict['outside_deployment_scope']),
           'artifact_checks': len(checked), 'source': SOURCE})


if __name__ == '__main__': main()
