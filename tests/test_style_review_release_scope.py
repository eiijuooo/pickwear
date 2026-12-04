"""Review UI repairs cannot change the source archived for customer deployment."""
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from tools.style_integration import release_publish
from tools.style_integration.paths import sha


class ReviewScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.out=self.root/'output';self.out.mkdir()
        app=self.root/'common/app.py';app.parent.mkdir();app.write_bytes(b'APP=1\n')
        self.archive=self.out/'source.tar'
        with tarfile.open(self.archive,'w') as t:
            info=tarfile.TarInfo('common/app.py');info.size=6;t.addfile(info,io.BytesIO(app.read_bytes()))
        (self.out/'deployment-manifest.json').write_text(json.dumps({'source_sha':'approved',
            'source_archive':{'path':'output/source.tar','sha256':sha(self.archive)}}))

    def validate(self):
        with patch.object(release_publish,'ROOT',self.root),patch.object(release_publish,'OUT',self.out),patch.object(release_publish.subprocess,'run'):
            return release_publish.approved_source('approved','review-ui-fix')

    def test_local_review_ui_change_does_not_change_deploy_source(self):
        ui=self.root/'tools/style_integration/ui/app.js';ui.parent.mkdir(parents=True);ui.write_text('fixed review save')
        self.assertEqual(self.validate(),'approved')

    def test_customer_code_change_still_rejected(self):
        (self.root/'common/app.py').write_bytes(b'APP=2\n')
        with self.assertRaisesRegex(ValueError,'approved_source_changed'):self.validate()

    def test_archive_replacement_still_rejected(self):
        self.archive.write_bytes(b'new source')
        with self.assertRaisesRegex(ValueError,'approved_archive_changed'):self.validate()


if __name__=='__main__':unittest.main()
