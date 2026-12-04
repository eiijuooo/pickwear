import copy
from pathlib import Path
import tempfile
import threading
import unittest
from common.style_artifact import digest
from tools.catalog_final import resume_contract as contract
from tools.catalog_final.resume_control import QualityControl
from tools.catalog_final.checkpoint import Ledger, RateLimiter


def observation():
    return {'target': {'status': 'identified', 'kind': 'shirt_blouse', 'view': 'whole',
        'outline_visible': True, 'surface_visible': True, 'closure_visible': True,
        'description': '앞 단추가 있는 흰색 셔츠'},
        'features': {k: 'absent' for k in contract.features()}}


class ResumeContractTests(unittest.TestCase):
    def check(self, value, category='top', subtype='셔츠/블라우스'):
        return contract.validate(value, {'id': 'unchanged'}, {'id': 'unchanged'},
            {'category_l1': category, 'category_l2': subtype})

    def test_registration_only_locates_target(self):
        hint = contract.target_hint({'category_l1': 'top', 'category_l2': '셔츠/블라우스',
            'sub_category_raw': '셔츠', 'color': 'white', 'name': 'SECRET-NAME', 'price': 99999, 'brand': 'BRAND'})
        self.assertNotIn('SECRET-NAME', contract.prompt(hint)); self.assertNotIn('99999', contract.prompt(hint))
        self.assertEqual(len(hint), 4)

    def test_inner_contamination_is_not_silently_corrected(self):
        value = observation(); value['features'].update(shirt_structure='present', tshirt_structure='present')
        original = copy.deepcopy(value); result = self.check(value)
        self.assertIn('target_feature_contamination:shirt_and_inner', result['issues'])
        self.assertEqual(result['publication'], 'hold'); self.assertEqual(value, original)

    def test_detail_outline_cannot_pass_as_neutral(self):
        value = observation(); value['target'].update(kind='pants', view='detail')
        value['features'].update(regular_outline='present', plain_surface='present')
        result = self.check(value, 'pants', '카고/워크')
        self.assertIn('visibility_overclaim:detail_outline', result['issues'])
        self.assertEqual(result['publication'], 'hold')

    def test_fleece_denim_conflict_is_review_not_forced_label(self):
        value = observation(); value['target']['kind'] = 'jacket_coat'; value['features']['denim_structure'] = 'present'
        result = self.check(value, 'outer', '플리스/무스탕')
        self.assertIn('registered_fleece_vs_observed_denim_needs_review', result['content_holds'])
        self.assertEqual(result['publication'], 'hold')

    def test_valid_unknown_and_detail_holds_do_not_stop_batch(self):
        value = observation(); value['target'].update(status='ambiguous', kind='uncertain', view='detail',
            outline_visible=False, surface_visible=False, closure_visible=False)
        value['features'] = {k: 'unobservable' for k in contract.features()}
        result = self.check(value)
        self.assertTrue(result['valid']); self.assertEqual(result['publication'], 'hold')
        control = QualityControl()
        for _ in range(60): control.record(result | {'stage': 'content_hold'})
        self.assertIsNone(control.reason)

    def test_obscured_region_is_not_absence(self):
        value = observation(); value['target']['closure_visible'] = False
        self.assertIn('visibility_absence_unverified:closure', self.check(value)['issues'])
        value['features']['concealed_closure'] = 'unobservable'
        self.assertTrue(self.check(value)['valid'])

    def test_visible_local_drape_not_confused_with_full_outline(self):
        value = observation(); value['target'].update(view='partial', outline_visible=False)
        value['features'].update({k:'unobservable' for k in contract.SILHOUETTE})
        value['features'].update(soft_drape='present', gathered_volume='present')
        result = self.check(value)
        self.assertTrue(result['valid'])
        self.assertEqual(result['publication'], 'hold')
        self.assertIn('partial_frame_full_garment_unverified', result['content_holds'])

    def test_unsupported_absence_stays_held_but_is_not_positive_shape_inference(self):
        value = observation(); value['target'].update(view='partial', outline_visible=False)
        value['features'].update(regular_outline='unobservable', oversized_outline='unobservable')
        result = self.check(value)
        self.assertIn('visibility_absence_unverified:straight_work_cut', result['issues'])
        self.assertEqual(result['publication'], 'hold')
        control = QualityControl()
        for _ in range(3): control.record(result | {'stage':'content_hold'})
        self.assertIsNone(control.reason)
        value['features']['straight_work_cut'] = 'present'
        positive = self.check(value)
        for _ in range(2): control.record(positive | {'stage':'content_hold'})
        self.assertIn('visibility_overclaim', control.reason)

    def test_polo_boundary_not_mislabeled_as_two_garments(self):
        value = observation(); value['features'].update(tshirt_structure='present', shirt_structure='present')
        result = self.check(value, 'top', '카라/헨리넥')
        self.assertNotIn('target_feature_contamination:shirt_and_inner', result['issues'])
        self.assertIn('collared_tshirt_feature_scope_unresolved', result['content_holds'])
        self.assertEqual(result['publication'], 'hold')

    def test_cancelled_before_generation_is_not_provider_failure_or_new_stop(self):
        control = QualityControl()
        for _ in range(2): control.record({'stage':'content_hold', 'issues':['visibility_overclaim:outline']})
        original = control.reason
        for _ in range(5): control.record({'stage':'cancelled_unstarted','issues':[]})
        self.assertEqual(control.completed, 2)
        self.assertEqual(control.reason, original)
        for _ in range(2): control.record({'stage':'provider_failure'})
        self.assertEqual(control.reason, original)

    def test_upper_features_on_pants_blocked(self):
        value = observation(); value['target']['kind'] = 'pants'; value['features']['shirt_structure'] = 'present'
        self.assertIn('target_feature_contamination:upper_on_pants', self.check(value, 'pants')['issues'])

    def test_partial_outline_never_auto_admitted_even_if_model_claims_visibility(self):
        value = observation(); value['target']['view'] = 'partial'
        value['features'].update(sweat_structure='present', regular_outline='present')
        result = self.check(value)
        self.assertTrue(result['valid']); self.assertEqual(result['publication'], 'hold')
        self.assertIn('partial_frame_full_garment_unverified', result['content_holds'])

    def test_sweat_pants_scope_is_held_without_inventing_target_confusion(self):
        value = observation(); value['target']['kind'] = 'pants'; value['features']['sweat_structure'] = 'present'
        result = self.check(value, 'pants', '스웨트/트레이닝')
        self.assertTrue(result['valid']); self.assertEqual(result['publication'], 'hold')
        self.assertIn('sweat_pants_feature_scope_unresolved', result['content_holds'])

    def test_confirmed_neutral_is_distinct_from_unknown(self):
        value = observation(); value['features']['plain_surface'] = 'present'; result = self.check(value)
        self.assertEqual(result['classification']['state'], 'neutral_basic')
        self.assertEqual(result['publication'], 'auto_candidate_pending_policy')

    def test_pants_fly_cannot_auto_supply_minimal_evidence(self):
        value = observation(); value['target']['kind'] = 'pants'
        value['features'].update(concealed_closure='present',plain_surface='present',regular_outline='present')
        original = copy.deepcopy(value); result = self.check(value,'pants','슬랙스')
        self.assertIn('minimal',result['classification']['labels'])
        self.assertEqual(result['publication'],'hold')
        self.assertIn('pants_concealed_closure_requires_specific_visual_evidence',result['content_holds'])
        self.assertEqual(value,original)

    def test_quarantined_fly_cannot_escape_when_other_styles_have_evidence(self):
        value = observation(); value['target']['kind'] = 'pants'
        value['features'].update(concealed_closure='present', cargo_pockets='present',
            reinforced_seams='present', oversized_outline='present')
        original = copy.deepcopy(value); result = self.check(value, 'pants', '카고/워크')
        self.assertTrue(result['schema_pass'])
        self.assertEqual(result['publication'], 'hold')
        self.assertIn('pants_concealed_closure_requires_specific_visual_evidence', result['content_holds'])
        self.assertEqual(value, original)
        control = QualityControl()
        for _ in range(60): control.record(result | {'stage': 'content_hold'})
        self.assertIsNone(control.reason)

    def test_pants_guard_does_not_blanket_remove_visible_jacket_flaps(self):
        value = observation(); value['target']['kind'] = 'jacket_coat'
        value['features'].update(concealed_closure='present', plain_surface='present',
            lapel_tailoring='present')
        result = self.check(value, 'outer', '재킷')
        self.assertEqual(result['publication'], 'auto_candidate_pending_policy')

    def test_common_error_stop_and_bounded_ramp(self):
        control = QualityControl(); self.assertEqual(control.workers(), 4)
        for _ in range(16): control.record({'stage': 'classified_neutral_basic'})
        self.assertEqual(control.workers(), 6)
        for _ in range(16): control.record({'stage': 'classified_neutral_basic'})
        self.assertEqual(control.workers(), 8); self.assertEqual(control.workers(rate_events=1), 4)
        control.record({'stage': 'content_hold', 'issues': ['visibility_overclaim:closure']})
        self.assertIsNone(control.reason)
        control.record({'stage': 'content_hold', 'issues': ['visibility_overclaim:outline']})
        self.assertIn('visibility_overclaim', control.reason)

    def test_updated_binding_does_not_reset_attempt(self):
        with tempfile.TemporaryDirectory() as folder:
            plan = {'limits': {'max_count_token_requests': 2, 'max_generation_attempts': 2, 'max_usd': 25}, 'history': {}}
            ledger = Ledger(Path(folder)/'ledger.sqlite3', plan, digest(plan))
            old = {'item_id': '001', 'job_sha256': 'stable-key', 'binding': {'contract': 'v5'}}
            ledger.initialize([old]); self.assertTrue(ledger.claim('stable-key'))
            ledger.reserve_count('stable-key'); ledger.reserve_generation('stable-key', .01)
            ledger.finish_generation('stable-key', 'content_hold', .001)
            ledger.initialize([old | {'binding': {'contract': 'v6'}}])
            self.assertFalse(ledger.claim('stable-key')); self.assertEqual(ledger.stats()['generation_attempts'], 1)

    def test_individual_failure_retains_reservation_without_retry(self):
        import httpx
        from tools.catalog_final.common import ai_gateway as gateway
        class Client:
            headers = {'x-goog-api-key': 'unit-test-key'}
            attempts = 0
            def post(self, url, json):
                if url.endswith(':countTokens'): return httpx.Response(200, json={'totalTokens': 3000})
                self.attempts += 1
                raise httpx.ReadTimeout('unit test')
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder); plan = {'limits': {'max_count_token_requests': 2, 'max_generation_attempts': 2, 'max_usd': 25}, 'history': {}}
            ledger = Ledger(folder/'db', plan, digest(plan)); job = {'item_id': '001', 'job_sha256': 'key',
                'category_l1': 'top', 'target_hint': {'category_l1': 'top'}, 'binding': {}}
            ledger.initialize([job]); ledger.claim('key'); client = Client(); stop = threading.Event()
            result = gateway.generate(job, b'image', 'image/png', ledger, RateLimiter(10, 100000), stop,
                observation=contract, folder=folder, provider_client=client, halt_on_individual_failure=False)
            self.assertEqual(client.attempts, 1); self.assertFalse(stop.is_set())
            self.assertEqual(result['status'], 'transport_unknown_usage')
            self.assertEqual(result['rate_input_tokens'], 3000+gateway.SCHEMA_MARGIN)
            self.assertGreater(result['reserved_input_tokens'], result['rate_input_tokens'])
            self.assertGreater(ledger.stats()['unknown_or_inflight_reserved_usd'], 0)
            self.assertFalse(ledger.claim('key'))


if __name__ == '__main__': unittest.main()
