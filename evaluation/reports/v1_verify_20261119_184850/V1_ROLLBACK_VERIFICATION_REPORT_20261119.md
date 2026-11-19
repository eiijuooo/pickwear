# V1 복귀 상태 검증 — 2026-11-19

검증 회차: `v1_verify_20261119_184850`. 종료 증거 UTC: 2026-11-19T10:01:04.872561+00:00 (KST는 +9시간).
대상: 2026-11-18 11:11:16 KST 요청(turn `01a1ec6c-3202-7ad0-b9dd-9af762c3c62f`)의 답변 직후.
이번 작업은 검증만 수행했다. 앱 파일·SPEC·README·운영 설정·운영 서비스는 수정/복구하지 않았다.

## 최상단 판정

| 대상 | 판정 | 현재 근거와 한계 |
|---|---|---|
| 1. 목표 시점 연결 | 정상(프런트 번들), 미확인(전체 소스) | 당시 turn의 CSS 수정·빌드·반영 명령과 당시 번들 SHA가 현재와 연결된다. 145개 전체 소스 기준은 Nov19 수집이라 Nov18 전체 파일의 독립 원본은 아니다. |
| 2. 활성 소스 V1 동일성 | 정상(145개 기준 대조), 미확인(완전한 시점 동일성) | 145/145 일치, 누락/해시 불일치0. V2 활성 경로 분리 확인. 해당 필터 밖 파일까지 원본 동일로 확대하지 않음. |
| 3. 실행 이미지·마운트·실제 번들 | 정상(보존 실행본 비교) | 운영9개 동일 ID/이미지/시작시각. 현재 HTML/JS/CSS=컨테이너=당시 SHA=기존 dist. 재빌드 없음. 역할별 이미지 안 일부 파일과 host 차이는 아래 분리. |
| 4. 1440px 박스 모델 | 정상(정적 계산), 미확인(실측) | `.header-inner`, `main`, `footer`: border-box/max-width1440/padding48+48. 내부1344. 브라우저 bounding rectangle·390px 전체 overflow는 이번 미실측. |
| 5. 문서 내용/바이트 | 일부 미확인 | README3개 원본 기준 해시 일치, 5개 기록 기반 내용 복원. SPEC 원본 바이트 및 12.6의 잘린 끝부분은 미확인. |
| 6. 데이터·설정·원장 | 정상(측정 범위), 미확인(전체 Redis 과거 동일성) | 보호32개·processed10420개·.env/registry/current 일치. 시작/종료에 관찰된 AI 원장5키 차분0. 과거 전체 Redis 스냅샷 없으므로 사용자 상태 전체 동일 주장 안 함. |
| 7. 기능 검증 | 정상(격리 API/관련8테스트), 미확인(실제 화면) | 실제 V1 이미지의 격리 HTTP27요청, 아래 계약 검증. 화면·키보드·실물 모바일·사진 표시 미확인. |

**결론:** 현재 제공되는 실행본과 프런트 번들은 요청한 V1 목표의 확인 가능한 증거와 일치한다. 그러나 모든 소스·문서·화면이 당시와 완전히 동일하다고 단정할 근거는 부족하다. 추가 복구는 하지 않았다.

## 1. 역사적 기준과 145개 해시

- `history_connection.json`: 실제 target turn 시작/완료 epoch, 명령 이력. 목표 turn은 11:11:16 시작, 11:17:25 KST 완료. 스타일 max-width1344→1440, 테스트·README 정정, frontend 빌드/기동이 그 답변에 포함됐다.
- 당시 `frontend_box_model_20261118/final_verification.json`의02:15:59Z 번들 SHA와 이번 HTTP 바이트가 모두 같다. 따라서 '1344 오수정본'을 검증 기준으로 삼지 않았다.
- `design_revision_20261119_before_hashes.json`은 다음 날 설계 개정 전 목록이다. 해당 설계 turn은 epoch1795072327에 시작했다. 파일 mtime으로 목표 시점 동일성을 인정하지 않는다.
- `source_comparison.json`에 기준파일 자체 SHA,145개 예상/현재 SHA 및 제외62개를 보존했다. 필터는 `.py/.ts/.tsx/.css/.json/.yml` + data 제외다. 모든 소스 전체나 문서·잠금파일 전체를 포괄하지 않는다.
- `active_paths.json`에 이 목록에 없는 현재 코드·도구를 따로 열거했다. 목록 밖이라는 이유만으로 V2 추가라고 판단하지 않는다. 복구 도구 및 `tests/test_v1_recovery.py`처럼 목표 이후 추가된 자료는 역사적 V1 소스와 구분한다.
- 현재 root는 운영 `/data/index`, `/data/processed`, `.env`, reports의 실제 bind source와 연결된다. Python 서비스 코드는 host bind가 아닌 이미지 내 `/app`이다. 프런트도 이미지 안 정적 번들을 제공한다.

## 2. V2 분리·보관

- `displaced.json`: 이관한16개 논리 경로가 활성 위치에서 모두 없음. pre-rollback tar의 각 파일과 displaced 현재 바이트 대조. 불일치0.
- tar SHA가 rollback_result의 SHA와 일치한다. 이것은 **복귀 전 혼합 상태**를 보관한 것으로 V1 원본 증명이 아니다.
- 활성 서비스 코드/진입점/Compose의 V2 import·파생 빌드 참조 검색 결과0. 새 테스트 실행은 두 명시 모듈만 수집하여 displaced 테스트가 섞이지 않았다.
- 운영 마운트는 displaced/candidate를 가리키지 않는다. 후보 데이터와 과거 보고서는 삭제하지 않았다.
- `docs/ACTIVE_VERSION.md`는 새 복귀 안내다. SPEC 제목의 '설계 명세서 v2'는 기존 문서 제목이므로 미배포 V2 활성 증거가 아니다.

## 3. 운영 실행 서비스

아래는 실행 중9개다. `runtime.json`에는 별도로 같은 프로젝트 라벨의 과거 exited 컨테이너도 보존했다. 과거 종료 컨테이너를 현재 운영 불일치로 집계하지 않는다.

| 서비스 | 현재 이미지 ID | 기준 이미지 | 상태/health | 시작 UTC | 재시작 수 | 진입점 | 마운트 |
|---|---|---|---|---|---:|---|---|
| frontend | `sha256:6329bd18a8810c5ceabfbf31d52c6893578316290031e0e14654da4519dc87f7` | 동일 | running/healthy | 2026-11-18T02:15:09.86658059Z | 0 | `/docker-entrypoint.sh nginx -g daemon off;` | 없음 |
| api-gateway | `sha256:40c8286d4615be9e5596feda0c83ee1c1e45110a23c57a2d63a5054331789e86` | 동일 | running/healthy | 2026-11-17T22:25:09.961975358Z | 0 | `python -m uvicorn api_gateway.app:app --host 0.0.0.0 --port 8000` | /data/index ← C:\Users\오하은\Documents\ChatGPT\pickwear\data\index (ro); /data/processed ← C:\Users\오하은\Documents\ChatGPT\pickwear\data\processed (ro); /app/.env ← C:\Users\오하은\Documents\ChatGPT\pickwear\.env (ro); /app/evaluation/reports ← C:\Users\오하은\Documents\ChatGPT\pickwear\evaluation\reports (ro) |
| rec-models | `sha256:94088c27a84ba6901d8aa4a9c7148412b4b76f102414609f331fe0c8b09882c2` | 동일 | running/healthy | 2026-11-17T22:24:58.993247894Z | 0 | `python -m uvicorn rec_models.app:app --host 0.0.0.0 --port 8003` | /data/index ← C:\Users\오하은\Documents\ChatGPT\pickwear\data\index (ro); /data/processed ← C:\Users\오하은\Documents\ChatGPT\pickwear\data\processed (ro) |
| dashboard | `sha256:4d73daa81ca2dedcfbf16b0cb2566dba78e323f3dcf5f016cfc54ee8372ada75` | 동일 | running/healthy | 2026-11-17T13:48:44.577828026Z | 0 | `python /app/common/operator_start.py streamlit run dashboard/streamlit_app.py --server.address=0.0.0.0 --server.port=8501 --browser.gatherUsageStats=false --server.enableStaticServing=true` | 없음 |
| ct-pipeline | `sha256:fccfcbeea0b4475083b33d0199725127883bd9afb4cb5c369e1c998a454c9cce` | 동일 | running/healthy | 2026-11-17T13:03:52.429809276Z | 0 | `python /app/common/operator_start.py python -m ct_pipeline.monitor` | /app/data/processed ← C:\Users\오하은\Documents\ChatGPT\pickwear\data\processed (ro); /app/evaluation/reports ← C:\Users\오하은\Documents\ChatGPT\pickwear\evaluation\reports (rw); /app/data/index ← C:\Users\오하은\Documents\ChatGPT\pickwear\data\index (ro) |
| simulator | `sha256:75719cce968d3af9cfa7bb5b30e63de5ebf242dbb1227c534394c87228a08c77` | 동일 | running/healthy | 2026-11-17T11:13:19.500129747Z | 0 | `python -m simulator.main serve` | /state ← C:\Users\오하은\Documents\ChatGPT\pickwear\data\runtime\simulator (rw) |
| search-engine | `sha256:8e9d3ccdd0891e23952f4aae011cbc3d4bd15f8e366270cb5d6ea4498efb03f4` | 동일 | running/healthy | 2026-11-17T10:46:22.12756539Z | 0 | `python -m uvicorn search_engine.app:app --host 0.0.0.0 --port 8002` | /data/index ← C:\Users\오하은\Documents\ChatGPT\pickwear\data\index (ro); /data/processed ← C:\Users\오하은\Documents\ChatGPT\pickwear\data\processed (ro); /app/.env ← C:\Users\오하은\Documents\ChatGPT\pickwear\.env (ro) |
| redis | `sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe` | 동일 | running/healthy | 2026-11-16T16:27:22.177385543Z | 0 | `docker-entrypoint.sh redis-server --appendonly yes` | /data ← pickwear_redis_data (rw) |
| minio | `sha256:b706300e9994b92f0f28e25211150ee4f1f1e81ca68bcaca3d4ffa77775e2924` | 동일 | running/healthy | 2026-11-16T16:27:21.935982535Z | 0 | `minio server /data --console-address :9001 --quiet` | /data ← pickwear_minio_data (rw) |

- baseline 이미지 전체 ID는 `runtime.json`의 expected_image에 따로 보존.9개 모두 같음. 종료 확인에도 동일 컨테이너·시작시각·restart count 유지.
- `containers.inspect.dpapi`의 원래 마운트를 메모리에서 복호화하여 대조했다. gateway는 배열 순서만 달랐다. source/target/type/rw는 동일하다. manifest의 `/data/recovery/.../catalog`/`__RESTORE_ROOT__`는 복원 계획용 치환 경로라 실제 원래 마운트와 혼동하면 안 된다.
- uvicorn `--reload` 없음. Streamlit은 자체 파일 변경 감시가 있을 수 있으나 host 앱 소스 마운트가 없고 이미지 소스는 그대로다.
- gateway/search/rec `/health`: 모두 `v20261116-0441`;10410 전체/10246 서비스/10229 벡터/17서비스 벡터미보유. frontend는 같은 gateway의 버전을 사용한다. Redis/MinIO는 카탈로그 로더가 아니므로 직접 로드 버전은 해당없음. dashboard/CT/simulator의 실제 사용자 작업별 버전은 이번 읽기만으로 모두 검증한 것은 아니다.
- 운영 AI ON 유지, gemini-3.1-flash-lite/MINIMAL, gemini-embedding-2, 로컬 사용 원장과100/200/UTC일일300 한도 유지. 비밀값 미출력.
- 역할별 runtime archive 293파일 해시 항목을 현재 컨테이너에서 재계산: 불일치0. **host와의 차이**는 다음과 같으며 이전 recovery manifest에도 있던 차이이다. 배포 역할에서 쓰지 않는 복사본도 포함된다. 이번 복귀로 새로 생긴 장애라고 판단하지 않는다.
- api-gateway: api_gateway/README.md
- ct-pipeline: api_gateway/README.md, api_gateway/app.py, api_gateway/service.py, rec_models/app.py
- simulator: common/operator_client.py
- search-engine: common/operator_client.py, rec_models/app.py, rec_models/recommend_service.py
- MinIO 원래 이미지 ID는 현재 실행 중이나 로컬 이미지 저장소에서 사라졌던 이력이 있다. 복구용 rootfs 파생 이미지 ID는 원본과 다르다. 현재 원래 서비스 동일성과 향후 원본 이미지 재생성 가능성은 별개다.

## 4. 프런트와 폭

`bundle.json`: index.html, index-BC39QcHU.js, index-DVhntZut.css의 당시SHA/현재컨테이너/현재HTTP/기존dist 일치. index의 참조 자산을 실제 내려받았다. 서비스워커 등록 코드/개별 브라우저 캐시의 실행 내용은 별도 화면에서 측정하지 않았다.

전체 border-box 최대1440, 좌우padding48, border0, margin:auto, width:auto이다. viewport1440이면 content1344/start48, viewport1920이면 전체1440/start288이다.390에서는 padding16 규칙으로 outer390/content358이라는 **정적 계산**이다. 카드·이미지·패널을 포함한 실제 전체 문서 overflow 및 bounding rectangle은 미확인. 새 빌드는 수행하지 않았다.

## 5. 문서별 근거

| 문서 | 분류 | 근거/한계 |
|---|---|---|
| SPEC.md | 일부 구간만 확인 | 12.6 끝은 v8 보완; 원본 바이트 해시 없음 |
| README.md | 기록 기반 내용 복원 | 보관된 개정 전 파일의 안내문 역적용과 내용 일치; 원본 바이트 동일 미확인 |
| frontend/README.md | 기록 기반 내용 복원 | 보관된 개정 전 파일의 안내문 역적용과 내용 일치; 원본 바이트 동일 미확인 |
| api_gateway/README.md | 기록 기반 내용 복원 | 보관된 개정 전 파일의 안내문 역적용과 내용 일치; 원본 바이트 동일 미확인 |
| search_engine/README.md | 원본 해시 일치 | Nov19 기준 해시까지 일치 |
| rec_models/README.md | 원본 해시 일치 | Nov19 기준 해시까지 일치 |
| dashboard/README.md | 원본 해시 일치 | Nov19 기준 해시까지 일치 |
| evaluation/README.md | 기록 기반 내용 복원 | 보관된 개정 전 파일의 안내문 역적용과 내용 일치; 원본 바이트 동일 미확인 |
| tools/README_DEPLOY.md | 기록 기반 내용 복원 | 보관된 개정 전 파일의 안내문 역적용과 내용 일치; 원본 바이트 동일 미확인 |

- 원래 연속 출력의 관측된 4구간을 CRLF 정규화 후 현재 SPEC에서 직접 대조했다(`spec_segments.json`).12.6/12.7 제목 각1회, 코드 fence64개, 경계 문장이 잘린 채 이어진 형태는 확인되지 않았다.
- 그러나 잘린12.6 나머지9줄 범위는 v8 보완으로만 확인된다. 줄 수360 일치나 전체1556줄을 원문 동일성 증명으로 사용하지 않는다.
- 12.6에는 '슬라이더6개' 표현이 남아 있고 현재 API/레지스트리는 동적4개다. 이번에 원문을 고쳐 일치시켜서는 안 되므로 기존 문서 한계로 기록한다.
- README5개는 보관된 개정 직전 파일에서 실제 삽입 안내문만 제거했을 때 내용이 같음을 재확인했다. 이것이 원래 바이트 해시 확보를 대신하지는 않는다.

## 6. 격리 기능 검증과 실패 기록

운영 사용자 상태를 바꾸지 않도록 `pickwear-v1-verify-184850` 프로젝트를 새로 사용했다. 운영 이미지 ID 고정, catalog/processed readonly, 별도 시험 Redis(tmpfs), 별도 빈 MinIO(tmpfs), 시험용 .env(운영 키·토큰 복사 없음), AI OFF/세션0/일일0. search/rec는 internal 네트워크에만 연결했다. 호스트 관측이 필요한 frontend/gateway/dashboard만 별도 local-access 네트워크+127.0.0.1 포트를 사용했다. 운영 네트워크·named volume 공유 없음.

시험 준비에서 UTF-8 실행옵션 누락, MinIO 경로를 `/usr/bin`으로 가정한 오류, internal 네트워크의 호스트포트 미제공이 있었다. 시험 스크립트/Compose만 새 파일로 보완했다. 실제 MinIO 경로는 `/usr/local/bin/minio`. 운영 서비스 결함으로 집계하지 않는다. 시험 MinIO는 빈 저장소이며 gateway 초기화 시 bucket 준비가 없어서 health의 minio=false다. 운영 MinIO health는 true였다. 이미지 복원/재수집/전체 객체 검사는 하지 않았다.

| 확인 범위 | 결과 | 근거 |
|---|---|---|
| 취향 비율만 저장·대상/핏 보존 | 정상(API) | women/over 유지, features 재조회 |
| 명시적 all/any 해제 | 정상(API) | all/null 반환 |
| 추천·검색 두 목록 | 정상(API) | 실제 published 상품/점수/trace; keyword AI OFF 경로 |
| 일반 코디 | 정상(API) | 실제 세트 반환, 예산 이하 |
| top/bottom/outer 각각 고정 | 정상(API) | 세 반환안에 해당 anchor와 locked 유지 |
| 슬롯 교체·더보기 | 정상(API) | 실제 item_id 제외 목록과 교집합0 |
| 대안 소진 | 정상(API) | exclude누적 후 빈대안 반환 |
| 예산 부족→복원→재조합→교체 | 정상(API) | 같은 시험 사용자, 원래 anchor 유지 |
| 처리 과정/점수분해 | 정상(API) | 원시 응답의 trace·set_score·구성 점수 보존 |
| 관리 API | 정상(API) | 격리 admin/catalog,stats 인증된200 |
| 고객·관리 실제 화면, 세트 탭 조작 | 미확인 | 브라우저 조작 중 사용자 입력 감지로 중단 |
|390px·Escape·포커스·새로고침 UI복원|미확인|API/정적 계산으로 화면 통과 대체 안 함|
| 실물 모바일·사진 표시 | 미확인 | 기기 검수/객체 이전 미실행 |

`isolated_http.jsonl`27요청의 실제 입력·request_id·catalog_version·응답·trace·시간을 보존했다. `isolated_checks_connected.json`19검사 통과. `isolated_checks_remaining.json`28검사 중1개는 잘못된 시험 기대값 때문에 false였다: error='budget_shortfall'을 기대했지만 V1은 HTTP200/`budget_shortfall` 객체/빈sets 계약이다. 원시 실패는 그대로 두고 `flow_contract_correction.json`에 실제 계약상 정상임을 별도 기록했다. 서비스 코드를 수정하지 않았다.

컴퓨터 사용 스킬로 창 상태를 읽었지만 새 검수 탭 입력에서 `user input was detected in this window; call get_window_state before continuing`가 발생해 입력을 중단했다. 차단 우회·반복 없음. 새 화면 캡처는 없고 과거 캡처를 현재 검수로 사용하지 않았다.

관련 unit tests는 `tests.test_gateway_rules`5개(온보딩규칙,캐시,노출기록주체,대체제약,내부재시도), `tests.test_frontend_reference`3개(박스계산) 합8통과/실패0/skip0. 외부DNS/연결 차단, Windows asyncio loopback만 허용. `related_tests.txt`를 확인한다. 과거 socketpair 차단으로 실패한 기록은 그대로 유지했다. 전체 프런트/전체 서비스 테스트라고 표현하지 않는다.

시험7개는 검증 후 stop만 실행했다. 운영9개는 그대로이며 볼륨 삭제를 하지 않았다. 시험 tmpfs 상태는 중지 후 사라지므로 원시 요청/응답을 증거로 남겼다. 시험을 다시 켜는 것은 별도 검수이며 원래 V1 복구를 재실행하는 명령이 아니다.

## 7. 보존과 한계

- 보호32개(원천20·발행/current12), 공유processed10420개: 실제 SHA 대조 모두 일치. current/registry/.env 해시 동일. source145 및 문서9개는 이번 시작→종료에도 변경0.
- `pre-rollback-files.tar`와 displaced 파일 보존. 기존 보고서 수정 없음. 새 파일은 이 회차 디렉터리 안에만 생성했다.
- 실제 공급자 요청을 이 작업에서 시작한 횟수0. 격리 HTTP 응답 provider_calls 합0, 시험 Redis 공급자 카운터키없음. 운영에서 시작/종료 측정한 세션/일일5키 차분0. `metrics:ai_calls:A3/A4/A5`는 종료값만 있어 해당 지표의 구간차분은 null로 기록했다. 없는 키를0으로 채우지 않는다.
- 전체 과거 사용자 피처·밴딧 값의 전후 기준은 없어 완전한 byte equality는 미확인. Redis 복원/FLUSH/사용자/AI원장 쓰기 명령은 운영에 실행하지 않았다. health GET의 접근로그·지연 관측은 생길 수 있다.
- 원천 DB 열기/수정, 상품 재수집, 파이프라인/재발행,벡터재생성,학습,배포,Git작업 없음.
- 과거 추천timeout, A4신규검색 공유3초 동시성공 제한, 과거벡터 모델미검증을 이번 복귀로 해결했다고 하지 않는다.

## 8. 실행 명령·증거

모든 검증 스크립트는 이 폴더에 있다. Python은 `.\.venv\Scripts\python.exe -B -X utf8 <script>`로 실행했다.
- verify.py: 파일/프로세스/HTTP. 과거 exited컨테이너에 docker exec 시도하다 중단한 부분은 runtime_detail.py에서 실행 중9개만 대상으로 후속 확인.
- runtime_detail.py: DPAPI 원래inspect와 runtime소스/카운터 읽기.
- prepare_isolation.py, compose*.json: 격리 준비; 최종 compose-host-access.json. `docker compose --env-file <이폴더>/.env -f <이폴더>/compose-host-access.json up -d --no-build` (운영과별도 프로젝트).
- flows_connected.py, flows_remaining.py: 시험API. 운영 BASE_URL 사용없음.
- test_readonly.py, document_audit.py, finalize.py: 관련 검사와 종료 대조.
- `docker compose --env-file <이폴더>/.env -f <이폴더>/compose-host-access.json stop`: 시험만 중지.

## 9. 필요한 후속 결정

이번에 앱 결함을 확인해 임의수정한 내용은 없다. 문서/완전시점동일성은 원본 자료가 추가로 있어야 증명할 수 있다. 기존 '145개=당시 전체 동일' 표현은 범위를 좁혀 해석해야 한다.
화면 수동 확인은 격리환경을 별도 승인된 검수 때 다시 준비한 뒤 고객 서랍/비율복원/세트탭/390px키보드, 관리6탭을 확인해야 한다. 현재 중지한 시험 주소를 정상 접속 URL로 안내하지 않는다. 운영3000/8501 접근 자체는 사용자 노출기록이 생길 수 있다.
**추가 복구·기능수정·Git업로드는 수행하지 않고 여기서 종료한다.**
