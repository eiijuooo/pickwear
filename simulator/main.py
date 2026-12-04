"""Explicit finite synthetic traffic; all HTTP requests share one rate limiter."""
import argparse,json,os,random,time
import tempfile
from pathlib import Path
from uuid import uuid4
from datetime import datetime,timezone
from common.operator_client import OperatorClient

DEFAULT_USERS=1000
DEFAULT_RPS=5
DEFAULT_DURATION=300
ROOT=Path(os.environ.get('SIM_STATE_DIR','/state'))
HEARTBEAT=Path(tempfile.gettempdir())/'sim-heartbeat'
RULES_ONLY_FIELDS={
    '/health':set(),'/api/personas':set(),
    '/api/onboarding':{'user_id','description'},'/api/onboarding/select':{'user_id','persona'},
    '/api/recommend':{'user_id','top_n'},
    '/api/events':{'user_id','event_type','item_id','event_id','request_id'},
    '/api/budget-set':{'user_id','budget','anchor_item_id'},
    '/api/outfit/swap':{'user_id','budget','item_ids','swap_slot','exclude_item_ids'},
}

def validate_rules_only(path,payload,method):
    if path not in RULES_ONLY_FIELDS or set(payload or {})-RULES_ONLY_FIELDS[path]:
        raise RuntimeError('rules_only_request_forbidden')
    if path=='/api/onboarding' and (payload or {}).get('description','')!='':
        raise RuntimeError('rules_only_description_forbidden')
    expected='GET' if path in ('/health','/api/personas','/api/recommend') else 'POST'
    if method!=expected:raise RuntimeError('rules_only_method_forbidden')


def save(path,value):
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8');temporary.replace(path)


def click_weights(rows):
    return [max(0,float(row.get('persona_fit',0)))/(rank+1) for rank,row in enumerate(rows)]


class Session:
    def __init__(self,config,client=None):
        self.config=config;self.client=client or OperatorClient();self.rng=random.Random(config['seed'])
        self.started=time.time();self.deadline=time.monotonic()+config['duration'];self.next_request=0;self.requests=0
        self.path=ROOT/config['run_id'];self.path.mkdir(exist_ok=False)
        self.log=(self.path/'requests.jsonl').open('x',encoding='utf-8');self.version=None
    def stopped(self):return time.monotonic()>=self.deadline or (ROOT/'stop').exists()
    def call(self,path,payload=None,method='GET'):
        if self.config.get('rules_only'):validate_rules_only(path,payload,method)
        HEARTBEAT.touch()
        while time.monotonic()<self.next_request:
            HEARTBEAT.touch()
            if self.stopped():raise InterruptedError()
            time.sleep(min(.1,max(0,self.next_request-time.monotonic())))
        if self.stopped():raise InterruptedError()
        self.next_request=time.monotonic()+1/self.config['rps']
        request_started_at=time.time()
        result=self.client.call(path,payload,method);self.requests+=1
        self.log.write(json.dumps({'at':time.time(),'request_started_at':request_started_at,'path':path,'input':payload,**result},ensure_ascii=False)+'\n');self.log.flush()
        body=result['body']
        if result['status']!=200:raise RuntimeError('api_status_'+str(result['status']))
        if self.version and body.get('catalog_version')!=self.version:raise RuntimeError('catalog_changed')
        self.version=body.get('catalog_version');self.status('running')
        return body
    def status(self,status,reason=None):
        save(ROOT/'status.json',{'run_id':self.config['run_id'],'status':status,'reason':reason,'requests':self.requests,
             'started_at':self.started,'ends_at':self.started+self.config['duration'],'observed_at':time.time(),
             'catalog_version':self.version,'synthetic':True,'config':self.config})
    def event(self,user,kind,item,request_id):
        return self.call('/api/events',{'user_id':user,'event_type':kind,'item_id':item,
            'event_id':self.config['run_id']+'-'+str(self.requests),'request_id':request_id},'POST')
    def flow(self,user,persona):
        self.call('/api/onboarding',{'user_id':user,'description':''},'POST')
        self.call('/api/onboarding/select',{'user_id':user,'persona':persona},'POST')
        rec=self.call('/api/recommend',{'user_id':user,'top_n':20})
        rows=rec['recommendations'];weights=click_weights(rows)
        if rows and sum(weights)>0:
            selected=self.rng.choices(rows,weights=weights,k=1)[0]
            self.event(user,'click',selected['item_id'],rec['request_id'])
        outfit=self.call('/api/budget-set',{'user_id':user,'budget':200000},'POST')
        if not outfit.get('sets'):return
        anchor=outfit['sets'][0][0]['item_id'];self.event(user,'outfit_pick',anchor,outfit['request_id'])
        fixed=self.call('/api/budget-set',{'user_id':user,'budget':200000,'anchor_item_id':anchor},'POST')
        if not fixed.get('sets'):return
        group=fixed['sets'][0];slot=next(r['slot'] for r in group if r['item_id']!=anchor)
        seen=[]
        for _ in range(self.rng.randint(1,2)):
            swap=self.call('/api/outfit/swap',{'user_id':user,'budget':200000,'item_ids':[r['item_id'] for r in group],
                           'swap_slot':slot,'exclude_item_ids':seen},'POST')
            seen.extend(r['item_id'] for r in swap.get('alternatives',[]))
    def run(self):
        status='completed';reason=None
        try:
            health=self.call('/health')
            if health.get('ai_configuration',{}).get('ai_disabled') is not True and not self.config.get('rules_only'):
                raise RuntimeError('AI_OFF_required')
            personas=self.call('/api/personas')['personas']
            cycle=0
            while not self.stopped():
                index=cycle%self.config['users']
                self.flow('sim-'+self.config['run_id']+'-'+str(index),personas[index%len(personas)]['key']);cycle+=1
        except InterruptedError:status='stopped' if (ROOT/'stop').exists() else 'completed'
        except (RuntimeError,KeyError,ValueError) as error:status='failed';reason=str(error)
        finally:self.status(status,reason);self.log.close();self.client.close()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['serve','start','status','stop'])
    parser.add_argument('--users',type=int,default=int(os.environ.get('SIM_USER_POOL',DEFAULT_USERS)))
    parser.add_argument('--rps',type=float,default=float(os.environ.get('SIM_RPS',DEFAULT_RPS)))
    parser.add_argument('--duration',type=float,default=float(os.environ.get('SIM_DURATION_SEC',DEFAULT_DURATION)))
    parser.add_argument('--seed',type=int,default=20261116)
    parser.add_argument('--rules-only',action='store_true',help='Allow AI ON gateway only for strictly allowlisted non-AI requests')
    args=parser.parse_args();ROOT.mkdir(exist_ok=True,parents=True)
    if args.action=='status':print((ROOT/'status.json').read_text() if (ROOT/'status.json').exists() else '{"status":"idle"}');return
    if args.action=='stop':(ROOT/'stop').touch();print('stop requested');return
    if args.action=='start':
        if min(args.users,args.rps,args.duration)<=0:raise ValueError('positive settings required')
        status=json.loads((ROOT/'status.json').read_text()) if (ROOT/'status.json').exists() else {}
        if status.get('status')=='running' or (ROOT/'start.json').exists():raise RuntimeError('already running or queued')
        (ROOT/'stop').unlink(missing_ok=True)
        config=dict(run_id=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:8],users=args.users,
                    rps=args.rps,duration=args.duration,seed=args.seed,rules_only=args.rules_only)
        save(ROOT/'start.json',config);print(json.dumps({'queued':config['run_id']}));return
    # A restart never replays an already claimed job.
    if (ROOT/'status.json').exists():
        old=json.loads((ROOT/'status.json').read_text())
        if old.get('status')=='running':save(ROOT/'status.json',{**old,'status':'interrupted_restart'})
    while True:
        HEARTBEAT.touch()
        pending=ROOT/'start.json'
        if pending.exists():
            config=json.loads(pending.read_text());pending.rename(ROOT/(config['run_id']+'.claimed.json'))
            Session(config).run()
        time.sleep(.25)
if __name__=='__main__':main()
