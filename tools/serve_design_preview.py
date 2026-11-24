"""Loopback-only static preview; never serve repository files or an API."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote,urlsplit

ROOT=Path(__file__).resolve().parents[1]/'output/v1-design-preview-20261124'
PORT=19680
ALLOWED_SUFFIXES={'.html','.css','.js','.json','.image','.woff2','.woff','.png'}


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        relative=unquote(urlsplit(self.path).path).lstrip('/') or 'index.html'
        p=(ROOT/relative).resolve()
        if not p.is_relative_to(ROOT.resolve()) or not p.is_file() or p.suffix not in ALLOWED_SUFFIXES:
            self.send_error(404);return
        super().do_GET()
    def do_HEAD(self):
        relative=unquote(urlsplit(self.path).path).lstrip('/') or 'index.html';p=(ROOT/relative).resolve()
        if not p.is_relative_to(ROOT.resolve()) or not p.is_file() or p.suffix not in ALLOWED_SUFFIXES:
            self.send_error(404);return
        super().do_HEAD()
    def end_headers(self):
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        super().end_headers()
    def guess_type(self,path):
        if str(path).endswith('.image'):return 'image/jpeg'
        return super().guess_type(path)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=PORT);a=p.parse_args()
    if not (ROOT/'index.html').is_file() or not (ROOT/'data.json').is_file():raise SystemExit('Build and prepare preview first')
    ThreadingHTTPServer(('127.0.0.1',a.port),partial(Handler,directory=str(ROOT))).serve_forever()
