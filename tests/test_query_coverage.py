import unittest
from search_engine.query_guidance import build
from search_engine.query_parser import parse_details


class Coverage(unittest.TestCase):
    def coverage(self, text, vector=False):
        parsed, spans = parse_details(text)
        return parsed, build(parsed, spans, vector)

    def test_original_spans_not_joined_and_mood_not_failed_filter(self):
        for text in ('첫 출근 때 입을 단정한 바지', '출근할 때 입는 깔끔한 셔츠', '차분한 분위기의 옷'):
            parsed, result = self.coverage(text, True)
            self.assertFalse(result['unsupported_requirements'])
            self.assertTrue(result['semantic_phrases'])
            for phrase in result['semantic_phrases']+result['unconfirmed_phrases']:
                self.assertIn(phrase,text)
            self.assertNotIn('첫 때',str(result))
            self.assertFalse(result['meaning_guaranteed'])
        self.assertEqual(self.coverage('첫 출근 때 입을 단정한 바지')[0]['situation'],'work')

    def test_explicit_conditions_survive_and_no_unsupported_warning(self):
        parsed, result=self.coverage('검정 바지 6만원 이하')
        self.assertEqual(parsed['colors'],['black'])
        self.assertEqual(parsed['price_max'],60000)
        self.assertFalse(result['unconfirmed_phrases'])
        self.assertFalse(result['unsupported_requirements'])

    def test_unimplemented_requirements_remain_visible_even_vector_success(self):
        for text, labels in [('오늘 배송 가능한 면 100% 바지',{'배송·도착 시점','소재 함량'}),
                             ('사진보다 통이 10cm 넓은 바지',{'정확한 치수','참고 사진 대비 치수·핏 차이'})]:
            for vector in (True,False):
                _, result=self.coverage(text,vector)
                self.assertEqual(result['unsupported_requirements'][0]['expression'],text)
                self.assertTrue(labels<=set(result['unsupported_requirements'][0]['requirements']))
                self.assertEqual(result['text_vector_used'],vector)

    def test_decimal_measurement_preserves_original_and_discount_is_not_material(self):
        text='사진보다 통이 10.5cm 넓은 바지'
        _, result=self.coverage(text)
        self.assertEqual(result['unsupported_requirements'][0]['expression'],text)
        _, result=self.coverage('30% 할인 바지')
        self.assertEqual(result['unsupported_requirements'][0]['requirements'],['지정한 할인율'])


if __name__=='__main__':unittest.main()
