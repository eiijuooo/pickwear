"""Isolated HTTP audit containers; never stops production services or clears Redis."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import httpx

ROOT=Path(__file__).resolve().parents[1]
LABEL="pickwear.audit=m4"
PREFIX="m4-audit-"
NAMES=[PREFIX+s for s in ("gateway","search","rec","redis","minio-fault")]
REPORT=ROOT/"evaluation/reports/m4_audit_environment.json"


def docker(*args):
    result=subprocess.run(["docker",*args],capture_output=True,text=True,encoding="utf-8",check=True)
    return result.stdout.strip()


def launch(role,image,command,port=None,extra=None):
    name=PREFIX+role
    args=["run","-d","--name",name,"--label",LABEL,"--network","pickwear_default",
          "--read-only","--tmpfs","/tmp","-e","DATA_DIR=/data","-e","AI_DISABLED=1",
          "-e","REDIS_URL=redis://m4-audit-redis:6379/15","-e","REDIS_KEY_PREFIX=m4:",
          "-e","SEARCH_ENGINE_URL=http://m4-audit-search:8002","-e","REC_MODELS_URL=http://m4-audit-rec:8003",
          "-e","OBJECT_STORE_ENDPOINT=http://minio:9000"]
    for source,target in (("data/index","/data/index"),("data/processed","/data/processed"),(".env","/app/.env"),
                          ("api_gateway","/app/api_gateway"),("common","/app/common"),
                          ("search_engine","/app/search_engine"),("rec_models","/app/rec_models")):
        args += ["-v",f"{ROOT/source}:{target}:ro"]
    if port:args += ["-p",port]
    for key,value in (extra or {}).items():args += ["-e",f"{key}={value}"]
    return docker(*args,image,*command)


def ready(url,seconds=40,require_ok=True):
    until=time.monotonic()+seconds
    with httpx.Client(timeout=4,trust_env=False) as client:
        while time.monotonic()<until:
            try:
                response=client.get(url)
                if response.status_code==200 and (not require_ok or response.json().get('status')=='ok'):return response.json()
            except httpx.HTTPError:pass
            time.sleep(.5)
    raise RuntimeError("audit_service_not_ready")


def start():
    existing=set(docker("ps","-a","--format","{{.Names}}").splitlines())
    if existing.intersection(NAMES):raise RuntimeError("Audit containers already exist; inspect them before restarting")
    ids={"redis":docker("run","-d","--name",PREFIX+"redis","--label",LABEL,"--network","pickwear_default",
          "-p","127.0.0.1:6394:6379","redis:7.4-alpine","redis-server","--appendonly","yes")}
    ids['search']=launch("search","pickwear-search-engine",["python","-m","uvicorn","search_engine.app:app","--host","0.0.0.0","--port","8002"])
    ids['rec']=launch("rec","pickwear-rec-models",["python","-m","uvicorn","rec_models.app:app","--host","0.0.0.0","--port","8003"])
    ids['gateway']=launch("gateway","pickwear-api-gateway",["python","-m","uvicorn","api_gateway.app:app","--host","0.0.0.0","--port","8000"],"127.0.0.1:8004:8000")
    health=ready("http://127.0.0.1:8004/health")
    REPORT.write_text(json.dumps({"containers":ids,"health":health,"redis_db":15,"redis_prefix":"m4:","production_services_untouched":True},ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"started":list(ids),"catalog_version":health['catalog_version']}))


def stop():
    owned=set(docker("ps","-a","--filter","label="+LABEL,"--format","{{.Names}}").splitlines())
    for name in NAMES:
        if name in owned:docker("rm","-f",name)
    # Deliberately do not prune volumes or reset counters.


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['start','stop']);args=parser.parse_args()
    start() if args.action=='start' else stop()
