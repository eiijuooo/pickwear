"""Bounded concurrency and repeated-error stop, separate from individual holds."""
from collections import Counter, deque
from common.style_artifact import digest
from .paths import ROOT, read, sha
from .checkpoint import StopRun

REVIEW_SIZE = 50
RAMP_STEPS = ((0, 4), (16, 6), (32, 8))
ERROR_WINDOW = 50
REPEATED_COMMON_ERROR = 2


class QualityControl:
    def __init__(self):
        self.window = deque(maxlen=ERROR_WINDOW)
        self.completed = 0
        self.worker_changes = []
        self.reason = None

    def record(self, result):
        if result is None or result.get('stage') == 'cancelled_unstarted':
            return
        self.completed += 1
        kinds = set()
        for issue in result.get('issues', []):
            prefix = issue.split(':', 1)[0]
            if prefix in ('target_feature_contamination', 'visibility_overclaim'):
                kinds.add(prefix)
        if result.get('stage') in ('contract_failure', 'parse_failure', 'provider_failure', 'execution_error'):
            kinds.add(result['stage'])
        self.window.append(kinds)
        totals = Counter(k for row in self.window for k in row)
        repeated = sorted(k for k, n in totals.items() if n >= REPEATED_COMMON_ERROR)
        if repeated and self.reason is None:
            self.reason = 'repeated_common_error:' + ','.join(repeated)

    def workers(self, rate_events=0, pilot_completed=False):
        if rate_events:
            return RAMP_STEPS[0][1]
        done = REVIEW_SIZE if pilot_completed else self.completed
        return max(n for threshold, n in RAMP_STEPS if done >= threshold)


def active_manifest_path(resume):
    if (resume/'manifest-r4.json').exists(): return resume/'manifest-r4.json'
    if (resume/'manifest-r3.json').exists(): return resume/'manifest-r3.json'
    revised = resume/'manifest-r2.json'
    return revised if revised.exists() else resume/'manifest.json'


def verify_manifest(folder, resume, plan, contract, pilot):
    manifest_path = active_manifest_path(resume)
    manifest = read(manifest_path)
    approval_path = resume/manifest.get('approval_file', 'approval.json')
    approval = read(approval_path)
    if (sha(approval_path) != manifest['approval_sha256'] or approval.get('approved') is not True
            or approval['original_plan_sha256'] != digest(plan) or approval['limits']['workers'] != 8
            or sha(resume/manifest.get('continuation_queue_file', 'queue.jsonl')) != manifest['continuation_queue_sha256']
            or digest(contract.schema()) != manifest['schema_sha256']):
        raise StopRun('continuation_approval_or_contract_mismatch')
    for name in ('max_generation_attempts', 'max_count_token_requests', 'max_embeddings', 'max_usd', 'automatic_generation_retries'):
        if approval['limits'][name] != plan['limits'][name]:
            raise StopRun('continuation_cannot_reset_or_expand_budget')
    for name, expected in manifest['original_attempted_receipts'].items():
        if sha(folder/'receipts'/name) != expected:
            raise StopRun('previous_receipt_changed')
    for name, expected in manifest['source_file_sha256'].items():
        if sha(ROOT/name) != expected:
            raise StopRun('continuation_source_changed_requires_new_manifest')
    if not pilot:
        path = resume/manifest.get('review_file', 'pilot-review.json')
        if not path.exists():
            raise StopRun('next_50_review_required')
        review = read(path)
        if review.get('continue') is not True or review.get('manifest_sha256') != sha(manifest_path):
            raise StopRun('next_50_review_stop_or_mismatch')
    return manifest
