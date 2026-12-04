"""Plan by default. A bounded, explicit approval promotes metadata, never evidence.

This writes a local artifact only. It cannot change service variables or deploy.
"""
import argparse
import copy
import json
import os
import subprocess
import tarfile
from common.catalog import Catalog
from common.style_artifact import digest, REVIEW_SCOPE, RELEASE_SCOPE
from common.style_policy import StyleStore
from .paths import ROOT, read, save, sha
from .release_label import OUT
from .release_review import REPRESENTATIVES
from .review_data import build as reviewed_data

# Six cards cover all six currently supported styles, the missing minimal
# boundary, knit/neutral and target isolation. This is not full human labeling.
STATE = ROOT/'tmp/v1-demo-candidate-20261126/state'
RELEASE_VERSION = 'ai-v5-partial-20261130-release1'


def immutable_data(artifact):
    ignored = {'publication', 'human_status', 'human_review_id'}
    return {'items': {k: {field: value for field, value in v.items() if field not in ignored}
                      for k, v in artifact['items'].items()},
            'source_records': artifact['source_records'], 'held': artifact.get('held', {}),
            'policy_sha256': artifact['policy_sha256'],
            'catalog_manifest_sha256': artifact['catalog_manifest_sha256']}


def eligible_reviews(records, cards, policy_version):
    fingerprints = {c['id']: c['evidence_sha256'] for c in cards}
    return {k: v for k, v in records.items() if v.get('source') == 'human'
            and v.get('policy_version') == policy_version
            and v.get('evidence_sha256') == fingerprints.get(k)}


def promote(artifact, reviews, cards, approval_ref):
    if not approval_ref.strip(): raise ValueError('explicit_release_approval_required')
    if artifact['scope'] != REVIEW_SCOPE or artifact['publication_policy']['approved']:
        raise ValueError('expected_unpublished_candidate')
    valid = eligible_reviews(reviews, cards, artifact['policy_version'])
    if any(valid.get(k, {}).get('decision') != 'okay' for k in REPRESENTATIVES):
        raise ValueError('representative_review_incomplete_or_held')
    if any(v.get('decision') != 'okay' for k, v in valid.items() if k in artifact['items']):
        raise ValueError('candidate_has_human_correction_or_hold')
    result = copy.deepcopy(artifact)
    result.update(scope=RELEASE_SCOPE, label_version=RELEASE_VERSION)
    result['publication_policy'].update(approved=True, approval_id=approval_ref,
        representative_review_sha256=digest(valid), required_samples=list(REPRESENTATIVES))
    for key, label in result['items'].items():
        label.update(publication='accepted_auto', human_status='unreviewed')
        if key in valid and valid[key]['decision'] == 'okay':
            label.update(publication='accepted_human', human_status='reviewed',
                         human_review_id=digest(valid[key]))
    if immutable_data(result) != immutable_data(artifact):
        raise ValueError('evidence_changed_during_promotion')
    return result


def validate_local(path):
    value = read(path)
    os.environ.update(STYLE_RUNTIME='isolated' if value['scope'] == REVIEW_SCOPE else 'production',
        STYLE_ALLOW_FIXTURE='0', STYLE_ALLOW_REVIEW='1' if value['scope'] == REVIEW_SCOPE else '0',
        STYLE_LABEL_PATH=str(path), STYLE_LABEL_SHA256=sha(path), STYLE_LABEL_VERSION=value['label_version'])
    return StyleStore(Catalog(STATE))


def approved_source(expected, head):
    """Bind deployed files, not later edits to a separate local review UI."""
    if not expected: return head
    subprocess.run(['git', 'cat-file', '-e', expected+'^{commit}'], cwd=ROOT, check=True)
    manifest_path=OUT/'deployment-manifest.json'
    manifest=read(manifest_path) if manifest_path.exists() else {}
    if manifest.get('source_sha')==expected and manifest.get('source_archive'):
        source=manifest['source_archive'];archive=ROOT/source['path']
        if sha(archive)!=source['sha256']:raise ValueError('approved_archive_changed')
        with tarfile.open(archive) as stream:
            for member in stream:
                if member.isdir():continue
                if not member.isfile() or member.name.startswith('/') or '..' in member.name.split('/'):
                    raise ValueError('approved_archive_path_invalid')
                path=ROOT/member.name
                if not path.is_file() or path.read_bytes()!=stream.extractfile(member).read():
                    raise ValueError('approved_source_changed:'+member.name)
        return expected
    changed = subprocess.check_output(['git', 'diff', '--name-only', expected, '--'], cwd=ROOT, text=True).splitlines()
    if any(not p.startswith('docs/') for p in changed):
        raise ValueError('approved_source_changed')
    return expected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--approval-ref', default='')
    parser.add_argument('--expected-candidate-sha', default='')
    parser.add_argument('--expected-source-sha', default='')
    args = parser.parse_args()
    path = OUT/'real-label-candidate.json'
    value = read(path); data = reviewed_data(); cards = data['cards']
    records = data['reviews']; valid = eligible_reviews(records, cards, value['policy_version'])
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    source = approved_source(args.expected_source_sha, head)
    store = validate_local(path)
    pending = [k for k in REPRESENTATIVES if valid.get(k, {}).get('decision') != 'okay']
    plan = {'source_sha': source, 'checkout_head': head, 'candidate_sha256': sha(path), 'items': sorted(store.labels),
        'immutable_evidence_sha256': digest(immutable_data(value)), 'published': False,
        'required_representatives': list(REPRESENTATIVES), 'pending_representatives': pending,
        'human': data['human'], 'held_items': sorted(value['held']),
        'release_requires': ['matching source/candidate hashes', 'representatives okay',
                             'no candidate correction/hold', 'explicit exact-version approval'],
        'metadata_only_promotion': ['scope', 'label_version', 'publication_policy',
                                    'item publication/human status/review reference'],
        'next_label_version': RELEASE_VERSION, 'whole_catalog_human_review_required': False,
        'applies_only_to_candidate_item_ids': True, 'deployment_performed': False}
    # Preserve the plan physically bound by the approved candidate manifest.
    save(OUT/('publication-release-plan.json' if args.publish else 'publication-plan.json'), plan)
    if args.publish:
        if args.expected_candidate_sha != sha(path) or not args.expected_source_sha:
            raise ValueError('approved_source_or_candidate_changed')
        released = promote(value, records, cards, args.approval_ref)
        target = OUT/(RELEASE_VERSION+'.json')
        encoded = (json.dumps(released, ensure_ascii=False, indent=2)+'\n').encode()
        if target.exists() and target.read_bytes() != encoded:
            raise ValueError('immutable_release_already_exists')
        if not target.exists(): target.write_bytes(encoded)
        validate_local(target)
        save(OUT/'publication-receipt.json', {'source_sha': source, 'checkout_head': head, 'candidate_sha256': sha(path),
             'release_sha256': sha(target), 'release_version': RELEASE_VERSION,
             'approval_ref': args.approval_ref, 'published_artifact_items': len(released['items']),
             'deployment_performed': False})
        print({'local_release_artifact': target.name, 'count': len(released['items'])})
    else:
        print({'candidate_count': len(store.labels), 'pending_cards': pending,
               'published': 0, 'action': 'plan-only'})


if __name__ == '__main__': main()
