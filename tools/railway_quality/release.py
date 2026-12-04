"""Future exact-bundle metadata promotion. No deploy, live mutation or local-service sync."""
import argparse
import copy
import subprocess
from common.style_artifact import digest, RELEASE_SCOPE
from .paths import *
from .review import IDS


def promote(base,delta,review,expected_cards,approval):
    if not approval.strip() or review.get('source')!='human_explicit_choices' or not review.get('reviewer'):
        raise ValueError('explicit_bundle_approval_and_human_record_required')
    decisions=review.get('decisions',[])
    if len(decisions)!=len({r['item_id'] for r in decisions}):raise ValueError('duplicate_review')
    by_id={r['item_id']:r for r in decisions}
    if set(by_id)-{r['item_id'] for r in expected_cards}:
        raise ValueError('unexpected_review_item')
    for card in expected_cards:
        row=by_id.get(card['item_id'],{})
        if row.get('decision') not in ('okay','modify','hold'):raise ValueError('representative_not_reviewed:'+card['item_id'])
        if any(row.get(k)!=card[k] for k in ('observation_sha256','original_image_sha256','policy_sha256','label_candidate_sha256')):
            raise ValueError('review_evidence_changed')
        if card['item_id'] in delta['items'] and row['decision']!='okay':raise ValueError('candidate_requires_correction:'+card['item_id'])
    if set(delta['items'])&set(base['items']):raise ValueError('base_items_cannot_be_replaced')
    if set(delta['items'])&set(delta.get('held',{})):raise ValueError('held_candidate_cannot_be_published')
    result=copy.deepcopy(base)
    result.update(label_version='ai-customer-partial-20261201-r2',scope=RELEASE_SCOPE,
        publication_policy={'approved':True,'approval_id':approval,'representative_review_sha256':digest(review),
            'automatic_scope':f"only {len(delta['items'])} validated delta item IDs; visual holds excluded; other new items not individually human reviewed"},
        source_records={**base['source_records'],**delta['source_records']},held={**base.get('held',{}),**delta.get('held',{})})
    for key,label in delta['items'].items():
        promoted=copy.deepcopy(label);promoted.update(publication='accepted_auto',human_status='unreviewed')
        if by_id.get(key,{}).get('decision')=='okay':
            promoted.update(publication='accepted_human',human_status='reviewed',human_review_id=digest(by_id[key]))
        result['items'][key]=promoted
    assert all(result['items'][k]==v for k,v in base['items'].items())
    assert not set(result['items'])&set(result['held'])
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--publish',action='store_true');p.add_argument('--approval-ref');p.add_argument('--review-json',type=Path)
    p.add_argument('--expected-source');p.add_argument('--expected-manifest');args=p.parse_args()
    if not args.publish:
        print({'published':False,'next':'exact candidate bundle approval + six explicit human decisions; no new local environment'});return
    m=read(OUT/'deployment-manifest.json')
    if (args.expected_source!=m['source_sha'] or args.expected_manifest!=sha(OUT/'deployment-manifest.json')
            or subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()!=m['source_sha']):
        raise ValueError('approval_source_or_manifest_changed')
    for entry in m['artifacts'].values():assert sha(ROOT/entry['path'])==entry['sha256']
    base=read(PUBLISHED);delta=read(OUT/'label-delta-candidate.json');review=read(args.review_json)
    assert sha(PUBLISHED)==delta['base_release_sha256']==m['base_release_sha256']
    cards=read(OUT/'representative-review.json')['cards'];assert [c['item_id'] for c in cards]==IDS
    released=promote(base,delta,review,cards,args.approval_ref or '')
    target=OUT/'release-data';target.mkdir(exist_ok=True)
    save(target/'style-label-release.json',released,exclusive=True)
    color=read(OUT/'search-color-candidate.json');color.update(approved=True,approval_id=args.approval_ref,status='published_search_family')
    save(target/'search-color-release.json',color,exclusive=True)
    receipt={'source_sha':m['source_sha'],'candidate_manifest_sha256':args.expected_manifest,'approval_ref':args.approval_ref,
        'human_record_sha256':sha(args.review_json),'actual_human_decisions':len(review['decisions']),
        'new_labels':len(delta['items']),'total_labels':len(released['items']),'base_preserved':len(base['items']),
        'new_human_label_reviews':sum(k in delta['items'] and r['decision']=='okay' for k,r in {r['item_id']:r for r in review['decisions']}.items()),
        'label_release_sha256':sha(target/'style-label-release.json'),'color_release_sha256':sha(target/'search-color-release.json'),
        'operating_deployment_performed':False,'local_services_changed':False}
    save(OUT/'publication-receipt.json',receipt,exclusive=True)
    save(OUT/'release-manifest.json',{**m,'status':'published_artifacts_not_deployed','publication_receipt':receipt},exclusive=True)
    print({'published_artifact_count':len(released['items']),'deployed':False})


if __name__=='__main__':main()
