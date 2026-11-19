"""Preserve pre-followup source/evidence and inspect secrets without emitting values."""
from pathlib import Path
import hashlib,json,shutil,os
from datetime import datetime,timezone
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m4_followup'


def main():
    DEST.mkdir(exist_ok=True)
    target=DEST/'baseline.json'
    if target.exists():raise RuntimeError('Baseline already exists; do not overwrite')
    paths=[]
    for folder in ('common','api_gateway','search_engine','rec_models'):
        for path in (ROOT/folder).rglob('*.py'):
            rel=path.relative_to(ROOT);out=DEST/'baseline_code'/rel
            out.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,out);paths.append(str(rel))
    evidence={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'evaluation/reports').glob('*') if p.is_file() and ('m4' in p.name.lower())}
    original=json.loads((ROOT/'evaluation/reports/m4_final_audit.json').read_text(encoding='utf-8'))
    preservation=[]
    for row in original['source20']+original['published12']:
        path=Path(row['path']);path=path if path.is_absolute() else ROOT/path
        with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        preservation.append({'path':str(path),'sha256':digest,'match_previous':digest==row['sha256']})
    env=ROOT/'.env';values=dotenv_values(env);key=values.get('LLM_API_KEY')
    status='missing' if 'LLM_API_KEY' not in values else 'empty' if not key or not key.strip() else 'example' if key.lower() in ('your_api_key','example','changeme','replace_me') or key.startswith('<') else 'present'
    result={'checked_utc':datetime.now(timezone.utc).isoformat(),'preservation':preservation,'historical_evidence':evidence,
      'code_files':paths,'env':{'path':str(env),'file_name':env.name,'suffix':env.suffix,'key_status':status,'process_key_present':bool(os.getenv('LLM_API_KEY')),
      'generation_model':values.get('GENERATION_MODEL'),'ai_disabled':values.get('AI_DISABLED')}}
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'preserved':len(preservation),'all_match':all(r['match_previous'] for r in preservation),'key_status':status}))


if __name__=='__main__':main()
