# V1 신상품·최신성 제거 — 2026-11-19

## 최종 판정

| 대상 | 판정 | 근거·한계 |
|---|---|---|
| 코드·새 파생 데이터 신상품 제거 | 통과 | 날짜/age/flag 불변성, 구형 입력 무시, 4가중치, 새 점수·centroid |
| 현재 고객3000·관리8501 반영 | 통과 | 실제 제공 번들 해시 일치, 실제 Edge headless 표시, 9서비스 healthy |
| 새 발행 일관성 | 통과 | `v20261119-2200`, 정상 S8 검증/publish, gateway/search/rec 같은 버전 |
| 사용자 저장·기존 기능 | 관련 범위 통과 | 격리 실제 gateway/Redis + 실제 전체 고객 앱. 운영 사용자 쓰기 시험 아님 |
| AI 호출 | 추가 0 | 같은 local-use 원장 및 UTC 일일 카운터 전후 차분0, 설정 동일 |
| 전체 수용·정식 성능·실물 모바일 | 이번 작업으로 완료 선언하지 않음 | 아래 범위 및 과거 미확인 유지 |

기준 코드 `6f8b34299ced3af9fb837d626fc01eb26f4e3f6f`에서 새 `codex/v1-remove-newness` 브랜치.
기존 `codex/v1-frontend-followup`, 체크포인트 `07b449d15fb81146e4021928cd07677a84f98e57`, 보존 태그를 변경하지 않았다.
V2 3단계/CAS/context/명칭 개편이 아니다. 현재 V1의 디자인·자동저장·두 벌 조합 정책 유지.

## 실제 사용처와 변경

| 경로 | 변경 전 → 현재 |
|---|---|
| SPEC 4·5·6·7·8·10·11·12장 | 상단 정책 개정과 관련 본문 정정. 수집 날짜를 출시일 근거로 사용하지 않음 |
| s4_normalize / 파생 items | 추정 item_age_days/is_new_item 제거. registered_at 원문·출처는 보존 |
| registry / persona_scores | new_item 규칙만 제거. 나머지 rule_increment/smoothing 유지하고 합계 정규화 재계산 |
| PROFILE/R1 | personalization/price/diversity/exploration 4종, 기존 각 기본값·범위0..5 그대로 |
| R2 | fresh_boost 가산 제거. 다른 후보 신호/후보 수/시드/클릭 제외 유지 |
| R3 | 기존 식·price/preference/avoid 계산 유지. 신상품 기여 없음 |
| R4/R5 | 최신성 항만 제거. 다양성/UCB/삽입/노출 정책 그대로 |
| search/retrieval | recent_key 호환 함수는 상수0, 동일 점수는 문자열 item_id. 날짜가 검색/후보/보충/대체 순서를 바꾸지 않음 |
| onboarding | 핏·색·가격 3문항 + 선택 자유 입력/직접 비율. 최신성 문항과 해당 키워드 가산 제거 |
| legacy API | 유효 freshness_weight/newness_pref 수용하되 계산 무시, ignored_fields/trace 표시. 기존 저장 취향 재분석 안 함 |
| A4/A5 | 프롬프트에 신상품 추정 금지. A5 검증도 근거 없는 신상품 표현 거부. 상품명 원문은 제외해 그대로 보존 |
| frontend | 신상품 문항·weight·분해 라벨 제거. 기존 상태/저장순서/대상·핏/직접 비율/코디는 유지 |
| dashboard | 기존6탭 유지, 추천 입력4종·API문항3종. 재디자인 없음 |
| 평가/A-B/CT/시뮬레이터 | A/B 가중치4종. CT 내장 코드 갱신, CT_RUN_EVAL=0. 시뮬레이터는 동적 API, 변경/실행 없음 |

페르소나 ID·이름·개수6·색·기본 비율 보존. 신상품을 약속하던 설명만 정정.
상의 없는 하의+고정 아우터 두 벌 조합도 기존대로 유지했다.

## 데이터 생성·발행

- 정책 `v1-no-newness-20261119`, 새 발행 `v20261119-2200`.
- 이전 발행 `v20261116-0441`과 모든 과거 보고서·실패 증거 보존.
- 전체10410 / 서비스10246 / 서비스 벡터10229 / 서비스 무벡터17, ID·큐레이션·상품 속성은 제거한2개 파생 필드 외 동일.
- 이전 상품 점수와 rule_hits를 현재 변경 전 registry로 재현한 다음 새 규칙으로 재계산.
- 변경 전 registry SHA와 원래 manifest registry SHA는 원래부터 다르다. 정확한 과거 registry 바이트는 이번에 확보하지 않았다.
  그 차이를 일치라고 주장하지 않는다. 현 V1 registry가 기존 점수·규칙 집계를 재현한다는 계산 근거를 사용했다.
- 6개 점수 열 각각1713개 변경, 6개 centroid 모두 변경. 신상품항 제거 후 합 정규화 영향이다.
- 각 persona 상위200 벡터 보유 상품 대표 목록·평균 centroid 생성. 새 임베딩/학습 없음.
- assets.snapshot, collection_source, FAISS, embeddings, item_ids, neighbors는 SHA 동일 바이트 복사.
- items/score/대표목록/centroid/registry snapshot/manifest만 새 파생본에 작성.
- S8 상품·이미지 키 목록·색인·이웃·유한값·정규화·ID 정합성 및 새 artifact SHA 검사 통과.
- 실제 ObjectStore에 새 runs manifest 업로드, processed 두 alias 및 current를 **기존 정상 publish**로 갱신했다.
  published 플래그만 변경하거나 기존 버전을 덮어쓰지 않았다. 전체 S1~S8 재실행/전체 객체 바이트 복원 안 함.
- 새 runtime은 manifest 정책/registry SHA와 centroid 재계산 일치를 확인한다. 검증 우회 없음.

## 캐시·기존 저장값

추천/검색/코디는 새 catalog_version으로 분리. 온보딩은 policy+catalog+registry+prompt/schema/model/AI모드로 분리.
A5는 새 프롬프트 해시로 기존 성공 캐시와 분리하고, 과거 catalog의 추천 근거는 resolve에서 사용하지 않는다.
A3 임베딩 캐시·원장 유지. Redis 전체 삭제/캐시 일괄 제거 없음.
추가 회귀에서 같은 사용자/피처의 이전 버전 캐시 적중 → 새 버전 미스 → 신상품 legacy 5/0 무관 동일 결과·캐시 적중을 확인했다.
기존 비율/대상/핏/클릭/밴딧을 마이그레이션하거나 자동 재분석하지 않았다.

## 검증 결과 (합산하지 않음)

- 관련 Python93개 통과/skip0 (`python_docker.txt`). 제거 전 기대값을 갖던 초기 실패는 `tests_before_updates.txt`로 보존.
- 최신 호환 관련27개 통과/skip0 (`final_compat_tests.txt`), 위93개와 중복.
- 캐시 경계 보완 후 관련7개 통과/skip0 (`cache_regression.txt`), 최종 A5 원문 보존/허위 신상품 거부 추가 후8개 통과/skip0 (`final_policy_tests.txt`). 중복 합산하지 않음.
- 프런트60개 통과, 타입 검사·production build 통과. 최초 sandbox EPERM은 검사 실행 환경 실패로 별도 보존.
- 실제 격리 HTTP16요청 모두 통과: legacy ignored, 비율, 추천 미스/히트, 키워드 개인화, 일반/고정 코디, 예산 부족/복구, swap/more 제외, preview.
- 실제 Edge headless + 격리 gateway/Redis: 빠른2번비율 변경·400ms debounce·마지막 값/여성·오버핏 유지·reload·focus·늦은 응답 덮어쓰기 방지 통과.
  1500ms 늦은 응답은 테스트에서 주입, 백엔드 저장은 대역 아닌 실제 격리 Redis.
- 실제 제공3000 HTML/JS/CSS를 사용한 UI에서 신상품 문항 없음·가중치4개 확인. API는 격리로 라우팅, 이미지는 운영의 읽기 전용 GET.
- 실제8501에서 추천·페르소나 탭 표시·4가중치·3문항, 총6탭 확인. 실행 버튼은 누르지 않았다.
- 웹폰트 외부 요청은 이번 UI 검사에서 차단. 과거 실폰트 검증을 재실행한 것이 아니며 실물 모바일도 미실행.
- 새 운영 무기록 preview HTTP200 최초1510.05ms/동일 snapshot 재사용29.01ms.
- 격리 추천 최초531.21ms/캐시21.12·21.20ms; preview 최초508.34ms/재사용415.18·454.48ms.
  후자는 요청마다 HTTP클라이언트 생성 포함, 운영 표본과 직접 개선율 계산 안 함. 전체 원시 trace 보존.
- snapshot_catalog bulk read 개선 파일 변경 없음. Lua 클라이언트1명령/서버10247읽기 의미 유지.
- 정식 p95를 산출할 표본 아님. 과거1091ms·고객 약2초 timeout 원인 미확인 유지.

## 반영·보존

빌드/교체: rec-models, search-engine, api-gateway, dashboard, frontend, ct-pipeline만.
Redis·MinIO·simulator 컨테이너 재시작/볼륨 변경 없음. 총9역할 healthy.
현재 gateway/search/rec 모두 v20261119-2200, 운영 AI ON 유지.
생성 gemini-3.1-flash-lite/MINIMAL, 임베딩 gemini-embedding-2/768, 시간 제한·100/200세션·UTC300일일 한도 그대로.
세션 생성9→9, embedding키 absent→absent(성공한 Redis 조회), UTC일일7→7. 신규 공급자 차분0.
.env는 작업 시작 private 복사본과 바이트 동일(키·토큰 출력 없음).
원천 DB/data/raw를 이번 빌드·검사에서 열거나 수정하지 않았다. 원천20개 전체 해시 검사를 다시 수행했다고 주장하지 않는다.
이전 manifest SHA 및 재사용6개 artifact 양쪽 SHA 확인. 상품 이미지 객체 쓰기 없음, 새 runs manifest만 추가.
현재/processed 변경은 이번 승인된 발행 변경이며 '모든32파일 불변'이라고 표현하지 않는다.
운영 사용자 데이터 전후 전체 값을 따로 덤프 비교하지 않았으므로 bytewise 동일성 주장 안 함.
쓰기 기능 시험은 별도 Redis; 운영 확인은 health/관리 읽기/무기록preview/이미지GET만 사용했다.

## 실행 명령

```powershell
.\.venv\Scripts\python.exe -X utf8 -m data_pipeline.derive_no_newness --version v20261119-2200 --baseline-registry data/recovery/v1-before-remove-newness-20261119/persona/persona_registry.json
# 격리 검증 후 정상 발행(이미 완료; 동일 버전으로 다시 실행하지 않음)
.\.venv\Scripts\python.exe -X utf8 -m data_pipeline.derive_no_newness --version v20261119-2200 --publish-existing
docker compose build rec-models search-engine api-gateway dashboard frontend ct-pipeline
docker compose up -d --no-deps rec-models search-engine api-gateway dashboard frontend ct-pipeline
npm --prefix frontend test
npm --prefix frontend run build
$env:V1_TEST_REAL_IMAGES='1'; node tools/v1_storage_browser.cjs
```
실제 순서는 후보 → 격리검증 → 이미지빌드 → 발행 → 교체였다.
Python은 기존 이미지+현재 소스 및 격리 published mount로 실행(93), 새 이미지로 캐시 경계7개 재확인.
호스트93개 실행은 출력 없는 지연으로 해당 검사 프로세스만 종료했다. 그 실행을 통과로 세지 않는다.

## 코드와 데이터 함께 복귀 (준비·dry-run만, 실제 복귀 미실행)

private 자료 `data/recovery/v1-before-remove-newness-20261119/`: 변경 전 .env/registry/SPEC/Compose/current, 이미지ID, AI before.
기존 실행 이미지에는 `pickwear-<role>:v1-before-no-newness-20261119` 태그 부여, 실제 이미지 보존.
`rollback_hashes.json`, `compose.rollback.json`, `restore_data.py`를 추가 준비했다. dry-run 해시·old published/current gate 통과.
새 버전은 삭제하지 않는다. 사용자가 복귀를 결정한 때만 아래 순서로 수행한다.

1. 새 작업 커밋/사용자 변경 보관 확인. `git status --short`가 비어 있지 않으면 자동 복귀 중단.
2. `docker compose stop frontend dashboard ct-pipeline api-gateway search-engine rec-models` (데이터 서비스는 그대로).
3. `git switch codex/v1-frontend-followup` 및 HEAD가 `6f8b34299ced3af9fb837d626fc01eb26f4e3f6f`인지 확인. reset/tag 이동 금지.
4. `python data/recovery/v1-before-remove-newness-20261119/restore_data.py --apply`를 프로젝트 venv로 실행.
   예상current/oldmanifest·alias hash/registry 일치/앱6개정지 검사 뒤 lock+atomic_write로 old processed alias·current 복원.
   중간 실패 시 앱을 시작하지 말고 자료/오류를 점검. 기존manifest·Redis·MinIO는 수정하지 않는다.
5. `docker compose -f docker-compose.yml -f data/recovery/v1-before-remove-newness-20261119/compose.rollback.json up -d --no-build --pull never --no-deps rec-models search-engine api-gateway dashboard frontend ct-pipeline`
6. health의 old catalog_version·이미지ID·frontend자산 확인. .env와 사용자/밴딧/AI원장은 최신값 그대로. Redis 복원/flush 금지.

코드만 바꾸고 새 data를 남기는 복귀는 금지. 이 절차의 실제 역전환은 이번 검증 중 실행하지 않았다.

## 원시 증거·남은 범위

- `evaluation/reports/v1_no_newness_20261119/`: build.json, publication.json, isolated_http.json, http_summary.json,
  python_docker.txt, final_compat_tests.txt, cache_regression.txt, frontend_tests_final2.txt, frontend_build.txt,
  build_images.txt, deploy.txt, final_runtime.json, runtime_preview.json, ui.json, ai_diff.json/ai_final.json,
  customer_four_weights.png, dashboard_four_weights.png, runtime_code_match.json.
- 실제 저장 E2E: `evaluation/reports/v1_storage_browser_2026-11-19T13-04-51-426Z/verification.json`, restored.png.
  그 이전 13-02 회차의 image-error/route close 실패도 보존(시험용 이미지 공급 문제, 실제 객체 읽기로 보완).
- 정책 변경 후 새로운 A4/A5 실출력 검수 없음(호출0 제한). 프롬프트/검증/캐시 정합성 범위만 확인.
- 기존 실생성 성공과 cold A3+A4 공유3초 실패 한계, 검색 정식 평가/과거벡터 의미적 호환성 미확인 유지.
- 기존 디자인 차이·관리 나머지 수동조작·실물 모바일을 이 검사로 모두 완료 처리하지 않는다.
- 기존 외부 배포 묶음은 이번 frontend/registry/추천엔진/파생발행을 포함하지 않는다. 외부배포 전에 새 묶음·데이터/버전 갱신 필요.
- AWS/유료자원/외부배포/전체객체복원 없음. 역사적 전체 소스·SPEC 원본 바이트 동일성 한계 유지.

## 실제 실행 이미지 (교체 후)

| 역할 | 이미지 ID |
|---|---|
| frontend | `sha256:5e58233bc38a63235ea335774895f443039c6636bb6d702e1a08567273d13c4c` |
| api-gateway | `sha256:80a64ec3874edaf896a613e5d61e8b32a2338d0cf5711d5895af4dbeb546472b` |
| search-engine | `sha256:113a0f73aa4bf57c37db7048870da6317b5f03e990688fc28525f7fcdaf426a1` |
| rec-models | `sha256:664c3d23fe948fdfff2fbce44bbef5229b54112ad8b67c00cf1af5b63398c13e` |
| dashboard | `sha256:a2078093796b4eca40dc106ee4078254a53372ece0d3828f7f0504e80b8117b3` |
| ct-pipeline | `sha256:89d571562e102fa97d0eab00abf7f650fdfabad2d0527c2923894b83b9b0cbdf` |
| simulator | `sha256:75719cce968d3af9cfa7bb5b30e63de5ebf242dbb1227c534394c87228a08c77` |
| redis | `sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe` |
| minio | `sha256:b706300e9994b92f0f28e25211150ee4f1f1e81ca68bcaca3d4ffa77775e2924` |

## 파생 근거 해시

```json
{
  "base_manifest_sha256": "69fe995ed32bd2f7b696673393324d7d33b127d0da5a9fc25d1c2afd8575c20c",
  "baseline_registry_sha256": "88d7ae9fa638061f48dba37185465ff879aeedbba4eab7d5e0da8113735eb6d1",
  "baseline_manifest_registry_sha256": "bb2381ae4aa1c9450e36653881d7e6629b67c7edd3b45d564361bb0e6293dff5",
  "reused_sha256": {
    "assets.snapshot.parquet": "73386ccef502ed90358562fb1d0c7a977186dd99c0e79a8f9d9a30b91b8b377c",
    "collection_source.json": "62cf2c9783b5b5463c7326f56bd390d7efc01a4fcc5149bcf888614b33f5d639",
    "faiss.index": "ab879638471ee4b7eb60227d7f257affbaf4dd9c07e5daf44958bd1eee61fefd",
    "item_embeddings.npy": "d6331696b23f2adec84c3102b1f33b46d1bc9cd0fddcbda6d6bd065f95435f10",
    "item_ids.json": "48b70a65a5d8dd4c61d9a4f8f34f1892e6954e281a53d7faf947056080faa522",
    "item_neighbors.parquet": "966a52f42d8fe2f0ca6a1f55d5faf3e468c99bd595d67c466a568d5b40c94b12"
  }
}
```
