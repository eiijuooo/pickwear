import unittest
from search_engine.unsupported_conditions import unsupported_conditions

class UnsupportedConditionsTests(unittest.TestCase):
    def test_supported_exclusion_not_reported_as_unsupported(self):
        for text in ('카키는 빼고 바지','검정 말고 네이비','카키 제외'):
            self.assertEqual(unsupported_conditions(text),[])
    def test_optional_and_ambiguous_are_distinct_not_exclusions(self):
        self.assertEqual(unsupported_conditions('검정이 아니어도 괜찮아요')[0]['reason'],'color_optional')
        self.assertEqual(unsupported_conditions('카키는 빼고싶은지 모르겠어')[0]['reason'],'color_scope_unresolved')
