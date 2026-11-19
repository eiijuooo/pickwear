# A3/A4 병렬 검색·분리 복구 검수 — 2026-11-20

## 최종 판정

| 항목 | 판정 | 범위 |
|---|---|---|
| A3/A4 독립 병렬 구조 | 통과 | 네트워크 차단32검사, 실제 Redis Lua 상한 별도1검사 |
| 새 검색 공유3초 양쪽 성공 | 실패 | A3 성공/A4 timeout, HTTP200은 대체 결과 |
| 잔여 호출 예산 | 준수 | 생성+1·임베딩+1, 이전 회차 포함4/4·2/2; 추가 호출 없음 |
| A5 템플릿 표시 | 격리 UI 통과 | jsdom2개; 새 정책 실출력 미확인 |
| 묶음 파일/이미지 연결 | 통과 | v10 SHA 확인, v11 347파일 검증·변경3이미지 파일 해시 일치 |
| 분리9서비스/스모크 | 통과 | 실제 HTTP11요청, 새 볼륨, 표본이미지2+전체runs12 |
| 저장·재기동 | 조건부 통과 | stop→up --wait 후 피처/이미지 유지; 동시 restart의502는 별도 실패 보존 |
| MinIO 파생 이미지 | 기동·표본 통과 | 원본과 다른rootfs이미지; 전체객체 바이트 재검사 아님 |
| 운영 반영 | 3서비스 | gateway/search/CT; 나머지6서비스 시작시각·이미지 유지 |
| 실제 브라우저/외부 배포 | 이번 미실행 | HTTP접근을 브라우저 검수로 표시하지 않음 |

기준 HEAD `1f4be1278f061687e14a17f6d5bdd05daa55bb7d`, 기존 보고서/태그 보존.
텍스트 A3 원문과 A4 규칙 파서 잔여 문자열은 독립적이다. SPEC2/5.1을 먼저 정정하고 텍스트 전용 요청만 병렬화했다. 사진+텍스트는 기존 A3 두 호출 우선 계약 유지.
검색3초/예약0.6초/생성5초/요청2회/모델/한도/SDK재시도 금지는 동일하다.

## 실제 공급자 검수

이전 회차 잔여 생성1·임베딩1을 이미 소비했다. 합계 생성4/4·임베딩2/2로 추가 호출 없음.
공통 원장 local-use-20261117 생성12→13, 임베딩1→2; UTC20261119 일일11→13.
원문: evaluation/reports/v1_parallel_restore_20261120/{plan,search,after}.json.
A3 성공(전체1273.73ms, 공급자1174.43ms). A4 시작 잔여2.052초, timeout(전체2241.89ms, 응답헤더 미수신).
전체 HTTP2610.19ms, 실제 공급자2회. 규칙 조건을 보존한 hybrid 대체 결과이며 A3+A4 모두 성공한 것은 아니다.
A4가 실패했으므로 같은 입력 캐시 재요청을 하지 않았다. 과거 직렬 실패도 보존한다. 서로 다른 질의의 개선율/p95/안정성을 주장하지 않는다.

## 구현·검사

공유 records의 위치 기반 갱신을 제거하고 각 호출의 record를 사용한다. 원자적 Redis Lua 예약은 실제 worker 시작 직전에 수행하며 만료된 대기 작업은 예약/공급자 호출을 하지 않는다.
같은 RedisState가 동시 batch를 장애로 오인하지 않도록 짧은 상태 접근만 직렬화한다. 공급자 대기는 병렬이다.
취소된 queued interpretation의 semaphore 반환을 보완했다. 이미 전송한 외부 요청의 공급자 내부 취소/완료는 확인할 수 없다. 로컬 transport는 기존 socket timeout으로 종료하며 재시도하지 않는다.
최종 네트워크 차단 unittest32개 통과. 최초 sandbox TEMP 권한오류2개는 별도 원문 보존, workspace TEMP 재실행32개 통과와 합산하지 않는다.
A5 설명 UI jsdom2개 통과: template을 AI 생성이라고 표시하지 않는다. 실제 브라우저/새 생성 검수 아님.
A5 새 정책 실출력은 미확인. 현재5초+템플릿은 즉시 사용 가능하나 생성 성공 보장 없음. 비동기 생성은 job/status/cancel/캐시/화면 완료 상태 계약이 필요한 별도 정책 선택이며 이번에 구현하지 않았다.

## 기동 검수 실행 안내

`tools/prepare_bundle_rehearsal.py BUNDLE NEW_DIRECTORY`는 묶음 전체 SHA, 파일별 SHA와 경로를 확인하고 별도9서비스 설정을 준비한다.
새 Redis/MinIO 볼륨·독립 network·loopback포트19300/19501/19000/19002/19090·시험용 .env만 사용한다. 운영 frozen Compose/restore --apply는 사용하지 않는다.
MinIO는 기존 rootfs 파생 이미지 a8b02251...이며 원본 이미지와 다른 ID다. 새 컨테이너 실행 결과는 아래 최종 증거에 기록한다.
실제 이미지 복구는 이전9이미지 아카이브와 이번 변경 이미지 아카이브를 함께 보존한다. Git 소스만으로 전체 이미지 재현을 증명하지 않는다.
DPAPI는 원래 Windows 로그인용이며 다른 서버로 운영 비밀값을 전달하지 않는다.
기동/스모크/종료 판정은 최종 증거를 참조한다. 외부 배포 아님.

## 분리 기동 실제 결과와 한계

고유 프로젝트 `pw-v1-parallel-rehearsal-20261120`, 작업폴더 `data/runtime/m10/rehearsal-v11-20261120`.
운영과 겹치는 named volume0, 모든 bind mount는 시험폴더 안이다. raw/운영.env/AI원장은 연결하지 않았다.
운영키 없이 시험용.env를 생성했고 모든 시험 AI는OFF, CT_RUN_EVAL0, simulator 대기다.
초기 Docker 메모리7.55GiB 중 운영 약2.2GiB, 호스트 디스크32GiB 여유를 확인한 뒤 순차 기동했다.

1. internal network에서9서비스healthy였으나 Docker 호스트 포트 미제공으로 스모크가 연결 실패했다. 시험용 일반network+127.0.0.1포트로 수정했다. 물리적 인터넷 차단 성공이라고 하지 않는다.
2. 검수 도구의 pandas 미설치로 이미지 복원 단계가 멈췄다. 기존 pyarrow로 수정했다. 앱 결함 아님. 실패 원문은 rehearsal_smoke_first/second.txt에 보존했다.
3. 최종 실제 HTTP11요청으로 취향분석/확정/피처조회/추천/keyword검색/일반·고정코디/교체/카운터를 확인했다. 상품 점수·가격·고정·예산은 API 결과로 검증했다. 인증없음·오류401, 정상토큰200, 없는API404 확인.
4. 원본/썸네일 실제1상품2객체와 runs12개만 시험MinIO로 논리 복원했다. SHA와 gateway바이트 확인. 새 policy runs manifest 포함. 나머지 이미지의 이전20503객체 검증은 재사용하며 전체복원을 반복하지 않았다. 표본 밖 이미지가 없는 시험 저장소를 완전한 상품이미지 복원이라고 표시하지 않는다.
5. 동시 docker compose restart 후 frontend→gateway 연결거부502가 관측됐다. 의존성 순서를 기다리는 stop→up --wait 후9서비스healthy·기존피처 동일·표본이미지 동일·고객/관리HTTP200을 확인했다. 재시작 순서와 nginx의 시작 시 upstream 해석 제약을 복귀 안내에 남긴다. 동시재시작 안정성을 해결했다고 하지 않는다.
6. 시험9서비스 stop 완료, 시험볼륨 삭제 없음. 운영9healthy, frontend/rec/dashboard/simulator/Redis/MinIO 이미지와 시작시각 유지. 운영 AI ON, 모델/한도/원장 유지.

증거 폴더: `evaluation/reports/v1_parallel_restore_20261120/`.
`isolation.json`, `smoke.json`, `smoke-http.jsonl`, `restart.json`, `production_final.json`, `preservation.json`, `redis_lua.txt`.
변경된 런타임 이미지 파일과 v11 소스의 SHA를 gateway/search/CT 각각 대조했다. 기존6이미지 전체가 최신 host소스와 바이트 동일하다는 주장은 하지 않는다.
보호35파일(원천20+발행12+current+registry+.env)은 시작baseline과 해시 일치. 키/토큰 값은 출력하지 않았다. 사용자 상태 전체 전후 스냅샷은 없으며 이번 쓰기검사는 독립 저장소에서만 수행했다.

## 최종 묶음과 복귀

v10과 검수용v11을 보존한다. 최종v12는 같은 앱/데이터·객체를 재사용하고 이번 검수도구/최종문서를 포함한다.
`data/runtime/m10/bundle-v12-v1-parallel-20261120.tar` 및 `.json`/`.sha256`.
v11기동검증을 v12의 새 기동이라고 표현하지 않는다. v11→v12의 앱·발행파일·객체manifest 동일성을 별도 JSON으로 연결하며 변경은 도구·문서·테스트 범위다.
실제 실행이미지는 `data/recovery/v1-parallel-20261120/changed-images.tar`와 `recovery-manifest.json`, 이전9이미지 아카이브를 함께 사용한다.
새3이미지 아카이브는 이미지ID로 저장해 운영태그를 임의 바꾸지 않는다. 이미지로드/실행은 이번엔 기존 로컬이미지를 pin하여 확인했으며 다른 호스트 Docker import/load 재현까지 검수한 것은 아니다.

운영 복귀(필요할 때만): 기존 before-parallel-20261120 태그의3이미지를 image만 지정한 별도 override로 사용하고 `docker compose -f docker-compose.yml -f OVERRIDE up -d --no-deps --wait search-engine api-gateway ct-pipeline`.
그 후 customer `/health`를 확인한다. gateway IP가 바뀌어 frontend가 연결에 실패하면 `docker compose exec frontend nginx -t` 후 `docker compose exec frontend nginx -s reload`로 재해석한다. frontend이미지/사용자상태/데이터버전을 교체하지 않는다.
복귀 태그는 `pickwear-api-gateway:before-parallel-20261120`, `pickwear-search-engine:before-parallel-20261120`, `pickwear-ct-pipeline:before-parallel-20261120`.
운영 frozen Compose와 DPAPI는 운영 복귀용이다. 분리리허설에 사용하지 않는다. 원래 Windows 로그인 외에서 DPAPI복호화 가능하다고 가정하지 않는다.

정식 검색 정확도·상품벡터 의미호환성·실물모바일·과거 고객timeout 원인은 여전히 별도 미확인이다. 기존AI OFF 성능평가와 이번 단일AI ON요청의 지연을 합치지 않는다. AWS/유료자원/외부배포 없음.
