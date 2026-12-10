import unittest
from common.catalog_eligibility import classify
from common.catalog_exercise import VERSION
from common.catalog_stages import VERSION as OLD, stages


class ExerciseScopeTests(unittest.TestCase):
    def item(self,name,category='티셔츠',slot='top'):
        return dict(name=name,sub_category_raw=category,slot=slot,has_image=True,
            curation_status='approved',curation_reasons=[],is_bundle=False)

    def test_explicit_purpose_cannot_be_rescued_by_loose_fit(self):
        for title in ('[짐웨어] 와이드핏 스웨트 팬츠','와이드 운동복 밴딩','트레이닝 헬스 반바지'):
            row=self.item(title,'스웨트팬츠','bottom')
            self.assertEqual(classify(row,VERSION)['status'],'excluded')

    def test_old_policy_remains_reproducible(self):
        row=self.item('[짐웨어] 와이드핏 스웨트 팬츠','스웨트팬츠','bottom')
        self.assertEqual(classify(row,OLD)['status'],'eligible')

    def test_fashion_counterexamples_remain(self):
        for title in ('브라운 리브 밴딩 티셔츠','요가 베어 스웨트셔츠','Running Fever T-shirt',
                      '스포츠웨어 루즈 핏 데님 팬츠','배색 트랙 팬츠'):
            self.assertEqual(classify(self.item(title),VERSION)['status'],'eligible',title)

    def test_ambiguous_running_is_review_not_inferred(self):
        self.assertEqual(classify(self.item('RUNNING TEE'),VERSION)['status'],'review')
        self.assertEqual(classify(self.item('드라이 핏 러닝 탑'),VERSION)['status'],'excluded')

    def test_dedicated_category_and_underwear(self):
        for category in ('요가팬츠','피트니스 탑','레깅스','브라'):
            self.assertEqual(classify(self.item('일반 상품',category),VERSION)['status'],'excluded')

    def test_pack_and_sports_pack_differ(self):
        normal=classify(self.item('[2PACK] 무지 긴팔 티셔츠'),VERSION)
        sport=classify(self.item('[2PACK] 기능성 러닝 티셔츠'),VERSION)
        self.assertTrue(stages(normal)['search']);self.assertFalse(stages(normal)['outfit'])
        self.assertFalse(any(stages(sport).values()))


if __name__=='__main__':unittest.main()
