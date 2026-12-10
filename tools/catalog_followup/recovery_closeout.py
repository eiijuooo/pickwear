"""Close the approved release from saved evidence; no network or provider calls."""
from collections import Counter
from pathlib import Path
import json

from .railway_release import ROOT, DEST, ROLES, read, save, sha, now
from .recovery_deploy import update_manifest

REPORT = ROOT / 'docs/RAILWAY_CATALOG_MAINTENANCE_RELEASE_20261209.md'
ITEM_FIELDS = ('item_id', 'name', 'slot', 'price', 'price_checked_at', 'product_url',
               'sleeve', 'thickness', 'season', 'locked', 'style_evidence')


def checks(value):
    values = value['checks']
    return list(values.values()) if isinstance(values, dict) else [x['passed'] for x in values]


def main():
    assert not REPORT.exists(), 'Preserve a previous closeout rather than overwrite it.'
    manifest = read(DEST / 'release-manifest.json')
    receipt = read(DEST / 'publication-receipt.json')
    summary = read(DEST / 'label-summary.json')
    final = read(DEST / 'deployment-final-readback.json')
    boundaries = read(DEST / 'live-boundaries.json')
    browser = read(DEST / 'browser/browser-results.json')
    before = read(DEST / 'cache-before-live.json')
    after = read(DEST / 'cache-final-readback.json')
    labels = read(DEST / 'release-data/style-label-release.json')
    eligibility = read(DEST / 'release-data/catalog/index' / manifest['catalog'] / 'eligibility.json')
    source = read(DEST / 'release-source.json')
    assert final['health']['status'] == 'ok'
    assert final['health']['catalog_version'] == manifest['catalog']
    assert all(final['services'][r] == manifest['images'][r] for r in ROLES)
    assert all(checks(boundaries)) and boundaries['passed']
    for role in ('search-engine', 'api-gateway'):
        assert before['roles'][role]['used'] == after['roles'][role]['used']
        assert not after['roles'][role]['source_mismatches']
        assert after['roles'][role]['real_redis_ping']
    for name, expected in receipt['artifacts'].items():
        assert sha(DEST / 'release-data' / name) == expected, name
    runtime_files = {n: h for n, h in source['files'].items()
                     if n.startswith(('common/', 'api_gateway/', 'rec_models/', 'search_engine/', 'persona/'))}
    assert all(sha(ROOT / n) == h for n, h in runtime_files.items())
    flows = {}
    for key in ('jiwon', 'taehyun'):
        x = read(DEST / f'live-http-{key}.json')
        assert x['passed'] and all(checks(x)) and x['provider_calls'] == 0
        assert sum(i['price'] for i in x['final']) == x['total']
        flows[key] = {
            'set_number': x['set_number'], 'saved_name': x['saved']['name'],
            'saved_id': x['saved']['id'], 'saved_at': x['saved']['saved_at'],
            'items': [{k: i.get(k) for k in ITEM_FIELDS} for i in x['final']],
            'initial_total': sum(i['price'] for i in x['initial']),
            'swaps': [{k: i.get(k) for k in ('item_id', 'price', 'delta_price', 'set_total_price')}
                      for i in x['swaps']],
            'total': x['total'], 'remaining': x['remaining'],
            'comparison_item_ids': [i['item_id'] for i in x['comparison']],
            'independent_http_session_restored': x['independent_http_session'],
            'independent_browser_restored': False, 'human_selection': False,
            'checks_passed': len(checks(x)),
        }
    pre = read(DEST / 'changed-path-asgi.json')
    candidate = read(DEST / 'candidate-checks.json')
    provenance = read(DEST / 'provenance-serialization-checks.json')
    assert all(checks(pre)) and all(checks(candidate)) and all(checks(provenance))
    remaining = read(DEST / 'remaining-reasons.json')['rows']
    assert len(remaining) == 867 == summary['targets'] - summary['additional_candidate_count']
    published_states = dict(Counter(v['state'] for v in labels['items'].values()))
    assert sum(published_states.values()) == 8747
    assert receipt['retained_operating_labels'] + receipt['newly_published_labels'] == 8747
    ledger = {
        'new_generation_attempts': summary['additional_generation_attempts'],
        'cumulative_generation_attempts': summary['cumulative_generation_attempts'],
        'cumulative_generation_limit': summary['cumulative_generation_cap'],
        'remaining_attempt_capacity': summary['cumulative_generation_cap'] - summary['cumulative_generation_attempts'],
        'known_token_cost_usd': summary['known_token_cost_usd'],
        'unknown_reserved_usd': summary['unknown_reserved_usd'],
        'remaining_cost_cap_usd': summary['remaining_cost_cap_usd'],
        'new_embeddings': 0, 'automatic_retries': 0,
        'production_search_before': before['roles']['api-gateway']['used'],
        'production_search_after': after['roles']['api-gateway']['used'],
        'live_verification_provider_calls': 0,
        'cost_is_token_calculation_not_invoice': True,
    }
    verification = {
        'at_kst': now(), 'actual_production_active': True,
        'actual_production_api_passed': True, 'complete_browser_acceptance': False,
        'actual_http_checks': {**{k: v['checks_passed'] for k, v in flows.items()},
                               'boundaries': len(checks(boundaries))},
        'separate_candidate_checks': {'asgi_memory_redis_temporary_sqlite': len(checks(pre)),
                                     'artifact_consistency': len(checks(candidate)),
                                     'source_and_tamper_provenance': len(checks(provenance))},
        'browser': browser, 'preservation': boundaries['runtime']['preservation'],
        'frontend_assets_unchanged': manifest['frontend_unchanged'],
        'source_runtime_attested_files_per_role': {
            r: read(DEST / f'ready-active-{r}.json')['file_count'] for r in ROLES},
        'live_source_matches_release_bundle': True,
        'limitations': browser['limitations'] + [
            'Comparison contains two actual search results; UI comparison interaction not rechecked.',
            'No whole-catalog style accuracy, human satisfaction or new-image generalization claim.',
            'Latest full price/sales refresh remains blocked and separate.',
        ],
    }
    save(DEST / 'verification-summary.json', verification)
    final_summary = {
        'at_kst': now(), 'state': 'active_live_api_verified_browser_partial',
        'customer_url': 'https://frontend-production-4a46f225.up.railway.app/',
        'catalog': manifest['catalog'], 'service_items': 9705, 'single_items': 9614,
        'search_wishlist_only_packs': 91, 'original_items': 10410,
        'excluded': 315, 'eligibility_review_hold': 390, 'vectors': 9691,
        'free_revalidation_admitted': 34, 'new_observation_admitted': 60,
        'this_segment_admitted_states': summary['candidate_states'],
        'new_generation_admitted_states': summary['new_candidate_states'],
        'remaining_label_items': len(remaining), 'remaining_states': dict(Counter(x['state'] for x in remaining)),
        'prior_operating_labels': 8306, 'removed_ineligible_labels': 57,
        'retained_labels': 8249, 'newly_published_labels': 498,
        'new_label_sources': {'prior_reobservation': 203, 'expanded': 201, 'recovery': 94},
        'operating_labels': 8747, 'published_states': published_states,
        'label_release_sha256': receipt['label_release_sha256'],
        'source_git_head': manifest['source_git_head'],
        'source_commit_matches_bundle': False, 'source_bundle_sha256': manifest['source_bundle_sha256'],
        'backend_images': manifest['images'], 'frontend_changed': False,
        'policy': manifest['policy'], 'bonus': .02, 'outfit_policy': 'complete-first-v1',
        'ledger': ledger, 'demos': flows, 'new_human_review_count': 0,
        'full_price_refresh': {'completed': False, 'target': 9705, 'newly_checked_in_this_segment': 0,
                               'shared_operating_prices_preserved': 9614, 'restored_original_pack_prices': 91,
                               'seven_price_updates_kept_separate': True, 'soldout_5110280_blocked': True},
        'local_services_changed': False, 'raw_observations_changed': False,
        'complete_browser_acceptance': False,
    }
    save(DEST / 'final-summary.json', final_summary)
    manifest.update(state=final_summary['state'], production_activated=True,
                    final_observed_at_kst=final['at_kst'], complete_browser_acceptance=False,
                    final_summary_sha256=sha(DEST / 'final-summary.json'),
                    verification_summary_sha256=sha(DEST / 'verification-summary.json'),
                    source_commit_matches_bundle=False,
                    publication_receipt_is_immutable_pre_activation_record=True)
    update_manifest(manifest)
    report(manifest, receipt, summary, flows, verification, final_summary)
    evidence = ['release-manifest.json', 'publication-receipt.json', 'final-summary.json',
                'verification-summary.json', 'remaining-reasons.json', 'label-summary.json',
                'deployment-final-readback.json', 'cache-final-readback.json', 'live-boundaries.json',
                'live-http-jiwon.json', 'live-http-taehyun.json', 'price-inheritance.json',
                'price-source-database-reconciliation.json', 'browser/browser-results.json',
                'browser/jiwon-saved.jpg', 'browser/taehyun-saved.jpg']
    save(DEST / 'closeout-evidence-index.json', {
        'files': {n: sha(DEST / n) for n in evidence},
        'report': str(REPORT.relative_to(ROOT)), 'report_sha256': sha(REPORT)})
    print(json.dumps({'state': manifest['state'], 'labels': 8747, 'remaining': 867,
                      'report': str(REPORT), 'new_network_or_ai_calls': 0}, ensure_ascii=False))


def report(m, r, s, flows, verification, final_summary):
    out = [
        '# Railway 카탈로그·라벨 실제 반영 결과 — 2026-12-09\n',
        f"기록 시각: {now()}. 고객 주소: https://frontend-production-4a46f225.up.railway.app/\n",
        '승인된 라벨·상품 적격성 배포를 rec → search → gateway 순서로 반영했다. '
        '세 역할의 실제 이미지·파일 해시·카탈로그·발행물을 대조했고 공개 health도 정상이다. '
        '프런트 소스·번들·배포, 로컬 실행 서비스, 가격·인증·사용자 자료·볼륨·AI 한도는 변경하지 않았다. '
        '**전수 가격 갱신과 독립 브라우저 복원은 미완료**이며 배포 성공과 구분한다.\n',
        '## 1. 관찰 보완과 발행 수\n',
        '| 항목 | 실제 수 |\n|---|---:|',
        '| 원본 | 10,410 |\n| 서비스 대상 | 9,705 |\n| 단품 / 검색·상품 저장 전용 다팩 | 9,614 / 91 |',
        '| 적격성 제외 / 검토 보류 | 315 / 390 |\n| 재사용 벡터 / 벡터 없는 상품 | 9,691 / 14 |',
        '| 기존 운영 라벨 | 8,306 |\n| 새 제외 기준으로 빠진 기존 라벨 | 57 |',
        '| 기존 유지 + 신규 발행 | 8,249 + 498 = **8,747** |',
        '| 신규 498의 출처 | 이전 후보 203 + 확대 후보 201 + 이번 94 |',
        '| 최종 발행: 직접 근거 / 중립 / 지원 밖 | 5,489 / 2,542 / 716 |',
        '| 남은 라벨 미발행 단품 | **867** |\n',
        '남은 961개 중 기존 원응답 재검증으로 34개를 확보했다. 추가 생성 757회에서 '
        '직접 근거 56·중립 2·지원 밖 2개가 통과했다. 합계 94개이며 새로운 사람 검수는 0건이다. '
        '발행 수는 모든 상품에 선택 스타일이 붙었다는 뜻이 아니다.\n',
        '대상 의류와 모델의 전신 범위를 분리하고, 가려진 부분의 부재를 전체 무지로 확대하지 않게 했다. '
        '품목별 간결한 질문, 특징별 근거 연결, 작은 로고/큰 그래픽·일반 플라이/숨김 여밈·'
        '니트/스웨트·조절끈/장식 리본 경계를 검사했다. 원응답은 수정하지 않았다. '
        'JSON 저장 시 키 순서가 바뀌면 출처 재검증이 실패하던 문제는 고정된 입력 필드 순서로 수정했다.\n',
        '구조 검사 후 대상 전체/바지 경계 76개를 에이전트가 이미지 대조했고 34개를 추가 보류했다'
        '(무료 재검증 27·신규 관찰 7). 이는 사람 검수가 아니다. '
        '여밈 오류 43개의 기존 격리와 과거 원응답·실패·원장을 유지했다.\n',
        '남은 867개는 내용 보류 723·이번 호출/계약 실패 1·미시도 143이다. '
        '미시도는 공통 오류 상품군 격리 142개와 원본 없는 2183513이다. '
        '부분 사진의 근거 부족 641건 등 사유는 서로 겹친다. 한 상품의 여러 사유를 더해 상품 수로 쓰지 않았다. '
        '남은 상품별 ID·원응답·입력·사유는 `remaining-reasons.json`에 있다. '
        '한도 잔여를 쓰기 위해 같은 입력을 재호출하거나 보류를 강제 발행하지 않았다.\n',
        '## 2. 실제 버전과 해시\n',
        f"- Git 기준 HEAD: `{m['source_git_head']}`. 미커밋 변경을 포함하므로 운영 소스 커밋으로 대체하지 않는다.\n"
        f"- 실제 소스 묶음 SHA256: `{m['source_bundle_sha256']}`\n"
        f"- 카탈로그: `{m['catalog']}` / manifest SHA256: `{r['catalog_manifest_sha256']}`\n"
        f"- 라벨 발행 SHA256: `{r['label_release_sha256']}`\n"
        '- 정책 `style-v2-20261130-r2`, 고객 6스타일, OR 최대 2개, 보너스 0.02, '
        '`complete-first-v1` 유지. 미니멀 신규 선택과 코디 V2 비활성.\n',
        '| 역할 | 실제 활성 배포 | 이미지 digest |\n|---|---|---|',
    ]
    for role, row in m['images'].items():
        out.append(f"| {role} | `{row['deployment']}` | `{row['image']}` |")
    out += [
        '\nrec/gateway는 라벨 8,747개를 적재한다. search는 조건·벡터 후보 검색 역할이며 '
        '라벨 적재 0은 역할 차이다. 역할별 실행 파일 157개의 해시를 확인했다. '
        '`release-source.json`의 소스·전송물 해시와 실제 이미지 digest는 서로 다른 식별자다.\n',
        '프런트는 기존 `bf611e3`, `index-BF5WYhF4.js` / `index-m5Ts5Ys0.css` 그대로다. '
        '실제 외부 제공 바이트 해시는 release-manifest에 보존했다. '
        'publication-receipt의 production_activated:false는 발행 직후 기록이므로 수정하지 않았다. '
        '최종 활성 상태는 별도 release-manifest의 production_activated:true로 기록했다.\n',
        '## 3. 실제 운영 검수와 시연 값\n',
        '실제 HTTPS·nginx·세 백엔드·운영 Redis·회원 SQLite에서 지원 53개, 태현 51개, '
        '권한/자격/캐시 경계 65개 검사를 통과했다. 별도 ASGI 187개(메모리 Redis·시험 SQLite), '
        '정합성 10개, 출처/변조 검사 24개는 운영 검사와 분리했다.\n',
        '사진+문장은 두 입력 벡터와 A4의 기존 성공 캐시를 사용했다. 검정 바지·6만 원 상한, '
        '고정·유지 슬롯·교체 차액·합계·저장을 실제 응답으로 확인했다. 별도 색 제외/네이비/충돌 검사는 '
        '실제 search HTTP의 AI 차단 규칙/키워드 대체 경로이며 신규 A4 성공으로 세지 않았다.\n',
        '| 시연·저장본 | 실제 상품·운영 가격 | 합계 | 잔액 |\n|---|---|---:|---:|',
    ]
    for key, name in [('jiwon', '지원 · 조합1 · 코디1'), ('taehyun', '태현 · 조합2 · 코디2')]:
        f = flows[key]
        items = '<br>'.join(f"{i['slot']} {i['item_id']} · {i['name']} · {i['price']:,}원" for i in f['items'])
        out.append(f"| {name} | {items} | {f['total']:,}원 | {f['remaining']:,}원 |")
    out += [
        '\n지원: 초기 168,690원 → 6595029 적용 155,680원(-13,010원) → '
        '5151560 적용 167,180원(+11,500원). 바지5678982·아우터1797622 유지. '
        '태현: 초기86,620원 → 1015441 적용80,220원(-6,400원) → 3272946 적용86,620원(+6,400원). '
        '두 번째 교체가 처음 상의로 돌아오므로 다양성 개선으로 설명하지 않는다. '
        '이번 선택은 검수 에이전트의 실제 적용이며 새로운 사용자 착용 판단이 아니다.\n',
        '두 코디는 별도의 HTTP 로그인 세션에서도 같은 스냅샷으로 조회됐다. '
        '고객 브라우저에서는 계정 전환·각 저장 목록/상세, 지원의 저장본 재편집과 '
        '5151560→6595029→5151560 연속 교체를 직접 확인했다. 상품 이미지도 정상 표시됐다. '
        '**독립 브라우저 복원은 도구 연결 실패로 미확인**이다. 같은 브라우저의 계정 전환이나 '
        '별도 HTTP 세션을 독립 브라우저 완료로 바꾸어 기록하지 않았다. '
        '사진 파일 선택 도구도 중단되어 브라우저 사진 제출은 미완료다. '
        '두 상품 비교는 실제 검색 상품의 비교자료를 확인했으며 비교 버튼 조작은 재검수하지 못했다.\n',
        '계정 간 조회·삭제 404, 미로그인 401, Origin/CSRF 403, 옛 카탈로그/라벨 문맥409를 확인했다. '
        '실제 Redis의 별도 60초 시험 키로 옛 제외 상품 캐시 우회를 확인했다. 기존 고객 캐시는 지우지 않았다. '
        '제외된 저장본 재편집은 합성 옛 스냅샷으로 실행 중 검증기를 확인했고, 실제 저장 자료 보존은 따로 대조했다.\n',
        '1685307은 검색·상품 저장에서 **3팩 전체19,900원**, 낱벌 고정·코디·교체에서 차단된다. '
        '6017260·5381185·4851403과 품절5110280의 새 구매 유입도 차단했다. '
        '일반 패션 반례4311929·2359698·5774848·3579885는 유지됐다.\n',
        'SQLite 무결성 정상. 기존 계정6개·저장 코디15개·상품 저장9개가 모두 변경/누락0으로 보존됐다. '
        '검수 후 코디17개·상품 저장11개이며 기존 자료를 덮어쓰지 않았다. '
        '이번 작업에서 같은 볼륨의 별도 강제 재기동 시험은 추가하지 않았다.\n',
        '![지원 코디1 저장 상세](../output/catalog-maintenance-20261209-r5/browser/jiwon-saved.jpg)\n',
        '![태현 코디2 저장 상세](../output/catalog-maintenance-20261209-r5/browser/taehyun-saved.jpg)\n',
        '## 4. 호출·비용·발표 캐시\n',
        f"추가 생성 **757회**, 누적 **2,006/2,210회**. 임베딩0·자동/SDK재시도0. "
        f"토큰 계산액 **${s['known_token_cost_usd']:.8f}**, 미확정 비용 예약 **${s['unknown_reserved_usd']:.6f}**, "
        f"총$6 상한 잔여 **${s['remaining_cost_cap_usd']:.8f}**. 실제 청구서 금액으로 표현하지 않는다.\n",
        '수치상 남은204회는 이미 시도한 상품의 재시도나 격리 상품의 강제 처리를 허용하지 않는다. '
        '이번 구간 공급자 처리시간 합계809.21초·실효56.13시도/분,429는0회다. '
        '검토·중단·원격 배포·브라우저 오류 시간을 포함한 전체 작업시간과 다르다.\n',
        '운영 시연/검수 공급자 호출은0회이며 공통 원장 임베딩26/103·생성28/34가 전후 동일하다. '
        '라벨 관찰 원장과 운영 검색 원장을 섞지 않았다. 운영 일일상한300도 유지했다. '
        '지원·태현 사진/문장 캐시는 **12/10 16:52 KST경**, A4는 **16:55경** 만료한다. '
        '12/11 14시 발표 전 정상 검색 갱신을 별도로 해야 하며 이번에 TTL연장/과거캐시 재주입/미리갱신을 하지 않았다. '
        '현재 남은 운영 요청 여유는 임베딩77·생성6이지만 당시 일일/공급자 쿼터가 허용해야 한다.\n',
        '## 5. 전수 가격 갱신 — 별도 미완료\n',
        '공통 상품9,614개의 운영 판매가·정가·할인·확인일을 그대로 승계했다. '
        '복구 다팩91개는 원래 기록 가격과 단위를 사용했다. 이전7개 가격/확인일 보완 후보는 분리했다. '
        '품절5110280의 새 구매 차단만 포함했다. 이번 운영 가격은 최신 판매처 조회값이라는 뜻이 아니다.\n',
        '과거 `sale_price_and_collect_1000_v5.zip`의 `refresh_prices.py --refresh-all`과 '
        '10/27 CSV500개updated·430개가격변경을 확인했다. 외장 원천 DB를 읽기 전용으로 비교한 결과 '
        '이전500행·후기10,412행 중 공통ID495개, 그중 가격차426개, 후기추가ID9,917개다. '
        '이후 수집으로 늘어난 행을 추가 가격갱신 배치로 세지 않았다. 확인한 폴더/ZIP에서 '
        '다른 성공 가격갱신 배치·로그는 찾지 못했다. 전체10,410개/현재9,705개의 최신가 증거가 아니다.\n',
        '남은 전수 가격/판매상태 갱신의 대상은9,705개이고 이번 구간 신규조회0개다. '
        '진행하려면 판매처가 허용한 현재 가격·판매상태 피드/API 또는 확인된 파일이 필요하다. '
        '필수 연결값은 상품ID·색/옵션·판매단위·현재판매가·품절/종료상태·확인시각·출처링크다. '
        '직접 자동조회 경로를 쓰려면 그 접근이 허용됨을 확인할 수 있는 판매처 권한/문서가 필요하다. '
        '이 자료를 받으면 전 대상의 변경/동일/품절/종료/실패/미시도를 구분하고 실패 상품은 기존값을 유지한다.\n',
        '이전 자동 승인 검토는 **musinsa.com 상품1015441 페이지의 자동 가격·판매상태 조회**를 '
        '무단 자동 수집 제한 및 외부 제한 준수 조건을 이유로 거부했다. 비밀정보 전송은 없는 '
        '단일 공개상품 조회 범위였다. 이 작업에서 다른 도구·계정으로 재시도하지 않았다. '
        '이 거부는 승인된 Railway 라벨 배포와 별개다.\n',
        '## 6. 실제 실패·제한과 복귀\n',
        '처음 rec 업로드는 Railway 코드 스냅샷 생성 단계에서 실패했다. 자동 승인 거부가 아니었고 '
        '운영 활성화 전이었다. 동일한 승인 데이터/소스를 손실 없는 tar.xz로 묶어 '
        '해제 후 파일 해시를 대조한 뒤 한 번 재전송했다. 기존 실패 기록과 첫 전송물도 보존했다.\n',
        '순차 카탈로그 전환 중 브라우저 도구 장시간 중단으로 역할 간 버전 불일치 구간이 길어졌다. '
        '08:19KST health에서 rec 의존성degraded를 실제 관찰했고, search/gateway 전환 완료 후 '
        '08:20:55KST부터 health정상을 확인했다. 중단 없는 무정지 전환이었다고 기록하지 않는다. '
        '이후 전환 작업에는 브라우저 검수를 끼우지 않고 세 역할을 먼저 일치시킨다.\n',
        '구형 탭의 설정 저장은 범용 “다른 탭에서 설정…” 안내가 나타났고 같은 값 재시도는 복구하지 못했다. '
        '페이지 새로고침 후 저장·상품 화면 이동이 성공했다. 이번 범위는 frontend변경을 금지하므로 '
        '문구·자동복구를 수정하지 않았다. 실물 착용감·보온성·전체 스타일 정확도는 별도 미측정이다.\n',
        '배포 직전 성공 이미지는 아래와 같다. 문제가 확인되면 **gateway → search → rec** 순서로 '
        '`recovery_deploy rollback --role ...`를 실행하고 각 역할의 성공 상태와 아래 digest, '
        '원래 카탈로그v20261203-1935·라벨8,306개·외부health를 확인한다. '
        'frontend는 변경하지 않았으므로 복귀 대상이 아니다.\n',
        '| 역할 | 복귀 이미지 digest |\n|---|---|',
    ]
    for role in reversed(ROLES):
        out.append(f"| {role} | `{m['rollback_services'][role]['image']}` |")
    out += [
        '\n원래 설정은 `data/runtime/catalog-maintenance-20261209-r5/<role>.env`(0600)에 보존했다. '
        '회원 백업은 같은 운영 볼륨의 `/state/customer-backups/pre-maintenance-r5-20261209.sqlite3`이며 '
        'SQLite Connection.backup()을 사용했다. 복귀 시 현재회원DB·WAL·SHM·새 저장자료·캐시·원장은 '
        '삭제하거나 백업으로 덮어쓰지 않는다. 외장디스크와 로컬 카탈로그 포인터도 변경하지 않았다.\n',
        '정확한 artifact·실행 이미지·검수·수치 근거는 '
        '`output/catalog-maintenance-20261209-r5/release-manifest.json`, `final-summary.json`, '
        '`verification-summary.json`, `closeout-evidence-index.json`에 모았다. '
        '과거 후보/발행시점 기록을 현재 활성 상태로 소급 수정하지 않았다.\n',
    ]
    REPORT.write_text('\n'.join(out), encoding='utf-8')


if __name__ == '__main__':
    main()
