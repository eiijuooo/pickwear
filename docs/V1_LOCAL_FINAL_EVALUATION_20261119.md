# V1 로컬 최종 평가·시연 검수 — 2026-11-19

기준 HEAD: `dce66842f78f2b0ab9918308a0b25e243a57bb84`, 시작 Git clean.
브랜치 `codex/v1-remove-newness` 유지. 기존 태그/브랜치 reset 또는 이동 없음.
현재 카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119`, 네 가중치.

## 최신 판정

| 대상 | 판정 | 실제 범위 |
|---|---|---|
| 새 정책 추천 지표 | 통과 | 200명 합성 입력·고정 밴딧, 공식 전체10410 분모 |
| 일반/고정 코디 유효율 | 통과 | 반환 세트 각각12개; 빈 결과·부족·400응답은 별도 집계 |
| 네 가중치 A/B | 실행·통제 확인 | 같은200명/seed/무기록 snapshot, 실제 적용값 검증 |
| 고객 API 성능 | 조건별 p95 통과 | HTTP100회씩, AI OFF·캐시 조건 명시, 최대 지연 보존 |
| 관리 미리보기 성능 | 측정 완료 | 새 snapshot100회/재사용100회 분리, 명세에 없는 목표 부여 안 함 |
| 관리6탭 표시·실행 | 아래 범위 통과 | 격리 실제 Streamlit/API/Redis; 운영8501은 지표 읽기 확인 |
| 고객 핵심 흐름 | 기존 근거 재사용 | 이번 frontend 변경/재빌드 없음, 운영 index 일치 확인 |
| 새 정책 A4/A5 실출력 | 미확인 | 기존 AI 성공 기록과 구분, 이번 공급자0회 |
| 정식 검색 정확도·실물 모바일 | 미확인 | 사람 검토/질의 벡터·실기기 없음 |

로컬 시연 체크포인트 보관 가능. '모든 검수 완료', 외부 배포 완료, 과거 timeout 원인 해결 선언은 아니다.

## 리포트 출처와 실제 수정

시작 시 운영 `/api/admin/reports/*`는 현재 envelope v20261119-2200과 달리
M6 `m6-20261116-124006-d0b99670`, AB `ab-20261117-124205-1548db6e`의 v20261116-0441을 반환했다.
기존 same_catalog=false 경고는 정상 작동했다. 과거 결과의 policy/active_weights는 null/미기록이지 새 정책 성과가 아니다.
새 완료 회차를 기존 조회기가 선택함을 실제 운영 API와8501 브라우저에서 확인했다.
기존 보고서·미완료/-host 제외·동일 회차 묶음 선택 로직을 유지했다.

변경:
- evaluation/run_eval.py: metadata에 policy_version/active_weights/PROFILE 적용 방식 추가. 현재 worker 로그 제외 범위를 명시해 과거 파일 검증과 구분.
- evaluation/run_ab.py: 남아 있던 five 문구를 four로 정정, 정책·활성 가중치 기록, 200개 실제 응답 applied_weights와 요청값 일치 강제 검증.
- SPEC11.2·evaluation/README: 이전5가중치·운영AI OFF 안내를 실제4가중치·평가만OFF 조건에 맞춤. 정책 변경 아님.
- dashboard/ui.py: 평가 자체의 정책·가중치 표시. 누락된 과거 메타데이터는 '미기록'. 화면 재디자인 없음.
- evaluation/collector.py: 선택적 관리자 인증을 admin 경로에만 전달. 원장에 헤더/토큰 기록하지 않음.
- evaluation/extended_benchmark.py: 기존 collector/metrics를 사용한 추천hit/preview생성·재사용 별도 측정.
- evaluation/local_gateway.py: 주입형 평가 서비스에 admin_catalog 초기화가 누락되어 /admin/catalog 500 재현.
  운영과 동일한 catalog_summary로 한 번 초기화하도록 보완. **운영 gateway 결함으로 확대하지 않음**.
  격리 gateway만 재시작 후 같은 실제 관리 탭/HTTP200 확인. 이미 끝난 고객 성능 측정을 재실행할 계산 변경은 없다.
- tests/test_final_evaluation_contract.py: 4가중치/0값/구형5필드 거부, 인증 경로 한정·로그 비밀값 미포함 검사.

점수식·후보수·캐시정책·timeout·registry·카탈로그·사용자 정책 변경 없음.

## 실행 환경·격리·CT

Windows 호스트 + Docker Desktop(관측 메모리 한도7.55GiB), 순차 요청 동시성1.
별도 pw-v1-final-redis, pw-v1-final-worker, pw-v1-final-dashboard 및 독립 네트워크/namespace 사용.
운영 .env/키는 전달하지 않았다. 시험 .env는 새 격리 admin token과 AI_DISABLED=1만 포함(Git 제외).
index/processed는 발행본 읽기 전용. 이미지 저장소는 연결하지 않아 image GET503/자리표시가 예상됨.
이 상태를 운영 MinIO 장애로 해석하지 않는다. 기존 이미지 검증 재실행 없음.
운영9서비스·정상 CT 감시가 함께 존재. 평가 worker 안에 평가용3프로세스 및 대기 중 관리용3프로세스가 있었다.
평가 실행 중 simulator/브라우저 조작을 병행하지 않았고 시작 부근 운영 보고서 읽기5건이 있었다.
품질 도중 Docker 관측 worker약92%CPU/2.67GiB; 연속 자원 계측은 아니므로 상세 스케줄링 원인 확정 불가.

CT Monitor.tick(run_eval=True) → 기존 eval_runner → 기존 run_eval 실제 실행.
격리 event counter에10000 경계 fixture를 1회 넣었다. 이를 실제 사용자 이벤트10000건으로 보고하지 않는다.
`ct_trigger.json`: scheduled→completed, last_eval에 완료 run 연결, 다음 tick crossed_intervals0으로 재실행 없음.
M6 수행 중 A/B 실행 시도는 기존 잠금으로 skipped(evaluation_already_running); 완료 뒤 실행했다.
운영 CT_RUN_EVAL=0 그대로. 평가 namespace와 관리·시뮬레이터 demo-final namespace도 분리되어 평가가 스스로 다음 평가를 유발하지 않았다.

## 품질 결과

기본 추천: registry PROFILE 혼합, top50, users200, seed20261116. 응답을 보고 정답을 생성하지 않음.
- coverage_all: 0.416907, 분모/표본 10410, 목표 0.2, pass.
- coverage_service: 0.423580, 분모/표본 10246, 목표 0.2, pass.
- diversity_at_10: 5.125000, 분모/표본 200, 목표 4, pass.
- persona_response: 1.000000, 분모/표본 15, 목표 0.5, pass.

반응도는 6×6 행렬(비중복15쌍, 대각선 비교 제외)로 표시. 1.0은 상위20의 겹침 지표이며 취향 정확도100%가 아니다.
같은 입력5건 ID/원점수 재현, 품질 전후 bandit snapshot 동일. 사용자 저장/가상클릭 정답 없음.

일반 코디: 5요청/요청15세트/반환12세트, 유효12/12, 빈1, HTTP400 1(예산1원 부족의 의도적 경계 요청).
고정 코디: 5요청/요청15세트/반환12세트, 유효12/12, 빈1, budget_shortfall1, HTTP오류0.
반환0개를100%로 간주하지 않았다. 묶음·분류 제외, 고정 유지, 교체 예산·누적 제외·소진 검사는 outfit.json 참조.
가격·개별상품ID·세트 합계는 cases의 실제 응답에 보존. 요청 성공률과 반환 세트 유효율은 다른 지표다.

A/B: A=네 가중치1, B=exploration만0. 동일 scenarios.json·카탈로그·seed·빈 밴딧 조건.
R2 coverage 후보 유지, R5 탐색 슬롯만 비활성. 설정은 각200개 실응답 applied_weights 검증 통과.
| 조건 | Coverage 전체10410 | 다양성@10 | 반응도 |
|---|---:|---:|---:|
| A | 0.431124 | 5.175 | 1.000 |
| B | 0.367723 | 4.315 | 1.000 |

검색: 기존10개 초안의 keyword 조건일치만 실행. 별도 search_review_v1 초안30개는 reviewed0개.
두 현재 초안에서 신상품/최신성 조건 문구는 발견되지 않았다. 과거 원시 검색 사례는 수정하지 않았다.
팀 승인30~50개·검증된 대응 질의벡터가 없어 정식 정확도/vector/hybrid는 null·누락 사유 유지.
상품 벡터로 질의벡터 대체/새 임베딩/결과에 맞춘 기대조건 변경 없음.

## HTTP 성능 (ms)

기본 경로: 워밍업5회 후 각100회. 최초열은 그 조건의 첫 워밍업 요청이며 프로세스 최초 부팅 요청과 다르다.
품질 수집 후라 공통 계산 캐시는 이미 준비된 상태다. raw warmup도 보존한다.
추천은 사용자별 miss(top50), 검색/개인화 top50, 코디20만원·검색어 없음, swap은 준비된 슬롯풀.
추천hit은 별도 같은 사용자 캐시100회. 본측정 모든 경로 HTTP오류/전송예외/미완료0.
AI OFF 검색·개인화의 fallback 표시는 키워드 경로이며 dependency fallback/명시 timeout은0.

| 경로 | 최초 | p50 | p95 | 최대 | 목표 p95 |
|---|---:|---:|---:|---:|---:|
| recommend | 93.86 | 62.76 | 102.34 | 129.85 | 200 |
| search | 42.28 | 47.76 | 88.86 | 284.52 | 200 |
| personalized_search | 262.74 | 97.11 | 180.99 | 423.73 | 200 |
| outfit | 90.29 | 77.41 | 148.18 | 209.97 | 500 |
| swap | 31.74 | 18.16 | 92.46 | 1095.01 | 100 |
| recommend_hit | 64.83 | 25.79 | 59.06 | 129.09 | 200 |
| preview_fresh | 113.11 | 108.98 | 200.81 | 1402.27 | 없음 |
| preview_reuse | 121.23 | 33.23 | 127.21 | 1032.86 | 없음 |

추가 조건은 최초1회와 warmup5회 별도, 본100회. fresh는 snapshot ID100개, reuse는1개 유지.
관리 성능에 임의 합격 기준을 부여하지 않았다. first/warmup 오류 여부도 원시 원장에 보존.

swap 최대1095.01ms: request_id `8d1b1be8-9d04-454f-8f8e-e81cb56784d2`.
gateway middleware 경계9.79ms, O1약5.04ms, JSON준비/렌더 약0.58ms인데 client 전체1095ms.
서버 경계는 응답 헤더까지이므로 전송·클라이언트 수신/스케줄링 잔여 구간을 포함하지 않는다.
이 자료로 순수 Redis/점수 CPU 병목이라고 단정하지 않는다. snapshot 생성 최대1402ms도 보존.
고객 p95 미달/새503이 재현되지 않아 계산·대기 정책을 임의 수정하지 않았다.
과거1510/29·1091ms·고객2초 timeout을 이번 회차와 합치거나 개선율을 계산하지 않았다. 과거 원인 미확인 유지.

## 실제 브라우저 조작

Edge headless 실제 렌더러, 1600×1050(운영읽기1600×1000), 응답 재생/더미 없음.
격리18501은 실제 Streamlit→격리gateway/rec/Redis. 고객3000·관리8501과 별도임을 유지한다.

| 탭 | 이번 확인 |
|---|---|
| 데이터 파이프라인 | admin_catalog500을 시험 진입점에서 수정 후 실제 표시. 사람 검증 미확인 그대로 |
| 검색 | 초안/정식미확인/vector·hybrid누락 표시 캡처, 실제 검색 정확도 UI 실행으로 승격 안 함 |
| 추천·페르소나 | 실제 비율 변경, 네 direct weight, exploration1→0, 동일 snapshot ID, 점수/trace·원본 응답 다운로드 검증 |
| 코디 | 일반생성→선택상품고정(outfit_pick)→교체대안·금액 변화 표시 캡처. 운영 이벤트 아님 |
| 지표 | 새 M6/AB·현재/평가버전·정책·완료시각·판정 표시. 운영8501에서도 읽기만 직접 확인 |
| 운영 | 라이브 탭이 열린 동안20초·2RPS·사용자2 시뮬레이터 실제 실행. 최근이벤트·밴딧 갱신/종료 확인 |

시뮬레이터35요청, event_total10001→10009(기존 fixture10000과 관리outfit_pick1 포함).
추가8건은 합성click4/outfit_pick4. 완료 후5초 요청수35 그대로, 운영 namespace에 쓰지 않음.
CT 종료 연결·중복 억제는 위 실제 API/Monitor 근거로 확인. 브라우저에서 평가를 시작하는 새 버튼을 만들지 않았다.

시험 도구 문제도 보존: Home키가 Streamlit slider 값을 바꾸지 않았고 빠른10번 키 입력은0.1까지 도달.
렌더 완료를 기다린 지원 ArrowLeft 조작과 aria값/다운로드 응답으로 실제0 확인.
중첩 details selector 충돌·초기탭 로딩 중 클릭 timeout은 도구 선택자/준비 대기 보완으로 해결.
이를 서비스 점수 결함으로 기록하지 않고 이전 로그도 보존했다.

고객은 직전 V1 검증의1440/390·저장/복원/순위/고정·교체·실제이미지를 재사용한다.
이번 프런트 소스·의존성·실행이미지 변경 없음. 새 실물 모바일 검수/새 고객 전체 E2E라고 주장하지 않는다.

## 테스트·반영·보존

관련 Python65개 통과/skip0: 평가 계산·원장·collector·CT·대시보드 계약·새 인증/4weights 검사.
초기 평가 실행 파일경로 ModuleNotFoundError는 python -m 진입점으로 수정; 실패 로그 보존.
frontend 타입/빌드/60개 과거 검증은 재사용하며 이번 실행 횟수에 합산하지 않는다.

운영 dashboard/ct-pipeline만 새 이미지로 교체. 기존 이미지는 `:v1-before-final-eval-20261119` 태그 보존.
gateway/search/rec/frontend/Redis/MinIO/simulator 재시작 안 함. 운영 CT_RUN_EVAL=0 확인.
운영 AI ON·모델·시간·100/200세션·UTC300일일 한도 유지, .env는 이전 private보존본과 동일.
같은 회차 시작/종료 AI 원장: 생성·임베딩·UTC일일 모두 차분0. 격리 M6/AB/추가성능/시뮬레이터 A3/A4/A5도0.
M6는 published index 전체 및 과거 증거1252파일 해시 불변 확인. 현재 평가 로그만 제외를 메타데이터에 기록.
원천20개 전체 해시/MinIO 전체 바이트를 다시 검사한 것이 아님. 원천DB 접근/수집/발행/이미지쓰기/데이터초기화 없음.
운영 사용자 상태는 쓰기 시험하지 않았고 전체 전후 덤프 동일성까지 주장하지 않는다.
격리3컨테이너는 종료하고 데이터/로그를 삭제하지 않았다. 운영9서비스 유지.

## 실행·증거·남은 항목

실행: `python -m ct_pipeline.eval_runner`는 Monitor의 실제 평가 함수로 호출됨.
CT_RUN_EVAL=1 격리 Monitor → `python -B -m evaluation.run_eval --no-ai --runtime-only --run-id m6-20261119-133611-ea4a8cfa`.
이후 `python -m ct_pipeline.eval_runner --kind ab` → `ab-20261119-134004-7e7b7449`.
추가 측정 `python -m evaluation.extended_benchmark --run-id latency-extra-v1-20261119`(격리주소/namespace 환경변수 필요).
시험명/namespace 재사용으로 과거 증거를 덮어쓰지 않는다.

원시 근거:
- evaluation/reports/m6-20261119-133611-ea4a8cfa/{metadata,recommendation,outfit,search,latency,ai_calls}.json 및 시도/HTTP원장.
- evaluation/reports/ab-20261119-134004-7e7b7449/{metadata,scenarios,ab}.json 및 원장.
- evaluation/reports/latency-extra-v1-20261119/results.json 및 원장.
- evaluation/reports/v1_final_eval_20261119/: reports_before/after, ct_trigger, slow_swap_boundary,
  live_before/after, sim_browser, preview_ui_a/b/추가assertions, admin_browser, ui캡처, production_8501_metrics,
  tests.txt, runtime_after, images_before, ai_before/after/diff, build/deploy, executed_source_hashes.

사진 저장소 없는 격리 이미지503은 정상 제한; 실제 운영 MinIO·이미지 과거 검증은 별도 근거.
새 정책 A4/A5 실출력, cold A3+A4 공유3초, 정식 검색 평가·벡터 의미적 호환성, 실물 모바일은 미확인 유지.
기존 배포 묶음은 이번 및 직전 프런트/정책/평가 변경을 포함하지 않는다. 묶음 갱신·AWS·외부배포 미실행.

## 반영 이미지

| 역할 | 현재 이미지 |
|---|---|
| frontend | `sha256:5e58233bc38a63235ea335774895f443039c6636bb6d702e1a08567273d13c4c` |
| dashboard | `sha256:f1131d4c4f7a79ed4f038ae439efc25f8021786e724128aec50abe7d01c4d4a3` |
| ct-pipeline | `sha256:2af6462f5f2ae67541b0802c8f5c70cf9c9cb968859bf42ef20cd4f048ddfeb3` |
| api-gateway | `sha256:80a64ec3874edaf896a613e5d61e8b32a2338d0cf5711d5895af4dbeb546472b` |
| search-engine | `sha256:113a0f73aa4bf57c37db7048870da6317b5f03e990688fc28525f7fcdaf426a1` |
| rec-models | `sha256:664c3d23fe948fdfff2fbce44bbef5229b54112ad8b67c00cf1af5b63398c13e` |
| redis | `sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe` |
| minio | `sha256:b706300e9994b92f0f28e25211150ee4f1f1e81ca68bcaca3d4ffa77775e2924` |
| simulator | `sha256:75719cce968d3af9cfa7bb5b30e63de5ebf242dbb1227c534394c87228a08c77` |

복귀: 현재 변경을 커밋 보관한 뒤 이전 코드 `dce66842...`를 별도 브랜치/작업공간에서 선택하고,
보존한 dashboard·ct-pipeline 이미지 태그를 Compose image override로 지정해 --no-build --pull never --no-deps로 두 역할만 기동한다.
이번에는 카탈로그 정책이 그대로이므로 current/registry/Redis를 되돌리지 않는다.
신상품 제거 이전으로 돌아갈 때만 별도 [V1_NO_NEWNESS 복귀절차](V1_NO_NEWNESS_20261119.md)를 사용한다.
