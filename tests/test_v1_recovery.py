import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from v1_recovery_common import dpapi, digest, verify_snapshot
from prepare_v1_restore import validate_config, prepare, render_config
from verify_v1_recovery import archive_image_ids


class RecoveryTests(unittest.TestCase):
    def test_oci_index_identity_and_corrupt_descriptor(self):
        import io, tarfile, hashlib
        raw = b'{"schemaVersion":2}'
        sha = hashlib.sha256(raw).hexdigest()
        for content, valid in [(raw, True), (b'corrupt', False)]:
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode='w') as tar:
                files = {'manifest.json':b'[]', 'index.json':json.dumps({'manifests':[
                    {'digest':'sha256:'+sha, 'size':len(raw)}]}).encode(), 'blobs/sha256/'+sha:content}
                for name, data in files.items():
                    info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
            stream.seek(0)
            with tarfile.open(fileobj=stream) as tar:
                if valid:self.assertEqual(archive_image_ids(tar), {'sha256:'+sha})
                else:
                    with self.assertRaises(ValueError):archive_image_ids(tar)

    @unittest.skipUnless(os.name == 'nt', 'Windows DPAPI required')
    def test_private_roundtrip_and_corrupt_envelope(self):
        plain=b'FAKE_TEST_VALUE_NOT_A_SECRET'
        encrypted=dpapi(plain)
        self.assertNotIn(plain,encrypted)
        self.assertEqual(dpapi(encrypted,True),plain)
        with self.assertRaises(ValueError):dpapi(b'not envelope',True)

    def test_file_hash_mismatch_fails(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            p=Path(folder);(p/'source').write_bytes(b'original')
            (p/'recovery_manifest.json').write_text(json.dumps({'files':{'source':{'sha256':digest(p/'source')}}}))
            verify_snapshot(p)
            (p/'source').write_bytes(b'changed')
            with self.assertRaises(ValueError):verify_snapshot(p)

    def test_manifest_path_escape_fails(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            p=Path(folder)
            (p/'recovery_manifest.json').write_text(json.dumps({'files':{'../outside':{'sha256':'fake'}}}))
            with self.assertRaises(ValueError):verify_snapshot(p)

    def test_pinned_image_no_build_and_external_volume(self):
        manifest={'project':'pickwear','services':{'api':{'image_id':'sha256:exact'}}}
        config={'name':'pickwear','services':{'api':{'image':'sha256:exact','pull_policy':'never'}},
                'volumes':{'redis':{'external':True,'name':'existing-volume'}}}
        validate_config(config,manifest)
        config['services']['api']['image']='latest'
        with self.assertRaises(ValueError):validate_config(config,manifest)
        config['services']['api']['image']='sha256:exact';config['services']['api']['build']='.'
        with self.assertRaises(ValueError):validate_config(config,manifest)

    def test_preparation_never_overwrites_existing_directory(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            p=Path(folder);(p/'sentinel').write_text('keep')
            with self.assertRaises(FileExistsError):prepare(p,p)
            self.assertEqual((p/'sentinel').read_text(),'keep')

    def test_literal_dollar_is_not_compose_substitution(self):
        rendered=render_config({'environment':['EXAMPLE=${FAKE_VARIABLE}'],'path':'__RESTORE_ROOT__/.env'},Path('data/recovery/stage'))
        self.assertIn('$${FAKE_VARIABLE}',rendered)
        self.assertNotIn('__RESTORE_ROOT__',rendered)


if __name__=='__main__':unittest.main()
