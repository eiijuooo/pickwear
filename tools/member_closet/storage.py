"""Consistent SQLite backup, invoked on the existing volume only AFTER approval.

Never copy just a live database file or delete its WAL/SHM. No user data is
printed or bundled. This helper is tested using disposable test accounts only.
"""
import os
from contextlib import closing
from pathlib import Path
import sqlite3


def backup(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not source.is_file() or source == destination:
        raise ValueError('existing_source_and_distinct_destination_required')
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as live, closing(sqlite3.connect(destination)) as saved:
        live.backup(saved)
        if saved.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('backup_integrity_failed')
    return {'method': 'SQLite Connection.backup', 'integrity': 'ok', 'bytes': destination.stat().st_size}
