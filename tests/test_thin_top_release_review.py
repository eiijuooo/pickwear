from tools.thin_top_release.review import validate
import unittest


def exported(ids=('women-winter-auto', 'women-street')):
    return {'pack': 'thin-top-policy-20261201', 'source': 'human_browser_export',
            'judgments': [{'case_id': k, 'fingerprint': k, 'judgment': '그대로 입을 만함',
                           'reason': ''} for k in ids]}


CARDS = [{'id': k, 'fingerprint': k} for k in ('women-winter-auto', 'women-street', 'men-casual')]


def test_v1_scope_does_not_require_v2_judgment():
    result = validate(exported(), CARDS)
    assert result['missing'] == [] and len(result['required']) == 2
    assert result['outside_deployment_scope'] == []


def test_absence_and_negative_are_not_auto_approved():
    value = exported(('women-street',))
    value['judgments'][0]['judgment'] = '한 벌 교체'
    result = validate(value, CARDS)
    assert result['missing'] == ['women-winter-auto']
    assert result['needs_case_handling'] == ['women-street']


def test_old_evidence_and_automatic_test_not_human_review():
    value = exported(); value['judgments'][0]['fingerprint'] = 'old'
    with unittest.TestCase().assertRaises(AssertionError): validate(value, CARDS)
    value = exported(); value['source'] = 'automated_browser_test'
    with unittest.TestCase().assertRaises(AssertionError): validate(value, CARDS)


def test_optional_actual_v2_judgment_preserved_without_expanding_scope():
    result = validate(exported(tuple(c['id'] for c in CARDS)), CARDS)
    assert len(result['required']) == 2
    assert result['outside_deployment_scope'][0]['case_id'] == 'men-casual'


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(unittest.FunctionTestCase(v) for k, v in list(globals().items()) if k.startswith("test_"))
