# V1 검색·취향 안내 — 배포 전 보완과 실제 연결 검수

2026-11-24 KST. **배포 후보 구현·격리 실제 연결 검수 완료. Railway 및 로컬 시연본에는 미반영. 새 실제 AI 공급자 호출 0회.**

| 대상 | 판정 | 범위·제한 |
|---|---|---|
| 검색 조건·대체 안내 | 통과 | 고객용 A4 안내 1곳, 기술 코드는 접힌 상세. 필터·순위·완화·미해석 표현 분리 |
| 취향 저장·결과 시점 | 통과 | 미저장 기본값, 저장 중/실패/재저장, 서버 확정값, 이전 결과/갱신 결과 구분 |
| 실제 서비스 연결 | 통과 | 실제 Edge 앱→HTTP gateway→search/rec→전용 Redis. API 응답 재생 아님 |
| 검색 계산 전후 | 일치 | 사진 1장·문장 1개·결합 입력의 후보·순서·점수·해석 조건 정확히 일치 |
| 사진 실패·전송 재시도 | 통과 | 완료된 실패 1회, 내부 TCP 전송 장애 2회. 공급자 호출 수와 분리 |
| 배포 중간 상태 | 통과 | 구형 프런트/새 API, 새 프런트/구형 안내 필드. 실제 HTTP로 확인 |
| 390px·1600px | 통과 | 가로 넘침 없음, 버튼·포커스 확인. 데스크톱 전체 1440px 유지 |
| 검색 A4 실제 지연 | 미해결 | 기존 실제 공급자 timeout 기록 유지. 이번에는 AI 경계에서 오류 주입 |
| Railway 배포·운영 검수 | 미실행 | 현재 시연본·환경변수·원장·볼륨 보존. 이번 결과는 배포 후보 |

## 기준과 최종 구현

- 브랜치: `codex/v1-search-guidance-20261124`.
- 시작 HEAD: `3d7c21343c9a4484993f479af28f8238ae9b95d3`. 전달받은 `9c65b42c2cdd4752a66da09db3537f5047e89a9d` 이후 문서·검수 도구 커밋이 있었으며 그대로 이어갔다.
- **최종 구현 SHA: `32bd785b9f33b2d51cc17985e0b190395f8f3a1e`**. 이후 이 보고서 보관 커밋은 문서만 추가한다.
- 카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119`, 점수식·후보 수·페르소나·모델·공유3초·응답 예약0.6초·개별 생성5초·운영 한도를 유지했다.
- 기존 미커밋 `RAILWAY_DEMO_ADDENDUM_20261124.md/.json`은 바이트 해시가 시작 값과 같고 커밋에서 제외했다. 복구/demo/릴리스 태그, `data/index/current`, registry, 운영용 `frontend/dist/index.html`도 시작 해시와 같다.
- Compose에는 소스 bind mount나 자동 reload가 없고 프런트는 정적 이미지다. Docker 엔진이 꺼져 있어 운영 서비스를 자동 기동하지 않고 별도 프로세스 환경을 사용했다.

## 재현한 문제와 수정

| 재현한 문제 | 필요한 수정 | 파일 |
|---|---|---|
| 결과 상단과 처리 패널의 중복 A4 대체 안내, 기술 코드 노출 | 고객 문장은 상단 한 곳. `ai_interpretation` 등은 ‘대체 동작 상세’에 보존. 다른 저장소 장애의 대체 안내는 유지 | `SearchContext.tsx`, `TracePanel.tsx` |
| 검색 모드만으로 문장 전체가 벡터에 쓰였다고 추정 | Q4 `input_types/vector_inputs`와 Q5 실제 색인 사용을 함께 확인. 구형 응답은 추정하지 않음 | `search_engine/engine.py`, `searchGuidance.ts` |
| 결합 입력이 키워드로 대체됐는데 사진 반영 여부가 불명확 | 사진이 반영되지 않았고 검색어로만 찾았음을 표시 | `SearchContext.tsx`, `searchGuidance.ts` |
| 복원 응답보다 첫 추천이 먼저 도착하거나 실패한 편집값을 결과의 취향처럼 표시 | 복원 확인 후 첫 요청. 편집값·서버 확정값·결과 요청 시점 비율과 revision 분리 | `useApp.ts`, `state.ts` |
| 저장 성공 시 편집한 소수 비율이 남고 새로고침 후 다른 값처럼 보임 | 기존 서버 정규화 응답을 즉시 표시. 실제 97/0.6×5 입력→95/1×5, 98/0.4×5→100/0×5를 확인. 서버 계산은 그대로 | `useApp.ts` |
| 저장은 성공했지만 400ms 대기·결과 갱신 중 이전 결과가 새 취향처럼 보일 수 있음 | ‘저장 완료 · 이전 결과 표시 중 · 결과 갱신 중’으로 구분. 저장 실패는 검색 성공으로 지우지 않음 | `SearchContext.tsx`, `useApp.ts` |
| Redis 조회 실패로 기본 취향 결과가 반환돼도 저장된 취향으로 설명 | API `persona_source=default`면 기본 비율과 ‘저장된 취향 조회 실패 · 기본 취향 결과’를 표시 | `SearchContext.tsx`, `state.ts`, `useApp.ts` |
| 390px에서 중복 설명이 상품을 밀어냄 | 중복 문장 삭제, 입력 사용 설명 접기, 기존 취향 버튼을 같은 행에 배치 | `search-context.css` |

SPEC 5.7의 표시 계약에 먼저 보완했고, 새 정책·API 입력·점수 계산은 추가하지 않았다. 이번 gateway 앱 코드는 변경하지 않았다. 이전 구현의 최초 사진 실패 전달 수정은 그대로 검수했다.

## 실제 연결 환경과 결과

**API 응답을 재생하지 않았다.** 전체 React 앱의 요청이 실제 FastAPI gateway/search/rec와 실제 Redis에 도달했다. Redis는 새 전용 `127.0.0.1:16389`, `guidance-integration:` namespace, 128MB/AOF로 구성했다. Ubuntu 공식 패키지를 작업 폴더에만 풀어 실행한 Redis **8.0.5**이며 운영 **7.4**와 버전이 다르다. 시스템 Redis 설치·운영 Docker 시작은 하지 않았다.

발행 데이터는 읽기 전용으로 재사용했다. 기존에 성공한 사진·텍스트 벡터 2개만 **시험 Redis**에 넣고 실제 AI gateway의 캐시 조회·벡터 검증을 거쳤다. A4 timeout과 사진 timeout/공급자 연결 오류는 AI 경계에서 주입했다. 한도 소진은 빈 시험 namespace에서 실제 원자적 예약과 상한0으로 발생시켰다. SDK 공급자 함수는 차단했고 운영 키·`.env`·운영 원장을 읽거나 복제하지 않았다.

MinIO는 실제 상품 썸네일 67개와 시험 업로드를 읽고 쓰는 로컬 어댑터다. 이 범위 밖 이미지 404는 시험 Redis의 image_error 이벤트로만 기록됐다. **새 MinIO E2E가 아니다.** 프런트 프록시는 투명한 localhost HTTP 어댑터로, 이번에는 Railway nginx/TLS/로그인을 재검수하지 않았다. 외부 폰트·네트워크는 차단했다.

### 동일 입력의 계산 비교

기준 앱 코드 `3d7c213…`를 별도 폴더에서 실행한 gateway/search와 수정 실행본을 같은 카탈로그·성공 벡터·시험 사용자 상태에 연결했다. 대상 `all`, 핏 `any`, 기본 취향, 빈 클릭/세션 조건, 검색 개인화 비중0.7을 사용했다. 시간·request_id·추가 안내 메타데이터는 비교에서 제외했다.

| 입력 | 모드 | 유사도순 상위 3개 ID | 전후 비교 |
|---|---|---|---|
| `카키 바지 주말 산책` | hybrid | `1343750`, `7122619`, `7415466` | 12개 후보·두 정렬·점수·parsed_query·personal_blend 정확히 같음 |
| `테스트 바지.png` | vector | `5339819`, `2383020`, `3792520` | 위와 같음 |
| 같은 사진+같은 문장 | hybrid | `4396927`, `5339819`, `7102724` | 위와 같음 |

이 표본의 Q6는 `filters={}`, `ranking={category_l1:pants, colors:[khaki]}`다. 따라서 바지·카키를 필수 필터라고 표시하지 않는다. ‘주말 산책’은 별도 조건 미해석으로 표시하며, Q4/Q5가 증명한 문장 벡터 사용은 접힌 설명에만 안내한다. 완화된 성별/계절, 남은 가격 필터, off 속성은 기존 계산과 관련 단위 검사로 확인했다. 모든 완화 조합을 실제 브라우저로 실행한 것은 아니다.

**새 사람 기준 검색 품질·만족도 평가가 아니다.** 사진1장·문장1개와 기존 성공 벡터의 제한된 비교다. 추천·코디 점수 모듈은 변경하지 않았으며, 추천 저장 연결과 코디 조작은 아래 실제 흐름으로 확인했다.

### 브라우저 저장·코디·실패 흐름

Edge `157.0.4341.60`, 새 프로필, service worker 차단, device scale1에서 확인했다.

- 한 사용자로 대상 men→핏 regular 선택→빠른 직접 비율 변경→실제 저장→결과 갱신→새로고침 복원을 확인했다. 대상·핏과 최종 서버 비율이 유지된다. 정렬 두 버튼만 바꿨을 때 저장 요청은 0회다.
- 저장을 느리게 하여 저장 중/저장 완료/아직 이전 결과 상태를 분리했다. 입력 포커스와 Escape 후 실제 취향 버튼 복귀는 기존 근거와 관련 회귀를 유지했다.
- 시험 Redis ACL에서 gateway의 HSET을 거부해 실제 저장503을 만들었다. 실패 안내→권한 복구→화면의 ‘취향 다시 저장’→실제 저장·추천 갱신·복원을 확인했다. 사용자 초안 비율이 서버 확정 결과처럼 표시되지 않는다.
- HGETALL 거부로 실제 기본 취향 대체 응답을 만들고 기본값 표시를 확인했다. 장애 제거 후 저장 취향이 다시 반환됐다. 지연된 복원 중 편집이 실패하는 경계 조건은 관련 hook 회귀로도 확인했다.
- 실제 사진 결과의 `5339819`를 고정하고 3개 코디의 고정 유지→2안 선택→상의 대안6개→교체를 확인했다. 표본 교체 합계 **167,300원**이 실제 상품 가격 합과 일치했다. 이 금액은 시험 시점 사례다.
- 사진 한도/timeout/공급자 연결 오류에서 최초 Q4 원인이 gateway와 화면까지 남았다. ‘사진 빼고 검색어 입력’은 `바지` 입력을 보존하고 포커스를 돌려준 뒤 실제 키워드 상품을 반환했다. 결합 입력 키워드 대체에는 사진 미반영 안내를 확인했다.

| 장애 조건 | 실제 내부 gateway→search 요청 | 실제 공급자 시도 | 판정 |
|---|---:|---:|---|
| 완료된 사진 한도 실패 | 1 | 0 | 최초 `ai_call_limit` 유지 |
| 완료된 사진 timeout | 1 | 0 | 최초 `timeout` 유지; AI 경계 주입 |
| 완료된 사진 공급자 연결 오류 | 1 | 0 | `provider_transport_or_server` 유지; AI 경계 주입 |
| 실제 내부 TCP 연결 강제 종료 | 2 | 0 | 1회 재시도(총2회) 유지, `X-AI-Allow`는 1→0, 키워드 성공 |

관측한 고유 응답116개 중115개가 호출0을 보고했고, 1개는 Redis 조회 불가로 `provider_calls=null/count_source=unavailable`이었다. 그 응답을 0으로 바꾸지 않았다. 별도 시험 원장 전수 조회의 예약값0, 공급자 함수 진입0, 테스트 네트워크 제한으로 **이번 실제 공급자 시도0**을 확인했다. 운영 원장 전후 수치를 측정했다는 주장은 아니다.

## 모바일 배치와 중간 배포 호환성

390×844, 기본 취향·같은 텍스트 조건의 첫 상품 상단은 **1114.42→984.50px**, 처음 보기까지 필요한 스크롤은 **270.42→140.50px**였다. 취향 버튼은 수정 후 y578~622/x277.55~361에 있어 초기 뷰포트 안에 있다. 두 화면 모두 가로 넘침0이다. 마지막 빌드의 저장 취향100% 표본은 첫 상품940.50px이며, 취향 요약 길이가 다른 표본이므로 위 전후 개선량에 섞지 않는다. 첫 상품이 초기 화면 안에 모두 보이는 것은 아니다.

1600×1000의 `.header-inner`, `main`, `footer`는 모두 border-box, width/max-width1440px, 좌우 padding48px, border0, bounding width1440px다. 내부 콘텐츠1344px이고 전체 박스를1344px로 줄이지 않았다.

실제 HTTP로 다음 순서를 확인했다. 구형 source snapshot은 `b1066da…`, 구형 정적 번들은 이전 검수에 보존한 시연 번들이며 각 파일 해시는 JSON에 있다.

1. 구형 frontend+구형 gateway+새 search: 12개 상품 표시.
2. 구형 frontend+새 gateway+새 search: 정상 상품 표시.
3. 새 frontend+새 gateway+구형 search: ‘필터·순위 구분 정보 없음’ 표시, 원문 벡터 사용을 추정하지 않음.

실제 Railway 재배포나 gateway 주소 변경 검수는 이번에 하지 않았다. 기존 자동회복 근거를 유지한다.

## 검사·실패 기록·A4 판단

- 프런트 전체 회귀 **75개 통과** 후 추가된 저장/복원 경계 수정은 관련 **34개 통과**로 확인했다. 두 수를 더하지 않는다.
- Python 관련 **29개 통과**: 검색 안내·오류 envelope·transport·search core·parallel AI. TypeScript `tsc --noEmit`, Vite 격리 빌드 통과.
- 최종 빌드 실제 연결 증분 브라우저11항목 통과. 앞서 완료한 검색 비교·저장 실패·코디·오류·호환성의 개별 증거를 재사용했으며, 중간에 중단된 전체 실행을 ‘전체 통과’로 바꾸지 않았다.
- 초기 회귀2개 실패와 실제 화면의 서버 정규화 불일치가 수정 근거다. 이후 저장 재시도 표본 및 초기 상태 준비 표본에서 Redis 저장 단계 wall time이 약253.5/266ms로 기존250ms 대기 제한을 넘겨503이 발생했다. 순수 Redis 서버 지연으로 단정하지 않는다. 해당 실패 원문을 보존했다. 기존 재연결 대기 뒤 수동 재저장/준비 확인으로 완료했으며 **제한 시간을 늘리거나 정식 성능 문제 해결로 기록하지 않았다.**
- 사진 연결 오류 한 표본의 `null` 호출 수 때문에 검수 도구의 ‘반드시 응답0’ 가정이 실패했다. 실제 원인은 유지되었고 내부 요청도1회였다. 도구를 독립 원장 확인으로 보완한 후 해당 경로를 확인했다. 위 미제공 응답도 보존했다.
- 일부 Windows asyncio 로그의 ConnectionResetError는 의도한 전송 끊기/브라우저 취소와 함께 보존했다. 실제 상품 반환 성공과 이 로그를 구분했다.

원시 텍스트 검수의 실제 ID는 **`8e164e54-bd07-4043-a3cf-9d185a5e4fa5`**다. `8e146e54…`는 기존 안내 보고서 전사 오류였으므로 그 문서에 정정 이력을 추가했다. 원시 응답과 기존 보완 JSON은 수정하지 않았다. 원문 파일 SHA는 `c154bd07cb1bf8a6bd8e16e84ee66b16e002ae4ec9f3c5bf8fe522acd1401e37`이다.

기존 실제 A3 약536ms 성공/A4 약2.329초 응답 헤더 미수신 기록과 병렬 시작 근거를 유지한다. 이번 A4는 오류 주입이므로 실제 공급자 지연 개선 증거가 아니다. 모델·시간 제한·운영 한도를 변경할 새 근거는 확보하지 않았다.

## 증거·재현·종료

- [선별 증거 JSON](V1_SEARCH_GUIDANCE_PREDEPLOY_20261124.json): 전체 구현 SHA, 전후 계산 해시, 번들·캡처 해시, 회차별 성공/실패, 보존·종료 기록.
- 원시 자료: `tmp/search-guidance-integration-20261124/`. `final-audit.json`, `regression-before.json`, `frontend-final.json`, `frontend-last.json`, 역할별 `.log/.jsonl` 및 모든 `browser-*/verification.json` 보존.
- [390px 수정 전](../tmp/search-guidance-integration-20261124/browser-1795507593844/mobile-before.png) / [수정 후](../tmp/search-guidance-integration-20261124/browser-1795507593844/mobile-after.png).
- [실제 저장 실패](../tmp/search-guidance-integration-20261124/browser-1795508011032/save-failed.png) / [코디 교체](../tmp/search-guidance-integration-20261124/browser-1795508011032/outfit-swapped.png).
- [구형 응답 안내](../tmp/search-guidance-integration-20261124/browser-1795508167305/old-api-response.png) / [최종 모바일](../tmp/search-guidance-integration-20261124/final-browser-1795509000513/final-mobile.png) / [기본값 대체](../tmp/search-guidance-integration-20261124/final-browser-1795509000513/redis-default-fallback.png).
- 마지막 검수 정적 자산: `assets/index-hz7l_I36.js` / `assets/index-CipJdMpd.css`. 운영 `frontend/dist` 대신 `tmp/search-guidance-integration-20261124/dist`에 빌드했다.
- 재현 도구: `tools/search_guidance_http_runtime.py`, `http_prepare.py`, `http_bridge.cjs`, `http_browser.cjs`, `final_browser.cjs`, `http_audit.py`는 모두 파일명 앞 `search_guidance_` 접두사를 사용한다. 보존 성공 벡터/이미지/기준 번들, Playwright+Edge, 발행 데이터, 전용 Redis가 필요하다. `http_prepare`는 기존 worker 기록이나 점유된 포트가 있으면 중단하여 덮어쓰기를 막는다. 새 회차에는 새 증거 디렉터리를 지정하고 테스트 전용 Redis를 준비해야 한다.
- 시험용 Python 프로세스14개(전후 비교용 7개 실행 인스턴스와 Windows 실행 래퍼), 포트19400~19407을 종료했다. PID·명령을 확인한 시험 Redis16389/PID455만 종료했고 AOF·업로드·실패 로그는 보존했다. Docker·Railway를 시작/중지하지 않았다.

## 반영과 역할별 복귀

이번은 **배포 후보**다. 원격 push·재배포·새 이미지·새 묶음·태그 갱신은 하지 않았다. 실제 반영 시 구현 SHA의 **search-engine→api-gateway→frontend** 순서를 사용한다. 이번 추가 앱 수정은 search/frontend지만 현재 Railway 대비 이전 안내 분기의 gateway 오류 전달도 필요하므로 세 역할을 함께 인계한다. Redis·MinIO·rec-models·dashboard·CT·simulator·AI 한도·인증/프록시는 변경 대상이 아니다.

아래는 기존 11/24 관측 배포 기록이며 이번에 새로 조회한 현재값이 아니다. 반영 직전 역할별 이전 성공 ID/이미지를 다시 고정한다.

| 역할 | 이전 성공 deployment | 기록된 소스 SHA |
|---|---|---|
| frontend | `b7531075-e05e-4292-a1af-dc5c1c416324` | `7f0126191a6006379bfe7bcfc31bc563cd94a762` |
| api-gateway | `54f83564-762b-4358-aaa1-eb74662ca8e0` | `08c268f00bfba3c33719852a98d90bce0fae6fa3` |
| search-engine | `2dfeda36-529a-48fc-a14b-a531960280fe` | `41e3601b4f3ddc6326d35350304215a6d121cafd` |

전체 앱 복귀가 필요하면 **frontend→api-gateway→search-engine** 역순으로 확인된 이전 성공 배포를 선택한다. 특정 역할만 문제가 있으면 그 역할만 되돌린다. 이미지가 보존되어 있지 않아 이전 소스로 재빌드할 경우 바이트 동일 재현은 별도다. **볼륨·사용자 취향·캐시·AI 원장은 복원하거나 초기화하지 않는다.**

v13은 데이터 복원 기준이며 이번 후보 및 이후 Railway 코드 변경을 포함하지 않는다. [기존 배포·복귀 문서](RAILWAY_DEPLOY_20261123.md), [시연 준비 정정](RAILWAY_DEMO_ADDENDUM_20261124.md), [이전 안내 검수](V1_SEARCH_GUIDANCE_20261124.md)를 함께 참조한다. 독립 Docker 이미지/Redis7.4 연결, 실제 Railway 반영 후 검수, 새 AI 공급자 응답, 실물 모바일·사람 기준 품질 평가는 남은 범위다.
