import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from api_gateway.admin_reports import report,_read_set
ROOT=Path(__file__).resolve().parents[1]
NAMES=('recommendation','outfit','search','latency','ai_calls')
class FollowupTests(unittest.TestCase):
    def setUp(self):_read_set.cache_clear()
    def make(self,root,name,date='1'):
        p=root/name;p.mkdir()
        (p/'metadata.json').write_text(json.dumps(dict(schema_version=1,completed=True,catalog_version='v1',finished_kst=date)))
        for n in NAMES:(p/(n+'.json')).write_text(json.dumps({'value':None,'status':'unconfirmed','name':n}))
        return p
    def test_cached_set_preserves_unknown_and_reuses_reads(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);self.make(root,'m6-a')
            first=report(root,'search');second=report(root,'search')
            self.assertEqual(first,second);self.assertIsNone(second['report']['value'])
            self.assertEqual(_read_set.cache_info().misses,1)
            self.assertEqual(_read_set.cache_info().hits,1)
    def test_new_complete_run_replaces_cached_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);self.make(root,'m6-a');report(root,'search')
            self.make(root,'m6-b','2');self.assertEqual(report(root,'search')['run_id'],'m6-b')
    def test_corrupt_other_member_cannot_be_hidden_by_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=self.make(root,'m6-a');report(root,'search')
            (p/'outfit.json').write_text('corrupt')
            with self.assertRaises(FileNotFoundError):report(root,'search')
    def test_missing_member_cannot_be_hidden_by_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p=self.make(root,'m6-a');report(root,'search')
            (p/'latency.json').unlink()
            with self.assertRaises(FileNotFoundError):report(root,'search')
    def test_streamlit_script_directory_can_import_sibling(self):
        # Match Streamlit's script-directory sys.path. A plain root-cwd AppTest
        # incorrectly passes even when the actual image lacks PYTHONPATH.
        env_line=next(l for l in (ROOT/'dashboard/Dockerfile').read_text().splitlines() if l.startswith('ENV '))
        configured=dict(part.split('=',1) for part in env_line.split()[1:])
        self.assertEqual(configured['PYTHONPATH'],'/app')
        command=[sys.executable,'-c','from common.operator_client import OperatorClient; print(OperatorClient.__name__)']
        env={**os.environ,'PYTHONPATH':str(ROOT)}
        result=subprocess.run(command,cwd=ROOT/'dashboard',env=env,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        env.pop('PYTHONPATH')
        result=subprocess.run(command,cwd=ROOT/'dashboard',env=env,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
if __name__=='__main__':unittest.main()
