"""Experiment guards only: never calls a provider or operating service."""
import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.style_lab import review_data
from tools.style_lab.common.ai_gateway import Gateway, ExperimentStopped, MAX_GENERATIONS, RESERVED_USD, USD_CAP, MAX_RETRIES
from tools.style_lab.paths import ROOT, CRITERIA, read
from tools.style_lab.schema import semantic_issues
from tools.style_lab.server import validate_review
from tools.style_lab.analyze import totals, accepted


class StyleContractTest(unittest.TestCase):
    def setUp(self):
        self.keys=[s['key'] for s in read(CRITERIA)['styles']]
        self.value={'target_ids':['007'],'state':'style_evidence','styles':[
            {'key':k,'degree':2 if i==0 else 0,'support':['구조','절제된 표면'] if i==0 else [],'counter':[]}
            for i,k in enumerate(self.keys)]}

    def test_independent_styles_and_string_ids(self):
        self.assertEqual(semantic_issues(self.value,['007']),[])
        self.assertIn('target_identity_mismatch',semantic_issues(self.value,['7']))

    def test_missing_style_is_not_filled_with_zero(self):
        self.value['styles'].pop()
        self.assertIn('missing_or_duplicate_style',semantic_issues(self.value,['007']))
        self.assertEqual(len(self.value['styles']),2)

    def test_neutral_and_unknown_not_accepted_as_direct(self):
        for state in ('neutral_basic','undeterminable','outside_supported'):
            self.value['state']=state
            self.assertIn('neutral_outside_unknown_with_direct_label',semantic_issues(self.value,['007']))

    def test_direct_state_needs_label(self):
        self.value['styles'][0]['degree']=1
        self.assertIn('positive_state_without_direct_label',semantic_issues(self.value,['007']))

    def test_structured_success_is_not_contract_success(self):
        self.assertFalse(accepted({'status':'ok','semantic_issues':['missing_or_duplicate_style']}))
        self.assertFalse(accepted({'status':'provider_error'}))


class BudgetGuardTest(unittest.TestCase):
    def setUp(self):
        self.gateway=Gateway.__new__(Gateway)
        self.gateway.db=sqlite3.connect(':memory:')
        self.gateway.db.execute('CREATE TABLE calls (id INTEGER PRIMARY KEY,job TEXT,kind TEXT,started TEXT,status TEXT,reserved REAL,actual REAL,payload_sha TEXT,meta TEXT)')
        self.addCleanup(self.gateway.db.close)

    def test_worst_case_is_under_declared_cap(self):
        self.assertLess(MAX_GENERATIONS*RESERVED_USD,USD_CAP)

    def test_attempts_and_unknown_failures_consume_capacity(self):
        for i in range(MAX_GENERATIONS):self.gateway.record(str(i),'generate','hash',RESERVED_USD)
        with self.assertRaisesRegex(ExperimentStopped,'experiment_limit'):
            self.gateway.record('extra','generate','hash',RESERVED_USD)
        self.assertEqual(self.gateway.stats()['generation_attempts'],MAX_GENERATIONS)
        self.assertEqual(self.gateway.stats()['unknown_generation_usage'],MAX_GENERATIONS)

    def test_retry_limit_is_independent(self):
        for i in range(MAX_RETRIES):self.gateway.record(str(i),'retry','hash',RESERVED_USD)
        with self.assertRaisesRegex(ExperimentStopped,'retry_limit'):
            self.gateway.record('extra','retry','hash',RESERVED_USD)

    def test_count_tokens_is_separate_from_generation(self):
        self.gateway.record('one','count','hash')
        self.assertEqual(self.gateway.stats()['generation_attempts'],0)
        self.assertEqual(self.gateway.stats()['count_token_requests'],1)

    def test_actual_cost_does_not_release_attempt_reservation(self):
        key=self.gateway.record('one','generate','hash',RESERVED_USD)
        self.gateway.finish(key,'ok',{},.001)
        self.assertEqual(self.gateway.stats()['reserved_usd'],RESERVED_USD)
        self.assertEqual(self.gateway.stats()['known_actual_usd'],.001)


class HumanReviewTest(unittest.TestCase):
    def setUp(self):
        self.keys={s['key'] for s in read(CRITERIA)['styles']}
        self.value={'case_id':'one','decision':'hold','source':'human','reviewer':'별칭','reason':'확인 필요','labels':[],'state':'undeterminable'}

    def test_unknown_preserved_separate_from_neutral(self):
        actual=validate_review(self.value,{'one'},self.keys)
        self.assertEqual(actual['state'],'undeterminable')

    def test_correction_needs_reason(self):
        self.value.update(decision='correct',reason=' ')
        with self.assertRaisesRegex(ValueError,'correction_reason_required'):validate_review(self.value,{'one'},self.keys)

    def test_neutral_does_not_accept_style_labels(self):
        self.value.update(state='neutral_basic',labels=[next(iter(self.keys))])
        with self.assertRaisesRegex(ValueError,'non_style_state_with_labels'):validate_review(self.value,{'one'},self.keys)

    def test_empty_direct_labels_can_only_be_held(self):
        self.value.update(state='style_evidence',decision='accept')
        with self.assertRaisesRegex(ValueError,'direct_label_required'):validate_review(self.value,{'one'},self.keys)
        self.value['decision']='hold'
        validate_review(self.value,{'one'},self.keys)

    def test_automation_never_in_human_counts(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp',prefix='style-lab-test-') as tmp:
            target=Path(tmp).resolve()
            assert target.is_relative_to(ROOT.resolve())
            sample={'cases':[],'products':{},'catalog_version':'test','product_case_count':0,'outfit_cases':0,'swap_pairs':0,'holdout_count':0}
            (target/'samples.json').write_text(json.dumps(sample))
            (target/'criteria.json').write_text(CRITERIA.read_text('utf8'),encoding='utf8')
            (target/'qa-reviews.json').write_text(json.dumps({'one':{**self.value,'source':'automation'}}),encoding='utf8')
            with patch.object(review_data,'OUT',target):
                self.assertEqual(review_data.build(include_qa=True)['human']['reviewed'],0)

    def test_reviewers_preserved_when_same_case_is_revised(self):
        first={**self.value,'reviewer':'first','decision':'hold'}
        second={**self.value,'reviewer':'second','decision':'correct'}
        result=review_data.human_counts({'one':second},[{'new':first},{'new':second}])
        self.assertEqual((result['reviewers'],result['reviewed'],result['corrected'],result['held']),(2,1,1,0))

    def test_automation_history_is_not_a_reviewer(self):
        result=review_data.human_counts({},[{'new':{**self.value,'source':'automation'}}])
        self.assertEqual((result['reviewers'],result['recorded_actions']),(0,0))


class OutfitArithmeticTest(unittest.TestCase):
    def test_swap_prices_anchor_and_budget_independent_of_style(self):
        products={'a':{'price':88200},'b':{'price':37050},'c':{'price':29890}}
        case={'kind':'swap','before':['b','a'],'after':['c','a'],'before_total':125250,'after_total':118090,'delta':-7160,'anchor':'a','budget':150000}
        self.assertTrue(all(totals(case,products)[k] for k in ('sum_matches','budget_ok','anchor_kept')))
        broken=copy.deepcopy(case);broken['after_total']=125250
        self.assertFalse(totals(broken,products)['sum_matches'])


if __name__=='__main__':unittest.main()
