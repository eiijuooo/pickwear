"""Real HTTP validation against an isolated, identical rec image on host 8004."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
from time import perf_counter
import urllib.request
import urllib.error
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
BASE="http://127.0.0.1:8004"
SAMPLES=100
WARMUP=5


def http(path,body=None,base=BASE):
    request=urllib.request.Request(base+path,data=json.dumps(body,ensure_ascii=False).encode() if body is not None else None,
                                   headers={"Content-Type":"application/json"})
    start=perf_counter()
    try:response=urllib.request.urlopen(request,timeout=10)
    except urllib.error.HTTPError as error:response=error
    with response:
        data=json.load(response);status=response.status
    assert {"request_id","catalog_version","trace"}<=data.keys()
    return status,data,(perf_counter()-start)*1000


def redis_cli(*args):
    return subprocess.check_output(["docker","exec","pickwear-m3-audit-redis","redis-cli","-n","15","--json",*args],text=True).strip()


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--condition",choices=["normal","outage"],required=True)
    condition=parser.parse_args().condition
    registry=json.loads((ROOT/"persona/persona_registry.json").read_text(encoding="utf-8"))["personas"]
    status,health,_=http("/health");assert status==200
    report={"checked_at":datetime.now(timezone.utc).isoformat(),"condition":condition,"health":health,
            "isolation":"Separate temporary Redis container, DB15, m3audit prefix; same rec image and read-only catalog; host 8004 -> internal 8003"}
    personas={}
    for p in registry:
        status,result,_=http("/recommend",{"user_id":"m3-review","top_n":20,"persona_hint":p["key"]})
        assert status==200 and len(result["recommendations"])==20
        assert result["degraded"]==([] if condition=="normal" else ["redis"])
        personas[p["key"]]=result
    report["personas"]=personas
    keys=list(personas)
    report["overlap_top20"]={a:{b:len({r["item_id"] for r in personas[a]["recommendations"]}&{r["item_id"] for r in personas[b]["recommendations"]}) for b in keys} for a in keys}
    assert len({tuple(r["item_id"] for r in x["recommendations"]) for x in personas.values()})==len(keys)
    _,cold,_=http("/recommend",{"user_id":"m3-click","top_n":20})
    clicked=cold["recommendations"][0]["item_id"]
    _,warm,_=http("/recommend",{"user_id":"m3-click","top_n":20,"recent_clicks":[clicked]})
    assert clicked not in {r["item_id"] for r in warm["recommendations"]}
    assert cold["recommendations"]!=warm["recommendations"]
    report["click_comparison"]={"cold":cold,"recent_clicks":[clicked],"warm":warm}
    _,search,_=http("/search",{"query":"검정 와이드 슬랙스","top_k":50},"http://127.0.0.1:8002")
    _,reranked,_=http("/rerank-candidates",{"user_id":"m3-search","top_n":20,"candidates":search["results"],"persona_hint":keys[0]})
    assert {r["item_id"] for r in reranked["recommendations"]}<={r["item_id"] for r in search["results"]}
    report["search_rerank"]={"input_ids":[r["item_id"] for r in search["results"]],"response":reranked}
    request={"user_id":"m3-repro","top_n":20,"recent_clicks":[clicked]}
    _,a,_=http("/recommend",request);_,b,_=http("/recommend",request)
    # With zero rewards, impressions cannot change UCB (SPEC reward<=0 rule).
    assert a["recommendations"]==b["recommendations"]
    report["zero_reward_reproducible"]=True
    if condition=="normal":
        # Audit-only data. Exercise the exact internal reward hook, never a public event API.
        code="from rec_models.bandit_store import BanditStore; s=BanditStore.from_env(); " + \
             "; ".join("assert s.record_reward('audit_reward_only',%r)"%e for e in ["view","click","cart","purchase"])
        subprocess.run(["docker","exec","pickwear-m3-audit-rec","python","-c",code],check=True)
        value=json.loads(redis_cli("HGETALL","m3audit:bandit:item:audit_reward_only"))
        assert abs(float(value["reward"])-7.05)<1e-8 and value["clicks"]=="1" and "impressions" not in value
        report["reward_separate_from_impressions"]=value
        report["global_impressions_before_benchmark"]=json.loads(redis_cli("GET","m3audit:bandit:global:impressions"))
    durations=[]
    for i in range(WARMUP+SAMPLES):
        payload={"user_id":"m3-latency","top_n":20,"persona_hint":keys[i%len(keys)]}
        if i%2:payload["recent_clicks"]=[clicked]
        status,result,elapsed=http("/recommend",payload)
        assert status==200 and result["degraded"]==([] if condition=="normal" else ["redis"])
        if i>=WARMUP:durations.append(elapsed)
    report["latency"]={"samples":SAMPLES,"warmup":WARMUP,"p50_ms":float(np.percentile(durations,50)),
        "p95_ms":float(np.percentile(durations,95)),"max_ms":max(durations),
        "conditions":"sequential loopback HTTP, top_n20, each persona, alternating cold/recent-click, no response cache",
        "p95_le_200":float(np.percentile(durations,95))<=200}
    report["functional_passed"]=True
    report["passed"]=report["latency"]["p95_le_200"]
    output=ROOT/f"evaluation/reports/m3_http_{condition}.json"
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"condition":condition,"passed":report["passed"],"latency":report["latency"],"overlap":report["overlap_top20"]},ensure_ascii=False))


if __name__=="__main__":main()
