"""Certificate deployment rollback and IP ingress contracts."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import deploy_tls
import lightsail_inventory


class TLSDeploymentTests(unittest.TestCase):
    def test_second_file_copy_failure_preserves_previous_pair(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'tls').mkdir()
            sources=[]
            for name in ('fullchain.pem','privkey.pem'):
                (root/'tls'/name).write_bytes(b'old-'+name.encode())
                p=root/name;p.write_bytes(b'new-'+name.encode());sources.append(p)
            original=deploy_tls.shutil.copyfile
            def copy(source,destination):
                if Path(source).name=='privkey.pem':raise OSError('injected disk failure')
                return original(source,destination)
            with patch.object(deploy_tls,'validate',return_value=sources),patch.object(deploy_tls.shutil,'copyfile',side_effect=copy):
                with self.assertRaises(OSError):deploy_tls.deploy(root,root,'203.0.113.8')
            for name in ('fullchain.pem','privkey.pem'):
                self.assertEqual((root/'tls'/name).read_bytes(),b'old-'+name.encode())

    def test_inventory_keeps_returned_id_and_rejects_price_difference(self):
        valid = {**lightsail_inventory.APPROVED, 'isActive': True,
                 'supportedPlatforms': ['LINUX_UNIX'], 'bundleId': 'returned-by-api'}
        rows = [valid, {**valid, 'price': 48}, {**valid, 'isActive': False},
                {**valid, 'supportedPlatforms': ['WINDOWS']}, {**valid, 'ramSizeInGb': 4}]
        self.assertEqual(lightsail_inventory.candidates(rows), [valid])

    def test_invalid_certificate_never_replaces_existing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'tls').mkdir()
            target = root / 'tls/fullchain.pem'
            target.write_bytes(b'old')
            with patch.object(deploy_tls, 'validate', side_effect=ValueError('invalid')):
                with self.assertRaises(ValueError):
                    deploy_tls.deploy(root, root, '203.0.113.8')
            self.assertEqual(target.read_bytes(), b'old')

    def test_nginx_failure_restores_both_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'tls').mkdir()
            source = []
            for name in ('fullchain.pem', 'privkey.pem'):
                (root / 'tls' / name).write_bytes(b'old-' + name.encode())
                src = root / name
                src.write_bytes(b'new-' + name.encode())
                source.append(src)
            with patch.object(deploy_tls, 'validate', return_value=source), patch.object(
                    deploy_tls, 'run', side_effect=subprocess.CalledProcessError(1, 'nginx')):
                with self.assertRaises(subprocess.CalledProcessError):
                    deploy_tls.deploy(root, root, '203.0.113.8')
            for name in ('fullchain.pem', 'privkey.pem'):
                self.assertEqual((root / 'tls' / name).read_bytes(), b'old-' + name.encode())

    def test_reload_follows_configuration_test(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cert, key = root / 'cert', root / 'key'
            cert.write_bytes(b'newcert')
            key.write_bytes(b'newkey')
            with patch.object(deploy_tls, 'validate', return_value=(cert, key)), patch.object(deploy_tls, 'run') as run:
                deploy_tls.deploy(root, root, '203.0.113.8')
            self.assertEqual(run.call_args_list[0].args[0][-1], '-t')
            self.assertEqual(run.call_args_list[1].args[0][-2:], ['-s', 'reload'])

    def test_only_challenge_is_public_and_http_redirects(self):
        root = Path(__file__).resolve().parents[1] / 'frontend/production'
        exception = (root / 'acme-location.conf').read_text()
        self.assertIn('location ^~ /.well-known/acme-challenge/', exception)
        self.assertIn('try_files $uri =404', exception)
        self.assertNotIn('proxy_pass', exception)
        for name in ('https.conf', 'acme.conf'):
            text = (root / name).read_text()
            self.assertIn('location / { return 301 https://$host$request_uri; }', text)
            self.assertIn('acme-location.conf', text)
        self.assertNotIn('auth_basic off', (root / 'routes.conf').read_text())
