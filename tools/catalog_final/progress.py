"""Read-only progress and pilot inspection material. No AI or operating calls."""
from collections import Counter
from datetime import datetime,timedelta,timezone
import json
import sqlite3
import textwrap
from PIL import Image,ImageDraw,ImageFont
from .paths import OUT,read,save

KST=timezone(timedelta(hours=9))
PILOT_SIZE=50
CARDS_PER_PAGE=12
FONT='C:/Windows/Fonts/malgun.ttf'


def snapshot():
    folder=OUT/'full-labeling';path=folder/'execution.sqlite3'
    with sqlite3.connect('file:'+path.as_posix()+'?mode=ro',uri=True) as db:
        rows=db.execute('SELECT key,item_id,status,counts,attempts,reservation,actual,details FROM jobs').fetchall()
    receipts=[read(p) for p in (folder/'receipts').glob('*.json')]
    tokens=Counter()
    for r in receipts:
        for key in ('promptTokenCount','candidatesTokenCount','thoughtsTokenCount'):
            tokens[key]+=r.get('usage',{}).get(key,0)
    states=Counter(r[2] for r in rows);used=sum(r[4] for r in rows)
    actual=sum(r[6] or 0 for r in rows);reserved=sum(r[5] for r in rows if r[6] is None)
    runs=[read(p) for p in sorted((folder/'runs').glob('*.json'))]
    started=runs[0]['started_at'] if runs else None
    first=datetime.fromisoformat(started) if started else datetime.now(timezone.utc)
    elapsed=(datetime.now(timezone.utc)-first).total_seconds()
    done=sum(count for key,count in states.items() if key.startswith('classified_'))
    times=[r.get('elapsed_ms',0)/1000 for r in receipts if r.get('elapsed_ms')]
    value={'observed_at_kst':datetime.now(KST).isoformat(),'started_at_kst':first.astimezone(KST).isoformat(),
        'jobs':len(rows),'generation_attempts':used,'state_counts':dict(states),'http_codes':dict(Counter(r.get('http_status','transport') for r in receipts)),
        'contract_valid_classified':done,'known_actual_usd':actual,'unconfirmed_or_inflight_reserve_usd':reserved,
        'guard_used_usd':actual+reserved,'remaining_cap_usd':25-actual-reserved,'tokens':dict(tokens),
        'elapsed_seconds_including_reviews':elapsed,'effective_attempts_per_minute':used/elapsed*60 if elapsed else 0,
        'provider_seconds_mean':sum(times)/len(times) if times else None,'count_requests':sum(r[3] for r in rows),
        'failed_generation_count':sum(r[4] for r in rows if not r[2].startswith('classified_') and r[2] not in ('generation_started','received_unvalidated')),
        'no_generation_attempt_yet':len(rows)-used,'embeddings':0,'automatic_retries':0,'published_new':0,
        'old_reused_published':24,'old_held':10,'human_reviewers':0,'runs':runs}
    save(folder/'progress-summary.json',value)
    return value,rows


def pilot_material(rows):
    folder=OUT/'full-labeling';queue=[json.loads(s) for s in (OUT/'label-queue.jsonl').read_text(encoding='utf8').splitlines()][:PILOT_SIZE]
    source={r['item_id']:r['source_row'] for r in map(json.loads,(OUT/'decisions.jsonl').read_text(encoding='utf8').splitlines())}
    statuses={r[0]:r[2] for r in rows};cards=[]
    font=ImageFont.truetype(FONT,16);small=ImageFont.truetype(FONT,13)
    for q in queue:
        raw=folder/'receipts'/(q['job_sha256']+'.json');validation=folder/'validation'/(q['job_sha256']+'.json')
        value=read(raw) if raw.exists() else {};verdict=read(validation) if validation.exists() else {}
        cards.append({'item_id':q['item_id'],'source_name':source[q['item_id']]['name'],
            'target_slot':q['category_l1'],'status':statuses[q['job_sha256']],
            'present':[k for k,v in value.get('value',{}).items() if v=='present'],
            'unobservable':[k for k,v in value.get('value',{}).items() if v=='unobservable'],
            'classification':verdict.get('classification'),'issues':verdict.get('issues',[]),
            'image':str(folder/'inputs'/(q['item_id']+'.image')),'human_review':False})
    save(folder/'pilot-cards.json',cards)
    for start in range(0,len(cards),CARDS_PER_PAGE):
        page=Image.new('RGB',(1200,1380),'white');draw=ImageDraw.Draw(page)
        for n,row in enumerate(cards[start:start+CARDS_PER_PAGE]):
            x=(n%4)*300;y=(n//4)*460
            path=folder/'inputs'/(row['item_id']+'.image')
            if path.exists():
                with Image.open(path) as image:
                    image=image.convert('RGB');image.thumbnail((290,300));page.paste(image,(x+(300-image.width)//2,y))
            lines=[row['item_id']+' / '+row['target_slot']]+textwrap.wrap(row['source_name'],width=24)[:2]
            lines+=textwrap.wrap(', '.join(row['present']),width=38)[:5]
            lines+=[row['status']]
            for j,line in enumerate(lines):draw.text((x+4,y+302+j*16),line,fill='black',font=font if j==0 else small)
        page.save(folder/('pilot-contact-'+str(start//CARDS_PER_PAGE+1)+'.jpg'),quality=92)


def main():
    import sys
    value,rows=snapshot()
    if '--pilot-material' in sys.argv:pilot_material(rows)
    print(json.dumps({k:v for k,v in value.items() if k!='runs'},ensure_ascii=False))


if __name__=='__main__':main()
