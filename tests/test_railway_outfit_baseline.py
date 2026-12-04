import copy
import unittest
from tools.railway_outfit_baseline import apply_verified_outfit


class PinnedReleaseTests(unittest.TestCase):
    def setUp(self):
        self.old={'services':{r:{'service':r,'deployment':'old','image':'old','status':'SUCCESS'}
            for r in ('rec-models','search-engine','api-gateway','frontend','redis')}}
        rows=copy.deepcopy(self.old['services'])
        for r in rows:
            if r!='redis':rows[r].update(deployment='new',image='sha256:new')
        self.receipt={'schema_version':'outfit-operating-release-v1','additional_calls':{'generation':0},
            'published_count':9,'frontend':{'status':'pending'},
            'operating':{'checks_complete':True,'published_label_count':24,'style_policy':'style-v2-20261130-r2',
                'style_bonus':.02,'catalog_version':'v20261125-0215','services':rows}}

    def test_inherited_stale_candidate_fields_are_not_operating_truth(self):
        self.assertEqual(apply_verified_outfit(self.old,self.receipt)['services']['frontend']['image'],'sha256:new')
        self.assertEqual(self.old['services']['frontend']['image'],'old')

    def test_rejects_changed_unaffected_service_and_unverified_release(self):
        self.receipt['operating']['services']['redis']['image']='unexpected'
        with self.assertRaises(AssertionError):apply_verified_outfit(self.old,self.receipt)
        self.receipt['operating']['services']['redis']['image']='old'
        self.receipt['operating']['checks_complete']=False
        with self.assertRaises(AssertionError):apply_verified_outfit(self.old,self.receipt)


if __name__=='__main__':unittest.main()
