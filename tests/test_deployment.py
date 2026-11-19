"""Independent archive safety/conflict and production ingress checks."""
import io,json,sys,tarfile,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from bundle_common import safe,check_file,file_record,validate_lifecycle,UPLOAD_RULE
from import_bundle import preflight_files,unpack
from export_bundle import sources


class DeploymentTests(unittest.TestCase):
    def test_unsafe_paths(self):
        for name in ('../a','/etc/passwd','C:/a','a\\b','.env','data/raw/catalog.sqlite','a/../b'):
            with self.assertRaises(ValueError):safe(name)
        self.assertEqual(str(safe('.env.example')),'.env.example')

    def test_lifecycle_only_uploads(self):
        validate_lifecycle([UPLOAD_RULE])
        for rules in ([{**UPLOAD_RULE,'Filter':{'Prefix':'images/'}}],[],[UPLOAD_RULE,UPLOAD_RULE]):
            with self.assertRaises(ValueError):validate_lifecycle(rules)

    def test_existing_mismatch_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'source';source.write_bytes(b'expected')
            record=file_record(source,'data/index/current')
            target=root/'target';(target/'data/index').mkdir(parents=True)
            existing=target/record['path'];existing.write_bytes(b'keep me')
            with self.assertRaises(ValueError):preflight_files(target,root,[record])
            self.assertEqual(existing.read_bytes(),b'keep me')
            existing.write_bytes(b'expected');preflight_files(target,root,[record])

    def test_checksum_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'file';p.write_bytes(b'ab');record=file_record(p,'file');p.write_bytes(b'cd')
            with self.assertRaises(ValueError):check_file(p,record)

    def test_archive_symlink_rejected_before_extract(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);bundle=root/'bad.tar'
            with tarfile.open(bundle,'w') as archive:
                m=tarfile.TarInfo('unsafe');m.type=tarfile.SYMTYPE;m.linkname='/etc';archive.addfile(m)
            with self.assertRaises(ValueError):unpack(bundle,root/'staging')

    def test_source_allowlist_covers_untracked_and_excludes_secrets(self):
        root=Path(__file__).resolve().parents[1];_,files=sources(root)
        names={str(p.relative_to(root)).replace('\\','/') for p in files}
        for name in ('frontend/package-lock.json','frontend/Dockerfile','infra/minio.Dockerfile','docker-compose.prod.yml','tools/import_bundle.sh','.env.example'):
            self.assertIn(name,names)
        for folder in ('api_gateway','rec_models','search_engine','frontend','dashboard','ct_pipeline','simulator','data_pipeline'):
            self.assertIn(folder+'/Dockerfile',names)
        self.assertIn('simulator/main.py',names)
        self.assertFalse(any(n=='.env' or n.startswith('data/raw/') or '/node_modules/' in n for n in names))

    def test_production_auth_covers_all_routes(self):
        root=Path(__file__).resolve().parents[1]
        text=(root/'frontend/production/routes.conf').read_text()
        self.assertIn('auth_basic_user_file /tmp/site.htpasswd',text)
        self.assertNotIn('auth_basic off',text)
        self.assertIn('proxy_intercept_errors off',text)
        self.assertIn('proxy_set_header Authorization ""',text)

    def test_ports_replace_instead_of_merge(self):
        root=Path(__file__).resolve().parents[1]
        text=(root/'docker-compose.prod.yml').read_text()
        self.assertEqual(text.count('ports: !reset []'),5)
        self.assertIn('127.0.0.1:${DASHBOARD_TUNNEL_PORT:-18501}:8501',text)
        self.assertIn('ports: !override',text)
