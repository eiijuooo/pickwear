# Railway 버건디 테마 반영 — 2026-12-09

## 실제 반영

- 고객 URL: https://frontend-production-4a46f225.up.railway.app/
- 브랜치: `design/burgundy-theme`
- 배포 소스: `cf2b97309669fb1be3bd0a71676636d36e95a7dd`
- 프런트 배포 ID: `254662d5-b71e-4787-a2a7-dc42c4588918` · SUCCESS
- 실행 이미지: `sha256:60b4d3c8ce8568e491efb60e5658d8a27b30938cab18b91e2a16890ded78a4a7`
- JS: `/assets/index-PvZkLNXQ.js` · `94f1c511a059cf24ae22555b54b919a023a51671966ebd735a61562ab506d171`
- CSS: `/assets/index-UNGbkg6E.css` · `6c3fa53aec69f35d680edbec00480c03736b6114b8c9fd6762943336db905d88`
- 실제 전송: 추적된 프런트와 기존 프런트 Dockerfile/nginx 파일 91개. 비밀값·DB·회원 원자료·handoff·전체 실험 자료 제외.
- backend 서비스 배포, 변수/도메인/빌드 설정, 볼륨, 가격/라벨/카탈로그 변경 없음. `/health`는 전후 모두 `ok`, `v20261209-0224`.
- 기존 `VITE_STYLE_V2=1`, `VITE_ACCOUNT_AUTH=1`, `SITE_AUTH_ENABLED=0` 유지. 코디 V2 활성화 아님.
- 기존 로컬 3000/19700/19701 및 Docker/Redis/MinIO 변경 없음. 검수 전용 19805/19806만 일시 실행.
- 신규 AI 공급자 호출 0. 운영 검색은 실행하지 않음.

## 전후 화면과 검수 자료

전후 캡처 비교 입구（별도 보관: `../output/burgundy-theme-20261209/index.html`）

16장면 × 4폭 × 전후 = 128개 조합의 첫 화면/전체 화면 캡처. 로그인 오류와 개발자 보기 별도 캡처 포함.
`captures/{before|after}-{scene}-{1440|1024|390|320}-{first|full}.jpg`

장면: login, register, home, settings, search, results, outfit, swap, failure, closet, saved, delete, empty-closet, wishlist, empty-wishlist, complete.

- 변경 전 기준은 작업 시작 시 보존한 실제 소스(기존 미커밋 시작 화면 후보 포함). 12/9 운영 화면 15장은 제공된 handoff 원본으로 별도 보존했다. 변경 전 캡처를 전부 운영 새 캡처라고 표시하지 않는다.
- 변경 후 로컬 화면은 실제 React/Vite 개발 서버에 **기존 예제 API 응답을 재생**했다. 실제 회원 인증·SQLite·Redis 검수 아님.
- 예제 상품/가격은 보존된 12/4 시연 응답이며 최신 운영 가격 검증 자료가 아니다.
- 계정 표시는 캡처용 표시 마스크 처리. 운영 앱에는 마스크가 포함되지 않는다.
- 운영 캡처: `captures/production-after-login-{폭}-{first|full}.jpg`. 새 탭에서 공개 로그인 화면을 확인했다.
- 운영 로그인 상태 복원으로 홈 화면 표시 및 로그아웃은 확인했다. 신규 로그인·검색·저장 전체 경로는 사람 확인 대상으로 남긴다.

화면 검수 JSON（별도 보관: `../output/burgundy-theme-20261209/browser-qa.json`） · 기능 대조（별도 보관: `../output/burgundy-theme-20261209/interaction-qa.json`） · 운영 브라우저（별도 보관: `../output/burgundy-theme-20261209/production-browser.json`） · 운영 폰트（별도 보관: `../output/burgundy-theme-20261209/production-fonts.json`）

## ID별 상태

아래 완료는 구현·명시한 로컬/공개 운영 검수 범위다. 로그인 필요한 운영 전체 흐름까지 완료했다는 뜻은 아니다.

| ID | 상태 | 근거/범위 |
|---|---|---|
| T1 | 완료 | 테마를 첫 import로 적용하고 기존 변수 별칭을 보존. |
| T2 | 완료 | 236행 전수 대조: 직접 토큰 218행, 컴포넌트 규칙 우선 9행, 대체·이동 9행. |
| T3 | 완료 | 예산 슬롯 색·인라인 강조색 토큰화. 옷 칩·원단 색 10값만 유지. |
| T4 | 완료 | 전체 흰 바탕, 구획은 surface·line. |
| T5 | 완료 | 반경 토큰 7/8/12/999와 0/50%만 남음. |
| T6 | 완료 | 카드·하트·일러스트 그림자 제거, 모달 그림자 유지. |
| F1 | 완료 | head에서 3개 웹폰트 로딩. 운영 document.fonts 검사 true. |
| F2 | 완료 | DM Sans + Noto Sans KR, 숫자 tabular-nums. 기존 CSS 중복 폰트 import 제거. |
| F3 | 완료 | Instrument Serif 400·spacing/stroke .015em·점 버건디. scaleX 없음. |
| F4 | 완료 | 소스의 12px 미만 글자 0. 검수용 계정 가림 CSS는 앱에 포함하지 않음. |
| F5 | 완료 | 제목 위계·상품명·가격 크기 정리, 전체 상품명 상세 유지. |
| C1 | 완료 | 버튼·로딩·비활성 표현 정리. 중복 제출 처리 유지. |
| C2 | 완료 | 선택 타일은 soft/선, 주 버튼은 accent 채움으로 분리. |
| C3 | 완료 | 16px 입력·48px 높이·7px 반경, 회원 입력 오류 연결/aria-invalid 추가. |
| C4 | 완료 | 카드 8px·패널 12px·그림자 없음. |
| C5 | 완료 | 사진·고정 배지·할인율·코디 버튼 토큰화, 사진 비율/결과 열 수 유지. |
| C6 | 완료 | 공통 머리말: PC 한 줄, 모바일 로고/계정과 메뉴 두 줄. |
| C7 | 완료 | 오류 바탕+아이콘+문장, 경고·저장 성공 구분. |
| C8 | 완료 | 실제 Tab 이동에서 청록 3px/offset 4px 확인. |
| C9 | 완료 | 오버레이·그림자·반경만 변경. 기존 포커스/Esc 처리와 회귀 테스트 유지. |
| C10 | 완료 | 공통 바닥글과 22px 워드마크, 본문 정렬선 일치. |
| C11 | 완료 | 최대1328·여백48/32/20/16. 4개 폭 가로 넘침 없음. |
| S1 | 완료 | 소개/정적 예시/로그인 2열, 모바일 소개→폼→예시→칩. |
| S2 | 완료 | 탐색 시작·3단계 예시·저장한 상품/내 코디. 추가 API 없이 링크 카드 사용. |
| S3 | 완료 | 기존 선택·저장 계약을 유지한 설정 테마. |
| S4 | 완료 | 사진 업로드·검색 입력·단계 표시 정리. |
| S5 | 완료 | 결과·정렬·조건·미해석 표현. 기존 그리드/보드 구조 유지. |
| S6 | 완료 | 조합·교체·금액·저장 상태 테마. 금액/고정/미교체 슬롯 유지. |
| S7 | 완료 | 목록·상세·삭제 확인·빈 상태 테마. |
| S8 | 완료 | 하트·오류·빈 상태 테마. 실제 예제 요청의 저장/해제 동작 확인. |
| S9 | 완료 | 완료 체크·보조 버튼, 해당 !important 제거. |
| S10 | 완료 | 개발자 요소도 토큰화. 원본 근거는 dev=1에서 유지. |
| X1 | 완료 | API 점수·영어 점수 키·JSON·trace는 dev=1 렌더만. 연결 대체 경고는 고객 문장 유지. |
| X2 | 완료 | residual을 인용한 실제 미적용 표현. HTML 문자열 주입 차단 검수. |
| X3 | 완료 | AccountHeaderContext로 기존 세션/로그아웃 재사용, 모든 회원 화면 동일 머리말. |
| X4 | 완료 | 일반 강조 버건디 통일. 의미 있는 경고·포커스·옷 색은 예외. |
| X5 | 완료 | 할인은 버건디, 오류는 바탕+아이콘+문장. |
| X6 | 완료 | 운영 브라우저 제목은 기존 APP_NAME 기반 맞춤 의류 탐색. |
| X7 | 완료 | 작은 글씨·실제 폰트 로딩 확인. |

색 교체표 236행의 위치·최종 토큰·대체 이유는 color-audit.json（별도 보관: `../output/burgundy-theme-20261209/color-audit.json`）에 보존했다. 02 지침과 03 표가 겹치는 경우 선택 타일·포커스·그림자 지침을 우선했다. 예: 선택 글자는 soft 바탕에서 읽히는 accent, 하트는 그림자 없음, 포커스는 focus 토큰.

## 검사 명령과 결과

로컬 `npm` 실행 파일이 없어 package.json의 build 단계와 같은 명령을 설치된 Node로 각각 실행했다. 새 의존성 설치 없음.

```text
NODE=node
cd frontend
$NODE node_modules/typescript/bin/tsc --noEmit
$NODE node_modules/vitest/vitest.mjs run
VITE_ACCOUNT_AUTH=1 VITE_STYLE_V2=1 $NODE node_modules/vite/bin/vite.js build
```

- 타입 검사: 통과.
- 테스트: **42파일 224건 통과**. 테스트의 잘못된 Item fixture 타입과 effect 대기 시점 1건을 수정한 뒤 재검수. 초기 실패 로그는 보존했다.
- Vite 운영 빌드: 통과. 정확한 커밋으로 추출한 전송 소스를 따로 빌드해 JS/CSS 해시 일치 확인.
- lint: package.json에 스크립트/설정 없음. 미실행이며 통과로 집계하지 않음.
- hex 검사: 테마 밖 7줄/10값, 전부 T3-c 옷 색/원단 예외. CSS hex 0, Space Grotesk 0, 로고 scaleX 0, 12px 미만 소스 글자 0.
- 반경 검사: 토큰 외에는 기존 0/50%만 있음. CSS 중복 Google Fonts import 0.
- 4개 폭에서 가로 넘침·깨진 이미지·44px 미만 버튼 없음. 캡처의 계정 가림용 0px 텍스트는 앱이 아닌 검수 도구 값이다.
- 키보드: Tab 이동에서 포커스 `3px #236B81`, offset 4px 확인. 기존 모달 포커스·Esc 동작은 기존 회귀 테스트 재사용.

테스트 로그（별도 보관: `../output/burgundy-theme-20261209/tests-verified.log`） · 빌드 로그（별도 보관: `../output/burgundy-theme-20261209/build-final.log`） · 정확한 커밋 빌드（별도 보관: `../output/burgundy-theme-20261209/stage-build-comparison.json`） · hex 잔존（별도 보관: `../output/burgundy-theme-20261209/hex-residual.txt`）

## 기능 회귀와 미확인 범위

실제 React 화면에서 같은 예제 응답/입력을 사용했다.

- 로그인/로그아웃, 홈→설정→사진+문장 검색, 상품 고정, 얇은 긴팔 조건, 연속 교체, 저장 실패→재시도, 내 코디 상세→삭제, 상품 저장 해제 확인.
- 전후 전체 흐름의 요청 경로·method·횟수 동일. 폰트/정적 예시 이미지 요청만 새로 추가.
- 두 번째 교체 후 상의 23,900원 + 고정 바지 58,900원 + 아우터 79,920원 = **162,720원**, 잔액 **37,280원**, 직전 교체 차액 **+520원**이 전후 동일. 이 값은 로컬 재생 검수용 기록이다.
- 저장 상세 텍스트/상품/합계 동일. 실패 후 고정·다른 슬롯·합계 유지. 현재 적용 상품과 다음 대안 처리 유지.
- API 클라이언트·세션·상태·검색 hook·코디 hook·저장 API·상품 저장·화면 복원 모듈 9개는 시작 시점과 바이트 해시 동일.
- 신규 기능/점수식/랭킹/계절·예산 계산 변경 없음. dev=1은 렌더만 제어.
- 실물 휴대폰·운영 회원으로 검색→교체→저장 전체 흐름·실제 Redis/SQLite 회귀는 이번에 재실행하지 않았다.

## 운영 검수

- 공개 HTML 200, 새 JS/CSS 해시 일치, `/readyz` 200.
- 새 브라우저 탭 로그인 화면에서 1440/1024/390/320 모두 이미지 로딩·가로 넘침 없음.
- 콘솔 오류 0. DM Sans/Instrument Serif 및 한국어 글리프의 Noto Sans KR 로딩 true.
- `/api/account/me` 200(member 없음), 비로그인 `/api/closet`·`/api/wishlist` 401, `/api/admin/stats` 404 유지.
- `/api/images/5678982?size=thumb` 200.
- 다른 서비스의 배포 ID/이미지·설정 지문·볼륨 상태가 배포 전과 같음.
- 최초 운영 탭 확인 때 이전 HTML 로드/세션 복원 중 로그인 폼 대기가 있었다. 새 번들로 다시 연 뒤 기존 세션의 홈과 로그아웃을 확인했고, 로그아웃된 새 탭에서는 로그인 화면이 정상 표시됐다. 이를 백엔드 장애나 해결된 근본 원인으로 단정하지 않는다.

사람이 운영 계정으로 확인할 항목: 로그인 → 설정 → 검색 → 상품 저장/비교 → 고정 코디 → 연속 교체 → 저장 → 내 코디/다른 브라우저 조회 → 삭제/로그아웃. 테스트로 추가한 항목만 정리한다. 비밀번호를 에이전트에게 전달할 필요 없다.

## 목표 시안과의 차이

- 정적 로그인 예시는 저장소에 이미 있던 상품 사진을 사용했다. 현재 추천/판매가로 오해하지 않도록 가격 숫자는 넣지 않고 예시임을 표시했다.
- 홈의 저장 개수·마지막 합계·썸네일을 새로 조회하지 않았다. 현재 받은 목록이 없는 홈에서는 지침의 허용안인 두 링크 카드를 사용해 API 종류/횟수를 유지했다.
- 기존 공용/회원 인증 안내와 경고·계절 충돌·가격 변경 정보는 의미를 유지했다.
- 기존 미커밋 `frontend/demo-candidate/swapFeedback.ts`와 nginx IPv4 후보 수정은 보존했지만 이번 전송물에서 제외했다. 실행 프런트는 해당 demo-candidate 파일을 import하지 않는다. nginx는 배포 전 추적 버전을 그대로 사용했다.

## 복귀 기준

- 이전 소스: `bf611e36fec44140b0579e28362224bc9c00335f`
- 태그: `pre-burgundy-20261209`
- 이전 프런트 배포: `d9393cd2-018e-49ca-9e9c-070a7bdc5f78`
- 이전 이미지: `sha256:ef71c61844b392eee04cf67c82e00ef3c9be1bb23ebed0d41f96c645c7bce237`
- **복귀:** Railway frontend의 위 배포를 `usePreviousImageTag:true`로 재배포한다. 환경변수·백엔드·회원 자료는 변경하지 않는다.
- 현재 묶음의 도구: `tmp/mac-recovery-20261208/venv/bin/python tools/burgundy_theme/release.py rollback`. 보호 값이 달라졌으면 자동 중단한다. 복귀 자체는 실행하지 않았다.

배포 manifest（별도 보관: `../output/burgundy-theme-20261209/release-manifest.json`） · 배포 전 기준（별도 보관: `../output/burgundy-theme-20261209/predeploy.json`） · 전송 파일/해시（별도 보관: `../output/burgundy-theme-20261209/transfer-inventory.json`）

## 단계별 커밋

- `0d9d666044475b3ca6e23feb6f712d4c25620ce9` — Apply burgundy tokens and web fonts
- `2c840fc9ad1498c08dba1d786172c9da54410f8d` — Unify customer header and shared burgundy controls
- `8ac10b0fc1e4df31eb4e19658a73693b50484857` — Apply burgundy login and home layouts
- `cf2b97309669fb1be3bd0a71676636d36e95a7dd` — Keep diagnostics opt-in and show unresolved search expressions

## 변경 파일

- `.gitignore`
- `frontend/index.html`
- `frontend/src/Board.tsx`
- `frontend/src/BudgetSummary.tsx`
- `frontend/src/Card.tsx`
- `frontend/src/DevInfo.tsx`
- `frontend/src/Preferences.tsx`
- `frontend/src/TracePanel.tsx`
- `frontend/src/assets/entry/4686775.jpg`
- `frontend/src/assets/entry/5110280.jpg`
- `frontend/src/assets/entry/5151471.jpg`
- `frontend/src/assets/entry/5678982.jpg`
- `frontend/src/customer/Closet.tsx`
- `frontend/src/customer/Compare.tsx`
- `frontend/src/customer/Conditions.tsx`
- `frontend/src/customer/Customer.tsx`
- `frontend/src/customer/EntryExample.tsx`
- `frontend/src/customer/EntryIntroduction.tsx`
- `frontend/src/customer/Illustrations.tsx`
- `frontend/src/customer/MemberGate.tsx`
- `frontend/src/customer/MemberHeader.tsx`
- `frontend/src/customer/MemberHome.tsx`
- `frontend/src/customer/OutfitPanel.tsx`
- `frontend/src/customer/OutfitStyleSummary.tsx`
- `frontend/src/customer/Product.tsx`
- `frontend/src/customer/SaveOutfit.tsx`
- `frontend/src/customer/StyleResult.tsx`
- `frontend/src/customer/StyleSettings.tsx`
- `frontend/src/customer/customer.css`
- `frontend/src/customer/disclosure.css`
- `frontend/src/customer/entry.css`
- `frontend/src/customer/header.css`
- `frontend/src/customer/illustrations.css`
- `frontend/src/customer/member-mobile.css`
- `frontend/src/customer/member.css`
- `frontend/src/customer/outfit-final.css`
- `frontend/src/customer/quality.css`
- `frontend/src/customer/settings.css`
- `frontend/src/customer/style-guidance.css`
- `frontend/src/customer/wishlist.css`
- `frontend/src/main.tsx`
- `frontend/src/panels.css`
- `frontend/src/pickwear-theme.css`
- `frontend/src/responsive.css`
- `frontend/src/search-context.css`
- `frontend/src/styles.css`
- `frontend/tests/design.test.tsx`
- `frontend/tests/developer-disclosure.test.tsx`
- `frontend/tests/disclosure.test.tsx`
- `frontend/tests/entry-home.test.tsx`
- `frontend/tests/member-mobile.test.tsx`
- `frontend/tests/member.test.tsx`
- `frontend/tests/ui.test.tsx`
- `tools/burgundy_theme/audit.cjs`
- `tools/burgundy_theme/migrate-css.cjs`
- `tools/burgundy_theme/preview.mjs`
- `tools/burgundy_theme/refine-css.cjs`
- `tools/burgundy_theme/release.py`
