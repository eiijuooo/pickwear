# V1 검색·취향 안내 — Railway 반영 및 외부 사용자 검수

2026-11-24 KST. **기존 production에 반영 완료. 새 viewer 브라우저에서 고객 흐름 통과. 신규 AI 공급자 호출 0회.**

- 고객: <https://frontend-production-4a46f225.up.railway.app>
- 관리자: <https://dashboard-production-c9bab703.up.railway.app> — 별도 운영자 인증, 고객 계정 접근 불가.
- 실행 코드: **`5498e378e5a3c517523258e5855fab54bc1c4064`**, 브랜치 `codex/v1-search-guidance-20261124`.
- 기존 프로젝트 `pickwear-v1-demo-20261123` / production / `asia-southeast1-eqsg3a`.
- 카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119` 유지.

| 대상 | 판정 | 실제 범위 |
|---|---|---|
| 신규 사용자·Redis 장애 구분 | 통과 | 정상 기본값과 실제 피처 조회 실패 trace를 구분하도록 마지막 표시 결함 수정 |
| 첫 저장·결과 갱신·새로고침 | 통과 | 실제 배포 Docker 실행본과 Redis **7.4.12**, 신규 사용자 첫 저장 200, 재시도 없이 복원 |
| gateway 단독 복귀 호환 | 통과 | 격리 실제 HTTP의 새 프런트+구형 gateway+새 search, 후보·순서·점수 일치 |
| 세 역할 순차 배포 | 통과 | search→gateway→frontend, 각 단계 SUCCESS 뒤 고객 HTTPS 검색 확인 |
| 제공 HTML·JS·CSS | 일치 | 검수한 격리 빌드와 실제 외부 응답의 파일명·SHA-256 일치 |
| 외부 고객 흐름 | 통과 | 인증, 실제 상품 이미지, 키워드·안내, 두 정렬, 취향 저장·복원, 사진 캐시, 고정·세트·교체·합계 |
| 관리자 경계 | 통과 | 고객 `/api/admin/stats` 404, 관리자 익명/고객 계정 401, 운영자 6탭·실제 데이터 읽기 |
| 새 사진·새 AI 생성 | 현재 불가 | 임베딩 3/3·생성 4/4, 잔량 각각 0. 기존 성공 캐시만 재사용 가능 |
| 멘토의 실제 별도 PC | 미실행 | 로컬 서버·기존 로그인·취향에 의존하지 않는 새 Edge 프로필로 외부 HTTPS 검수. 멘토 PC 자체는 직접 조작하지 않음 |

## 마지막 재현과 수정

시작 HEAD는 `97abc1aaa0039a231b35fb82df0a4d74932ef135`, 기존 구현은 `32bd785b9f33b2d51cc17985e0b190395f8f3a1e`였다. 기존 미커밋 시연 문서 두 개를 그대로 두고 같은 작업 브랜치에서 진행했다.

`persona_source=default`는 **저장한 적 없는 정상 사용자도 반환하는 값**이다. 이전 표시가 이 값과 클라이언트 저장 상태만으로 조회 장애를 추론하는 문제를 재현했다. SPEC 5.7을 먼저 명확히 하고 `frontend/src/SearchContext.tsx`에서 실제 `features` 단계의 `source=fallback`·`status=fallback`이 함께 있는 경우에만 장애 안내를 표시하도록 수정했다.

- 정상 신규 사용자: `기본값(미저장)`·`취향 미설정`.
- 실제 피처 조회 실패: `기본값(임시 적용)`·`취향 조회 실패 · 기본 취향으로 임시 표시`.
- 추천 캐시·노출 기록 등 다른 Redis 단계의 실패만으로 취향 조회 실패를 추정하지 않는다.
- 필터·순위 신호, 모델·시간 제한·점수식·후보 수·카탈로그는 변경하지 않았다.

관련 회귀는 수정 전 **15개 중 2개 실패**, 수정 후 관련 프런트 **37개 통과**, TypeScript 검사·격리 Vite 빌드 통과다. 기존 전체 75개 및 Python 29개 검수는 [이전 배포 후보 보고서](V1_SEARCH_GUIDANCE_PREDEPLOY_20261124.md)를 재사용하며 이번 실행 수에 합산하지 않는다.

기존 보고서에서 `persona_source=default` 자체를 조회 실패 표시 근거로 설명한 부분은 이번 문서가 정정한다. 이전 보고서·원시 실패 증거는 수정하지 않았다.

## 격리 연결과 기존 저장 503의 범위

최종 격리 검수 6항목을 실제 Edge→HTTP gateway/search/rec→시험 Redis로 확인했다. API 응답 재생이 아니다. Redis ACL에서 실제 `HGETALL`을 거부하여 피처 조회 실패를 발생시켰고, 공급자 함수는 차단했다.

- 정상 새 사용자와 실제 조회 실패 화면을 각각 확인.
- 새 프런트+구형 gateway+새 search에서 12개 결과와 후보·두 정렬·점수의 동일성 확인.
- 구형 gateway+구형 search에 안내 분류 필드가 없으면 `필터·순위 구분 정보 없음` 표시.

로컬 Docker 엔진은 꺼져 있었으므로 시연 서비스를 자동 시작하지 않았다. 격리는 기존 Redis **8.0.5** 프로세스 환경을 사용했다. 이전 회차 첫 저장 503은 그 환경의 실패 기록으로 유지하며 원인이 해결됐다고 소급 판정하지 않는다.

대신 반영 후 **실제 Railway Docker 실행본/Linux Python 3.12.16/Redis 7.4.12**에서 서로 다른 신규 사용자 2명의 첫 저장을 관찰했다. 두 요청 모두 200·stored=true, 재시도 0회였다. 브라우저 HTTP 관측은 각각 약 **177ms, 234ms**였다. 최종 사용자의 저장→결과 갱신→새로고침 복원까지 통과했다. 이는 소수 기능 표본이며 정식 성능 평가나 지연 원인 해결의 증명이 아니다.

## 실제 순차 반영

직전 성공 배포·이미지·서비스 설정·변수 해시·7개 볼륨 연결을 `pre-deploy.json`으로 고정했다. 원격에 보관한 구현 SHA에서 필요한 160개 파일만 `git archive`로 추출해 배포했다. `.env`, 데이터, 캐시, 개인 백업은 업로드하지 않았다.

| 역할 | 새 SUCCESS 배포 ID | 실제 이미지 digest |
|---|---|---|
| search-engine | `4a8cf578-66d6-46fa-a908-3bfe4ef3366f` | `sha256:fe45cfa32638e48a44fb9f249a63fb0f13faa71f7051eb9e2c2c309291f6a9bd` |
| api-gateway | `af8885a2-910b-449e-8bf4-acb5006ec03d` | `sha256:ccb958a1d8ce0a245be5716a71ae1d37f10316e8937b24636509037efd58d2b0` |
| frontend | `9028fa64-cf43-4295-8a45-5085331c4955` | `sha256:fc6e24192da51b4927d0d0551498617d6a3347b9e00b7ec4fa644962d2ad1c17` |

각 단계의 준비와 검색 확인 후 다음 역할로 진행했다. 각 검색 응답은 200·12개·추가 공급자 호출 0회였고 Q6 조건 정보가 있었다. 단계별 request_id는 search `9b3d2f83-a53a-4088-baad-286b4921a594`, gateway `c606c0e8-4ece-4255-9e5b-398ddb87a2c5`, frontend `812f9c6a-d904-40de-ac7f-30f01f444e22`다.

Backend 파일의 실행 중 SHA-256을 추출한 커밋 파일과 대조했다. 프런트 nginx·인증·프록시 설정은 유지하고 정적 앱만 갱신했다. 실제 HTTPS 자산:

| 파일 | SHA-256 |
|---|---|
| `index.html` | `67f5af42f8e5642f92d1593f73c2030ac46b54283e1479018defd8220395c8ac` |
| `assets/index-vdO_qCeV.js` | `e46597c6120114eccbebdb7110841efba1b61ba193dbb89ed0f8bd0f524ddff3` |
| `assets/index-CipJdMpd.css` | `d4ac3d12f426e223f8859909a4b2477b7e130618b06f28d70beef3a0f40c1ded` |

gateway에는 이전 안내 분기의 사진 최초 오류 전달도 함께 반영됐다. 기존 search 실행본에 있던 `common/ai_audit.py`·`common/ai_errors.py`의 허용된 오류 진단도 gateway 이미지에 맞춰졌다. 이 변경은 새 AI 호출·모델·시간 제한 변경이 아니다.

## 새 viewer의 실제 외부 흐름

Edge 157.0.4341.60의 새 headless 프로필, CSS 1600×1000, 기존 세션/쿠키/사용자 상태 없이 시작했다. 앱 데이터로는 새로운 검수 사용자 ID만 부여했다. 실제 HTTPS 응답을 사용하고 API 대역·응답 재생을 넣지 않았다. 허용된 요청 외 네트워크는 차단하도록 설정했으며 최종 실행의 예상 밖 차단은 0건이었다.

1. 익명 401 → viewer 인증 후 실제 상품 카드·사진 표시. 정상 신규 사용자에게 장애 안내 없음.
2. `바지` 검색 → 12개. `필수 조건: 추가 조건 없음`, `순위에 반영: 바지`. 벡터 호출 한도로 키워드 경로를 사용했으며 공급자 호출 0회. 유사도순·개인화순 전환은 취향을 저장하지 않음.
3. 결과의 `취향 바꾸기` → 가성비형 100% → 첫 저장 200 → 결과 갱신 및 `저장 완료`.
4. 새로고침 → Redis의 `persona_source=stored`, `{value:100}`과 화면의 가성비형 100% 복원. 0% 항목 생략은 기존 저장 계약이다.
5. 원본 `테스트 바지.png` → 실제 A3 성공 캐시 → vector 검색 12개·상품 사진. 유사도순 ID와 순서는 11/23 Railway 기록의 12개와 모두 일치. 새 사진 일반화/사람 기준 품질 평가는 아니다.
6. 상품 `5339819` 바지 고정 → 3개 코디 반환, 각 세트의 고정 상품·가격 합계 일치 → 2안 선택 → 비고정 상의의 실제 교체 대안 반환.
7. 상의 `3435636`으로 교체 → 바지 `5339819` 유지, **21,890 + 88,200 + 76,890 = 186,980원**, 예산 200,000원·잔여 13,020원 표시.

최종 고객 실행은 **18항목 통과, API 실패 0건**이다. 관리자 실행은 별도 새 운영자 프로필에서 **12항목 통과**: 익명/고객 인증 차단, 6탭, 원천10,410·서비스10,246·색인10,229 표시, 현재 카탈로그의 기존 평가 리포트 표시. 관리자 실행 버튼·CT·시뮬레이터는 누르지 않았다.

실제 저장 request_id `9c0ef66a-d397-4bdc-8220-4528500da6f3`, 사진 `d8b605bd-be5b-4b8a-9c9a-930c74d068e8`, 코디 `084fbaae-609a-4721-b0f6-49d56ab18775`, 교체 `6066d52d-f25f-4c0f-88cc-363d37a8a921`.

## 멘토 전달 범위와 AI 제한

고객 주소와 **viewer 계정의 기존 암호를 별도 안전한 경로**로 전달하면 된다. 암호·API 키는 이 문서와 발표자료에 넣지 않는다. 로컬 서버 시작·SSH·관리자 토큰은 필요 없다. 별도 PC의 멘토는 새로운 사용자로 시작하며, 취향은 **같은 브라우저의 사용자 ID** 기준으로 복원된다. 공용 viewer 암호로 서로 다른 PC의 취향이 자동 동기화되는 계정 서비스는 아니다.

점검 순서: `바지` 검색 → 조건 안내 확인 → 취향 바꾸기 → 가성비형 등 직접 조절 → 저장 완료 → 새로고침 → 마음에 드는 바지의 `이 옷으로 코디` → 2안 → 상의 `다른 옷으로` → `이 옷으로 교체`와 합계 확인.

사진을 확인하려면 [검수한 원본 파일](../output/railway-demo-20261204/테스트%20바지.png)을 그대로 전달한다. 캡처·재압축·변형된 사진은 다른 입력이므로 성공 캐시가 보장되지 않는다. 현재 캐시 만료는 **2026-11-30 23:09 KST경**, 마지막 TTL 535,379초다. 만료 전에 다시 상태를 확인해야 하며 12/4까지 남아 있다고 가정하면 안 된다.

- 운영 AI ON 유지. 생성 `gemini-3.1-flash-lite`/MINIMAL, 임베딩 `gemini-embedding-2`/768 유지.
- 영속 실행 원장: 임베딩 **3/3**, 생성 **4/4**, 각각 남은 시도 **0회**. 이번 추가 시도 **0회**. 일일 잔량이 있어도 실행 상한을 넘길 수 없다.
- A3 캐시 적중 수만 7→8. A3/A4/A5 공급자 계수 3/3/1 및 원장은 전후 동일.
- **멘토가 처음 올리는 사진은 현재 검색할 수 없다.** 캐시 없는 사진 한 장당 임베딩 추가 1회가 필요하며 실패도 포함해 별도 승인 후에만 상한을 변경한다.
- 새 자유 입력 취향 분석·AI 이유 문장 생성도 잔량 0이다. 직접 선택형 취향·키워드·규칙/템플릿 대체는 사용할 수 있다. 기존 A4/A5 성공 기록을 이번 새 생성으로 표시하지 않는다.
- 검색 A4의 기존 시간 초과는 미해결로 유지한다. 이번은 공급자 성능 재검수가 아니며 모델·공유3초·개별5초·호출 정책은 바꾸지 않았다.

## 보존과 복귀

배포 전후 비교 결과: **9서비스 SUCCESS**, 변경한 3역할 외 6서비스의 배포 ID·이미지 동일, 7개 볼륨 ID/서비스/마운트/상태 동일, 서비스 설정과 세 역할의 전체 변수 해시 동일. 인증·고객/관리자 도메인·정책·카탈로그·AI 원장을 유지했다.

전용 검수 사용자에 정상 저장·조회·선택 요청을 실행했으므로 그 사용자의 피처·노출·선택 기록과 사진 업로드/캐시 사용 기록은 발생했다. 이를 운영 데이터 전체가 바이트 동일하다는 의미로 확대하지 않는다. 기존 사용자 피처를 덮어쓰거나 전체 카운터·캐시·볼륨을 초기화하지 않았다.

기존 미커밋 `RAILWAY_DEMO_ADDENDUM_20261124.md/.json`, 로컬 `frontend/dist/index.html`, `data/index/current`, registry, 기존 태그 참조의 해시는 이전 기준과 같다. 로컬 Docker·시연본을 시작/재시작하지 않았다. 새 묶음은 만들지 않았다. **v13은 데이터 복원 자료이며 이번 Railway 앱 변경을 포함하지 않는다.**

| 역할 | 복귀할 이전 성공 배포 ID | 이미지 digest |
|---|---|---|
| frontend | `b7531075-e05e-4292-a1af-dc5c1c416324` | `sha256:d119905fe32c20f8e35fb422001de232ec68e01202a42fb57e1adb91c7638141` |
| api-gateway | `54f83564-762b-4358-aaa1-eb74662ca8e0` | `sha256:004fb13807f94f23d0eb792ced812912d8c9b1f86f8971b922b4fe52477cdf8c` |
| search-engine | `2dfeda36-529a-48fc-a14b-a531960280fe` | `sha256:f11991c9553929c5c6a066f5336fc9318f645b30bd284124469e7684f3800b5d` |

Railway의 해당 production 서비스 → Deployments에서 위 이전 배포를 선택해 Rollback한다. 반영 후 과거 배포 상태는 `REMOVED`이지만 읽기 API의 **canRollback=true, canRedeploy=true**, 이미지 digest 일치를 세 역할 모두 확인했다. CLI 5.75.0에는 `rollback` 하위 명령이 없으므로 존재하지 않는 CLI 명령을 안내하지 않는다. 복귀는 이번에 실행하지 않았다.

한 역할만 문제면 해당 역할을 복귀하고 `/health`·키워드 검색·저장·이미지를 확인한다. 호환 문제가 생기면 **frontend→api-gateway→search-engine** 순서로 위 버전을 복귀한다. 설정·한도·볼륨·취향·캐시·원장에는 손대지 않는다. gateway 단독 복귀의 새 프런트 조합은 앞의 격리 HTTP 검수 근거를 사용한다. 플랫폼 보존 기간 이후에도 이전 이미지가 남는다고 보장하지 않으므로 실행 직전 canRollback을 재확인한다.

## 증거와 제한

이번 원시 증거 루트: `tmp/railway-guidance-release-20261124/`. [요약 JSON](RAILWAY_SEARCH_GUIDANCE_RELEASE_20261124.json)에 파일명·해시·역할별 버전을 연결했다.

- `pre-deploy.json`, `source.json`, `uploaded-*.json`, `checked-*.json`, `before-browser.json`, `after.json`, `production-runtime.json`, `release-audit.json`, `rollback-availability.json`.
- `frontend-tests.json`, `regression-before.json`, `preflight-browser-1795510843191/verification.json`, `local-provider-audit.json`, `shutdown.json`, `closed-ports.json`.
- 최종 실제 고객: `external-browser-1795512300298/verification.json`, 캡처 `01-new-viewer-default.png`~`07-replaced-outfit.png`.
- [검색 조건 화면](../tmp/railway-guidance-release-20261124/external-browser-1795512300298/02-keyword-conditions.png), [저장 복원 화면](../tmp/railway-guidance-release-20261124/external-browser-1795512300298/04-reloaded-persisted-taste.png), [사진 검색](../tmp/railway-guidance-release-20261124/external-browser-1795512300298/05-cached-photo-real-cards.png), [교체 후 화면](../tmp/railway-guidance-release-20261124/external-browser-1795512300298/07-replaced-outfit.png).
- 관리자: `tmp/railway-20261123/ai-followup/admin-https-1795512107770/verification.json` 및 `01-catalog.png`, `02-metrics.png`.
- 보존한 도구 중단 기록: 격리 초기 2회는 Redis/worker 준비 타이밍, 외부 `1795512107877`은 스크롤 전 lazy 이미지 대기, `1795512209543`은 0% 생략 비교 오류였다. 후자는 첫 저장·실제 복원 응답과 캡처가 성공했지만 검수 assertion이 잘못 실패했다. 앱 장애로 분류하거나 삭제하지 않았다.

이번 외부 검수는 실제 서비스 연결이며, 과거 응답 재생 검수와 구분한다. 물리적으로 다른 PC/실물 모바일, 대규모 동시 사용자, 신규 사진·사람 기준 검색/취향 품질, 신규 A4/A5 생성·공급자 안정성은 확인하지 않았다. 과거 SPEC 전체 원본 바이트 동일성 한계도 유지한다. [기존 배포·복귀](RAILWAY_DEPLOY_20261123.md)와 [배포 전 검수](V1_SEARCH_GUIDANCE_PREDEPLOY_20261124.md)를 함께 참조한다.
