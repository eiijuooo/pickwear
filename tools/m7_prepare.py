"""Record preservation evidence and provision only missing admin credentials."""
import hashlib,json,secrets,re
from pathlib import Path
from datetime import datetime,timezone
from dotenv import dotenv_values
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m7'


def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    DEST.mkdir(exist_ok=True)
    target=DEST/'baseline.json'
    if target.exists():raise RuntimeError('baseline already exists')
    base=json.loads((ROOT/'evaluation/reports/m4_followup/baseline.json').read_text(encoding='utf-8'))
    files=[Path(r['path']) for r in base['preservation']]
    history=[p for p in (ROOT/'evaluation/reports').rglob('*') if p.is_file() and DEST not in p.parents]
    env=ROOT/'.env';before=dotenv_values(env);content=env.read_bytes();token=before.get('ADMIN_TOKEN')
    changed=not bool(token and token.strip())
    if changed:
        token=secrets.token_urlsafe(32)
        text=content.decode('utf-8-sig')
        text=re.sub(r'(?m)^ADMIN_TOKEN=.*$', 'ADMIN_TOKEN='+token,text) if re.search(r'(?m)^ADMIN_TOKEN=',text) else text.rstrip()+'\nADMIN_TOKEN='+token+'\n'
        env.write_bytes(text.encode('utf-8'))
    after=dotenv_values(env)
    assert all(after.get(k)==v for k,v in before.items() if k!='ADMIN_TOKEN')
    # Mount only the role-specific .env, never the Gemini key, into dashboard/CT.
    for role in ('dashboard','ct'):
        path=ROOT/'data/runtime'/role/'.env';path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists() and dotenv_values(path).get('ADMIN_TOKEN')!=token:raise RuntimeError('existing projected token differs')
        if not path.exists():path.write_text('ADMIN_TOKEN='+token+'\n',encoding='utf-8')
    result={'at':datetime.now(timezone.utc).isoformat(),'preservation':{str(p.relative_to(ROOT)):sha(p) for p in files+history},
            'admin_token_added':changed,'other_env_values_preserved':True,'env_after_sha256':sha(env),
            'llm_key_present':bool(after.get('LLM_API_KEY')),'projected_env_roles':['dashboard','ct']}
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('admin_token_added','other_env_values_preserved','llm_key_present')}))
if __name__=='__main__':main()
