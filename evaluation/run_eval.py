"""M6 executable: immutable inputs, isolated HTTP evidence, pure metrics."""
import argparse
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common.catalog import Catalog
from evaluation.collector import Collector, digest, write_json
from evaluation.quality import recommendations, outfits, searches
from evaluation.benchmark import measure, SAMPLES
from evaluation.metrics import ai_delta

SEED = 20261116
KST = timezone(timedelta(hours=9))


def main():
    if '--ab' in sys.argv:
        sys.argv.remove('--ab')
        from evaluation.run_ab import main as run_ab
        return run_ab()
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', default=datetime.now(KST).strftime('m6-%Y%m%d-%H%M%S'))
    parser.add_argument('--seed', type=int, default=SEED)
    parser.add_argument('--samples', type=int, default=SAMPLES)
    parser.add_argument('--no-ai', action='store_true', required=True)
    parser.add_argument('--runtime-only', action='store_true', help='container has index/processed only; host preservation audited separately')
    parser.add_argument('--namespace', default=os.environ.get('EVAL_NAMESPACE','m6-eval:'))
    args = parser.parse_args()
    if not args.run_id.startswith('m6-') or Path(args.run_id).name != args.run_id or args.samples<1:
        parser.error('invalid run id or sample count')
    folder = ROOT/'evaluation/reports'/args.run_id
    folder.mkdir(exist_ok=False)
    c = None; before = None; start_count = 0
    meta = dict(schema_version=1, run_id=args.run_id, started_kst=datetime.now(KST).isoformat(),
                settings=vars(args), scope='V1 AI OFF isolated evaluation; synthetic inputs are not ground truth',
                namespace=args.namespace, state_control='fresh isolated Redis; quality before exposure-writing latency',
                completed=False)
    baseline = json.loads((ROOT/'evaluation/reports/m4_followup/baseline.json').read_text(encoding='utf-8'))
    protected = ([p for p in (ROOT/'data/index').rglob('*') if p.is_file()] if args.runtime_only
                 else [Path(r['path']) for r in baseline['preservation']])
    # Capture all historical evidence and .env without ever printing the key.
    historical = list((ROOT/'evaluation/reports').rglob('*'))
    worker_folder=folder.with_name('worker-'+args.run_id)
    active_logs=ROOT/'evaluation/reports'/os.environ.get('EVAL_ACTIVE_LOG_FOLDER','__none__')
    if active_logs.parent!=ROOT/'evaluation/reports':raise ValueError('invalid active log folder')
    historical = [p for p in historical if p.is_file() and folder not in p.parents and worker_folder not in p.parents and active_logs not in p.parents]
    meta['excluded_active_logs']=str(active_logs.relative_to(ROOT))
    meta['excluded_current_worker_logs']=str(worker_folder.relative_to(ROOT))
    env_files = [ROOT/'.env'] if (ROOT/'.env').is_file() else []
    fingerprints = {str(p.relative_to(ROOT)):digest(p) for p in protected+historical+env_files}
    try:
        catalog = Catalog(ROOT/'data')
        meta.update(catalog_version=catalog.version, counts=catalog.counts,
                    registry_sha256=digest(ROOT/'persona/persona_registry.json'),
                    policy_version=catalog.manifest.get('policy_version'),
                    active_weights=['personalization','price','diversity','exploration'],
                    weight_mode='registry PROFILE mixture; no explicit override')
        c = Collector(folder, catalog.version, os.environ.get('EVAL_GATEWAY','http://127.0.0.1:8010'),
                      os.environ.get('EVAL_SEARCH','http://127.0.0.1:8012'),
                      os.environ.get('EVAL_REC','http://127.0.0.1:8013'),
                      os.environ.get('EVAL_REDIS','redis://127.0.0.1:6396/0'), args.namespace)
        meta['health_before'] = c.check_off()
        if c.bandit_snapshot()['key_count']:
            raise RuntimeError('quality requires fresh namespace; create a new isolated run environment')
        meta['query_embedding_cache_keys_before'] = list(c.redis.scan_iter(c.namespace+'cache:query_embedding:*'))
        before = c.counters(); start_count=c.requests
        if not before['available']: raise RuntimeError('cannot verify supplier counters')
        personas = c.call('gateway', '/api/personas', method='GET')['body']['personas']
        dataset_path = ROOT/'evaluation/search_eval_set.jsonl'
        dataset = [json.loads(line) for line in dataset_path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
        meta['dataset_sha256'] = digest(dataset_path)
        write_json(folder/'search_inputs.json', dataset)
        print('recommendation quality: 200 scenarios, controlled snapshots', flush=True)
        recommendations(c, catalog, personas, args.seed)
        print('outfit and draft search', flush=True)
        outfit = outfits(c); searches(c, dataset)
        meta['bandit_before_latency'] = c.bandit_snapshot()
        measure(c, outfit['swap_payload'], args.samples)
        meta['bandit_after_latency'] = c.bandit_snapshot()
        meta['health_after'] = c.check_off()
        if (ROOT/'data/index/current').read_text().strip()!=catalog.version:
            raise RuntimeError('current_changed')
        meta['completed'] = True
    except Exception as error:
        meta['error_type'] = type(error).__name__
        meta['error'] = str(error)
        raise
    finally:
        if c:
            after = c.counters()
            write_json(folder/'ai_calls.json', {**ai_delta(before['values'] if before else None,
                         after['values'],c.requests-start_count), 'before_observation':before,
                         'after_observation':after, 'scope':'all HTTP calls after initial safety health guard'})
            c.close()
        rows = [{'path':path, 'match':(ROOT/path).is_file() and digest(ROOT/path)==value}
                for path,value in fingerprints.items()]
        meta['preservation'] = {'protected32':[r for r in rows if ROOT/r['path'] in protected],
                                'historical_files':len(historical), 'all_unchanged':all(r['match'] for r in rows),
                                'mismatches':[r for r in rows if not r['match']],
                                'env_unchanged':next((r['match'] for r in rows if r['path']=='.env'), None),
                                'host_source_audit_required':args.runtime_only}
        meta['finished_kst'] = datetime.now(KST).isoformat()
        write_json(folder/'metadata.json', meta)
        print(str(folder), flush=True)


if __name__ == '__main__': main()
