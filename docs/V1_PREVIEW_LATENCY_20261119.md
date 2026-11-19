# V1 관리 미리보기·격리 저장 후속 — 2026-11-19

기준: `codex/v1-frontend-followup`, 시작 `3c58517ca3b0985c1a7cb28faa934b137718c47d`.
보존 태그와 체크포인트 브랜치는 변경하지 않는다.

## 판정

- **수정/검증 완료:** 관리 전체 스냅샷의 명령 포장·RESP 파싱 비용을 줄였다.
  전체10246개, 동일 값/순서/점수, 무기록 계약을 유지한다. 운영 확인 최초219.24ms/반복23.06·21.24ms, 모두200/가용 스냅샷.
- **미해결 관측 유지:** 과거 최초503/3490ms의 모든 시간을 설명하지 못했다.
  수정 후 격리 HTTP에서도1091.37ms 표본이 있었으며 삭제하지 않았다.
  과거 고객 추천 약2초 timeout과 동일 원인이라고 단정하지 않는다.
- **실제 격리 저장 E2E 통과:** Headless Edge 전체 앱 → 실제 gateway/rec → 별도 Redis.
  빠른 비율 저장·마지막 값 복원·women/over 유지·입력 포커스·늦은 응답 방지를 확인했다.
  기존 응답 재생 검증과 별도이며, 실물 모바일 검수는 아니다.
- 관리8501 화면·프런트 코드/실행본은 변경하지 않았다. 전체 수용/정식 p95 통과 선언이 아니다.

## 원인 범위와 수정

기존 첫503(request_id `6dc7715c-8fea-463a-9373-5aa9fbf6d95d`)은 gateway2029.62ms,
rec3556.86ms/snapshot3490.12ms였다. 상류 작업이 caller timeout 뒤에도 계속된 것은 기존 로그로 확인된다.
반복1 HTTP1571.08ms와 preview106.97ms 차이는 기존 로그만으로 이벤트 루프/스케줄링/직렬화에
정확히 배분할 수 없다. global preview lock63.72ms도 차이 전체를 설명하지 못한다.

별도 Redis에 합성 밴딧10246개를 넣어 진단했다(평가 정답/운영 성과가 아님).
기존 GET1+HGETALL10246 transaction의 프로파일은 command pack/RESP parse가 CPU 비용의 주된 부분이었다.
프로파일링 해제 비교10회: 기존194.86~265.93ms, 새58.32~133.68ms.
모든 성공 스냅샷의 items/total SHA가 동일했다. 작은 표본을 정식 p95로 사용하지 않는다.

`catalog_snapshot.py`: 원자적인 읽기 전용 Lua에서 GET+HMGET을 수행하고 JSON 문자열1개를 반환한다.
클라이언트 명령1개/서버 읽기10247개다. 서버에서 점수나 순위를 계산하지 않는다.
Redis write 없음, 기존 0.25초 실행 대기/재접속 정책 유지, 재시도 추가 없음.
고객 추천의 후보 집합 snapshot()은 그대로다. 관리 snapshot_catalog()만 사용한다.
새 캐시/TTL/축소 후보는 없으며 기존 snapshot 최대64세션/명시 갱신/프로세스 수명을 유지한다.

계측: 요청 수신→worker, threadpool 대기, preview lock, batch 구성, IO lock/worker,
execute wall/thread CPU, JSON decode, Python 변환, snapshot/route wall.
execute wall은 wire+server+RESP+connection 혼합이므로 순수 Redis 서버 지연으로 부르지 않는다.
부모·자식/병렬 구간을 합산하지 않는다. payload/키/토큰/사용자 원문은 로그에 넣지 않는다.

수정 후1091.37ms 표본의 snapshot1049.88ms 중 변환941.64ms, Redis 실행75.79ms,
caller CPU972.57ms였다. 별도 GC 관찰에서는 gen2 약43~69ms가 관측됐지만942ms를 재현하지 못했다.
GC/CPU/스케줄링 중 확정 원인은 남는다. GC 전역 정책이나 자원을 임의 변경하지 않았다.
GC 진단 중 실행 제한을 우회한 계측은 **독립 Python 진단 과정만**이며 서비스 제한은 변경하지 않았다.
첫 bounded probe는 timeout으로 unavailable 후 진단 스크립트 오류가 났다. 원시 파일을 보존하며 성공 표본에서 제외했다.

## HTTP 비교 조건

Docker 기존 이미지의 baseline과 수정 소스 read-only mount rec를 각각 새 프로세스로 실행.
둘 다 같은 별도 Redis/namespace·발행 카탈로그·top_n12, profile 비활성.
실제 gateway InternalClient(공유2초)에서 내부 HTTP 수행. 운영 CT는 유지,
시뮬레이터 실행/평가 부하를 만들지 않았다. CPU stats는 측정 뒤 단일 관측이므로 동시 부하의 완전한 증거가 아니다.

| 조건 | n | 최소/중앙/최대 ms | 오류 |
|---|---:|---|---:|
| 기존 새 snapshot | 6 |183.32 /245.49 /326.29|0|
| 기존 동일 snapshot 재사용 |6|11.01 /14.21 /15.01|0|
| 수정 새 snapshot |6|85.19 /161.63 /1091.37|0|
| 수정 동일 snapshot 재사용 |6|11.01 /15.38 /20.41|0|

첫 요청 포함, 느린 표본 전량 보존. 새 스냅샷끼리도 메모리/GC 상태가 완전히 같지는 않다.
관리 미리보기에 새로운 성능 목표를 만들지 않았다. 고객 추천의 SPEC 목표도 변경하지 않았다.

## 실제 저장 브라우저 검수

도구 `tools/v1_storage_browser.cjs`, 설치된 Playwright1.56/Edge 실제 headless renderer,
1600×1000, 새 context, frontend/dist만 정적 제공. HTTP는 loopback18000의 격리 gateway로 allowlist 전달.
검색/온보딩 자유입력/A5/외부/이미지는 차단. 테스트 이미지는 넣지 않으며 이미지 실패 이벤트도 격리 저장소에만 간다.
격리 서비스는 AI OFF/키 없음, 운영 AI ON/키/한도는 유지했다.

첫 성공 회차는437ms debounce/단일 저장/새로고침 복원을 확인했다.
최종 회차는 두 빠른 ArrowRight 입력, 한 번의 저장, 실제 features 확인,
여성·오버핏 유지, 실제 추천 응답에만1500ms 전달 지연을 주어 다음 저장과 경합시켰다.
최신 응답 상품명 순서와 DOM 일치, 포커스 유지, 새로고침 마지막 값 복원까지 통과했다.
상품/응답을 대역으로 만들지 않았다. 전달 지연은 테스트 코드에만 있다.
중간 테스트 기대값 오류2회(서버 정수 정규화·0항목 생략)는 원시 기록 보존 후 계약대로 수정했다.
앱 결함으로 분류하지 않는다. 프런트 소스 수정 없음.

최종 `evaluation/reports/v1_storage_browser_2026-11-19T12-35-58-046Z/verification.json`, `restored.png`.
첫 성공 `v1_storage_browser_2026-11-19T12-29-55-256Z/`와 중간 실패 회차도 보존한다.
기존 1440/390px/순위2초/교체/실제 사진·폰트는 기존 보고서 근거를 재사용하며 다시 검사하지 않았다.
관리 화면 미확인과 실물 모바일은 이번 고객 검수로 통과 처리하지 않는다.

## 테스트·운영 반영

관련 unittest **38개 통과/skip0**: catalog_snapshot, dashboard_redesign, recommend_core, gateway_redis.
실제 Redis 회귀는 별도 컨테이너의 고유 namespace만 사용했다. 전체 테스트/프런트 타입·빌드는
프런트 미변경이므로 반복하지 않았다. 테스트 실행 초기에는 이미지에 tests/dashboard가 없어 import 실패했고,
읽기 전용 mount 보완 후 최종38개를 실행했다. 이전 테스트 수와 합산하지 않는다.

운영 rec만 교체했다. 첫 반영 측정은219.24/23.06/21.24ms 모두200.
이후 ms 상수를 이름으로 정리한 최종 이미지로 재반영했다(숫자·계산·동작 동일).
최종 실행 이미지와 4개 수정 rec 파일의 host/runtime hash 일치를 별도로 확인한다.
최종 rec 이미지: `sha256:b7d624131f158592064047edb2ee35349b99a397d6f174d1d1d17bc5cc177be0`.
기존 이미지: `sha256:94088c27a84ba6901d8aa4a9c7148412b4b76f102414609f331fe0c8b09882c2`,
별도 태그 `pickwear-rec-models:v1-before-preview-20261119` 보존.
복귀 명령(이번 실행하지 않음):
```
docker tag pickwear-rec-models:v1-before-preview-20261119 pickwear-rec-models:latest
docker compose up -d --no-deps --no-build rec-models
```
복귀 후 소스와 이미지 차이를 기록해야 하며 Git reset은 필요하지 않다.
frontend/gateway/search/Redis/MinIO/dashboard/CT/simulator는 재시작하지 않았다.
격리4컨테이너는 종료했고 삭제/운영 볼륨 공유가 없다.

## 보존·증거·인계

원시 자료: `evaluation/reports/v1_preview_latency_20261119/`.
`compare.json`, `http_compare_valid.json`, `production.json`, `gc_unbounded_diagnostic.json`,
`probe_profile.txt`, `tests_final3.txt`, `runtime_hashes.json`, `services_final.txt`, AI before/final.
tmp 진단 코드도 원시 증거로 보존한다. 최초 잘못된 method 호출로 실패한 http_compare.json은
유효 HTTP 측정으로 집계하지 않는다. 공급자 호출은 어느 진단에도 없다.

운영 원장 전후: generation9→9, embedding 미존재→미존재, UTC daily7→7.
조회 성공한 원장 기준 실제 공급자 차분0. AI ON/3.1-flash-lite/MINIMAL/embedding2/768,
세션100/200·일일300·원장local-use-20261117 유지. 격리 서비스에는 키를 제공하지 않았다.

원천/발행/current/registry/.env/키/토큰/운영 사용자 상태/MinIO에 쓰는 작업 없음.
MinIO 객체/전체 보호 데이터 해시는 이미 검증된 범위를 이번에 반복하지 않았다.
이 사실을 새 전체 바이트 검증이나 모든 사용자 값의 전후 동일성으로 확대하지 않는다.
변경 파일은 rec4개·테스트2개·브라우저 도구·문서이며 V2/AWS/점수/정책 변경 없음.
과거 원본 전체 소스/SPEC 바이트 동일성 한계는 그대로다.
기존 배포 묶음에는 이번 rec 변경·최신 프런트가 포함되지 않는다. 실제 외부 배포는 하지 않았다.
