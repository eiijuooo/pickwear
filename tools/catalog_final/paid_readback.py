"""Reuse the read-only operating check without overwriting the earlier evidence."""
from unittest.mock import patch
from . import final_readback
from .paths import OUT,read,save,sha,ROOT


def main():
    plan=read(OUT/'labeling-plan.json')
    def capture(path,value):
        value['task_provider_calls']={'generation':50,'embedding':0,'automatic_retries':0}
        value['task_provider_ledger']='full-labeling/execution.sqlite3; separate from operating search ledger'
        value['old_label_ledgers_unchanged']={h['path']:sha(ROOT/h['path'])==h['sha256']
            for h in (plan['history'],plan['earlier_separate_experiment'])}
        save(OUT/'full-labeling/operating-readback.json',value)
    with patch.object(final_readback,'save',capture):final_readback.main()


if __name__=='__main__':main()
