import copy
import unittest
from tools.railway_outfit_followup_baseline import apply_verified_followup,SOURCE


class FollowupBaselineTests(unittest.TestCase):
    def setUp(self):
        self.old={'services':{r:{'service':r,'deployment':'old','image':'old','status':'SUCCESS'}
            for r in ('rec-models','search-engine','api-gateway','frontend','redis')}}
        rows=copy.deepcopy(self.old['services']);roles=('api-gateway','frontend')
        for role in roles:rows[role].update(deployment='new',image='sha256:new')
        self.release={'schema_version':'outfit-style-operating-release-v1','scope':'fixes_only',
            'local_runtime_changed':False,'additional_calls':{'verified_requests':0},
            'operating':{'checks_complete':True,'outfit_policy':'complete-first-v1',
                'style_policy':'style-v2-20261130-r2','style_bonus':.02,'published_label_count':24,
                'catalog_version':'v20261125-0215','services':rows,'source_by_role':{r:SOURCE for r in roles}},
            'rollback':{'services':{r:copy.deepcopy(self.old['services'][r]) for r in roles}}}

    def test_only_verified_two_roles_advance_and_old_state_is_immutable(self):
        got=apply_verified_followup(self.old,self.release)
        self.assertEqual(got['services']['frontend']['image'],'sha256:new')
        self.assertEqual(got['services']['search-engine']['image'],'old')
        self.assertEqual(self.old['services']['frontend']['image'],'old')

    def test_reject_unapproved_policy_and_incomplete_external_checks(self):
        for field,value in [('outfit_policy','complete-style-v2'),('checks_complete',False),('published_label_count',25)]:
            with self.subTest(field=field):
                changed=copy.deepcopy(self.release);changed['operating'][field]=value
                with self.assertRaises(AssertionError):apply_verified_followup(self.old,changed)

    def test_reject_unrelated_service_drift_and_wrong_rollback(self):
        changed=copy.deepcopy(self.release);changed['operating']['services']['rec-models']['image']='drift'
        with self.assertRaises(AssertionError):apply_verified_followup(self.old,changed)
        changed=copy.deepcopy(self.release);changed['rollback']['services']['frontend']['image']='older'
        with self.assertRaises(AssertionError):apply_verified_followup(self.old,changed)


if __name__=='__main__':unittest.main()
