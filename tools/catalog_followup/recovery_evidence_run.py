"""Run conservative local evidence for still-unattempted approved products."""
import argparse
from common import style_evidence_contract as contract
from . import recovery_group_run as grouped
from . import expanded_run as runner

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');p.add_argument('--limit',type=int);args=p.parse_args()
    grouped.REVISION=grouped.DEST/'evidence-revision';grouped.RUN=grouped.DEST/'observation-evidence'
    grouped.contract=contract
    grouped.SOURCES=grouped.SOURCES+('common/style_evidence_contract.py','tools/catalog_followup/recovery_evidence_run.py')
    if args.prepare:grouped.plan()
    else:
        runner.DEST=grouped.DEST;runner.RUN=grouped.RUN;runner.prepare=grouped.prepare
        runner.contract=contract;runner.ExpandedLedger=grouped.factory
        runner.run(args.limit)
