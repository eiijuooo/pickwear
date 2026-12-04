import copy
import json
from pathlib import Path
import unittest
from tools.railway_style_baseline import apply_verified_style, ROLES


class StyleBaselineTests(unittest.TestCase):
    def setUp(self):
        self.before={'services':{r:{'service':r,'deployment':'old-'+r,'image':'old-image'} for r in ROLES}}
        self.before['services']['dashboard']={'deployment':'unchanged'}
        self.receipt={'pass':True,'source_sha':'approved','approved_source_sha':'approved',
          'publication_approved':True,'published_count':9,'release_artifact_sha256':'published',
          'candidate_artifact_sha256':'candidate','external_browser_pass':True,'local_browser_pass':True,
          'other_services_unchanged':True,'volumes_unchanged':True,'provider_delta':{'A3':0},
          'checks':{'physical_hashes':True},'other_variables_unchanged':{r:True for r in ROLES},
          'roles':{r:{'before':copy.deepcopy(self.before['services'][r]),'after':{'service':r,
           'deployment':'new-'+r,'image':'new-image','status':'SUCCESS'},'source_verified':True} for r in ROLES}}

    def test_only_four_verified_roles_change(self):
        result=apply_verified_style(self.before,self.receipt)
        self.assertEqual(result['services']['dashboard'],self.before['services']['dashboard'])
        self.assertEqual(self.before['services']['frontend']['image'],'old-image')
        self.assertEqual(result['services']['frontend']['image'],'new-image')

    def test_live_drift_is_not_adopted(self):
        self.receipt['roles']['frontend']['before']['image']='unreviewed'
        with self.assertRaises(AssertionError):apply_verified_style(self.before,self.receipt)

    def test_candidate_hash_cannot_be_publication(self):
        self.receipt['release_artifact_sha256']='candidate'
        with self.assertRaises(AssertionError):apply_verified_style(self.before,self.receipt)

    def test_failed_browser_cannot_be_baseline(self):
        self.receipt['external_browser_pass']=False
        with self.assertRaises(AssertionError):apply_verified_style(self.before,self.receipt)

    def test_unverified_code_cannot_be_baseline(self):
        self.receipt['roles']['api-gateway']['source_verified']=False
        with self.assertRaises(AssertionError):apply_verified_style(self.before,self.receipt)


if __name__=='__main__':unittest.main()
