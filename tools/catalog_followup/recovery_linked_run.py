"""Eliminate redundant feature/evidence references for unattempted inputs."""
import argparse
from common import style_feature_notes as contract
from . import recovery_group_run as grouped
from . import expanded_run as runner

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--limit',type=int);args=p.parse_args()
    grouped.REVISION=grouped.DEST/'linked-revision';grouped.RUN=grouped.DEST/'observation-linked'
    grouped.contract=contract
    grouped.SOURCES=grouped.SOURCES+('common/style_evidence_contract.py','common/style_feature_notes.py','tools/catalog_followup/recovery_linked_run.py')
    if args.prepare:grouped.plan()
    else:
        runner.DEST=grouped.DEST;runner.RUN=grouped.RUN;runner.prepare=grouped.prepare
        runner.contract=contract;runner.ExpandedLedger=grouped.factory
        runner.run(args.limit)
