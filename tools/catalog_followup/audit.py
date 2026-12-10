"""Full deterministic stage audit and price work queue; all source data read-only."""
from collections import Counter
import csv
import json
from pathlib import Path
import pyarrow.parquet as pq
from common.catalog_eligibility import classify
from common.catalog_stages import VERSION, stages
from common.catalog_admission import row_hash
from tools.catalog_maintenance_audit import sha

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'output/catalog-maintenance-20261208-r2'
BASE = ROOT/'tmp/v1-demo-candidate-20261126/state/index/v20261125-0215'
RELEASE = ROOT/'output/catalog-label-release-20261203/release-data'
CURRENT = RELEASE/'catalog/index/v20261203-1935'
PREVIOUS = ROOT/'output/price-label-review-20261208'
VISUAL = {
    '1838936':'명시 컴프레션 반팔과 몸판 밀착 절개 일치',
    '5775482':'명시 컴프레션 긴팔과 몸판 밀착 구조 일치',
    '5891228':'명시 컴프레션 긴팔과 몸판 밀착 구조 일치',
    '5101556':'명시 요가·필라테스용 쇼츠, 사진에서 하의 판매 대상 확인',
    '6388945':'명시 요가복·필라테스복 부츠컷, 상의 아닌 하의 관찰',
    '7430610':'등록 요가팬츠이나 넓은 바지 외형: 전용/일상 겸용은 검토 유지',
    '3750666':'짧은 밀착형 바이커 쇼츠 단독 이미지',
    '5083041':'바이커 쇼츠의 밀착 하의 확인; 함께 입은 브라는 별개',
    '7165455':'밀착형 바이커 쇼츠 단독 이미지',
    '6261876':'스커트 레이어드 하의로 전용 운동복과 다름; 판매 구성 검토',
    '4311929':'요가하는 곰 그래픽의 일반 스웨트셔츠, 요가 전용복 아님',
    '6017260':'짐웨어 명칭이 있으나 일반 와이드 스웨트 팬츠 구조',
    '5381185':'헬스 명칭이 있으나 일반 여유 있는 버뮤다 스웨트 쇼츠',
}


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, default=lambda x:x.isoformat())
        f.write('\n')


def csv_save(path, rows):
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def main():
    if OUT.exists():raise ValueError('existing_followup_preserved')
    OUT.mkdir()
    original=pq.read_table(BASE/'items.parquet').to_pylist()
    current={r['item_id']:r for r in pq.read_table(CURRENT/'items.parquet').to_pylist()}
    labels=read(RELEASE/'style-label-release.json')['items']
    assets={r['item_id']:r for r in pq.read_table(BASE/'assets.snapshot.parquet').to_pylist()}
    records=[]
    for source in original:
        key=source['item_id'];item=current.get(key,source)
        decision=classify(item,VERSION)
        before='current_eligible' if key in current else 'previous_blocked'
        after=('search_restored' if key not in current else 'retained') if decision['status']=='eligible' else ('new_'+decision['status'] if key in current else 'previous_block_preserved')
        records.append({'item_id':key,'before':before,'change':after,'decision':decision,
            'stages':stages(decision),'source_row_sha256':row_hash(source),'current_row_sha256':row_hash(item),
            'source_row':item,'image':assets.get(key,{}),'existing_label':key in labels})
    with (OUT/'decisions.jsonl').open('x',encoding='utf8') as f:
        for row in records:f.write(json.dumps(row,ensure_ascii=False,default=lambda x:x.isoformat())+'\n')
    eligible=[r for r in records if r['decision']['status']=='eligible']
    single={r['item_id'] for r in eligible if r['stages']['label']}
    source_holds=read(PREVIOUS/'held-rechecks.json')
    known={r['item_id'] for r in source_holds}
    for r in csv.DictReader((PREVIOUS/'label-review-final.csv').open(encoding='utf-8-sig')):
        if r['published']=='False' and r['item_id'] not in known:
            source_holds.append({'item_id':r['item_id'],'old_state':r['old_state'],
                'next_work':r['work_group'],'reasons':[r['hold_reasons']],
                'raw_sha256':r['raw_sha256'],'human_reviewed':False,'source':'prior_hold_preserved'})
    held=[r for r in source_holds if r['item_id'] in single]
    save(OUT/'remaining-held.json',held)
    visual=[]
    for key,note in VISUAL.items():
        p=ROOT/f'output/catalog-final-20261203/full-labeling/inputs/{key}.image'
        visual.append({'item_id':key,'note':note,'image_path':str(p.relative_to(ROOT)),
            'image_sha256':sha(p),'reviewer':'agent_visual_observation','human_review':False})
    save(OUT/'visual-evidence.json',visual)
    csv_save(OUT/'eligibility-changes.csv',[{
        'item_id':r['item_id'],'name':r['source_row']['name'],'change':r['change'],
        'decision':r['decision']['status'],'reason':r['decision']['message'],
        'search':r['stages']['search'],'recommend':r['stages']['recommend'],
        'outfit_swap_anchor':r['stages']['outfit'],'label':r['stages']['label'],
        'existing_label':r['existing_label']} for r in records])
    previous_prices={r['item_id']:r for r in csv.DictReader((PREVIOUS/'price-changes-reviewed.csv').open(encoding='utf-8-sig'))}
    save(OUT/'reused-price-records.json',{k:v for k,v in previous_prices.items() if k in {r['item_id'] for r in eligible} and k in ('5110280','5678982','5151471','1015441','7319959')})
    price_rows=[]
    for r in eligible:
        key=r['item_id'];old=previous_prices.get(key,{})
        confirmed=key in ('5110280','5678982','5151471','7319959')
        price_rows.append({'item_id':key,'name':r['source_row']['name'],'old_price':r['source_row']['price'],
            'checked_general_price':74890 if key=='5151471' else r['source_row']['price'] if confirmed else '',
            'state':'confirmed_reused' if confirmed else 'coupon_only_retained' if key=='1015441' else 'unattempted_external_collection_restriction',
            'source_url':r['source_row']['product_url'],'previous_checked_at':r['source_row']['price_checked_at'],
            'new_checked_at':old.get('checked_at','') if confirmed else '',
            'sold_out':key=='5110280','purchase_scope':'whole_pack' if not r['stages']['label'] else 'catalog_item',
            'option_stock_verified':False,'operating_applied':False})
    csv_save(OUT/'price-status-all.csv',price_rows)
    summary={'policy':VERSION,'source_count':len(records),'current_service':len(current),
        'changes':dict(Counter(r['change'] for r in records)),
        'decisions':dict(Counter(r['decision']['status'] for r in records)),
        'service_search_items':len(eligible),'recommend_outfit_label_items':len(single),
        'search_only_packs':len(eligible)-len(single),'labels_reused':len(single & set(labels)),
        'labels_removed_from_candidate':sorted(set(labels)-single),'unpublished_single_items':len(held),
        'held_work':dict(Counter(r['next_work'] for r in held)),
        'held_excluded':sorted(r['item_id'] for r in source_holds if r['item_id'] not in single),
        'price_target':len(price_rows),'general_price_confirmed_reused':4,'price_change_reused':1,
        'new_bulk_price_requests':0,'price_unconfirmed':len(price_rows)-4,
        'full_price_eta':None,'price_blocker':'external terms article11.2.9 and default robots disallow; no authorized feed',
        'new_AI_calls':0,'published':False,'agent_visual_count':len(visual),'new_human_review_count':0,
        'hashes':{'decisions':sha(OUT/'decisions.jsonl'),'source_items':sha(BASE/'items.parquet'),
            'current_items':sha(CURRENT/'items.parquet'),'labels':sha(RELEASE/'style-label-release.json'),
            'stage_policy_source':sha(ROOT/'common/catalog_stages.py')}}
    assert len(single)==summary['labels_reused']+len(held)
    save(OUT/'audit-summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
