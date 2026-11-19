"""Run M6 client inside isolated Docker network; source audit remains on host."""
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sys
import subprocess
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from evaluation.collector import digest, write_json
from m6_environment import docker, NETWORK


def main():
    run_id=datetime.now(timezone(timedelta(hours=9))).strftime('m6-%Y%m%d-%H%M%S')
    host=ROOT/'evaluation/reports'/(run_id+'-host');host.mkdir(exist_ok=False)
    baseline=json.loads((ROOT/'evaluation/reports/m4_followup/baseline.json').read_text(encoding='utf-8'))
    paths=[Path(r['path']) for r in baseline['preservation']]+[ROOT/'.env']
    old=[p for p in (ROOT/'evaluation/reports').rglob('*') if p.is_file()]
    hashes={str(p.relative_to(ROOT)):digest(p) for p in paths+old}
    def env_snapshot():
        details=json.loads(docker('inspect',*[f'm6-eval-{r}' for r in ('gateway','search','rec','redis')]))
        return [{'name':r['Name'],'id':r['Id'],'image':r['Image'],'networks':list(r['NetworkSettings']['Networks']),
                 'ai_off':'AI_DISABLED=1' in r['Config']['Env']} for r in details]
    write_json(host/'before.json',{'run_id':run_id,'hashes':hashes,'environment':env_snapshot(),
               'docker_stats':docker('stats','--no-stream','--format','{{.Name}} {{.CPUPerc}} {{.MemUsage}}')})
    args=['docker','run','--name',run_id+'-client','--network',NETWORK,'--read-only','--tmpfs','/tmp',
          '-e','EVAL_GATEWAY=http://m6-eval-gateway:8000','-e','EVAL_SEARCH=http://m6-eval-search:8002',
          '-e','EVAL_REC=http://m6-eval-rec:8003','-e','EVAL_REDIS=redis://m6-eval-redis:6379/0']
    for source,target,mode in [('evaluation','/app/evaluation','rw'),('common','/app/common','ro'),
                               ('data/index','/app/data/index','ro'),('data/processed','/app/data/processed','ro'),
                               ('persona','/app/persona','ro')]:
        args+=['-v',f'{ROOT/source}:{target}:{mode}']
    args+=['pickwear-api-gateway','python','-B','-m','evaluation.run_eval','--no-ai','--runtime-only','--run-id',run_id]
    with (host/'execution.txt').open('x',encoding='utf-8') as log:
        process=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8')
        for line in process.stdout:log.write(line);log.flush();print(line,end='',flush=True)
        code=process.wait()
    rows=[{'path':p,'match':digest(ROOT/p)==value} for p,value in hashes.items()]
    write_json(host/'after.json',{'exit_code':code,'preservation':rows,'all_unchanged':all(r['match'] for r in rows),
               'environment':env_snapshot(),'docker_stats':docker('stats','--no-stream','--format','{{.Name}} {{.CPUPerc}} {{.MemUsage}}')})
    print('Host evidence:',host)
    if code:raise SystemExit(code)


if __name__=='__main__':main()
