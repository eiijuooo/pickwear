"""Read-only catalogue/evidence audit. Writes only to a new report directory."""
from collections import Counter
from datetime import datetime, timezone
import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from types import SimpleNamespace

import pyarrow.parquet as pq

from common.style_artifact import digest, load as load_labels
from common.style_policy import calculate, policy
from common.catalog_admission import load as load_eligibility
from tools.catalog_final.resume_contract import validate as validate_target
from tools.style_integration.observation import validate as validate_features

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / 'output/catalog-label-release-20261203'
DATA = RELEASE / 'release-data'
BATCH = ROOT / 'output/catalog-final-20261203'
RUN = BATCH / 'full-labeling'
RESUME = RUN / 'resume-v6-20261203'
GIT = '/Users/ga-eun/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/fallback/git'
VERSION = 'price-label-audit-20261208-r1'
EXPECTED_ATTEMPTS = 9646
STATES = ('style_evidence', 'neutral_basic', 'outside_supported')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def save(path, value):
    with Path(path).open('x', encoding='utf8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write('\n')


def csv_file(path, fields, rows):
    with Path(path).open('x', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def reason_group(reasons, call_failure=False):
    """Triage work needed, never a new style verdict or publication approval."""
    if call_failure:
        return 'provider_or_response_failure_requires_separate_retry_approval'
    text = '|'.join(reasons)
    if any(x in text for x in ('mismatch','binding','missing','hash')):
        return 'identity_or_catalog_conflict_needs_source_review'
    if any(x in text for x in ('contamination','upper_on_pants','pants_on_upper','shirt_and_inner')):
        return 'target_garment_contamination_keep_held'
    if any(x in text for x in ('partial','detail','visibility','not_identified','neutral_evidence_incomplete')):
        return 'image_visibility_insufficient_keep_held'
    if any(x in text for x in ('scope_unresolved','concealed_closure')):
        return 'feature_definition_boundary_keep_held'
    if any(x in text for x in ('contradiction','duplicate')):
        return 'observation_conflict_keep_held'
    return 'preserved_hold_requires_specific_review'


def main(destination):
    out = Path(destination).resolve()
    if out.parent != (ROOT/'output').resolve() or out.exists():
        raise ValueError('new_direct_output_directory_required')
    out.mkdir()
    started = datetime.now(timezone.utc)
    git_env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
    status = subprocess.check_output([GIT, 'status', '--short', '--untracked-files=all'],
                                    cwd=ROOT, env=git_env, text=True)
    head = subprocess.check_output([GIT, 'rev-parse', 'HEAD'], cwd=ROOT, env=git_env, text=True).strip()
    source_guards = {str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/'frontend').rglob('*'))
                     if p.is_file() and any(p.is_relative_to(ROOT/x) for x in
                       ('frontend/src','frontend/demo-candidate','frontend/tests'))
                     and 'node_modules' not in p.parts and 'production' not in p.parts}
    catalog_version = (DATA/'catalog/index/current').read_text().strip()
    folder = DATA/'catalog/index'/catalog_version
    manifest = read(folder/'manifest.json')
    receipt = read(RELEASE/'publication-receipt.json')
    label_path = DATA/'style-label-release.json'
    artifact = read(label_path)
    inputs = {str(p.relative_to(ROOT)):sha(p) for p in
              (RUN/'execution.sqlite3', label_path, folder/'manifest.json',
               folder/'items.parquet', RELEASE/'item-outcomes.json',
               BATCH/'label-queue.jsonl', ROOT/'persona/style_registry.json')}
    physical = {name:sha(DATA/name)==expected for name,expected in receipt['artifacts'].items()}
    if not all(physical.values()):
        raise ValueError('publication_artifact_hash_mismatch')
    items = {r['item_id']:r for r in pq.read_table(folder/'items.parquet').to_pylist()}
    cat = SimpleNamespace(version=catalog_version, manifest=manifest, items=items)
    load_eligibility(cat, folder)
    env_names = ('STYLE_RUNTIME','STYLE_LABEL_SHA256','STYLE_LABEL_VERSION')
    previous = {k:os.environ.get(k) for k in env_names}
    try:
        os.environ.update(STYLE_RUNTIME='production', STYLE_LABEL_SHA256=sha(label_path),
                          STYLE_LABEL_VERSION=artifact['label_version'])
        admitted, admission = load_labels(label_path, cat, policy(), calculate)
    finally:
        for k,v in previous.items():
            if v is None: os.environ.pop(k,None)
            else: os.environ[k]=v
    original = {}
    bindings = {}
    for p in (BATCH/'label-queue.jsonl', RESUME/'queue.jsonl',
              RESUME/'queue-r3.jsonl', RESUME/'queue-r4.jsonl'):
        for line in p.read_text(encoding='utf8').splitlines():
            job=json.loads(line)
            bindings[digest(job['binding'])]=job
            if p==BATCH/'label-queue.jsonl':
                original[job['job_sha256']]=job
    db = sqlite3.connect((RUN/'execution.sqlite3').as_uri()+'?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    rows = [dict(r) for r in db.execute('select key,item_id,status,counts,attempts,reservation,actual from jobs')]
    db.close()
    assert len(rows)==EXPECTED_ATTEMPTS and all(r['attempts']==1 for r in rows)
    previous_outcomes = {r['item_id']:r for r in read(RELEASE/'item-outcomes.json')}
    prior_holds = read(RUN/'quality-holds.json')
    semantic = read(RESUME/'semantic-quality-holds.json')['items']
    csv_rows=[]; findings=[]; raw_hashes={}; image_hashes={}; partition=Counter()
    reasons_count=Counter(); groups=Counter(); rechecks=[]; inherited_changes=[]
    for n,row in enumerate(rows,1):
        key=row['key']; item_id=row['item_id']; job=original[key]
        raw_path=RUN/'receipts'/(key+'.json'); raw=read(raw_path)
        raw_hashes[key]=sha(raw_path)
        assert raw_hashes[key]==previous_outcomes[item_id]['receipt_sha256']
        assert raw['item_id']==item_id==job['item_id']
        reasons=[]; validation=None
        if raw.get('status')=='ok':
            bound=bindings[digest(raw['binding'])]
            assert bound['job_sha256']==key and bound['image']==job['image']
            image_path=RUN/'inputs'/(item_id+'.image')
            image_hashes[item_id]=sha(image_path)
            assert image_hashes[item_id]==job['image']['sha256']
            if 'target' in raw['value']:
                validation=validate_target(raw['value'],raw['binding'],bound['binding'],bound['target_hint'])
            else:
                validation=validate_features(raw['value'],raw['binding'],bound['binding'])
                if job['category_l1']=='pants' and raw['value'].get('concealed_closure')=='present':
                    reasons.append('pants_concealed_closure_requires_specific_visual_evidence')
            reasons += validation.get('issues',[])+validation.get('content_holds',[])
            if item_id in prior_holds: reasons.append(prior_holds[item_id]['issue']['kind'])
            if item_id in semantic: reasons.append(semantic[item_id]['reason'])
            state = ('call_parse_contract_failure' if not validation.get('schema_pass') else
                     'content_hold' if reasons or validation['publication']=='hold' else
                     validation['classification']['state'])
        else:
            state='call_parse_contract_failure'; reasons=[raw.get('status',row['status'])]
        reasons=sorted(set(reasons)); partition[state]+=1
        old=previous_outcomes[item_id]
        if old['state']!=state or set(old['reasons'])!=set(reasons):
            findings.append({'item_id':item_id,'prior_state':old['state'],'state':state,
                             'prior_reasons':old['reasons'],'reasons':reasons})
        if item_id in admitted:
            assert state in STATES
            calculated=calculate(raw['value'].get('features',raw['value']))
            assert all(calculated[k]==admitted[item_id][k] for k in ('styles','state','labels'))
            group='published_recalculation_and_admission_passed'
        else:
            group=reason_group(reasons,state=='call_parse_contract_failure')
            reasons_count.update(reasons); groups[group]+=1
            rechecks.append({'item_id':item_id,'old_state':old['state'],'recheck_state':state,
                'reasons':reasons,'next_work':group,'raw_sha256':raw_hashes[key],
                'input_image_sha256':image_hashes.get(item_id),'human_reviewed':False,
                'newly_publishable':False,'validation_version':VERSION})
        if row['status'].removeprefix('classified_') != state:
            inherited_changes.append({'item_id':item_id,'ledger':row['status'],'final':state})
        csv_rows.append({'item_id':item_id,'name':items[item_id]['name'],
            'old_state':old['state'],'new_state':state,'basis':'preserved_raw_and_unchanged_r4_rules',
            'hold_reasons':' | '.join(reasons),'published':item_id in admitted,
            'new_publication':False,'work_group':group,'raw_sha256':raw_hashes[key],
            'human_review':'not_performed'})
        if n%1000==0: print(json.dumps({'rechecked':n,'of':len(rows)}),flush=True)
    prior=read(BATCH/'artifacts/style-label-candidate.json')
    for item_id,label in prior['items'].items():
        assert admitted[item_id]==label
        csv_rows.append({'item_id':item_id,'name':items[item_id]['name'],
            'old_state':label['state'],'new_state':label['state'],'basis':'prior_published_evidence_unchanged',
            'hold_reasons':'','published':True,'new_publication':False,
            'work_group':'prior_24_reused','raw_sha256':label['raw_sha256'],
            'human_review':label.get('human_status','unreviewed')})
    for item_id,held in prior['held'].items():
        assert artifact['held'][item_id]==held
        group=reason_group([held.get('reason','preserved_prior_hold')]);groups[group]+=1
        csv_rows.append({'item_id':item_id,'name':items[item_id]['name'],
            'old_state':'prior_hold','new_state':'prior_hold','basis':'preserved_prior_hold',
            'hold_reasons':held.get('reason','preserved_prior_hold'),'published':False,
            'new_publication':False,'work_group':group,'raw_sha256':held.get('raw_sha256'),
            'human_review':held.get('human_status','unreviewed')})
    assert len(csv_rows)==len(items) and len({r['item_id'] for r in csv_rows})==len(items)
    price_rows=[{'item_id':key,'name':r['name'],'previous_price':r['price'],'new_price':'',
        'previous_list_price':r.get('list_price'),'new_list_price':'','source':r['product_url'],
        'previous_checked_at':str(r.get('price_checked_at')),'checked_at':'',
        'status':'unattempted_source_not_connected','applied':False,'sales_status':'not_rechecked'}
        for key,r in sorted(items.items())]
    csv_file(out/'label-review.csv',list(csv_rows[0]),csv_rows)
    csv_file(out/'price-changes.csv',list(price_rows[0]),price_rows)
    save(out/'held-rechecks.json',rechecks)
    save(out/'recheck-differences.json',findings)
    save(out/'source-integrity.json',{'inputs':inputs,'receipt_hashes':raw_hashes,
         'input_image_hashes':image_hashes,'release_artifact_checks':physical,
         'frontend_source_sha256':source_guards,'git_status':status,'head':head})
    assert all(sha(ROOT/p)==expected for p,expected in inputs.items())
    assert all(sha(ROOT/p)==expected for p,expected in source_guards.items())
    summary={'at':datetime.now(timezone.utc).isoformat(),'started_at':started.isoformat(),
      'elapsed_seconds':(datetime.now(timezone.utc)-started).total_seconds(),
      'validation_version':VERSION,'source_head':head,'catalog':catalog_version,
      'catalog_items':len(items),'new_attempts_rechecked':len(rows),'new_classification':dict(partition),
      'released':len(admitted),'released_states':dict(Counter(r['state'] for r in admitted.values())),
      'unpublished':len(artifact['held']),'preserved_old_published':len(prior['items']),
      'preserved_old_held':len(prior['held']),'recheck_differences':len(findings),
      'newly_publishable':0,'rule_changes':False,'hold_reasons_nonexclusive':dict(reasons_count),
      'triage_groups':dict(groups),'ledger_vs_effective':inherited_changes,
      'label_model_calls':0,'embedding_calls':0,'human_reviews':0,
      'previous_known_label_cost_usd':sum(r['actual'] or 0 for r in rows),
      'previous_unknown_reserved_usd':sum(r['reservation'] for r in rows if r['actual'] is None),
      'price_targets':len(items),'price_confirmed':0,'prices_changed':0,'price_unknown':len(items),
      'price_source':'no_live_feed_in_existing_repository; verified-observation import only',
      'price_dates':dict(Counter(str(r.get('price_checked_at'))[:10] for r in items.values())),
      'local_services_changed':False,'production_mutations':0,'frontend_sources_preserved':True,
      'live_runtime_admission':'not_executed; local artifact loader only',
      'prior_publication_artifact_sha256':sha(label_path),'policy':artifact['policy_version']}
    save(out/'audit-summary.json',summary)
    print(json.dumps({k:summary[k] for k in ('catalog_items','released','released_states','unpublished',
          'new_classification','recheck_differences','newly_publishable','elapsed_seconds')},ensure_ascii=False))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True)
    main(parser.parse_args().output)
