# V1 로컬 완성도 보완 — 2026-11-19

기준: `codex/v1-frontend-followup`, 시작 `8b50cf070ffd99e113aff530ae8d3abdd2a726a9`.
보존 태그 `v1-restored-20261119`와 체크포인트 브랜치는 변경하지 않는다.

## 결과

- 실제 상품 이미지·웹폰트를 포함한 시안/현재 앱 비교 완료. API 업무 응답은 기존 실제 기록 재생이며 신규 종단 검수가 아니다.
- 카드의 실제 추천 이유 코드가 영어로 노출되는 결함을 재현해 한국어 표시만 수정했다. 점수·순위·API·스타일·자동 저장은 변경하지 않았다.
- 관리 미리보기의 첫 요청 timeout을 재현하고 전체 상품 밴딧 스냅샷 조회로 범위를 좁혔다. 과거 고객 추천 timeout의 근본 원인 해결은 **미확인**이다.
- README의 오래된 M1~M4 안내를 실제 구현·실행·한계에 맞춰 갱신했다. 소스 업로드 누락이 아니었다.
- 관련 프런트 테스트22개 통과, 타입 검사·프로덕션 빌드 통과. frontend만 교체, HTTP 번들3파일 일치.
- 실제 공급자 호출 차분0. 9서비스 healthy, AI ON/모델/세션 한도 유지.

## 시안과 실제 데이터

기준 ZIP: `C:/Users/오하은/Desktop/Pickwear 화면 디자인.zip`.
SHA-256 `59d6adb666bf6b7003975d2ca3d4231004cf168f6c2628e2763fea608dd2633d` 직접 확인.
src만 `tmp/v1-polish/reference/`에 별도 추출했다. ZIP의 규칙/설정/상태·패키지 파일로 프로젝트를 덮어쓰지 않았다.
설치된 esbuild/React로 참조 시안을 별도 번들링했다. 시안만의 예시값은 참조 화면에만 남는다.

Playwright1.56/Headless Edge157.0.4341.60, 두 화면 모두1600×1000 CSS viewport, DPR1.
UI API는 기존 `v1_verify_20261119_184850/isolated_http.jsonl`을 재생했다.
운영 접근은 `http://127.0.0.1:3000/api/images/{id}?size=thumb` GET만 허용했다.
외부는 Google Fonts 두 호스트만 허용, 예상 밖 API/외부 요청은 차단했다.
이벤트는 테스트 메모리 acknowledgement로 운영에 전송하지 않는다. AI 기능을 조작하지 않았다.

| 비교 | 결과/차이 이유 |
|---|---|
| 전체 배치 | 시안 content-box 내부1344+padding96, 앱 border-box1440. x80·콘텐츠x128 일치 |
| 검색창 | 두 화면760×52px, 같은 Noto Sans KR·녹색 계열·테두리. 전체폭 보정 유지 |
| 글꼴 | 양쪽 FontFace status=loaded 확인. 앱 제목24px, 본문15px, 기본색rgb(31,42,39) 일치 |
| 이미지 | 실제 gateway GET14응답 모두200, 렌더러 naturalWidth>0 확인. ZIP은 실제 상품 사진이 아닌 ‘상품 사진’ 자리표시이므로 사진 내용 자체의 일치 대상은 없음 |
| 카드 | 4열·사진3:4 유지. 실제 긴 상품명/가격·5개 계산근거·이유 버튼·상품 링크로 높이가 증가함. 시안의 가짜4항목 점수로 바꾸지 않음 |
| 헤더 세로 간격 | 시안163px/앱146px. 시안의 직접 입력칸 내용/inline 배치와 실제 number control 구조 차이. 검색창/공통 컨테이너 핵심치수는 동일하며 무의미한 빈 높이를 추가하지 않음 |
| 취향 | 시안 가운데 단독440px, 앱 오른쪽 실제440px 서랍·viewport 내 스크롤. 동적 페르소나/고급 옵션 유지 |
| 코디 | 상품별 예산 막대·금액 범례·85%선→세트 금액/점수탭 순서 유지. 실제 예산/3세트/고정 상의 표시 |
| 처리 패널 | 시안 임의 단계/고정 수치 대신 실제 기록 전량 표시하므로 더 길다. 중첩시간 합산 없음 |

최초 참조 캡처에서는 React가 style 삽입 뒤 미리보기 메뉴를 다시 렌더링해 메뉴가 남았다.
검증 도구에서 **참조 화면의 메뉴만** capture 직전에 숨겨 두 번째 캡처를 최종 근거로 사용했다.
운영 앱에 미리보기 메뉴를 넣거나 CSS를 바꾼 것이 아니다. 첫 기록도 보존한다.

최종 캡처/DOM/이미지SHA:
`evaluation/reports/v1_visual_2026-11-19T11-40-29-512Z/`
의 `comparison.json`, `reference-find.png`, `reference-board.png`, `reference-drawer.png`,
`app-find.png`, `app-board.png`, `app-drawer.png`.
이전 캡처: `v1_visual_2026-11-19T11-37-56-029Z/`.
좁은390px·저장/포커스/늦은응답/순위2초·교체는 [이전 실제 브라우저 검증](V1_BROWSER_VERIFICATION_20261119.md)을 재사용했다.
이번 라벨 수정으로 그 전체 흐름·MinIO·전체 객체 검사를 반복하지 않았다. 실물 모바일은 미확인이다.

## 수정

`frontend/src/labels.ts`: 실제 응답의 `session_interest_match`, `mab_exploration`,
`bandit_reward_exploration`, `query_intent_match`, `recent_click_similarity`, `ranking_score` 표시명 추가.
근거는 ranking_service/rerank_bridge의 실제 반환 코드와 캡처다. 알려지지 않은 코드는 그대로 보존하며 이유를 추측하지 않는다.
원시 응답·점수 상세의 코드는 유지한다. API·점수식·가중치·제품정책 변경 없음.
`frontend/tests/reason-labels.test.ts`: 6개 라벨과 unknown fallback7검사.
`tools/v1_visual_compare.cjs`: 정적 시안/앱 비교 및 읽기전용 이미지 경로 검증 도구.

## 추천 지연 진단

기존 실패 `488a9987-a794-483f-87df-745562c714cf`의 rec약2010ms/fallback약1828ms는 보존한다.
당시 시작시간/request_id 연결 로그가 없으므로 전체 HTTP·Redis·CPU 원인을 소급 계산할 수 없다.
관련 과거 근거: `frontend_followup_20261118/historical_logs.txt`, `latency_small_before.json`,
`latency_restart.json`, `frontend_remaining_20261118/boundary_http.json`, `boundary_logs.txt`.
후속 기존 cache miss105.29ms/hit21.32ms 및 계측 후159.66/40.95ms는 당시 표본이며 이번 결과로 재사용하지 않는다.

이번에는 운영 사용자 피처/노출/캐시/보상을 쓰지 않는 기존 `/api/admin/recommend-preview`를
gateway 컨테이너 loopback에서 **3회만** 호출했다. 같은 preview_id/보존 snapshot, top_n12.
이는 고객 추천 캐시 경로나 최초 프로세스 시작 직후 실험이 아니다. 서비스 재시작 없이 첫 비교 세션과 반복을 나눴다.

| 단계 | HTTP | 결과 | 관측 |
|---|---:|---|---|
| 첫 비교 세션 |2029.62ms|503 preview_unavailable|gateway rec2001.27ms 제한 도달 |
| 반복1 |1578.74ms|200|rec HTTP1571.08ms, preview 함수106.97ms/lock63.72ms |
| 반복2 |20.29ms|200|rec HTTP9.29ms, preview 함수3.55ms/R2 2.59ms |

첫 request_id `6dc7715c-8fea-463a-9373-5aa9fbf6d95d`의 rec 완료 로그:
route3556.86ms, snapshot_read3490.12ms, setup3505.39ms, R1 2.65ms, R2 12.93ms.
따라서 이번 첫 미리보기 지연은 **전체10,246상품 밴딧 스냅샷 단계**가 대부분이다.
그러나 snapshot_read에는 Redis 배치 구성·I/O·결과변환·스케줄링이 함께 들어 있으므로 이를 순수 Redis 서버 지연으로 단정하지 않는다.
반복1의 HTTP와 함수 시간 차이 역시 스레드풀/네트워크/스케줄링 중 어느 하나로 확정하지 않았다.
실행 중 BanditStore 코드를 읽어0.25초 배치 대기 제한이 존재함을 확인했다. 전체 snapshot 단계의 wall time과 같은 측정치가 아니다.

시뮬레이터는 과거 회차 completed/20요청 상태였다. 수동 부하는 시작하지 않았고 CT는 기존 상태 유지.
사후 docker stats는 시점 관측이며 느린 요청 당시 CPU 증거로 쓰지 않는다.
미리보기와 고객 추천의 조회 집합/캐시 경로가 달라 **과거 고객 timeout의 원인은 여전히 미확인**.
필요한 다음 계측은 snapshot 내부 배치구성/I/O/변환·CPU/wall·thread dispatch를 분리하는 것이다.
정책 변경이나 timeout 연장, 근거 없는 캐시 추가/후보 축소로 가리지 않았다. 이번에는 백엔드 코드를 변경하지 않았다.
성공한 마지막20ms만으로 p95 통과나 해결을 선언하지 않는다.

## README 정정

체크포인트·복귀 전 보관본·v8에 이미 M1~M4 단계별 안내가 있었고 M5~M10 주요 소스는 Git에 있었다.
README는 상시9서비스 실행, 고객/관리 분리, M1~M9 구현과 M10 준비/미배포,
AI ON 실제 설정과 best-effort A4·원장 정책·미확인 사항으로 재작성했다.
과거 README는 보존 태그에서 열 수 있다. SPEC/과거 보고서/복귀 증거는 수정하지 않았다.

## 검증·반영·복귀

실행: `npm --prefix frontend test -- --run tests/reason-labels.test.ts tests/design.test.tsx` → 2파일22통과/0실패/0skip.
`npm --prefix frontend run build` → tsc 및 Vite 성공. 기존 jsdom21/과거46과 합산하지 않는다.
`node tools/v1_visual_compare.cjs` → 최종6캡처, 이미지14응답, page exception 없음.
첫 shell의 esbuild 인라인 명령 quoting 오류는 파일형 도구로 해결했고 앱 오류가 아니다.
일반권한 Docker/소켓 권한 오류는 승인된 권한으로 재실행했다. 실패 기록을 통과로 세지 않는다.

교체 전 이미지: `sha256:6329bd18a8810c5ceabfbf31d52c6893578316290031e0e14654da4519dc87f7`.
추가 보존 태그 `pickwear-frontend:v1-before-local-polish-20261119`.
`docker compose build frontend`, `docker compose up -d --no-deps frontend`만 수행했다.
현재 이미지: `sha256:59b62e75ed745bb816897fb70fe90c6488ee035ed827d40e37c821bcb4b31963`.
현재3000의 `index.html`, `index-zLMV3PWQ.js`, 기존 `index-DVhntZut.css` 바이트가 로컬 최종 빌드와 모두 일치했다.
관리8501 및 gateway/search/rec/Redis/MinIO 등 다른 서비스는 교체하지 않았다.

필요할 때 프런트만 되돌리는 명령(이번 실행 안 함):

```powershell
docker tag pickwear-frontend:v1-before-local-polish-20261119 pickwear-frontend:latest
docker compose up -d --no-deps --no-build frontend
```

현재소스의 라벨은 새 버전이므로 이미지 복귀와 Git 소스 상태는 별개다. 소스를 reset하지 않는다.
기존 이미지 아카이브·복구 자료/태그/체크포인트도 유지한다.

## AI·데이터 보존과 증거

AI 조회 전후 생성9→9, 당일UTC일일7→7, 임베딩 키 미존재→미존재(정의상 사용0)였다.
공급자 새 호출0, 조회 실패를0으로 채우지 않았다. AI ON,3.1-flash-lite/MINIMAL,embedding2/768,
local-use 세션100/200·일일300 유지. 남은 생성91/임베딩200/당일293(확인시점 값).
새로운 실 AI 성공 검수로 표현하지 않는다.
원천/발행/current/registry/비밀설정/보고서/V2보관본/데이터볼륨에 쓰기작업 없음.
보호32파일 전체 해시·객체복원은 반복하지 않았다. 이번에 모든 바이트를 재검사했다고 주장하지 않는다.
Git은 명시한 소스/테스트/도구/README/이 보고서만 포함하고 캡처·API원시기록·키·데이터·이미지백업은 제외한다.
원시 로그는 `evaluation/reports/v1_local_polish_20261119/`에 보존했다.
기존 배포 묶음은 새 라벨 변경을 포함하지 않는다. 새 묶음 생성·AWS·외부 배포·V2 개발은 미실행.
