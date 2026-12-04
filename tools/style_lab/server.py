"""Localhost-only review storage/export. No supplier calls or service mutations."""
import argparse
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Lock
from urllib.parse import urlparse
from uuid import uuid4
from .paths import ROOT, OUT, read, save
from .review_data import build, human_history

PORT=19698
MAX_BODY=32000
LOCK=Lock()
UI=ROOT/'tools/style_lab/ui'


def validate_review(data,case_ids,style_keys):
    if data.get('case_id') not in case_ids:raise ValueError('case_not_found')
    if data.get('decision') not in ('accept','correct','hold'):raise ValueError('invalid_decision')
    if data.get('source') not in ('human','automation'):raise ValueError('invalid_source')
    if not isinstance(data.get('reviewer'),str) or not data['reviewer'].strip():raise ValueError('reviewer_required')
    if len(data['reviewer'])>80 or len(data.get('reason',''))>4000:raise ValueError('too_long')
    if not isinstance(data.get('labels'),list) or any(x not in style_keys for x in data['labels']):raise ValueError('invalid_labels')
    if len(set(data['labels']))!=len(data['labels']):raise ValueError('duplicate_labels')
    if data.get('state') not in ('style_evidence','neutral_basic','outside_supported','undeterminable'):raise ValueError('invalid_state')
    if data['state']!='style_evidence' and data['labels']:raise ValueError('non_style_state_with_labels')
    if data['state']=='style_evidence' and not data['labels'] and data['decision']!='hold':raise ValueError('direct_label_required')
    if data['decision']=='correct' and not data.get('reason','').strip():raise ValueError('correction_reason_required')
    return {k:data[k] for k in ('case_id','decision','source','reviewer','reason','labels','state')}


class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
    def respond(self,status,value,download=False):
        value={**value,'request_id':str(uuid4()),'catalog_version':read(OUT/'samples.json')['catalog_version'],
               'trace':[{'step':'isolated_style_review','customer_policy_applied':False}]}
        body=json.dumps(value,ensure_ascii=False,indent=2).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)))
        if download:self.send_header('Content-Disposition','attachment; filename="style-review-export.json"')
        self.end_headers();self.wfile.write(body)
    def do_GET(self):
        path=urlparse(self.path).path
        if path=='/api/data':return self.respond(200,build(include_qa=urlparse(self.path).query=='qa=1'))
        if path=='/api/export':
            reviews=read(OUT/'reviews.json') if (OUT/'reviews.json').exists() else {}
            return self.respond(200,{'criteria':read(OUT/'criteria.json'),'human_reviews':reviews,
                                    'human_review_history':human_history(),'data':build()},True)
        if path in ('/','/index.html','/style.css','/app.js'):
            target=UI/('index.html' if path=='/' else path.lstrip('/'))
        elif path.startswith('/images/'):
            target=(OUT/path.lstrip('/')).resolve()
            if target.parent!=(OUT/'images').resolve():return self.respond(404,{'error':'not_found'})
        else:return self.respond(404,{'error':'not_found'})
        if not target.is_file():return self.respond(404,{'error':'not_found'})
        body=target.read_bytes();self.send_response(200)
        self.send_header('Content-Type',{'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.jpg':'image/jpeg'}[target.suffix])
        self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        if self.path!='/api/review':return self.respond(404,{'error':'not_found'})
        if self.headers.get('Origin') not in (f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}'):
            return self.respond(403,{'error':'same_origin_required'})
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.respond(415,{'error':'json_required'})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=MAX_BODY:raise ValueError('body_limit')
            data=json.loads(self.rfile.read(size));samples=read(OUT/'samples.json');criteria=read(OUT/'criteria.json')
            value=validate_review(data,{c['case_id'] for c in samples['cases']},{s['key'] for s in criteria['styles']})
            kind=next(c['kind'] for c in samples['cases'] if c['case_id']==value['case_id'])
            value['review_scope']='swap_after' if kind=='swap' else kind
            value['saved_at']=datetime.now(timezone.utc).isoformat();value['criteria_version']=criteria['version']
            target=OUT/('reviews.json' if value['source']=='human' else 'qa-reviews.json')
            with LOCK:
                existing=read(target) if target.exists() else {};previous=existing.get(value['case_id'])
                history=OUT/('review-history.jsonl' if value['source']=='human' else 'qa-review-history.jsonl')
                with history.open('a',encoding='utf8') as f:f.write(json.dumps({'previous':previous,'new':value},ensure_ascii=False)+'\n')
                existing[value['case_id']]=value;save(target,existing)
            return self.respond(200,{'saved':value,'human_counts':build()['human']})
        except (ValueError,TypeError,KeyError) as e:return self.respond(400,{'error':str(e)[:160]})


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=PORT);args=parser.parse_args();PORT=args.port
    ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
