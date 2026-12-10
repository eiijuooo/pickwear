"""Complete per-product price/label accounting without new external requests."""
from collections import Counter
from datetime import datetime
import json
from zoneinfo import ZoneInfo
import pyarrow.parquet as pq
from .audit import ROOT, OUT, CURRENT, read, save, sha
from .expanded_audit import DEST
from .expanded_candidate import DATA, CATALOG_VERSION


def prices():
    request=read(DEST/'price-access/all-product-request.json')
    observations={r['item_id']:r for r in read(OUT/'combined-price-evidence/observations.json')['observations']}
    source={r['item_id']:r['source_row'] for r in map(json.loads,(DEST/'decisions.jsonl').read_text().splitlines())}
    operating={r['item_id']:r for r in pq.read_table(CURRENT/'items.parquet').to_pylist()}
    candidate={r['item_id']:r for r in pq.read_table(DATA/'index'/CATALOG_VERSION/'items.parquet').to_pylist()}
    availability=read(DATA/'index'/CATALOG_VERSION/'eligibility.json')['availability']
    rows=[]
    for item in request['items']:
        key=item['item_id'];e=observations.get(key);old=operating.get(key,source[key]);new=candidate[key]
        verified=bool(e and e['status']=='verified')
        state=('verified_prior_changed' if old['price']!=e['price'] else 'verified_prior_same') if verified else ('unconfirmed_prior' if e else 'unattempted')
        if verified:assert new['price']==e['price']
        else:assert new['price']==old['price'] and new.get('price_checked_at')==old.get('price_checked_at')
        sale=availability.get(key)
        rows.append({'item_id':key,'name':item['name'],'source_url':item['product_url'],
            'selling_unit':item['selling_unit'],'price_status':state,
            'previous_price':old['price'],'candidate_price':new['price'],
            'previous_checked_at':old.get('price_checked_at'),'candidate_checked_at':new.get('price_checked_at'),
            'prior_price_evidence':e,'new_price_lookup_this_task':False,
            'sale_status':sale['status'] if sale else 'not_reconfirmed',
            'sale_evidence':sale,'option_stock_verified':False,
            'unresolved_reason':None if verified else e.get('reason') if e else 'authorized_current_bulk_price_source_unavailable',
            'operating_applied':False})
    counts=dict(Counter(r['price_status'] for r in rows));sales=dict(Counter(r['sale_status'] for r in rows))
    assert len(rows)==9705 and counts=={'unconfirmed_prior':1,'unattempted':9697,'verified_prior_changed':4,'verified_prior_same':3}
    save(DEST/'price-access/per-product-status.json',{'rows':rows,'request_sha256':sha(DEST/'price-access/all-product-request.json')})
    summary={'service_targets':len(rows),'whole_packs':request['whole_pack_count'],
        'prior_price_checked_attempts':len(observations),'prior_general_price_verified':7,
        'new_price_lookup_this_task':0,'price_partition':counts,'unconfirmed_prices':len(rows)-7,
        'sale_partition':sales,'full_price_and_availability_refresh_complete':False,
        'price_dates_preserved_on_unconfirmed':True,'prior_sold_out_item_not_used_in_new_purchase_test':'5110280',
        'historical_refresh_rows':500,'historical_changed_rows':430,'historical_prices_not_current':True,
        'blocker':'Previous automatic approval rejection remains applicable: merchant permission/current authorized feed not obtained',
        'same_denied_action_retried':False,'fresh_rejection_claimed':False,
        'per_product_sha256':sha(DEST/'price-access/per-product-status.json')}
    save(DEST/'price-summary.json',summary)
    return summary


def remaining():
    result=read(DEST/'expanded-reconciliation.json')['rows']
    targets={r['item_id']:r for r in read(DEST/'expanded-targets.json')}
    quality=read(DEST/'label-summary.json')['isolated_cohorts']
    rows=[]
    for row in result:
        if row['state'] in ('style_evidence','neutral_basic','outside_supported'):continue
        target=targets[row['item_id']];h=target['target_hint'];cohort=h['category_l1']+'|'+str(h['category_l2'])
        reasons=list(row['reasons'])
        if row['state']=='unattempted' and cohort in quality:
            reasons.append('cohort_quarantined:'+quality[cohort])
        if row['item_id']=='2183513':reasons.append('no_exact_registered_original_image')
        if row['state']=='unattempted' and row['count_requests']:
            reasons.append('count_only_then_global_contract_stop_no_generation')
        rows.append({**row,'category_l1':h['category_l1'],'category_l2':h['category_l2'],
            'specific_reasons':list(dict.fromkeys(reasons)),
            'requires_another_generation':row['generation_attempts']>0,
            'same_failed_input_automatically_retried':False})
    assert len(rows)==961
    save(DEST/'remaining-reasons.json',{'rows':rows,'partition':dict(Counter(r['state'] for r in rows)),
        'original_reconciliation_sha256':sha(DEST/'expanded-reconciliation.json'),
        'source_observations_unchanged':True})


def execution_sources():
    """Keep exact old implementations only when the pinned hash proves identity."""
    records=[]
    for folder in ('observation','observation-grammar-r2','observation-scoped'):
        manifest=read(DEST/folder/'execution-manifest.json')
        for name,expected in manifest['source_sha256'].items():
            current=ROOT/name;data=current.read_bytes();method='current_source'
            if sha(current)!=expected:
                archived=DEST/'observation/source-before-schema-fix'/current.name
                if archived.exists() and sha(archived)==expected:
                    data=archived.read_bytes();method='previous_exact_archive'
                elif name=='tools/catalog_followup/expanded_run.py':
                    import hashlib
                    restored=data.replace(b"observation=contract.for_job(job) if hasattr(contract,'for_job') else contract,",b'observation=contract,')
                    if hashlib.sha256(restored).hexdigest()==expected:
                        data=restored;method='reconstructed_exact_pinned_hash'
            import hashlib
            matches=hashlib.sha256(data).hexdigest()==expected
            stored=None
            if matches:
                stored=DEST/'execution-source-archive'/folder/name;stored.parent.mkdir(parents=True,exist_ok=True)
                with stored.open('xb') as f:f.write(data)
            records.append({'run':folder,'original_path':name,'expected_sha256':expected,
                'exact_source_recovered':matches,'method':method if matches else 'not_recovered',
                'archive_path':str(stored.relative_to(ROOT)) if stored else None})
    save(DEST/'execution-source-integrity.json',{'sources':records,'all_exact':all(r['exact_source_recovered'] for r in records)})


def main():
    summary=prices();remaining();execution_sources()
    print(json.dumps({'price':summary,'unpublished_remaining':961},ensure_ascii=False))


if __name__=='__main__':main()
