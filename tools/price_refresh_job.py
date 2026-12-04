"""One-shot Railway candidate preparation. Never activates a catalog or scrapes."""
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timedelta, timezone
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from data_pipeline.price_contract import INPUT_SCHEMA,make_plan,digest
from data_pipeline.price_catalog import folder,build,verify_candidate
from data_pipeline.state import writer_lock
from tools.price_refresh import exclusive_json

SEOUL=timezone(timedelta(hours=9))


def run(data,inbox):
    # Job owns its own volume. Mounting another service's /data is not assumed.
    with writer_lock(data/'price_updates/job.lock'):
        current=(data/'index/current').read_text().strip();base=folder(data,current)
        inputs=sorted(inbox.glob('*.json')) if inbox.exists() else []
        results=[]
        for source in inputs:
            identity=digest(source);receipt=data/'price_updates'/('job-'+identity+'.json')
            if receipt.exists():results.append({'input_sha':identity,'status':'already_processed'});continue
            observation=json.loads(source.read_text(encoding='utf-8'))
            if observation.get('schema')!=INPUT_SCHEMA or type(observation.get('test_only')) is not bool:
                raise ValueError('invalid_scheduled_observation_contract')
            if observation['test_only']:raise ValueError('scheduled_job_refuses_test_input')
            if observation.get('base_version')!=current:
                results.append({'input_sha':identity,'status':'stale_base_version',
                    'input_base':observation.get('base_version'),'expected_base':current,'activated':False})
                continue
            plan=make_plan(base,source,pq.read_table(base/'items.parquet').to_pylist())
            if plan['test_only']:raise ValueError('scheduled_job_refuses_test_input')
            target=data/'price_updates'/identity;target.mkdir(parents=True,exist_ok=True)
            plan_file=target/'plan.json'
            if plan_file.exists():
                if json.loads(plan_file.read_text(encoding='utf-8'))!=plan:raise ValueError('pending_plan_changed')
            else:exclusive_json(plan_file,plan)
            result={'input_sha':identity,'base_version':current,'plan_sha':digest(plan_file),
                    'changed':plan['changed_count'],'failed_retained':len(plan['failures']),'activated':False}
            if plan['changed_count']:
                # Persist the chosen version before build; a retry must not create another candidate.
                journal=target/'candidate.json'
                if journal.exists():version=json.loads(journal.read_text(encoding='utf-8'))['version']
                else:
                    version=datetime.now(SEOUL).strftime('v%Y%m%d-%H%M')
                    if folder(data,version).exists():
                        results.append({**result,'status':'version_slot_busy_retry_next_run'});continue
                    exclusive_json(journal,{'version':version})
                candidate=folder(data,version)
                if candidate.exists():
                    # Interrupted partial builds are preserved and require inspection, never overwritten.
                    if not (candidate/'manifest.json').is_file():raise ValueError('incomplete_candidate_requires_review')
                    verify_candidate(data,version,digest(plan_file))
                else:candidate=build(data,version,plan_file,source)
                result.update(status='candidate_ready_for_review',candidate_version=candidate.name)
            else:result.update(status='no_change')
            exclusive_json(receipt,result);results.append(result)
        return {'status':'completed' if inputs else 'no_verified_input','results':results,'activated':False}


if __name__=='__main__':
    data=Path(os.environ.get('PRICE_DATA_DIR','/price-work'))
    print(json.dumps(run(data,Path(os.environ.get('PRICE_INBOX','/price-work/inbox'))),ensure_ascii=False))
