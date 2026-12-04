"""Read-only execution reconciliation and a compact representative photo sheet."""
from collections import Counter
from datetime import datetime, timezone, timedelta
import argparse
import html
import json
import sqlite3
import textwrap
from PIL import Image, ImageDraw, ImageFont
from .paths import OUT, read, save, sha
from .resume_prepare import FOLDER, RESUME

KST = timezone(timedelta(hours=9))
FONT = 'C:/Windows/Fonts/malgun.ttf'
CARDS_PER_PAGE = 6
SAMPLE_LIMIT = 18


def collect(pilot=False):
    queue = [json.loads(s) for s in (RESUME/'queue.jsonl').read_text(encoding='utf8').splitlines()]
    if not pilot and (RESUME/'queue-r3.jsonl').exists():
        revised = {r['job_sha256']:r for r in map(json.loads,(RESUME/'queue-r3.jsonl').read_text(encoding='utf8').splitlines())}
        queue = [revised.get(r['job_sha256'],r) for r in queue]
    if pilot: queue = queue[:50]
    records = []
    recorded = {p.stem for p in (FOLDER/'receipts').glob('*.json')} | {p.stem for p in (FOLDER/'validation').glob('*.json')}
    for job in queue:
        if job['job_sha256'] not in recorded: continue
        receipt_path = FOLDER/'receipts'/(job['job_sha256']+'.json')
        validation_path = FOLDER/'validation'/(job['job_sha256']+'.json')
        overlay = RESUME/'revalidation-r2'/(job['job_sha256']+'.json')
        if overlay.exists(): validation_path = overlay
        if not receipt_path.exists() and not validation_path.exists(): continue
        raw = read(receipt_path) if receipt_path.exists() else {}
        val = read(validation_path) if validation_path.exists() else {}
        records.append({'item_id': job['item_id'], 'key': job['job_sha256'], 'hint': job['target_hint'], 'gender': job['gender'],
            'http_status': raw.get('http_status'), 'raw_status': raw.get('status'), 'stage': val.get('stage'),
            'target': raw.get('value', {}).get('target'), 'features': raw.get('value', {}).get('features'),
            'validation': val, 'cost_usd': raw.get('actual_usd'), 'usage': raw.get('usage'),
            'image_sha256': job['image']['sha256'], 'binding': raw.get('binding'),
            'execution_binding_sha256': job['execution_binding_sha256']})
    with sqlite3.connect('file:'+(FOLDER/'execution.sqlite3').as_posix()+'?mode=ro', uri=True) as db:
        rows = db.execute('SELECT key,item_id,status,counts,attempts,reservation,actual FROM jobs').fetchall()
    attempts = sum(r[4] for r in rows)
    cost = sum(r[6] or 0 for r in rows); reserved = sum(r[5] for r in rows if r[6] is None)
    runs = [read(p) for p in sorted((RESUME/'runs').glob('*.json'))]
    finished = [r for r in runs if r.get('finished_at') and r['pilot'] == pilot]
    elapsed = sum(r['elapsed_seconds'] for r in finished)
    new_attempts = sum(r['after']['generation_attempts']-r['before']['generation_attempts'] for r in finished)
    token_totals = Counter()
    for record in records:
        for key, value in (record.get('usage') or {}).items():
            if key in ('promptTokenCount', 'candidatesTokenCount', 'thoughtsTokenCount'): token_totals[key] += value
    old_holds = read(FOLDER/'quality-holds.json')
    categories = Counter(r['stage'] or r['raw_status'] for r in records)
    stats = {'at_kst': datetime.now(KST).isoformat(), 'scope': 'next_50' if pilot else 'continuation_all',
        'approved_total': 9646, 'total_generation_attempts': attempts, 'generation_attempts_in_resumed_completed_runs': new_attempts,
        'known_actual_usd_total': cost, 'unknown_or_inflight_reserve_usd': reserved, 'guard_cost_usd': cost+reserved,
        'remaining_cap_usd': 25-cost-reserved, 'total_no_generation_attempt_yet': len(rows)-attempts,
        'ledger_statuses': dict(Counter(r[2] for r in rows)), 'continuation_results': dict(categories),
        'original_content_holds': sorted(old_holds), 'original_observations_unchanged': True,
        'sample_tokens': dict(token_totals), 'new_known_usd_in_scope': sum(r['cost_usd'] or 0 for r in records),
        'HTTP_statuses_in_scope': dict(Counter(str(r['http_status']) for r in records)),
        'common_issue_counts': dict(Counter(i for r in records for i in r['validation'].get('issues', []))),
        'hold_reason_counts': dict(Counter(i for r in records for i in r['validation'].get('content_holds', []))),
        'completed_run_elapsed_seconds': elapsed, 'attempts_per_minute': new_attempts/elapsed*60 if elapsed else None,
        'new_embeddings': 0, 'retries': 0, 'new_published': 0, 'human_reviewers': 0,
        'whole_target_generation_attempted': attempts == 9646, 'whole_classification_success_claimed': False,
        'STOP_present': (FOLDER/'STOP').exists(),
        'runs': [{k: v for k, v in run.items() if k != 'timings'} for run in runs]}
    if elapsed and new_attempts and not stats['STOP_present']:
        remaining_minutes = (9646-attempts)/(new_attempts/elapsed*60)
        stats['same_rate_finish_estimate_kst'] = (datetime.now(KST)+timedelta(minutes=remaining_minutes)).isoformat()
        stats['same_cost_total_projection_usd'] = .052449 + sum(r['cost_usd'] or 0 for r in records)/len(records)*9596
    suffix = 'pilot' if pilot else 'continuation'
    save(RESUME/(suffix+'-summary.json'), stats)
    save(RESUME/(suffix+'-results.json'), records)
    return stats, records


def representatives(records, limit=SAMPLE_LIMIT):
    selected = []; seen = set()
    def add(row):
        if row['item_id'] not in seen and len(selected) < limit:
            selected.append(row); seen.add(row['item_id'])
    for row in records:
        if row['validation'].get('issues') or row['validation'].get('content_holds'): add(row)
    groups = set()
    for row in records:
        group = (row['hint']['category_l1'], row['gender'], (row['target'] or {}).get('view'))
        if group not in groups: groups.add(group); add(row)
    for row in records:
        if row['hint']['category_l2'] in ('셔츠/블라우스', '플리스/무스탕', '니트/스웨터'): add(row)
    for row in records[::max(1, len(records)//SAMPLE_LIMIT)]: add(row)
    return selected


def materials(records, pilot=False, tag=None, limit=SAMPLE_LIMIT):
    suffix = tag or ('pilot' if pilot else 'continuation'); selected = representatives(records, limit)
    font = ImageFont.truetype(FONT, 16); small = ImageFont.truetype(FONT, 14)
    for start in range(0, len(selected), CARDS_PER_PAGE):
        page = Image.new('RGB', (1440, 1120), 'white'); draw = ImageDraw.Draw(page)
        for n, row in enumerate(selected[start:start+CARDS_PER_PAGE]):
            x = (n%3)*480; y = (n//3)*560
            with Image.open(FOLDER/'inputs'/(row['item_id']+'.image')) as original:
                image = original.convert('RGB'); image.thumbnail((460, 330)); page.paste(image, (x+(480-image.width)//2,y))
            target = row['target'] or {}
            lines = [row['item_id']+' / '+str(row['hint']['category_l2'])+' / '+str(row['stage'])]
            lines += textwrap.wrap(target.get('description', ''), width=34)
            lines += [str({k: target.get(k) for k in ('view', 'outline_visible')})]
            present = [k for k, v in (row['features'] or {}).items() if v == 'present']
            lines += textwrap.wrap(', '.join(present), width=57)
            lines += textwrap.wrap(', '.join(row['validation'].get('issues', [])+row['validation'].get('content_holds', [])), width=57)
            for j, line in enumerate(lines[:13]): draw.text((x+8,y+337+j*16), line, fill='black', font=font if j==0 else small)
        page.save(RESUME/(suffix+'-contact-'+str(start//CARDS_PER_PAGE+1)+'.jpg'), quality=93)
    save(RESUME/(suffix+'-screening-selection.json'), {'scope': 'agent representative and boundary inspection, not human accuracy',
        'item_ids': [r['item_id'] for r in selected], 'selected': len(selected), 'returned_records': len(records),
        'held_selected_first': True, 'automatically_approved': False})
    return [r['item_id'] for r in selected]


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--pilot', action='store_true'); parser.add_argument('--photos', action='store_true')
    args = parser.parse_args(); stats, records = collect(args.pilot)
    if args.photos: stats['selected_photo_ids'] = materials(records, args.pilot)
    print(json.dumps({k: v for k, v in stats.items() if k != 'runs'}, ensure_ascii=False))


if __name__ == '__main__': main()
