# V1 프런트 실제 브라우저 후속 검수 — 2026-11-19

## 최종 판정

앱 결함은 재현되지 않았다. **변경 없는 V1 번들을 실제 Headless Edge로 실행한 응답 재생 UI 검증**을 완료했다.
새 서비스 종단 검수, 운영 저장, 실제 AI 호출, 실물 모바일 검수로 확대하지 않는다.
운영3000·관리8501 및 9서비스는 교체·재시작하지 않았다.

기준 브랜치 `codex/v1-frontend-followup`, 시작 HEAD `f948a1c85eed51f4bc509cb71f724ee2ac79aa7d`.
보존 태그 `v1-restored-20261119` → `07b449d15fb81146e4021928cd07677a84f98e57` 유지.
기존 [후속 보고서](V1_FRONTEND_FOLLOWUP_20261119.md), [체크포인트](V1_CHECKPOINT_20261119.md)의
역사적 전체 소스·SPEC 원본 바이트 동일성 한계는 그대로다. 이번 결과는 과거 원본 동일성을 추가 증명하지 않는다.

## 실행과 근거

- Playwright **1.56.0**, 설치된 Microsoft Edge **157.0.4341.60**, headless Chromium 실제 렌더러.
- 새 비영속 context, service worker 차단, CSS viewport1600×1000/390×844, deviceScaleFactor1, visualViewport.scale1.
- 서버는 `127.0.0.1`의 OS 할당 미사용 포트. index.html 및 dist/assets의 파일만 allowlist 제공.
  운영3000/8000이나 이전13010 탭·사용자 프로필을 사용하지 않았다. 종료 시 서버·브라우저 모두 닫았다.
- `npm install --prefix tmp/v1-browser-deps --no-audit --no-fund playwright@1.56.0`
- `node tools/v1_browser_replay.cjs`: 28개 assertion 통과, 실패0.
- `node tools/v1_browser_replay.cjs --remaining`: 미검사 응답 경합·390px 교체 조작7개 assertion 통과, 실패0.
- `node --check tools/v1_browser_replay.cjs`: 종료0.
- 앞서 Python 방식 설치는 `.venv`에 pip가 없어 실행되지 않았다. npm으로 테스트 전용 tmp에 설치했다.
  앱의 package.json·잠금파일·React/Vite 버전은 변경하지 않았다.

로컬 원시 근거(기존 자료를 덮어쓰지 않은 새 회차):

1. `evaluation/reports/v1_browser_2026-11-19T11-19-20-481Z/verification.json`
2. `evaluation/reports/v1_browser_2026-11-19T11-20-43-381Z/verification.json`

첫 회차의 `desktop-find.png`, `desktop-drawer.png`, `desktop-board.png`, `mobile-find.png`,
`mobile-drawer.png`, `mobile-board.png` 및 추가 회차의 `mobile-populated-alternatives.png`,
`mobile-replaced.png`에 실제 캡처를 보존했다. 원시 자료는 Git 제외 로컬 증거이며 이 보고서·도구만 커밋한다.

## 번들 기준

이번 테스트가 읽은 `frontend/dist` 세 파일의 SHA-256은 기존 `v1_final_verify_20261119_191523/bundle.json`의
목표/컨테이너/HTTP 비교 결과와 일치한다. 새 빌드·운영 자산 변경 없이 기존 비교 증거를 재사용했다.

|파일|SHA-256|
|---|---|
|index.html|0b90e1cae573f56309276dee7c605afb8e1bb3991477f334b726b152a741e7de|
|assets/index-BC39QcHU.js|a37782f55aa887220cc4a6f0f235eb70e425085e3040fdcf12cf3f3734345117|
|assets/index-DVhntZut.css|843d887bed62f84a94a066a5d26bbac489a8624235292add2e077be4b2369897|

## 실제 레이아웃

|1600px 대상|box-sizing|width / max-width|padding 좌/우|border 좌/우|rect 폭 / x|내부 폭|
|---|---|---|---|---|---|---|
|.header-inner|border-box|1440 / 1440|48 / 48|0 / 0|1440 / 80|1344|
|main|border-box|1440 / 1440|48 / 48|0 / 0|1440 / 80|1344|
|footer|border-box|1440 / 1440|48 / 48|0 / 0|1440 / 80|1344|

단위px. 콘텐츠 시작x128, 상품격자972px, 처리 패널 영역340px, 사이간격32px.
서랍은440px. 전체1344px 오수정 상태가 아니라 **전체1440 = 내부1344 + padding96**임을 DOM 실측했다.

390px에서 header/main/footer 전체390, 좌우padding16씩, 내부358px.
찾기·코디·서랍 모두 document.scrollWidth=clientWidth=390.
서랍390px, 검색창358px, 세트탭358px, 교체영역358px. 대안이 있는 상태와 없는 상태 모두 확인했다.
실제 검색창 클릭, 세트 전환, 교체·더보기, 서랍 Tab/Escape/포커스 복귀를 좁은 뷰포트에서 수행했다.

## 조작별 판정

|대상|이번 확인 범위|판정|
|---|---|---|
|서랍 열기/Escape/opener 복귀|전체 앱의 실제 버튼·키보드·activeElement|정상|
|빠른 두 번 비율 변경|실제 range에 ArrowRight2회, select 요청1회, 시작부터459ms 후 요청|정상|
|저장·결과 갱신 중 포커스|200ms 저장 대기 및 갱신 후 같은 input 유지|정상|
|새로고침 취향 복원|재생 select를 메모리에 저장하고 features로 재전달, 마지막22% 복원|정상·재생 범위|
|대상·핏 보존|비율만 저장한 body에 대상/핏 없음, features의 women/over UI 유지|정상·서버 영속성은 기존 근거|
|늦은 이전 결과|이전 추천 응답1800ms 지연 중 두 번째 변경; 최종 결과·포커스·새로고침 값 확인|정상·의도적 지연 대역|
|순위 표시|기존 실제 상품 배열을 시험에서 역순 재생; 공통상품 ↑11/9/7/5/3/1 실제 위치차와 일치|정상·추천 품질 아님|
|표시 지속시간|1.2초 시점 존재, 최초 관측부터2057ms 후 제거|정상|
|검색 정렬|기존 응답 두 목록의 이름·순서 일치, 전환 추가 검색0|정상|
|세트·고정|실제 기록3세트 전환,7369058 고정 유지|정상|
|교체/더보기|기존6개ID를 exclude_item_ids에 전송,다음6개와 중복0,선택 대안으로 카드 교체|정상|
|대안 소진|빈 alternatives 재생,소진 문구·더보기 disabled|정상·빈 상태 표시 범위|
|390px 조작|검색·서랍·세트·교체 대안·더보기 접근/문서 overflow|정상·실물 모바일 아님|

빠른 저장459ms는 첫 키 입력 준비부터 네트워크 수신까지의 관측이며 정확히400ms 타이머만 측정한 값은 아니다.
지연 응답 경합은 제어된 테스트 조건이며 운영 추천 timeout 재현으로 계산하지 않는다.

## 대역·네트워크 경계와 한계

기존 격리 실제 API 원장 `evaluation/reports/v1_verify_20261119_184850/isolated_http.jsonl`의
personas/features/select/recommend/search/anchor top/swap top/more top/exhaustion1 응답을 사용했다.
상품·점수는 기록값 그대로이며 순위 표시 시험에서만 추천 배열을 역순으로 재생했다.
취향 비율은 메모리 저장대역, 이벤트는 메모리 acknowledgement다. 대안 소진의 slot은 시험 입력에 맞춘
빈 응답 대역이다. 과거 trace는 응답 출처이며 이번 서버 실행 시간으로 집계하지 않는다.
운영 코드에 대역이나 가짜 상품·계산식을 넣지 않았다.

context.route는 page 생성 전에 등록했다. API는 전부 fulfil 또는 abort, 외부 요청은 전부 abort.
예상하지 못한 API0, page exception0. Google Fonts 요청은 차단되어 실제 웹폰트 로드/사진 미감 비교는
이번 통과 범위가 아니다. 이미지는 의도적503으로 자리표시·오류 이벤트 UI 경로를 확인했으며 실제 이미지 제공은
기존 MinIO 근거를 재사용한다. 외부 자산 차단 환경의 글꼴·사진 차이는 앱 결함으로 판정하지 않는다.

실제 공급자 요청 시작0: 운영 API와 공급자로 나가는 테스트 요청 경로가 없다.
운영 AI 원장 전후를 새로 조회한 차분 실측은 아니며, 다른 사용자 활동까지0이라고 주장하지 않는다.
운영 데이터·AI모드·모델·한도·.env·registry·current·볼륨에 쓰기/초기화/재시작 없음.
MinIO·보호파일 전체검사·기존jsdom21개는 반복하지 않았고 이번 브라우저 assertion과 합산하지 않는다.

## 변경·인계

변경은 `tools/v1_browser_replay.cjs`와 이 보고서뿐. 앱 소스/설정 수정, 타입 변경, 프로덕션 빌드 및
운영 frontend 교체는 필요하지 않았다. 기준 이미지와 복구 자료는 그대로이며 되돌릴 앱 변경도 없다.
테스트 도구 재실행에는 Git 제외 로컬 원시 응답과 보존 dist, 위 tmp 의존성 설치가 필요하다.
완전한 독립 설치형 E2E 배포 도구라고 주장하지 않는다.

추천 약2초timeout 원인은 여전히 미확인. 새 서비스 영속저장 E2E·실물 모바일·외부 웹폰트/상품사진 포함
시각적 시안 비교는 이번 범위에서 새로 수행하지 않았다. 기존 성공·실패 기록을 덮어쓰지 않는다.
이번 브라우저 검증으로 기존 CSS실측/클라이언트조작 미확인을 보완했으며 V2 개발·AWS·배포 작업은 하지 않았다.

동일 작업 브랜치에 도구와 문서를 보관하고 기준 태그/체크포인트 브랜치는 변경하지 않는다.
