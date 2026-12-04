"""Recover raw receipts/checkpoints without any provider request or publication."""
import json
from .paths import OUT, read, save
from .checkpoint import Ledger
from .common.ai_gateway import unique_object, INPUT_PRICE, OUTPUT_PRICE
from .label_run import finish_record
from common.style_artifact import digest


def main():
    plan=read(OUT/'labeling-plan.json');db=OUT/'full-labeling/execution.sqlite3'
    if not db.exists():
        print('No full-run ledger yet; paid execution remains pending.');return
    ledger=Ledger(db,plan,digest(plan))
    jobs={r['job_sha256']:r for r in map(json.loads,(OUT/'label-queue.jsonl').read_text(encoding='utf8').splitlines())}
    recovered=[]
    for path in (OUT/'full-labeling/receipts').glob('*.json'):
        key=path.stem;record=read(path)
        if key not in jobs or record.get('binding')!=jobs[key]['binding']:raise ValueError('receipt_binding_changed')
        target=OUT/'full-labeling/validation'/(key+'.json')
        if target.exists():continue
        if record.get('http_status')==200 and record.get('response_body'):
            body=json.loads(record['response_body']);usage=body.get('usageMetadata',{})
            if 'promptTokenCount' in usage and 'candidatesTokenCount' in usage:
                actual=(usage['promptTokenCount']*INPUT_PRICE+(usage['candidatesTokenCount']+usage.get('thoughtsTokenCount',0))*OUTPUT_PRICE)/1e6
                ledger.finish_generation(key,'recovered_receipt',actual)
                text=''.join(p.get('text','') for p in body.get('candidates',[{}])[0].get('content',{}).get('parts',[]) if not p.get('thought'))
                try:
                    record['value']=json.loads(text,object_pairs_hook=unique_object)
                    record['status']='ok' if body['candidates'][0].get('finishReason')=='STOP' else 'incomplete_output'
                except ValueError:record['status']='invalid_json'
            else:record['status']='usage_unknown'
        finish_record(jobs[key],record,ledger);recovered.append(key)
    save(OUT/'full-labeling/recovery.json',{'recovered':recovered,'provider_calls':0,'stats':ledger.stats()})
    print({'recovered':len(recovered),'provider_calls':0})


if __name__=='__main__':main()
