# 고객 화면 — M8

React + Vite + TypeScript. 서비스 이름은 `src/config.ts`의 APP_NAME만 사용한다.
Docker 고객 화면은 http://127.0.0.1:3000, 관리 대시보드는 별도 8501이다.

```powershell
docker compose build frontend
docker compose up -d --no-deps frontend
docker compose stop frontend
cd frontend
npm ci
npm run dev
npm run build
npm test
```

Vite 기본 개발 주소는 http://localhost:5173. 기본은 개발 프록시로 gateway8000을 이용한다.
SPEC15.4의 직접 연결은 공개 주소 변수 `VITE_API_BASE_URL=http://localhost:8000`로 선택할 수 있다.
Docker는 빌드된 정적 파일만 제공하고 /api/ 및 /health를 gateway로 프록시한다.
API 오류는 nginx SPA fallback으로 바뀌지 않는다. AI/관리/사이트 비밀은 frontend 빌드 컨텍스트에 없다.

## 상태·API 계약

`src/types.ts` 응답 타입, `src/api.ts` 모든 gateway 호출, `state.ts` reducer,
`useApp.ts` 400ms debounce·요청 취소/세대 확인·순차 취향 저장을 사용한다.
처음 생성한 user_id는 localStorage에 유지하며 기본 취향은 확정 저장하지 않는다.
페르소나와 기본 비율은 /api/personas, 기존 확정 비율은 /api/features에서 읽는다.
상품/벡터 유무로 프런트에서 제외하지 않는다. 실제 기본 추천은 /api/recommend다.

| 17개 항목 | 전달 / 적용 |
|---|---|
| 쇼핑 대상 | all/men/women; onboarding·search·recommend·outfit·swap |
| 핏 | onboarding fit_pref; 추천 preferred_fit, any는 생략 |
| 색 | onboarding color_pref |
| 가격 성향 | onboarding price_pref |
| 자유 입력 | onboarding description, 규칙 우선·지정 조건에서 A4 보조 해석; AI OFF는 규칙 대체 |
| 페르소나 비율 | 동적 키; onboarding/select persona_scores; 표시용 합100 조절 |
| 가중치4종 | 추천 *_weight 0..5; 생략 시 서버 혼합값, 0도 전달 |
| 검색어 | personalized-search query; 코디 query |
| 사진 | personalized-search image_base64; JPG/PNG decode·5MB 검사 |
| 검색 개인화 강도 | personalized-search personalization_weight 0..1 |
| 결과 개수 | 추천 top_n / 검색 top_k 1..50 |
| 결과 보기 | 같은 응답의 similarity_results/personalized_results; 추가 요청 없음 |
| 예산 | budget 양의 정수 |
| 세트 수 | set_count 1..5 |
| 계절 | season, 전체는 null |
| 아우터 | include_outer auto/yes/no |
| 고정 상품 | anchor_item_id 문자열; 모든 세트 고정/교체 불가 |
| 슬롯 교체 | item_ids, swap_slot, exclude_item_ids; 세트·슬롯별 목록 |

문항 변경은 onboarding→select로 저장하고 현재 화면을 다시 조회한다. 슬라이더만 바꾸면
분석 결과의 비율을 select에 전달한다. 저장 실패를 성공으로 표시하지 않는다.
추천 가중치는 검색/코디에 보낼 수 없는 필드이므로 추천 적용 범위를 화면에 명시한다.
예산 변경은 찾기 추천을 재요청하지 않는다. 순위 상승은 이전 위치와 비교한 2초 표시다.

이벤트 body.request_id는 결과 참조 ID. 전송 HTTP ID와 다르다. event_id로 서버 중복 방지,
같은 결과·상품·유형은 프런트에서도 중복 방지한다. 노출은 gateway가 기록한다.
outfit_pick 저장을 시도한 뒤 고정 코디로 이동한다. 기록 실패 시 지속 안내를 표시하고
독립적으로 가능한 코디 생성은 계속한다(SPEC9.4). 같은 논리 이벤트의 재전송은 동일 event_id를 사용한다.
click은 실제 링크 클릭 때,
image_error는 실패 이미지의 결과·상품별 한 번 기록한다. 전송 실패는 오류로 안내한다.
explain-results는 사용자가 누를 때만 호출한다. 현재 로컬 AI ON은 실제 생성/성공 캐시 출처를 표시하며,
AI OFF·실패·한도 도달 시에는 템플릿 출처를 표시한다. API 실검수와 브라우저 수동 확인은 구분한다.

## 코디·처리 과정

합계/세트점수/교체 delta는 서버 값만 사용한다. M8의 최소 API 추가 필드 item_mean_score는
기존 set_components의 상품 점수 평균으로, 가중치나 점수식 변경이 아니다.
교체 시 API가 준 공통 세트 분해 값을 남아 있는 카드에도 적용한다.
새 조합은 이전 제외 목록을 비우고, 다른 세트의 목록은 섞지 않는다.
최신 코디 생성이 사용자별 서버 풀을 바꾸므로 이전 생성 결과의 교체를 혼합하지 않는다.

trace는 배열 순서·단계·건수·시간·출처 그대로 표시한다. 부모/자식 시간은 합산하지 않는다.
AI 정보 미제공은 0으로 만들지 않는다. AI OFF 키워드 검색은 정상 대체 경로이며,
사진 단독503은 검색 성공으로 표시하지 않는다. 사진+텍스트의 키워드 대체와 구분한다.

## 검수 범위

Vitest/jsdom은 실제 브라우저가 아니다. 실제 Edge 조작·HTTP 검수와 분리한 결과는
`evaluation/reports/M8_REPORT.txt`, 원시 HTTP 및 테스트 로그는 `evaluation/reports/m8/`에 있다.
M7 수동 미확인 세 항목(추천 조절, 코디·교체, 시뮬레이터 라이브 변화)은 관리 대시보드의
별도 열린 항목이다. A4/A5 실제 출력·캐시 성공 사례는 AI_CONNECTION_FINAL_REPORT.txt에 있으며, cold A3→A4의 공유3초 timeout은 AI_CONNECTION_APPROVED13_REPORT.txt에 보존한다.
현재 로컬은 AI ON, 유한 세션100/200 및 UTC 일일300 한도다. 새 근거 기반 A5 결과는 LOCAL_AI_USE_REPORT_20261117.txt를 참조한다.
카드의 설명은 result_request_id로 서버가 저장한 추천 근거를 조회한다. 근거가 없으면 상품 요약이며 개인화 이유로 표시하지 않는다.
AI 문장/캐시/규칙 문장과 추천 계산 근거/상품 요약을 따로 표시한다. 화면이 이유 코드나 점수를 만들어 서버에 전달하지 않는다.
M8 보완/M9 로컬 통합은 evaluation/reports/M9_REPORT.txt와 새 m9 회차를 참조한다. M10 배포는 별도다.


## 2026-11-18 고객 디자인 개편
「Pickwear 화면 디자인.zip」의 Noto Sans KR, #29574c 강조색, 상품 카드, 검색 입력 바, 오른쪽 440px 취향 서랍을 적용했다. 패키지/잠금/Vite/API 클라이언트/useApp/reducer는 기존 것을 유지한다. 시안의 4화면 선택 메뉴·샘플 상품·가짜 trace·브라우저 점수식은 사용하지 않는다.
- 실제 2화면: 옷 찾기 / 코디 보드. 취향은 공통 오른쪽 서랍이다.
- 찾기의 결과 수/개인화 강도와 취향의 5개 추천 가중치는 접힌 고급 설정에 보존한다.
- 적용 버튼은 자동 저장을 대체하지 않는다. 분석/저장 대기 중 중복 저장은 비활성화하며 저장 완료 후 닫는다.
- 실제 API의 세부 점수/시간/AI 호출 수 미제공을 0으로 채우지 않는다. A3 성공+A4 대체는 각 trace를 그대로 표시한다.
- 시안의 원복 기능은 구현하지 않았다. 서버 이벤트 취소 계약이 없으며 장식 버튼을 두지 않는다.
- CSS 반응형 구현과 실제 좁은 브라우저/실물 모바일 검수는 구분한다. 새 검수 근거는 evaluation/reports/frontend_design_20261118/ 및 FRONTEND_DESIGN_REPORT_20261118.md 참조.
- 실행: docker compose up -d --no-deps --build frontend. 고객 http://127.0.0.1:3000, 관리자 8501은 별도이며 이번 변경 대상이 아니다.

2026-11-18 박스 모델 정정: 시안 content-box 1344px + 좌우 padding96px에 맞춰 앱 border-box 컨테이너의 전체 최대 폭은1440px다. 실제 웹폰트 로드와
최종 동일 뷰포트 시안 비교는 브라우저 URL 안전 중단 때문에 미확인이다.
비율100% 항목을 낮추면 다른 항목이 모두0인 경우 균등 분배하는 기존 함수가 적용된다.
과거 드래그 관측은 규칙 근거가 아니며, 별도 사용 제한이나 새 재분배 정책은 추가하지 않았다.
빠른 저장·2초 표시·포커스의 격리 테스트와 실제 브라우저 확인은 최종 후속 보고서에서 구분한다.

신상품 제거 정책: `v1-no-newness-20261119`. 기존 freshness_weight/newness_pref는 구형 입력 호환만 유지하며 ignored_fields로 표시하고 계산하지 않는다. 새 입력 UI는 핏·색·가격 문항과 네 가중치를 사용한다. 상품 원문의 신상 표현과 수집 날짜 출처는 신상품 판정 기능이 아니다.
