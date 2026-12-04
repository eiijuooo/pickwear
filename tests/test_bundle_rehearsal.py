"""Rehearsal refuses unsafe input before any Docker mutation."""
import hashlib,json,sys,tarfile,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from prepare_bundle_rehearsal import prepare

class RehearsalSafetyTests(unittest.TestCase):
    def test_existing_directory_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d,patch('subprocess.check_output') as command:
            with self.assertRaises(ValueError):prepare(Path('unused'),Path(d))
            command.assert_not_called()
    def test_checksum_failure_before_extraction_or_docker(self):
        with tempfile.TemporaryDirectory() as d,patch('subprocess.check_output') as command:
            root=Path(d);bundle=root/'x.tar';bundle.write_bytes(b'not a bundle')
            bundle.with_suffix('.tar.json').write_text(json.dumps({'sha256':'wrong'}))
            with self.assertRaises(ValueError):prepare(bundle,root/'target')
            self.assertFalse((root/'target').exists());command.assert_not_called()
    def test_tar_traversal_refused(self):
        import io
        with tempfile.TemporaryDirectory() as d,patch('subprocess.check_output') as command:
            root=Path(d);bundle=root/'x.tar'
            with tarfile.open(bundle,'w') as tar:
                for name,data in [('bundle-manifest.json',b'{"files":[],"objects":[]}'),('../outside',b'x')]:
                    member=tarfile.TarInfo(name);member.size=len(data);tar.addfile(member,io.BytesIO(data))
            bundle.with_suffix('.tar.json').write_text(json.dumps({'sha256':hashlib.sha256(bundle.read_bytes()).hexdigest()}))
            with self.assertRaises(ValueError):prepare(bundle,root/'target')
            self.assertFalse((root/'target').exists());command.assert_not_called()
