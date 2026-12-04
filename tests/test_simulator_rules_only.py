import unittest
from simulator.main import validate_rules_only

class RulesOnlyTests(unittest.TestCase):
    def test_current_non_ai_flow_allowed(self):
        for path,payload,method in [('/health',None,'GET'),('/api/onboarding',{'user_id':'u','description':''},'POST'),
                ('/api/recommend',{'user_id':'u','top_n':20},'GET'),('/api/budget-set',{'user_id':'u','budget':200000,'anchor_item_id':'001'},'POST'),
                ('/api/outfit/swap',{'user_id':'u','budget':200000,'item_ids':['001','002'],'swap_slot':'top','exclude_item_ids':[]},'POST')]:
            validate_rules_only(path,payload,method)
    def test_ai_endpoints_and_free_text_blocked_before_transport(self):
        for path,payload in [('/api/search',{}),('/api/explain-results',{}),('/api/onboarding',{'description':'자유 입력'}),
                ('/api/budget-set',{'query':'검정 셔츠'}),('/api/recommend',{'image_base64':'x'})]:
            with self.subTest(path=path),self.assertRaises(RuntimeError):validate_rules_only(path,payload,'POST')
    def test_query_string_and_wrong_method_cannot_bypass(self):
        with self.assertRaises(RuntimeError):validate_rules_only('/api/onboarding?description=x',{},'POST')
        with self.assertRaises(RuntimeError):validate_rules_only('/api/recommend',{},'POST')
