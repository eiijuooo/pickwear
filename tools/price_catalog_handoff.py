"""Explicit local staging into independent role roots and published job-base sync.

Run only against named roots. Does not upload, restart, publish or call providers.
A Railway operator first transfers the sealed catalog privately, then runs this
on each role's /state. A read-only source snapshot must be held stable throughout.
"""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import shutil
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from data_pipeline.price_contract import digest,load
from data_pipeline.price_catalog import folder,verify_candidate,verify_base,locks
from data_pipeline.s8_publish import PROCESSED_FILES
from data_pipeline.state import atomic_write,writer_lock,write_json

CATALOG_FILES=frozenset(('assets.snapshot.parquet','collection_source.json','faiss.index',
 'item_embeddings.npy','item_ids.json','item_neighbors.parquet','item_persona_scores.parquet',
 'items.parquet','manifest.json','persona_centroids.npy','persona_registry.json',
 'persona_representatives.json','price_changes.json'))
REQUIRED=CATALOG_FILES-{'price_changes.json'}


def inventory(source,manifest_sha):
    if source.is_symlink() or digest(source/'manifest.json')!=manifest_sha:
        raise ValueError('source_manifest_mismatch')
    paths=list(source.iterdir());names={p.name for p in paths}
    if not REQUIRED<=names<=CATALOG_FILES or any(p.is_symlink() or not p.is_file() for p in paths):
        raise ValueError('unexpected_catalog_files')
    hashes={p.name:digest(p) for p in paths};manifest=load(source/'manifest.json')
    if manifest.get('catalog_version')!=source.name or not manifest.get('consistency',{}).get('passed'):
        raise ValueError('source_catalog_not_verified')
    for name,expected in manifest.get('artifact_sha256',{}).items():
        if hashes.get(name)!=expected:raise ValueError('source_artifact_mismatch')
    return hashes


def matches(target,hashes):
    return target.is_dir() and not target.is_symlink() and {p.name for p in target.iterdir()}==set(hashes) and all(
        (target/n).is_file() and not (target/n).is_symlink() and digest(target/n)==h for n,h in hashes.items())


def copy_sealed(source,target,hashes):
    if target.exists():
        if matches(target,hashes):return 'already_staged'
        raise ValueError('target_version_conflict')
    temporary=target.parent/('.staging-'+target.name+'-'+uuid4().hex)
    shutil.copytree(source,temporary)
    if not matches(temporary,hashes):raise ValueError('staged_bytes_mismatch_preserved')
    # Failed partial copies stay under .staging-* for inspection, never current.
    temporary.rename(target)
    return 'staged'


def stage(source_data,target_data,version,plan_sha,expected_current):
    source_data,target_data=Path(source_data),Path(target_data)
    if source_data.resolve()==target_data.resolve():raise ValueError('separate_roots_required')
    with locks(target_data):
        current=(target_data/'index/current').read_text().strip()
        if current!=expected_current:raise ValueError('target_current_changed')
        source,manifest=verify_candidate(source_data,version,plan_sha)
        plan=load(source/'price_changes.json')
        if plan['test_only']:raise ValueError('handoff_refuses_test_prices')
        if plan['base_version']!=expected_current:raise ValueError('candidate_base_mismatch')
        verify_base(folder(target_data,expected_current),plan)
        hashes=inventory(source,digest(source/'manifest.json'))
        status=copy_sealed(source,folder(target_data,version),hashes)
        return {'status':status,'version':version,'current':current,'activated':False,
                'manifest_sha256':hashes['manifest.json'],'files':hashes}


def sync_job_base(source_data,target_data,version,manifest_sha,expected_current):
    source_data,target_data=Path(source_data),Path(target_data)
    if source_data.resolve()==target_data.resolve():raise ValueError('separate_roots_required')
    with ExitStack() as stack:
        stack.enter_context(writer_lock(target_data/'price_updates/job.lock'))
        stack.enter_context(locks(target_data))
        source=folder(source_data,version)
        hashes=inventory(source,manifest_sha);manifest=load(source/'manifest.json')
        if not manifest.get('published') or (source_data/'index/current').read_text().strip()!=version:
            raise ValueError('source_not_current_published')
        if manifest.get('price_update',{}).get('test_only'):raise ValueError('handoff_refuses_test_prices')
        current=(target_data/'index/current').read_text().strip()
        if current not in (expected_current,version):raise ValueError('target_current_changed')
        target=folder(target_data,version)
        if target.exists() and not matches(target,hashes):
            # A job's completed unactivated candidate can become the identical
            # published snapshot. No other content/metadata difference is allowed.
            previous=load(target/'manifest.json')
            previous['published']=True
            if previous!=manifest or any(digest(target/n)!=h for n,h in hashes.items() if n!='manifest.json'):
                raise ValueError('target_version_conflict')
            atomic_write(target/'manifest.json',lambda f:f.write((source/'manifest.json').read_bytes()))
        else:copy_sealed(source,target,hashes)
        if not matches(target,hashes) or (source_data/'index/current').read_text().strip()!=version:
            raise ValueError('source_changed_during_sync')
        backups={n:(target_data/'processed'/n).read_bytes() for n in PROCESSED_FILES}
        try:
            for n in PROCESSED_FILES:
                atomic_write(target_data/'processed'/n,lambda f,n=n:f.write((target/n).read_bytes()))
            atomic_write(target_data/'index/current',lambda f:f.write((version+'\n').encode()))
        except Exception:
            for n,body in backups.items():atomic_write(target_data/'processed'/n,lambda f,b=body:f.write(b))
            raise
        receipt={'status':'job_base_synced','previous':current,'version':version,
                 'manifest_sha256':manifest_sha,'files':hashes,'published_here':False}
        write_json(target_data/'price_updates'/('base-'+version+'.json'),receipt)
        return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['stage','sync-job-base'])
    p.add_argument('--source-data',type=Path,required=True);p.add_argument('--target-data',type=Path,required=True)
    p.add_argument('--version',required=True);p.add_argument('--expected-current',required=True)
    p.add_argument('--plan-sha');p.add_argument('--manifest-sha');a=p.parse_args()
    if a.action=='stage':r=stage(a.source_data,a.target_data,a.version,a.plan_sha,a.expected_current)
    else:r=sync_job_base(a.source_data,a.target_data,a.version,a.manifest_sha,a.expected_current)
    print(json.dumps(r,ensure_ascii=False))
