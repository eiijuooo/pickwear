"""Freeze the explicitly approved expansion without resetting the prior ledger."""
from collections import Counter
import hashlib
import json
from PIL import Image
from common.style_artifact import digest
from common.style_policy import policy
from .audit import ROOT,OUT,read,save,sha
from .expanded_audit import DEST,PRIOR,LEDGER
from . import observation_local as contract

MAX_NEW=1167
MAX_TOTAL=1449
MAX_COST=6
MODEL='gemini-3.1-flash-lite'
INPUT_MIME={'JPEG':'image/jpeg','PNG':'image/png','WEBP':'image/webp'}
MANIFEST_FILES=('common/style_visible_scope.py','tools/catalog_followup/observation_local.py',
    'tools/catalog_final/common/ai_gateway.py','tools/catalog_final/checkpoint.py',
    'common/style_policy.py','persona/style_registry.json')


def main():
    sources={r['item_id']:r for r in read(OUT/'reobservation-image-inventory.json')}
    rows=read(DEST/'expanded-targets.json')
    assert len(rows)<=MAX_NEW and len({r['item_id'] for r in rows})==len(rows)
    jobs=[];deferred=[]
    for row in rows:
        key=row['item_id'];source=sources[key]
        candidates=source.get('exact_registered_original',[])
        if not candidates:
            deferred.append({'item_id':key,'reason':'no_exact_registered_original_image'});continue
        image=candidates[0];path=ROOT/image['path']
        try:
            if sha(path)!=image['sha256']:raise ValueError('registered_image_hash_changed')
            with Image.open(path) as im:
                if im.format not in INPUT_MIME or im.format!=image['format'] or list(im.size)!=image['size']:
                    raise ValueError('image_type_or_size_changed')
                im.verify()
        except (OSError,ValueError) as error:
            deferred.append({'item_id':key,'reason':str(error)});continue
        previous=row.get('previous_request')
        prior_receipt=(previous or {}).get('raw_receipt_sha256') or source['receipt_sha256']
        hint=row['target_hint'];text=contract.prompt(hint)
        binding={'item_id':key,'catalog_version':'v20261209-0020',
            'source_image_sha256':image['sha256'],'prior_receipt_sha256':prior_receipt,
            'model':MODEL,'prompt_version':contract.VERSION,'prompt_sha256':hashlib.sha256(text.encode()).hexdigest(),
            'validation_version':contract.VALIDATION_VERSION,'style_policy_version':policy()['version'],
            'expansion_version':'remaining-eligible-20261209-r1','request_kind':row['request_kind'],
            'target_list_sha256':sha(DEST/'expanded-targets.json')}
        jobs.append({'item_id':key,'job_sha256':digest(binding),'binding':binding,
            'image':image,'target_hint':hint,'category_l1':hint['category_l1'],'request_prompt':text,
            'previous_additional_generation_attempts':row['previous_additional_generation_attempts'],
            'input_improvement':row['input_improvement'],'previous_issues':row['previous_issues'],
            'prior_target':source.get('old_target',{}),
            'request_kind':row['request_kind']})
    # Interleave categories/views to detect cross-cutting issues early, without an extra sample call.
    groups={}
    for j in jobs:groups.setdefault((j['category_l1'],j['prior_target'].get('view','unknown')),[]).append(j)
    ordered=[]
    while any(groups.values()):
        for key in sorted(groups):
            if groups[key]:ordered.append(groups[key].pop(0))
    with (DEST/'expansion-queue.jsonl').open('x') as f:
        for j in ordered:f.write(json.dumps(j,ensure_ascii=False)+'\n')
    save(DEST/'input-deferred.json',deferred)
    amendment={'version':'supplemental-scope-amendment-20261209-r1','approved':True,
        'approval_source':'Current user request: additional <=1167, cumulative <=1449 and $6 including prior usage',
        'original_plan_sha256':sha(OUT/'reobservation-proposal/plan.json'),
        'original_approval_sha256':sha(OUT/'reobservation-proposal/approval.json'),
        'ledger_path':str(LEDGER.relative_to(ROOT)),'before_rows_sha256':sha(DEST/'ledger-before-rows.json'),
        'prior_generation_attempts':282,'prior_count_requests':284,'prior_known_usd':.3959235,
        'target_list_sha256':sha(DEST/'expanded-targets.json'),'queue_sha256':sha(DEST/'expansion-queue.jsonl'),
        'count':len(ordered),'input_deferred':len(deferred),'model':MODEL,
        'observation_contract':contract.VERSION,'validation_version':contract.VALIDATION_VERSION,
        'schema_sha256':digest(contract.schema()),'policy_sha256':digest(policy()),
        'limits':{'max_additional_generation_attempts':MAX_NEW,'max_generation_attempts':MAX_TOTAL,
            'max_count_token_requests':284+MAX_NEW,'max_usd':MAX_COST,'max_embeddings':0,
            'automatic_generation_retries':0,'workers_initial':4,'workers_max':8,
            'http_requests_per_minute':120,'input_tokens_per_minute':400000},
        'source_sha256':{p:sha(ROOT/p) for p in MANIFEST_FILES},
        'request_kinds':dict(Counter(j['request_kind'] for j in ordered)),
        'source_bytes_transformed':False,'raw_observations_edited':False,
        'publication_requires_full_price_and_compatibility':True}
    save(DEST/'scope-amendment.json',amendment)
    print(json.dumps({'ready':len(ordered),'deferred':len(deferred),'amendment_sha256':sha(DEST/'scope-amendment.json')}))


if __name__=='__main__':main()
