"""Strict transfer primitives; no raw catalog or secret files."""
import hashlib
import json
from pathlib import Path, PurePosixPath

CHUNK=1024*1024
WORKERS=4
SCHEMA=1
UPLOAD_RULE={'ID':'uploads-seven-days','Status':'Enabled','Filter':{'Prefix':'uploads/'},'Expiration':{'Days':7}}


def digest(path):
    result=hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda:source.read(CHUNK),b''):result.update(block)
    return result.hexdigest()


def safe(name):
    p=PurePosixPath(name)
    if not name or p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name or str(p)!=name:
        raise ValueError('unsafe bundle path')
    if any(part in ('.env','node_modules','__pycache__','.git') for part in p.parts):
        raise ValueError('forbidden bundle path')
    if name.startswith('data/raw/'):
        raise ValueError('raw files forbidden')
    return p


def file_record(path,name):
    safe(name)
    return {'path':name,'size':path.stat().st_size,'sha256':digest(path)}


def check_file(path,record):
    if path.stat().st_size!=record['size'] or digest(path)!=record['sha256']:
        raise ValueError('checksum mismatch: '+record['path'])


def write_json(path,value):
    with path.open('x',encoding='utf-8') as out:json.dump(value,out,ensure_ascii=False,indent=2)


def validate_lifecycle(rules):
    if rules != [UPLOAD_RULE]:
        raise ValueError('only uploads/ seven-day lifecycle is allowed in deployment bundle')
