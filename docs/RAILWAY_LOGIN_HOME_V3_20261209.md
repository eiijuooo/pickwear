# 로그인·홈 v3 — frontend 운영 반영 (2026-12-09 KST)

## 반영 결과

- 고객 주소: https://frontend-production-4a46f225.up.railway.app/
- 브랜치: `design/login-home-v3`
- 배포 소스: `58bc86d922cf811ca5fd6585ef81865801c44960`
- frontend 배포 ID: `9a3fc19a-40d8-4e71-853a-a7278cc74339` · SUCCESS
- 이미지: `sha256:2faf26ebcefbb45f5b8b0283757e1a2f1732f12eb2e15fb166187b9bf2ff4079`
- JS: `/assets/index-C0tzUx39.js`
- CSS: `/assets/index-Yb_a3cTv.css`
- 기존 방식인 Railway CLI로 frontend만 배포했다. 추적 프런트 소스·기존 Docker/nginx·정적 사진 98파일을 전송했다. 환경변수·도메인·빌드 명령은 바꾸지 않았다.
- 다른 서비스의 배포 ID·이미지, 보호 설정 지문, 볼륨은 전후 일치했다. 백엔드·카탈로그·가격·회원 자료·스타일/코디 정책 변경 없음.
- 기존 미커밋 backend 작업과 `frontend/demo-candidate/swapFeedback.ts`, `infra/railway/frontend.conf.template` 수정은 보존하고 배포에 포함하지 않았다.
- 참고 `pickwear-login-home-handoff/`는 Git에서 제외했다. 기존 자료·제출 산출물은 수정하지 않았다.
- 새 라이브러리 설치·신규 AI 호출 0. 운영 이미지 API의 지정 사진 7장만 각 1회 수신했다.

운영 manifest（별도 보관: `../output/login-home-v3-20261209/release-manifest.json`） · 전송 파일과 SHA256（별도 보관: `../output/login-home-v3-20261209/transfer-inventory.json`）

## 구현과 시안 차이

- 로그인: PC 44px 2줄 제목, 제목 구분선, 예시 패널과 440px 폼 카드의 윗선 일치, 콘텐츠 높이 카드. 모바일 28px 4줄 제목, 테두리 없는 폼 우선, 예시 패널 후순서.
- 예시: 검색 결과 4장 → 선택 → 코디와 상의 비교. 실제 입력/버튼/링크가 아닌 장식이며 포커스 대상 0개, `aria-label="서비스 사용 예시"`, 사진 alt는 빈 값이다.
- 4장 결과 줄과 하단 두 박스 줄의 양끝 일치. 하단은 487:366 비율. PC 코디/비교 5장 모두 약 **135.48×162.57px**, 5:6·cover. 같은 크기를 보장하도록 공통 사진 폭을 계산한다. 상품 금액/확인일을 예시 안에 넣지 않았다.
- 시안 PC 캔버스는 실제 1464px이며 검수 화면은 1440px다. 따라서 시안의 약 141×170과 실제 사진 크기에 차이가 있다. 폼 폭·간격·사진 비율과 양끝 정렬을 유지했다.
- 기존 폼의 비밀번호 조건 도움말과 회원 안내 접기는 보존했다. 따라서 시안보다 로그인 카드가 길지만 예시 높이에 맞춰 늘리지 않았다. 입력·검증·placeholder·가입/로그인·만료·로그아웃 핸들러는 바이트 비교로 동일함을 확인했다.
- 홈: 기존 메뉴/액션 유지, 제목/설명과 세 카드 수정. 첫 카드 사진은 HTML/PNG의 가로 4장보다 최신 요청문의 **2×2**를 우선했다. 모바일 세 카드는 세로로 배치했다.
- 홈의 기존 저장한 상품·내 코디 바로가기는 그대로 유지했다. 추가 목록 조회나 새 API 없음.
- 예시 이미지 7장 모두 API에서 받은 **250×300 WEBP 원본 바이트**를 보존했다. 실제 형식과 확장자를 맞췄다. Vite는 작은 2장을 번들에 포함하고 5장은 해시가 있는 정적 파일로 제공한다.
- 기존 버건디 토큰을 재사용하고 로그인 단계선 전용 토큰 하나만 추가했다. 다른 화면에 사용되는 토큰 값은 바꾸지 않았다. 새 컴포넌트 CSS의 hex·`!important`는 0개다.

이미지 출처·원본 해시（별도 보관: `../output/login-home-v3-20261209/example-images.json`）

## 전후 캡처

시안·변경 전·변경 후 비교 화면（별도 보관: `../output/login-home-v3-20261209/index.html`）

| 화면 | 변경 전 | 변경 후 |
|---|---|---|
| 로그인 PC 1440 | 보기（별도 보관: `../output/login-home-v3-20261209/captures/before-login-1440.jpg`） | 보기（별도 보관: `../output/login-home-v3-20261209/captures/after-login-1440.jpg`） |
| 로그인 모바일 390 | 보기（별도 보관: `../output/login-home-v3-20261209/captures/before-login-390.jpg`） | 보기（별도 보관: `../output/login-home-v3-20261209/captures/after-login-390.jpg`） |
| 홈 PC 1440 | 보기（별도 보관: `../output/login-home-v3-20261209/captures/before-home-1440.jpg`） | 보기（별도 보관: `../output/login-home-v3-20261209/captures/after-home-1440.jpg`） |
| 홈 모바일 390 | 보기（별도 보관: `../output/login-home-v3-20261209/captures/before-home-390.jpg`） | 보기（별도 보관: `../output/login-home-v3-20261209/captures/after-home-390.jpg`） |

각 캡처의 `-first.jpg`는 첫 화면이다. 설정·검색 결과의 전후도 같은 경로에 보존했다.
운영 실제 화면: PC（별도 보관: `../output/login-home-v3-20261209/captures/production-login-1440.jpg`） · 모바일（별도 보관: `../output/login-home-v3-20261209/captures/production-login-390.jpg`）

로컬은 실제 React/Vite 코드 + 저장된 예제 API 응답 재생이다. 실제 회원 인증·SQLite/Redis 검수가 아니다. 계정 표시는 마스킹했다. 운영 캡처는 비로그인 공개 화면이다. 실물 휴대폰 확인은 하지 않았다.

## 검사 명령과 결과

기존 환경에 npm 실행 파일이 없어 설치된 Node로 package.json의 실제 단계를 실행했다. 새 설치 없음.

```text
cd frontend
NODE=node
$NODE node_modules/typescript/bin/tsc --noEmit
$NODE node_modules/vitest/vitest.mjs run
VITE_ACCOUNT_AUTH=1 VITE_STYLE_V2=1 $NODE node_modules/vite/bin/vite.js build
```

- 타입 검사 통과, **42파일·224테스트 통과**, Vite 운영 빌드 통과.
- 정확한 커밋으로 추출한 전송 소스에서도 타입 검사·빌드 통과. 검수 빌드의 JS/CSS 해시와 일치했다.
- lint는 기존 스크립트/설정이 없어 미실행. 통과로 표기하지 않는다.
- 로그인/가입 전환의 입력 속성·제약 동일. 예제 로그인 → 저장한 상품 → 내 코디 → 탐색 시작 → 로그아웃의 method/path/횟수 **전후 7건 동일**. 실제 API 계약 변경 없음.
- 1440/390에서 가로 넘침·깨진 이미지 없음. 예시 사진 모두 5:6·cover, 홈 사진 영역 150px.
- 기존 설정·검색 결과의 헤더/카드/그리드 위치와 크기가 전후 동일. 다른 기능 소스는 변경하지 않았으며 기존 회귀 테스트를 재사용했다.
- 첫 비교 때 브라우저 도구의 창 크기가 이전 탭에 적용되지 않았다. 그 기록은 `browser-qa-initial.json`으로 남기고, 동일 탭에서 실제 innerWidth를 확인해 다시 비교했다. 이를 앱 결함으로 집계하지 않았다.

테스트 로그（별도 보관: `../output/login-home-v3-20261209/tests.log`） · 빌드 로그（별도 보관: `../output/login-home-v3-20261209/build.log`） · 동일 커밋 빌드（별도 보관: `../output/login-home-v3-20261209/stage-build-comparison.json`） · 기능 요청 대조（별도 보관: `../output/login-home-v3-20261209/entry-flow.json`）

| 검사 | 결과 |
|---|---|
| settings_1440 | 통과 |
| results_1440 | 통과 |
| settings_390 | 통과 |
| results_390 | 통과 |
| pc_top_aligned | 통과 |
| form_content_height | 통과 |
| form_width_440 | 통과 |
| result_and_flow_edges_aligned | 통과 |
| five_photo_sizes_equal | 통과 |
| examples_not_focusable | 통과 |
| photos_5_6 | 통과 |
| photos_cover | 통과 |
| home_areas_150 | 통과 |
| home_layout_1440 | 통과 |
| home_layout_390 | 통과 |
| mobile_form_first | 통과 |
| auth_handlers_unchanged | 통과 |
| form_fields_and_handlers_unchanged | 통과 |
| no_component_hex | 통과 |
| no_important | 통과 |
| actual_viewports_match | 통과 |
| no_horizontal_overflow | 통과 |
| no_failed_images | 통과 |
| same_entry_api_sequence | 통과 |
| same_form_validation | 통과 |

## 배포 후 확인

- 고객 HTTPS 새 로그인 화면과 새 JS/CSS 해시 확인.
- PC 1440/모바일 390: 서로 다른 예시 사진 7장(화면 내 반복 포함 9곳) 모두 250×300 로드, 404/깨진 사진 없음.
- 콘솔 오류 **0개**. DM Sans, Instrument Serif, Noto Sans KR 한국어 글리프 로딩 확인.
- `/health`: 전후 `ok`, 카탈로그 `v20261209-0224`로 동일.
- `/readyz` 200, `/api/account/me` 비로그인 200, 보호된 상품/코디 저장 경로는 401, 관리자 경계 유지.
- 신규 회원 로그인·실제 저장/복원 전체 흐름은 운영에서 재실행하지 않았다. 기존 인증 코드를 바꾸지 않았고 로컬 응답 재생과 테스트 결과를 운영 인증 성공으로 확대하지 않는다.

운영 브라우저 검수（별도 보관: `../output/login-home-v3-20261209/production-browser.json`）

사람이 로그인해서 확인할 항목: 홈의 세 카드와 기존 메뉴, 탐색 시작→사용자 설정, 저장한 상품·내 코디 이동, 로그아웃. 새 가입이 필요하면 기존 가입/검증 안내를 확인한다. 비밀번호를 채팅에 전달할 필요 없다.

## 복귀 지점

- 이전 운영 소스: `cf2b97309669fb1be3bd0a71676636d36e95a7dd`
- 태그: `pre-login-home-20261209`
- 이전 배포 ID: `254662d5-b71e-4787-a2a7-dc42c4588918`
- 이전 이미지: `sha256:60b4d3c8ce8568e491efb60e5658d8a27b30938cab18b91e2a16890ded78a4a7`
- 복귀: Railway frontend의 위 배포를 **이전 이미지로 재배포**한다. 환경변수/백엔드/자료는 변경하지 않는다.
- 도구: `tmp/mac-recovery-20261208/venv/bin/python tools/login_home_v3/release.py rollback`. 보호 값 변경 시 중단한다. 이번에는 정상 확인되어 복귀를 실행하지 않았다.

## 변경 파일

- `.gitignore`
- `frontend/src/assets/entry-v3/1751580.webp`
- `frontend/src/assets/entry-v3/2103617.webp`
- `frontend/src/assets/entry-v3/2314616.webp`
- `frontend/src/assets/entry-v3/4306468.webp`
- `frontend/src/assets/entry-v3/5953433.webp`
- `frontend/src/assets/entry-v3/6202761.webp`
- `frontend/src/assets/entry-v3/7400057.webp`
- `frontend/src/customer/EntryExample.tsx`
- `frontend/src/customer/EntryIntroduction.tsx`
- `frontend/src/customer/MemberGate.tsx`
- `frontend/src/customer/MemberHome.tsx`
- `frontend/src/customer/entry.css`
- `frontend/src/pickwear-theme.css`
- `frontend/tests/entry-home.test.tsx`
- `tools/login_home_v3/preview.mjs`
- `tools/login_home_v3/release.py`
