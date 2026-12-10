"""Auditable input-only continuation of the 413 approved product IDs."""
from pathlib import Path
import copy
import hashlib
import json
from common.style_artifact import digest
from .audit import ROOT, OUT, read, save, sha
from . import observation_revision as contract

DEST = ROOT/'output/catalog-maintenance-20261208-r3'
READY = '''7095371 7044617 7334234 7172620 7337509 5416274 3154969 7397178 7326279 5416573 3443300 5429645 5735660 3461084 5745830 5920438 5946395 5988238 6060853 6092278 6188084 3753632 7033987
7084128 7119420 7264653 7266357 7315267 7323077 7345858 7356144 7395643 7429001 7469331 4326388 4419160 4508722 4556448 4651535 4660310 4730831 4813507
4896303 4941984 5004252 5113677 5273664 5279198 5290234 5308542 5338384 5374877 5433460 5439108 5494257 5506959 5582305
5582383 5589715 5618589 5632398 5728213 5735602 5797209 5852389 5859100 5944511 5944512 5947545 5956502 5983424 5999956 6030992 6046567 6046599 6046972 6061187 6073732 6075077
6122329 6300048 6305503 6446797 6754627 6851456 7033179 7059599
7068302 7068803 7073959 7126797 7131294 7134099 7145751 7161050 7178484 7219130 7224637 7229241 7253085 7262465
7286468 7328529 7328556 7329312 7356265 7376514 7381507 7387382 7399175 7409413 7417912 7420157 7455478'''.split()
MULTIPLE = {'5275736','5288211','6111922','6381083','6894992','7167417','7335327'}
POSE = {'5306789','6554709','6878776','7059610','7180912','7363972'}


def revise(job):
    result=copy.deepcopy(job)
    text=contract.prompt(job['target_hint'])
    result['original_job_sha256']=job['job_sha256']
    result['original_queue_record_sha256']=digest(job)
    result['request_prompt']=text
    result['binding'].update(prompt_version=contract.VERSION,
        prompt_sha256=hashlib.sha256(text.encode()).hexdigest(),
        validation_version=contract.VALIDATION_VERSION,
        original_job_sha256=job['job_sha256'])
    result['job_sha256']=digest(result['binding'])
    result['input_gate']='r3 whole-target screen; original bytes retained; explicit target and unknown scope'
    return result


def main():
    folder=DEST/'input-review';jobs=read(folder/'pending-jobs.json')
    known={j['item_id']:j for j in jobs}
    assert len(READY)==len(set(READY)) and set(READY)<=set(known)
    rows=[]
    for j in jobs:
        k=j['item_id'];permitted=k in READY
        reason=('whole_target_identifiable_with_explicit_scope' if permitted else
                'multiple_variants_or_overlap_need_unambiguous_target' if k in MULTIPLE else
                'pose_occlusion_or_target_identity_ambiguous' if k in POSE else
                'waist_or_garment_outline_hidden_by_other_clothing')
        rows.append({'item_id':k,'original_job_sha256':j['job_sha256'],
            'image_sha256':j['image']['sha256'],'selected_source':j['image']['path'],
            'input_ready':permitted,'reason':reason,'source_bytes_changed':False,
            'agent_input_review':True,'human_reviewed':False})
    save(folder/'decisions.json',{'version':'input-scope-review-20261208-r3',
        'allowed':len(READY),'deferred':len(jobs)-len(READY),'rows':rows,'policy_changed':False,
        'review_sheets':[f'pending-{n}.jpg' for n in range(1,8)],
        'note':'Input visibility screen only; output may still be held. No missing features inferred.'})
    revised=[revise(j) for j in jobs if j['item_id'] in READY]
    with (folder/'revision-queue.jsonl').open('x') as f:
        for j in revised:f.write(json.dumps(j,ensure_ascii=False)+'\n')
    save(folder/'revision-manifest.json',{'original_queue_sha256':sha(OUT/'reobservation-proposal/queue.jsonl'),
        'original_plan_sha256':sha(OUT/'reobservation-proposal/plan.json'),
        'original_approval_sha256':sha(OUT/'reobservation-proposal/approval.json'),
        'continuation_instruction_sha256':sha(Path('/Users/ga-eun/.codex/attachments/c910b18e-4f46-4c4b-b902-b38b62bbc5e2/붙여넣은 텍스트.txt')),
        'revision_queue_sha256':sha(folder/'revision-queue.jsonl'),'decisions_sha256':sha(folder/'decisions.json'),
        'contract':contract.VERSION,'validation':contract.VALIDATION_VERSION,
        'policy_unchanged':True,'original_image_bytes_unchanged':True,
        'count':len(revised),'scope':'same approved IDs and same ledger; unattempted only; no quota increase'})
    print(json.dumps({'ready':len(revised),'deferred':len(jobs)-len(revised),'new_calls':0}))


if __name__=='__main__':main()
