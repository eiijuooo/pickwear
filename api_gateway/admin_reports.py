"""Select a complete immutable report set; never accept a filesystem path."""
import json
from datetime import datetime,timezone
from functools import lru_cache
from pathlib import Path

REPORT_NAMES=frozenset(('recommendation','outfit','search','latency','ab'))
M6_NAMES=('recommendation','outfit','search','latency','ai_calls')
REPORT_CACHE_SETS=16


@lru_cache(maxsize=REPORT_CACHE_SETS)
def _read_set(files):
    # Completed reports are immutable. Stat identity invalidates corrections and
    # completed new runs without a TTL or mixing files across runs.
    return {name:json.loads(Path(path).read_text(encoding='utf-8')) for name,path,_,_ in files}


def _signature(folder,names):
    result=[]
    for name in names:
        path=folder/(name+'.json');stat=path.stat()
        result.append((name,str(path.resolve()),stat.st_mtime_ns,stat.st_size))
    return tuple(result)


def report(root,name):
    if name not in REPORT_NAMES:raise FileNotFoundError('report_not_allowed')
    candidates=[]
    for path in Path(root).glob('*/metadata.json'):
        if path.parent.name.endswith('-host'):continue
        try:
            meta=json.loads(path.read_text(encoding='utf-8'))
            names=('ab',) if name=='ab' else M6_NAMES
            expected=('ab-','m6-') if name=='ab' else ('m6-',)
            if (meta.get('schema_version')!=1 or meta.get('completed') is not True or
                not path.parent.name.startswith(expected) or not meta.get('catalog_version') or
                not all((path.parent/(n+'.json')).is_file() for n in names)):continue
            # Verify the whole set is readable before choosing it, not individual latest files.
            contents=_read_set(_signature(path.parent,names))
            if any(value.get('catalog_version',meta['catalog_version'])!=meta['catalog_version'] or value.get('run_id',meta.get('run_id',path.parent.name))!=meta.get('run_id',path.parent.name) for value in contents.values()):continue
            stamp=meta.get('finished_kst','')
            try:date=datetime.fromisoformat(stamp.replace('Z','+00:00'));date=date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date
            except ValueError:
                # Legacy test/old artifact ordinal dates retain their ordering but never outrank a real date.
                date=datetime.fromtimestamp(float(stamp or 0),timezone.utc)
            candidates.append((date.timestamp(),path.parent.name,meta,contents))
        except (OSError,ValueError,TypeError):continue
    if not candidates:raise FileNotFoundError('평가를 먼저 실행하세요')
    _,run_id,meta,contents=max(candidates,key=lambda r:(r[0],r[1]))
    return {'report_name':name,'run_id':run_id,'report_catalog_version':meta['catalog_version'],
            'metadata':meta,'report':contents[name]}
