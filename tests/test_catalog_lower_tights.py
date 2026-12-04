from types import SimpleNamespace
import json
import unittest
import tempfile
from pathlib import Path
from common.catalog_eligibility import classify, POLICY_VERSION, LEGACY_POLICY_VERSION
from common.catalog_admission import load,row_hash
from tools.catalog_cleanup.audit import sha

def item(name,category='조거',slot='bottom'):
    return {'item_id':'7389753','name':name,'sub_category_raw':category,'slot':slot,'has_image':True,'curation_status':'approved','curation_reasons':[],'is_bundle':False}

class LowerTightsTests(unittest.TestCase):
    def test_lower_sale_items_are_excluded(self):
        for name,category in [('로고 서포트 하프 타이즈 (블랙)','타이즈'),('달리기 하프 타이츠','반바지'),('RUNNING LONG TIGHTS','조거'),('9부 레깅스','부츠컷')]:
            with self.subTest(name=name):self.assertEqual(classify(item(name,category))['reason'],'leggings')

    def test_mentions_and_general_clothes_remain(self):
        for name,category,slot in [('레깅스와 입는 롱 티셔츠','티셔츠','top'),('레깅스 코디용 후디','후디','top'),('러닝 조거 팬츠','조거','bottom'),('트랙 팬츠','트랙팬츠','bottom'),('브라운 바람막이','바람막이','outer'),('TIGHT FIT JOGGER','조거','bottom')]:
            with self.subTest(name=name):self.assertEqual(classify(item(name,category,slot))['status'],'eligible')

    def test_previous_artifact_keeps_its_own_policy_and_unknown_policy_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);row=item('로고 서포트 하프 타이즈 (블랙)','타이즈')
            self.assertEqual(classify(row,LEGACY_POLICY_VERSION)['status'],'eligible')
            self.assertEqual(classify(row)['status'],'excluded')
            doc={'policy_version':LEGACY_POLICY_VERSION,'catalog_version':'old','original_count':1,'eligible':{row['item_id']:{'current_row_sha256':row_hash(row)}},'blocked':{},'source_catalog':'source'}
            file=folder/'eligibility.json';file.write_text(json.dumps(doc))
            cat=SimpleNamespace(version='old',items={row['item_id']:row},manifest={'eligibility':{'policy_version':LEGACY_POLICY_VERSION,'sha256':sha(file)}})
            load(cat,folder)
            doc['policy_version']=POLICY_VERSION;file.write_text(json.dumps(doc));cat.manifest['eligibility']={'policy_version':POLICY_VERSION,'sha256':sha(file)}
            with self.assertRaisesRegex(ValueError,'ineligible_or_changed_catalog_item'):load(cat,folder)
            with self.assertRaisesRegex(ValueError,'unsupported_eligibility_policy'):classify(row,'unknown')
