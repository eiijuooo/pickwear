"""Negative admission checks against actual preserved provider receipts."""
import copy
import json
from common.style_artifact import digest
from common.style_policy import policy
from common.style_recovery_source import verify,feature_source
from .recovery_source import wrap
from .recovery_finalize import RUNS
from .recovery_plan import DEST
from .audit import read,save


def main():
    results=[]
    for run,queue in RUNS:
        jobs={j['job_sha256']:j for j in map(json.loads,(DEST/queue).read_text().splitlines())}
        for path in (DEST/run/'validation').glob('*.json'):
            if read(path).get('publication')!='auto_candidate_pending_policy':continue
            job=jobs[path.stem]
            try:
                label,text=wrap(path.parent.parent/'receipts'/path.name,path,job,read(DEST/'scope-amendment.json'))
                record=json.loads(text);features=feature_source(record,label,job['target_hint'])
            except ValueError:continue
            assert features==label['observations']
            # Release JSON sorts object keys; that must not change prompt identity.
            verify(json.loads(json.dumps(record,sort_keys=True)),digest(policy()))
            results.append({'contract':job['binding']['prompt_version'],'check':'serialized_key_order_preserves_prompt','passed':True})
            cases={}
            altered=copy.deepcopy(record);altered['value']['target']['description']='changed after provider'
            cases['changed_observation']=altered
            altered=copy.deepcopy(record);altered['provenance']['scope_amendment']['limits']['max_usd']=60
            cases['changed_approval']=altered
            altered=copy.deepcopy(record);altered['binding']['item_id']='different-item'
            cases['changed_target']=altered
            altered=copy.deepcopy(record);altered['provenance']['original_receipt_text']+=' '
            cases['changed_raw_bytes']=altered
            for name,altered in cases.items():
                try:verify(altered,digest(policy()))
                except ValueError:results.append({'contract':job['binding']['prompt_version'],'check':name,'passed':True})
                else:raise AssertionError(name)
            results.append({'contract':job['binding']['prompt_version'],'check':'unchanged_source_admitted','passed':True})
            break
        else:raise AssertionError('no independently valid source in '+run)
    save(DEST/'provenance-serialization-checks.json',{'passed':True,'checks':results,'provider_calls':0})
    print(json.dumps({'checks':len(results),'passed':True}))


if __name__=='__main__':main()
