"""Serve only generated preview artifacts on loopback; no writable API or proxy."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1] / 'output/v1-choice-preview-20261125'
PORT = 19681
ALLOWED = {'.html', '.js', '.css', '.png', '.image', '.json', '.woff2'}


class Handler(SimpleHTTPRequestHandler):
    def safe_path(self):
        route = unquote(urlsplit(self.path).path)
        if re.fullmatch(r'/api/images/[A-Za-z0-9_-]+', route):
            # The unchanged current UI's image path maps ONLY to local snapshots.
            route = '/images/' + route.rsplit('/', 1)[-1] + '.image'
            self.path = route
        path = (ROOT / (route.lstrip('/') or 'index.html')).resolve()
        return path.is_relative_to(ROOT.resolve()) and path.is_file() and path.suffix in ALLOWED

    def do_GET(self):
        if not self.safe_path(): self.send_error(404); return
        super().do_GET()

    def do_HEAD(self):
        if not self.safe_path(): self.send_error(404); return
        super().do_HEAD()

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'self'; object-src 'none'")
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()

    def guess_type(self, path):
        if str(path).endswith('.image'): return 'image/jpeg'
        return super().guess_type(path)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--port', type=int, default=PORT); args = p.parse_args()
    if not (ROOT / 'manifest.json').exists(): raise SystemExit('Prepare preview materials first')
    ThreadingHTTPServer(('127.0.0.1', args.port), partial(Handler, directory=str(ROOT))).serve_forever()
