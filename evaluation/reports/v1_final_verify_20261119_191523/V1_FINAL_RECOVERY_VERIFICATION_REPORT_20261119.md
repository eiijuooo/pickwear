# V1 복귀 최종 검증 — 2026-11-19

고유 회차: `v1_final_verify_20261119_191523`. 현재 파일·실행본의 첫 관찰은 19:16:34–19:16:42 KST이며 종료 관찰은 `final_preservation.json`에 기록한다. 과거 회차 시각과 혼용하지 않는다.

목표: 2026-11-18 11:11:16 KST 요청, turn `01a1ec6c-3202-7ad0-b9dd-9af762c3c62f`의 답변 직후(완료 11:17:25 KST). **1344px 오수정본이 아니라 전체 border-box 1440px 보정본**이다.

## 최상단 판정

| 대상 | 기준 근거 | 현재 관찰 | 판정 | 증거 | 한계 |
|---|---|---|---|---|---|
| 1. 목표 시점과 소스 기준의 연결 | 목표 turn 명령 이력·당시 번들 SHA, 다음 날 V2 이전 해시 | 프런트 빌드는 직접 연결. 전체145개 기준은 Nov19 수집 | **미확인(전체), 정상(프런트)** | 이전 `history_connection.json`, `source_comparison.json`; 이번 `bundle.json` | 두 시점 사이 전체 파일의 무변경을 입증하는 독립 스냅샷 없음 |
| 2. 활성 소스와 V2 분리 | 복귀145개 기준, displaced 목록 | 145개 일치, 활성 V2 참조0, displaced 유지 | **정상(검사 범위)** | `current_file_checks.json`, `active_v2_references.json` | 145개는 전체 저장소 목록 아님 |
| 3. 실행 이미지·설정·마운트 | 원래9서비스와 복귀 실행 기록 | ID·이미지·시작·명령·마운트 동일, healthy9개 | **정상** | `runtime.json`, `health.json`, 기존 `runtime_sources.json` | 역할별 기존 host/image 차이는 아래 별도 기록 |
| 4. 실제 제공 프런트 번들 | 목표 turn 빌드 SHA | HTML/JS/CSS의 HTTP·컨테이너·기존dist 모두 동일 | **정상** | `bundle.json` | 개별 사용자 브라우저 캐시까지 동일하다는 뜻 아님 |
| 5. 1440px 화면 실측 | border-box/max-width1440, padding48+48 | 정적 규칙 정상. 실제 DOM bounding rectangle 아직 미수집 | **미확인(실측)** | CSS·기존 박스 계산3테스트, 이번 브라우저 관찰 | Edge DevTools 확인창에서 사용자 조작 대기. 픽셀 캡처만으로 실측을 대신하지 않음 |
| 6. 핵심 사용자 흐름 | 동일 V1 이미지 격리 API27요청·관련8테스트 | 기존 근거 유효. 이번은 화면 재생 관찰만 추가 | **정상(API), 미확인(전체 UI)** | 기존 `isolated_http.jsonl`, 검사JSON·`related_tests.txt` | 응답 재생을 실제 저장/검색/코디 종단 검수로 세지 않음 |
| 7. MinIO·필수 데이터 | 완료 MinIO 검증 원문·보호32개 | 보호 파일 유지, 동일 서비스/볼륨·assets. 완료 목록/표본 근거 재사용 | **정상(명시 범위)** | `minio_evidence_reuse.json`, 기존 inventory/samples/preservation | 전체 객체 바이트 검증 아님. 이번 S3 목록/표본 재조회0 |
| 8. 문서 복원 범위 | 기록 출력·v8의12.6 보완·문서별 해시 | 문서9개는 이전 복귀 검증 이후 변경0 | **미확인(원본 전체 바이트)** | 기존 `document_classification.json`, `spec_segments.json` | SPEC 원본 해시 없음, 내용 복원과 바이트 동일성 구분 |

새 서비스 결함이나 새 해시 불일치는 발견하지 않았다. 미확인은 불일치라는 뜻이 아니며, 근거가 부족한 항목을 정상으로 올리지 않았다.

## 기준 파일과 검사 범위

현재 AGENTS.md와 SPEC, 복귀 보고서, ACTIVE_VERSION, 복귀 증거 및 MinIO 원문을 읽었다. CLAUDE.md는 현재 위치에 없으며 존재한다고 가정하지 않았다. 참조 증거의 경로·크기·SHA는 `evidence_index.json`에 보존했다.

- 이전 상세 회차: `../v1_verify_20261119_184850/`. 당시 원시 증거를 수정하지 않고 재사용했다.
- 145개 기준: `../design_revision_20261119_before_hashes.json`. `.py/.ts/.tsx/.css/.json/.yml` 및 data 제외 필터의 기준이며, 원래 제외62개를 포함한 설명은 이전 `source_comparison.json`에 있다. 파일 수·mtime으로 시점 동일성을 인정하지 않았다.
- 현재145개는 이전 검증의 실제 SHA 및 원기준과 모두 일치한다. 누락0·불일치0. 기준 목록 외 활성 파일은 `active_v2_references.json`에 별도 열거했다. 복구/감사 도구 및 `tests/test_v1_recovery.py`는 목표 이후 자료로 구분한다. 목록 밖이라는 이유만으로 모두 V2 파일로 분류하지 않았다.
- displaced16논리 경로/41파일은 앞선 tar 대조 근거가 있으며 보관 위치가 유지된다. 활성 import·진입점·Compose V2 참조 검색0. 이전 명시 테스트 수집에는 displaced가 포함되지 않았다. 이번 새 테스트 수집은 실행하지 않았다.
- `pre-rollback-files.tar`는 복귀 전 혼합 상태 보관본이다. V1 원본으로 사용하지 않았다. SPEC 제목의 v2, 과거 보고서·보관 파일 문자열은 활성 V2 판정 근거로 쓰지 않았다.

## 실행본·설정·데이터

운영9개 모두 이전과 같은 컨테이너·이미지·시작시각·진입점·마운트이며 자동 reload 옵션이 없다. Python 앱 코드는 이미지 `/app`이고 host 앱소스 bind가 아니다. Streamlit 자체 감시와 관계없이 host 소스가 마운트되지 않았다. 설정 `.env`, processed/index 및 보고서 경로는 `runtime.json`의 실제 Source/Destination/RW로 확인했다. 복원 manifest의 치환 경로를 현재 마운트로 오해하지 않았다.

gateway/search/rec 실제 health와 current 모두 `v20261116-0441`: 전체10,410 / 서비스10,246 / 색인10,229 / 서비스 벡터 미보유17. raw DB를 열지 않았다. 보호32개와 설정·registry/current의 해시는 이전 검사 이후 동일하다. 이전 processed10,420개 검사도 근거로 연결하되 이번 전체 재검사라고 표시하지 않는다.

역할별 이미지 소스293개는 이전 `runtime_sources.json`에서 보관 archive와 일치했다. 현재 동일 이미지/컨테이너와 소스 비마운트 상태라 이를 재사용한다. 기존 host/image 차이: gateway README; CT의 gateway README/app/service와 rec app; simulator operator_client; search operator_client 및 rec app/recommend_service. 이번에 새로 생긴 복귀 차이로 분류하거나 해시를 맞추기 위해 수정하지 않았다.

registry의 현재/복귀 기준 SHA는 `88d7ae9fa638061f48dba37185465ff879aeedbba4eab7d5e0da8113735eb6d1`로 동일하다. 발행 시점 기록 등 다른 기준과의 기존 차이를 현재 복귀의 새 차이와 혼동하지 않는다. MinIO 실행 원본 이미지가 로컬 이미지 목록에서 사라졌던 이력과 별도 rootfs 파생 복구 이미지 존재는 유지한다. 실행 동일성과 향후 원본 이미지 재현 가능성은 별개다.

## 실제 제공 번들

`index.html`, `assets/index-BC39QcHU.js`, `assets/index-DVhntZut.css`를 실제3000 HTTP와 실행 컨테이너에서 읽고 기존dist·목표 SHA와 대조했다. 세 파일 모두 일치한다. 새 빌드·dist 덮어쓰기·컨테이너 재생성 없이 확인했다. 전체 SHA는 `bundle.json`에 있다. 기존 CSS는 전역border-box, `.header-inner`, `main`, `footer` 최대1440px 및 데스크톱 좌우48px다. 충분한 가용 폭에서 내부1344px가 되는 정적 계산과 실제 브라우저 실측은 다르다.

## 화면 관찰과 한계

이번에는 Edge의 검증용 새 탭에서 기존dist 바이트와 앞선 실제 API 응답을 재생했다. 주소는 일시적인 `127.0.0.1:13010`이며 운영3000으로 안내하지 않는다. 서버는 production/AI/Redis/MinIO에 접속하지 않으며 모든POST를403으로 거부한다. 이미지도 제공하지 않아 `layout_read_only`/사진 실패 안내가 나타난다. 이는 의도적으로 제한된 검증 환경의 응답이며 운영 이미지 결함이 아니다.

검색 입력·예산·고객 화면 탭·결과 카드·점수/처리 영역 렌더링은 관찰했다. 저장이나 실제 코디 버튼을 실행하지 않았다. 브라우저 최대화와 Ctrl+0 후 DevTools 확인창이 나타나 사용자에게 ‘열기 DevTools’만 요청했다. 확인창을 대신 넘기거나 우회하지 않았다. 따라서 현재 viewport CSS폭, bounding rectangle,390px overflow와 키보드·실물 모바일은 새 통과로 기록하지 않는다. 이후 실측이 확보되면 별도 증거와 추가 판정으로 연결한다.

## 핵심 흐름 재사용

동일 V1 코드로 이미 실행한 격리 HTTP27요청은 실제 published 상품을 사용했고 운영 밴딧·피처와 분리됐다. 비율만 저장시women/over유지, 명시all/any해제, 검색 두 목록, 일반3세트, top/bottom/outer각고정, 교체/더보기 중복제외·소진, 같은사용자 예산부족→복원→재조합→교체, 점수/trace, 관리API까지 확인했다. 이전28검사 중 잘못된 budget_shortfall 기대값 false는 `flow_contract_correction.json`으로 정정 근거를 연결하며 원시 실패를 보존한다.

gateway5테스트 범위: 온보딩규칙·기본값, 규칙캐시, 응답캐시메타데이터/피처/노출주체, 대체추천 성별·클릭제외, 내부재시도 중복방지. CSS3테스트는 정적 박스계산이다. 기존8통과/0skip이며 **이번 새 테스트0**이다. API 성공을 세트 탭·새로고침·관리 탭 실제 UI 성공으로 확대하지 않는다.

## MinIO 원문 재사용

`../v1_minio_verify_20261119/`의 원문보고서·inventory21페이지·samples·preservation을 확인했다. 원래 검증시각은19:06:29–19:06:50 KST다. 현재도 같은 MinIO ID/이미지/볼륨 `pickwear_minio_data`, 같은 버킷pickwear와 같은 assets SHA다.

- 기록 원본10,246 / 썸네일10,246 / uploads25 / runs11, 총20,528. prefixes를 섞지 않았다.
- assets ok10,246 대비 원본/썸네일 누락0·예상밖상품이미지0·0바이트0·중복키0. 저장된 전체목록을 현재 동일assets와 오프라인 재대조했다.
- 상의1015441·바지1100326·아우터1108007의 원본/썸네일6객체 디코딩, 원본3SHA assets일치, gateway6응답200 및 직접읽기 바이트동일.
- ETag를SHA로 쓰지 않았다. 썸네일의 과거 기준SHA와 전체20,492상품객체 바이트는 미검증. uploads수명만료는 상품손실이 아니다. 이번 새 S3목록/표본요청0, 설정/수명/권한 변경0.

## 문서 판정

| 문서 | 판정 범위 |
|---|---|
| SPEC.md | 일부 확인. 원본바이트해시 없음. 관측4구간·마지막구간 내용대조 일치 |
| search_engine/README.md, rec_models/README.md, dashboard/README.md | Nov19 과거 기준 해시 일치 |
| README.md, frontend/README.md, api_gateway/README.md, evaluation/README.md, tools/README_DEPLOY.md | 기록 기반 내용 복원. 원본 바이트 동일성 미확인 |

SPEC12.6은1201–1210줄이며 잘린 마지막부분을v8에서 보완한 한계를 유지한다. 12.6/12.7제목 각1개·fence64개, 연결 경계에서 확인된 중복/누락은 없다. 그렇다고 보이지 않던 원문까지 입증한 것은 아니다. ‘슬라이더6개’ 표현과 실제 동적4개는 기존 문서 차이로 유지하며 이번에는 수정하지 않았다.

## 보존·실행·최종 답변

실행: `.venv/Scripts/python.exe -B -X utf8 <이번폴더>/check.py`, `layout_server.py`, `finish.py`. 새 감사 자료만 이번폴더에 작성했다. 운영 소스/설정/비밀값/볼륨/기존증거 수정, 운영 재시작,복구,Git업로드,AI호출,DB접속·재수집·재발행 없음.

AI ON·gemini-3.1-flash-lite/MINIMAL·gemini-embedding-2/768·local-use-20261117 및100/200/UTC일일300한도 유지. MinIO검증종료→이번첫관찰 A3 3→3/A4 3→3/A5 10→10, 생성원장9→9. 임베딩원장키는없어null이며0으로 채우지 않았다. 종료 차분은 `final_preservation.json`으로 분리한다. 전체 사용자/밴딧 상태의 과거 바이트동일성은 주장하지 않는다.

과거 추천 약2초timeout, 신규검색 A3+A4공유3초 동시성공 한계, 원천벡터모델미검증은 기존 미해결항목이며 복귀로 해결됐다고 하지 않는다.

**현재 V1을 기준 버전으로 고정하고 Git에 보관할 준비가 되었는가? 최종 검증 완료본이라는 의미에서는 아직 아니다.** 현재 실행본 보존 자료는 확보됐지만 전체소스의 정확한 목표시점 연결·SPEC원본바이트 및 실제화면 실측/남은UI를 정상으로 확정할 근거가 부족하다. 새로 확인된 실행불일치를 고치기 위한 복구는 필요하다고 판정하지 않았다. 필요한 다음 조치는 (1)목표시점 전체원본이 있다면 추가대조, 없으면 기록복원 한계를 명시한 기준을 사용자와 확정, (2)DevTools 실측 및 격리 UI잔여확인이다. 이번에는 Git보관·업로드나 프런트수정으로 넘어가지 않았다.

## 종료 관찰 추가 — 19:25:59 KST

`final_preservation.json`: 시작 대비 소스145개·보호32개·설정3개·문서9개 차이0. 운영9개 ID/이미지/시작시각 유지. A3 3→3, A4 3→3, A5 10→10으로 공급자 지표 차분0, 생성 원장9→9. 임베딩 키는 양쪽 부재(null)라 별도 차분을0으로 만들어 넣지 않았다.

발행 manifest의 `persona_registry_sha256`은 `bb2381ae4aa1c9450e36653881d7e6629b67c7edd3b45d564361bb0e6293dff5`이며 현재 registry의 `88d7...eb6d1`과 다르다. 이전 격리 admin 원문에도 같은 manifest 해시가 있었고 복귀 기준 registry도 현재와 같다. **기존 발행 manifest 대비 차이**이며 이번 복귀로 새로 발생한 차이는 아니다. 파일을 수정하지 않았다.

브라우저 증거는 `browser_observation.json`, `browser_confirmation_0.png` 등이다. DevTools 확인창이 계속 남아 있어 승인을 대신 누르지 않았다. 화면 실측 미확인 판정은 유지한다. 읽기 전용 replay 서버는 종료했고 13010 LISTEN이 없음을 확인했다. 운영9서비스는 중지하지 않았다. 이어서 실측할 때만 같은 바이트의 검증 서버를 다시 준비해야 한다. 임시13010 주소를 정상 운영주소로 안내하지 않는다.

## DevTools 사용자 확인 후 추가 관찰

사용자 답변 ‘네’ 이후 Edge 검증 탭의 DevTools가 실제 열려 있음을 확인했다. Responsive 폭 입력값은588, Zoom은Fit to window였다. 이는1440px 실측값이 아니다.

자동 폭 입력 시 `element 1062 is not available in cached app state for msedge.exe`가 발생했다. 최신 창 상태를 다시 읽은 뒤 입력란 선택에서 `coordinate input geometry is unavailable`가 발생하여 더 이상 입력하지 않았다. 새 bounding rectangle·390px 검사는 완료하지 못했다. 기존1440px 실측 미확인 판정 유지.

이 추가 관찰은 이미 로드된 읽기 전용 재생 탭에서만 수행했다. 종료된 검증 서버나 운영 서비스를 다시 시작하지 않았고, 운영 API·공급자 호출·소스/설정 변경은 수행하지 않았다. 이번 관찰의 카운터를 새로 측정한 것은 아니므로 앞선 종료 차분과 구분한다.
