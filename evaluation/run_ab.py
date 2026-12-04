"""One public-contract parameter comparison, identical inputs and bandit snapshot."""
from datetime import datetime,timezone
import json,os,sys,argparse
from pathlib import Path
from common.catalog import Catalog
from evaluation.collector import Collector,write_json
from evaluation.metrics import coverage,diversity,persona_response,ai_delta

WEIGHTS=('personalization_weight','price_weight','diversity_weight','exploration_weight')
DEFAULT_A={k:1.0 for k in WEIGHTS}
DEFAULT_B={**DEFAULT_A,'exploration_weight':0.0}

def settings(value):
    result=json.loads(value)
    if set(result)!=set(WEIGHTS) or any(not isinstance(v,(int,float)) or not 0<=v<=5 for v in result.values()):
        raise argparse.ArgumentTypeError('provide all four weights in 0..5')
    return result


def main():
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser();parser.add_argument('run_id')
    parser.add_argument('--a',type=settings,default=DEFAULT_A);parser.add_argument('--b',type=settings,default=DEFAULT_B)
    args=parser.parse_args();run_id=args.run_id
    if Path(run_id).name!=run_id or not run_id.startswith('ab-'):parser.error('invalid run id')
    folder=root/'evaluation/reports'/run_id;folder.mkdir(exist_ok=False)
    choices=[]
    for path in (root/'evaluation/reports').glob('m6-*/metadata.json'):
        meta=json.loads(path.read_text(encoding='utf-8'))
        if meta.get('completed') and not path.parent.name.endswith('-host') and (path.parent/'scenarios.json').is_file():choices.append((datetime.fromisoformat(meta['finished_kst']).timestamp(),path.parent))
    source=max(choices)[1];scenario_data=json.loads((source/'scenarios.json').read_text(encoding='utf-8'));inputs=scenario_data['inputs']
    if len(inputs)!=200:raise RuntimeError('ab_requires_200_scenarios')
    write_json(folder/'scenarios.json',scenario_data)
    cat=Catalog(root/'data')
    source_meta=json.loads((source/'metadata.json').read_text(encoding='utf-8'))
    if source_meta.get('catalog_version')!=cat.version:raise RuntimeError('scenario_catalog_version_mismatch')
    c=Collector(folder,cat.version,os.environ['EVAL_GATEWAY'],os.environ['EVAL_SEARCH'],os.environ['EVAL_REC'],
                os.environ['EVAL_REDIS'],os.environ['EVAL_NAMESPACE'])
    meta=dict(schema_version=1,run_id=run_id,catalog_version=cat.version,completed=False,
              policy_version=cat.manifest.get('policy_version'),active_weights=list(WEIGHTS),
              started_kst=datetime.now(timezone.utc).isoformat(),source_scenarios=source.name,seed=scenario_data.get('seed'),settings={'A':args.a,'B':args.b})
    try:
        c.check_off();before=c.counters();snapshot=c.bandit_snapshot();conditions={}
        for label,value in (('A',args.a),('B',args.b)):
            groups=[]
            for payload in inputs:
                record=c.call('rec','/recommend',{**payload,**value,'record_impressions':False})
                if record['status']!=200:raise RuntimeError('ab_request_failed')
                if record['body'].get('applied_weights')!={k.removesuffix('_weight'):v for k,v in value.items()}:raise RuntimeError('weights_not_applied')
                groups.append(record['body']['recommendations'])
            persona_groups={};persona_records={}
            for key in [p['key'] for p in json.loads((root/'persona/persona_registry.json').read_text(encoding='utf-8'))['personas']]:
                record=c.call('rec','/recommend',dict(user_id='m6-controlled-persona',top_n=20,persona_scores={key:1.0},record_impressions=False,**value))
                if record['status']!=200:raise RuntimeError('persona_http_failure')
                persona_groups[key]=record['body']['recommendations'];persona_records[key]=record
            conditions[label]={'settings':value,'persona_response':persona_response(persona_groups),'persona_records':persona_records,'coverage' :coverage(groups,cat.counts['all_items']),'diversity':diversity(groups),
                                    'rankings':[[r['item_id'] for r in group] for group in groups]}
        after=c.counters();snapshot_after=c.bandit_snapshot()
        if snapshot!=snapshot_after:raise RuntimeError('ab_snapshot_changed')
        calls=ai_delta(before['values'],after['values'],c.requests)
        if calls['provider_attempts']!=0:raise RuntimeError('unexpected_ai_attempt')
        write_json(folder/'ab.json',dict(parameter='four_weights_exploration_slots',values={'A':args.a,'B':args.b},unit='dimensionless score multiplier; R2 coverage candidates retained',
                   run_id=run_id,catalog_version=cat.version,persona_scope='each setting: same persona input except one-hot ratio, top20, unique pair mean',
                   scenarios=len(inputs),conditions=conditions,bandit_before=snapshot,bandit_after=snapshot_after,
                   ai_calls=calls,production_default_changed=False,source_scenarios=source.name))
        meta['completed']=True
    finally:
        meta['finished_kst']=datetime.now(timezone.utc).isoformat();write_json(folder/'metadata.json',meta);c.close()
if __name__=='__main__':main()
