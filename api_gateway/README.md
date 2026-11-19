# M4 외부 API 계약

M7 추가: `/api/admin/stats`, `/api/admin/events/recent`, `/api/admin/bandit/top`,
`/api/admin/catalog`, `/api/admin/ct`, `/api/admin/reports/{name}`은 GET이며 비어 있지 않은
ADMIN_TOKEN과 일치하는 X-Admin-Token을 요구한다. 빈 설정도401이다. 정상/오류 메타데이터는
기존 계약을 따른다. 상세 관측/분모/리포트 선택/인증 계약은 `dashboard/README.md`에 있다.

8000에서 실행한다. 기존 8002 검색·8003 추천과 발행된 `index/current`를 재사용한다.
런타임에 index/processed만 읽기 전용으로 마운트하며 raw/는 마운트하지 않는다.
현재 9개 상시 서비스 설계를 유지한다. M8 고객 frontend는3000, M7 관리 dashboard는8501이다.
CT는 감시를 수행하고 simulator는 명시적으로 시작할 때만 트래픽을 만든다. data-pipeline은 별도 일회성 작업이다.

M8 표시 계약: budget-set 및 outfit/swap 상품 행의 `item_mean_score`는 기존 세트 계산의 상품 점수 평균이다.
`set_score`, `compatibility_score`, `query_match_score`, `budget_fit_score`, `set_total_price`와 함께
클라이언트가 그대로 표시한다. 점수식·정렬 변경은 없다. UI 계약은 `frontend/README.md`에 있다.

```powershell
docker compose build api-gateway search-engine rec-models
docker compose up -d --no-deps api-gateway search-engine rec-models
```

## 14개 API (M4 12개 + M5 2개)

JSON은 UTF-8이다. 알 수 없는 입력 필드, 잘못된 타입/범위는 422로 거부한다.
모든 JSON 응답·오류에 새 HTTP `request_id`, 실제 로드한 `catalog_version`, `trace`,
`degraded`가 있다. 카탈로그 로딩 실패 시 version은 null/503이다.
상품 ID는 문자열이며 rejected/없는 ID는 404다. 업로드는 별도 API가 아니라 검색 입력이다.

| 메서드·경로 | 입력·출력 |
|---|---|
| POST /api/onboarding | user_id, target_audience(all/men/women), fit_pref(regular/over/slim/any), color_pref(neutral/colorful/any), price_pref(low/medium/high/any), description(선택, 1000자). persona_scores, source, confirmed=false, stored |
| POST /api/onboarding/select | user_id, persona 또는 persona_scores. 유효한 양수 점수를 정규화해 확정. stored, persona_scores, session_interest |
| GET /api/personas | 레지스트리의 personas와 default_scores |
| POST /api/search | PublicSearchRequest: query(200자), image_base64, top_k(1..200), target_audience(all/men/women, 기본 all). results, parsed_query, search_mode, upload_id, ai |
| POST /api/personalized-search | 위 입력 + user_id, personalization_weight(0..1, 기본 .7). similarity_results, personalized_results, personal_blend, 각 결과의 combined_components/personal_components |
| GET /api/recommend | user_id 필수, top_n(1..100), target_audience(all/men/women), preferred_fit(slim/regular/over), 가중치 4종(0..5). recommendations, applied_weights, cache_hit, feature_version, persona_source |
| POST /api/explain-results | user_id, item_ids(1..20), context(1000자), result_request_id(선택). 순서가 같은 reasons, reason_source(ai/template), reason_basis, evidence. A5는 이 API에서만 허용 |
| POST /api/events | user_id, event_type(view/click/cart/purchase/search/outfit_pick/image_error), item_id(search 외 필수), query, request_id(결과 참조), event_id(선택). stored, duplicate, referenced_request_id |
| GET /api/features/{user_id} | features 및 persona_source. 기본 비율은 조회·추천에만 쓰고 확정 저장하지 않음 |
| GET /api/items/{item_id} | 발행 상품 정보와 image_url |
| GET /api/images/{item_id} | size=thumb/original. 실제 assets 객체 키에서 읽은 이미지 |
| GET /health | 서비스별 상태·카탈로그 버전 일치 여부·실제 상품/벡터 건수 |
| POST /api/budget-set | user_id, budget(양의 정수), set_count(1..5, 기본3), query(선택), target_audience(all/men/women), season(선택), include_outer(auto/yes/no), anchor_item_id(선택). sets, set_count, template, parsed_query, budget_shortfall(부족 시) |
| POST /api/outfit/swap | user_id, budget, item_ids(현재 세트2..3개), swap_slot(top/bottom/outer), exclude_item_ids, limit(1..50, 기본6), target_audience, season. alternatives, empty_reason(budget/no_candidates/null) |

설명 계약 v2: 선택 입력 `result_request_id`를 추천 응답의 request_id로 전달한다.
서버는 사용자·요청별로 1시간 보관한 이유 코드/계산 근거와 현재 카탈로그·상품을 대조한다.
검색/코디 결과나 만료·다른 사용자·다른 버전은 근거가 없으면 상품 요약으로 응답한다.
`reason_basis` 배열은 recommendation_evidence 또는 product_summary이며 `evidence`는 확인된 이유 코드·계산값·persona_source 또는 null이다.
기존 `context` 필드는 입력 호환성만 유지하며 v2에서는 생성 근거로 사용하지 않는다. 클라이언트가 주장한 사실을 신뢰하지 않는다.
프롬프트 해시와 verified-reason-v2 계약으로 이전 캐시와 분리한다. 실제 SDK 출력/캐시 재사용 시에도 개수·길이·숫자/미제공 주장 방어 검사를 수행한다.
이 검사는 일반적인 의미적 사실성 증명을 대신하지 않는다. 실패 시 검증된 이유 템플릿 또는 상품 요약 템플릿으로 대체한다.

이미지 성공 응답은 `Cache-Control: max-age=86400`, `X-Request-ID`,
`X-Catalog-Version`, `X-Trace` 헤더를 제공한다. X-Trace는 UTF-8 JSON trace 배열을
URL-safe Base64로 인코딩한 값이다. 이미지 오류는 동일한 JSON 오류 계약을 사용한다.
CORS_ORIGINS(.env 또는 비밀 아닌 환경변수)의 허용 origin에만 CORS 헤더를 제공하며
이미지 메타데이터 헤더도 노출한다. 기본 origin은 http://localhost:5173이다.

## 파이프라인·캐시·노출

Q1/Q2/Q4/Q3/Q5/Q6/Q7은 검색 엔진, Q8(개인화만)·Q9 응답 조립은 게이트웨이다.
Q8은 실제 M2 후보만 M3로 보내며 가격 등 검색 제약을 유지한다. M3 top_n 계약에 따라
개인화 목록은 최대 100개이고 유사도순 목록은 top_k까지 보존한다. 다른 버전의 내부 응답은
합치지 않는다. 추천 엔진 장애 시에도 발행 정보와 입력 후보 안에서만 대체한다.

추천 캐시 키는 catalog_version, feature_version, 정규화한 전체 추천 입력(가중치·대상·핏·
top_n·실제 피처), 속성 모드의 SHA-256이다. 보관 300초. click/cart/purchase/outfit_pick/취향 확정은
feature_version을 원자적으로 증가시켜 이전 캐시를 즉시 사용 대상에서 제외한다.
순수 규칙 파서 결과는 cache:search_intent:rule:{hash}에1시간 보관한다. 키에는 카탈로그 버전,
파서·공통 사전·스키마의 해시와 원문을 포함하며 Redis 장애 시 즉시 규칙 파서로 우회한다.
캐시에 request_id나 R 단계 trace를 저장하지 않는다. 히트 응답은 새 요청 ID와 실제
features/cache/impressions/response trace를 만든다.

게이트웨이가 최종 추천 및 개인화 목록의 노출을 기록한다. 내부 호출에는
record_impressions=false를 보내므로 내부 재시도는 노출을 기록하지 않는다.
캐시 미스·히트 모두 현재 HTTP request_id당 고유 상품 한 번씩 기록하고 Redis Lua의
impression:request:{request_id}(24시간)로 중복을 막는다. `view`는 별도 사용자 이벤트로
SPEC대로 노출을 추가한다. 저장소 장애 시 노출은 skipped/not_confirmed이며 성공으로 표시하지 않는다.

이벤트의 body.request_id는 이전 검색/추천을 참조하는 값이다. 현재 이벤트 HTTP 요청 ID와
별도로 events:recent에 http_request_id/referenced_request_id를 저장한다. 선택적 event_id는
event:dedup:{user}:{event_id}(24시간)로 중복 방지한다. event_id가 없으면 현재 HTTP ID가 기준이며
클라이언트의 별도 재전송까지 자동으로 동일 이벤트로 간주하지 않는다.

피처 TTL: recent_clicks(최근20), click_count, session_interest 7일; persona_scores/preferences 30일;
onboarding_scores 10분, 분석 캐시 1시간. feature_version은 단조 증가한다.
보상은 view .05/click1/cart2/purchase4/outfit_pick2, reward에 별도 누적한다.
click/cart/purchase/outfit_pick은 밴딧 clicks +1, 관심사는 각각 +1/+2/+3/+2다.
Lua가 이벤트 기록·보상·피처 버전·중복 토큰을 함께 처리한다. 미확인 저장은 503/stored=false다.

## AI 계약·호환성

M5 코디는 AI ON/OFF 모두 요청 허용 지점 없음·상한0이다. 내부 검색과 재시도에도
X-AI-Allow:0을 전달하며 추천/교차유사도는 저장 데이터만 사용한다.
생성 오류 후속은 M4_GENERATION_FOLLOWUP_REPORT.txt 참조. 공급자400의 원인은 SDK가 자동으로
전송하던 짧은 X-Server-Timeout이었다. 생성 요청에서 이 서버 지시 헤더만 제거했고 로컬 HTTP/Future
타임아웃과 검색3초/대체여유0.6초는 유지한다. 당시 생성 출력 미검증·OFF 기록은 과거 보고서에 보존한다.
2026-11-17에는3.6의 실제503 고수요 오류를 확인했고, 사용자 승인으로3.1 Flash-Lite를 검수했다.
SDK 최초 import와 클라이언트 생성을 AI ON 서비스의 준비 단계에서 수행하도록 보완했다. 준비 단계는 공급자를 호출하지 않는다.
프로세스 내 연결 풀을 재사용하고 요청마다 남은 HTTP 제한을 전달한다. 종료 시 클라이언트를 닫는다.
A4 검색/온보딩과A5 출력·캐시를 기존 제한 안에서 검증한 뒤 로컬 gateway/search를 AI ON으로 전환했다.
현재 근거는 AI_CONNECTION_FINAL_REPORT.txt이며, 과거 모든 타임아웃이 동일 원인이었다고 소급 단정하지 않는다.
추가 승인1회 결과는 AI_CONNECTION_APPROVED13_REPORT.txt에 별도 보존한다. 새 질의 A3 성공 후 A4는 공유 마감에서 timeout,
Q3 fallback 및 degraded=ai_interpretation을 반환했다. 이 실패는 해결로 바꾸지 않는다.
현재 local-use-20261117은 사용자 승인 생성100/임베딩200 세션누적과 UTC 일일합산300을 함께 적용한다.
connection-20261117의13/6 원장은 보존한다. AI_DISABLED=0과 남은 호출량은 별개다.
현재 사용량은 tools/ai_status.py를 gateway 컨테이너의 python stdin으로 실행해 확인한다. Redis조회 실패는 오류이며0으로 채우지 않는다.
thinking/schema는 유지했고 모델 변경은 위 사용자 승인에 한정된다. 오류는 비밀 제거한 code/status/message/fields와
provider_http / local_sdk_validation / provider_output_validation을 구분하고 Q3 실패는 degraded.ai_interpretation으로 표시한다.

## M5 코디 계약

`outfit.py:build_outfit_sets`는 상품 스냅샷·후보·파싱·유사도·설정만 받는 순수 함수다.
HTTP/Redis는 outfit_service에만 있다. 후보 수는 검색150/추천50, 고정 상품 모드 추천100이며
O2의 서비스 제외·묶음/분류충돌·대상·계절·예산 조건을 보충 후보와 교체에도 적용한다.
슬롯별3개 미만이면 최대15개까지 persona_fit(없으면 등록일) 순으로 보충한다.
나머지 슬롯의 미사용 최저가를 예약하고 세트 간 상품 중복을 막는다. 고정 상품만 재사용한다.
상품 점수는 SPEC7.3, 세트 점수는7.5를 그대로 적용하고 분해값을 반환한다.
세트 다양화의 중분류 감점은 다음 세트 선택 순서에 적용하며 세트 점수는7.3의 상품 점수를 사용한다.
아우터 고정이면 with_outer를 강제한다. 고정 상품이 없거나 제외 대상이면400, 최소 필요금액이
예산을 넘으면200/sets:[]/budget_shortfall:{anchor_price,min_required}다. 일반 후보2개 미만은400이다.
교체는 현재 상품과 exclude_item_ids를 제외하고 유지 상품 가격을 먼저 차감한다.
성공 세트의 실제 개수는 요청보다 작을 수 있다. 없는 상품으로 빈자리를 채우지 않는다.

슬롯 풀은 cache:outfit_pool:{user_id}에600초 보관한다. catalog_version·feature_version·대상·계절이
맞는 스냅샷만 재사용한다. 캐시가 없거나 맞지 않으면 후보를 다시 만들며 현재 예산·제외조건은 항상 재검사한다.
검색 장애는 추천 후보로, 추천 장애는 발행 페르소나 목록으로, Redis 장애는 기본 피처와 캐시 생략으로,
교차유사도 장애는 빈 행렬과 SPEC7.5 대체 계산으로 응답하고 trace/degraded에 남긴다.
고정 상품의 전체 후보 anchor_fit은 기존 유효 벡터의 단일 내적으로 계산하며 재생성하지 않는다.
상품 상세와 이미지는 기존 API 주소를 그대로 사용한다. 코디 생성에는 노출/클릭 이벤트를 자동 주입하지 않는다.
검수 기록은 M5_REPORT.txt와 evaluation/reports/m5/에 보존한다. 검색어 없는 생성 p95 기준은500ms다.

공개 검색·개인화 검색·추천·온보딩의 쇼핑 대상은 `all/men/women`이다.
all은 성별 제한 없음, men/women은 해당 성별과 unisex를 포함한다.
상품 성별 unisex는 공개 쇼핑 대상 값이 아니다(422). 검색 내부 기존 계약에는 all을 null로 변환하며
men/women은 그대로 보낸다. 개인화 재정렬에도 쇼핑 대상을 전달한다.
검색 문장의 성별 해석과 SPEC 5.5의 후보 부족 시 계절→성별 완화는 유지하고 trace.relaxed에 기록한다.
따라서 명시된 검색 완화가 발생한 경우와 처음부터 전체를 요청한 all을 구분한다.

설정은 저장소 루트 `.env`(확장명 없는 정확한 파일명)에서 시작 시 한 번 로드한다.
컨테이너에는 `./.env:/app/.env:ro`로 전달한다. 비밀 `LLM_API_KEY`는 이 파일에서만 읽는다.
AI_DISABLED 등 허용된 비밀 아닌 설정은 프로세스 환경변수가 .env보다 우선한다.
Compose의 AI_DISABLED는 시작 환경/.env에서 컨테이너로 전달되므로 변경 후 해당 서비스 재생성이 필요하다.
모델·키 로딩도 캐시하므로 변경 후 gateway/search를 재시작한다. health.ai_configuration은 키 존재 상태만 제공한다.

실제 SDK import/call은 common/ai_gateway.py에만 있다. .env의 키를 읽으며 비밀을
환경변수·로그로 복사하지 않는다. 2026-11-17 사용자 결정에 따라 GENERATION_MODEL=gemini-3.1-flash-lite를
명시한다. 이전3.6 검수 기록은 보존하며 다른 모델이나 자동 연결 별칭으로 자동 전환하지 않는다.
GENERATION_THINKING_LEVEL=MINIMAL, include_thoughts=false를 명시한다.
공식3.1 Flash-Lite 문서는 구조화 출력과 MINIMAL 추론을 지원한다. 최소 추론은 추론 완전 비활성화를 뜻하지 않는다.
설정/SDK 스키마 검증과 실제 공급자 연결 성공은 별개다. 최신 연결은 AI_CONNECTION_FINAL_REPORT.txt, 과거 실패는 M4_LIVE_AI_REPORT.txt를 확인한다.
모델/SDK/정책 변경 시 기존 캐시와 호환되는 것으로 가정하지 않는다.

A3는 gemini-embedding-2, 768차원만 허용한다. 다른 모델로 자동 전환하지 않는다.
텍스트는 원천 target-v1의 `Find a clothing product photo showing:` 접두사를 쓴다.
이미지는 첫 프레임, EXIF 회전, 흰색 알파 합성, RGB JPEG 품질90, 최대768(확대/자르기 없음)으로
전처리한다. 현재 Pillow 전처리 규약은 원천 Sharp 구현과 별도 버전으로 캐시 키에 기록한다.
Gemini Embedding 2에는 task_type을 보내지 않고 문장 지시문과 멀티모달 contents를 사용한다.
과거 responseModelVersion=null/model_and_version_verified=false는 변경하지 않는다.
현재 키 읽기·실연결 결과는 evaluation/reports/M4_LIVE_AI_REPORT.txt를 확인한다. 현재 API 연결 성공을 과거 모델 버전·벡터 의미적 호환성·검색 품질 검증으로 확대하지 않는다.

공식 근거:
- https://ai.google.dev/gemini-api/docs/embeddings
- https://ai.google.dev/gemini-api/docs/models/gemini-embedding-2
- https://ai.google.dev/gemini-api/docs/models/gemini-3.6-flash
- https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite
- https://ai.google.dev/gemini-api/docs/generate-content/thinking
- https://ai.google.dev/gemini-api/docs/structured-output

검색 실제 공급자 시도 상한은 재시도 포함2회. A3 우선, 텍스트+이미지로 소진되면 Q3 생략.
AI OFF/캐시 적중은 실제 호출0. SDK HttpRetryOptions(attempts=1)은 최초 요청 포함1회다.
게이트웨이→검색은 전체3초/추천2초 안에 최대2시도이며 검색 retry에는 X-AI-Allow:0을 보낸다.
X-Deadline-Unix와 X-Request-ID를 공유하고 AI는 남은 시간에서 검색 대체 경로용 .6초를 남긴다.
Redis의 ai:request:{id}:calls 및 ai:daily:{UTC날짜}를 원자적으로 증가시킨다(2일 보관).
Redis 불통이면 실제 AI를 부르지 않는다. 캐시 키에는 모델·차원·전처리/입력 규약·입력 해시·스키마가 있다.
API의 ai.records와 Redis metrics:ai_calls/ai_result는 공급자 실행/실패/캐시/생략을 구분한다.
생성 캐시는 모델·입력(프롬프트) 해시·스키마·AI 모드·thinking level·generation-v2로 구분한다.
온보딩 외부 캐시도 모델·프롬프트·스키마·레지스트리·모드를 포함하고 AI ON 실패 대체 결과는 저장하지 않는다.
A3 캐시 키/값과 상품 벡터는 변경하지 않는다. Redis 전체 초기화는 하지 않는다.
공급자 성공 기록에는 요청 모델, 제공되는 응답 모델 버전, 토큰 사용량, 지연을 담는다.
캐시 기록의 cached_metadata는 이전 성공의 출처이며 이번 공급자 실행을 의미하지 않는다.
검색의 ai.provider_calls는 재시도를 합산한 요청 원장을 조회하며 확인 불가 시 null로 표시한다.
AI OFF는 게이트웨이가 내부 허용 헤더도 꺼서 0회를 보장한다. 누적 지표를 초기화하지 않는다.

## 장애·업로드

검색 장애는 검색503, 추천은 유지. 추천 장애는 페르소나 기반 대체 추천.
Redis 장애는 기본 취향·캐시 우회·기록 생략, 저장 API는503. MinIO 장애는 이미지/업로드503.
AI 장애·출력 오류·한도는 규칙/키워드/템플릿으로 대체한다. 이미지만 있고 A3 불가면503.
대체 결과에도 rejected/클릭 제외·성별·가격·입력 후보 범위를 지킨다.

base64 디코딩 바이트5MB 이하와 실제 JPEG/PNG 디코딩을 검증한 뒤 uploads/UUID에 저장한다.
uploads-seven-days 수명 규칙은 Filter.Prefix=uploads/, Expiration.Days=7이며 기존 다른 규칙을 보존한다.
상품 images/original, images/thumb, runs에 수명 규칙을 적용하지 않는다.
업로드 저장 후 검색 실패 시에도 upload_id를 오류 응답에 포함한다.

## 검수와 M5 인계

M4 후속 검수: `tools/m4_followup_bench.py after --n 100`, `tools/m4_followup_http.py`.
결과는 `evaluation/reports/m4_followup/`와 `M4_FOLLOWUP_REPORT.txt`에 별도로 보존한다.
이미 존재하는 측정 파일은 덮어쓰지 않으므로 반복 측정은 새 label을 사용한다.
내부 HTTP는 연결 풀을 재사용하고 동일 X-Request-ID를 전달한다.
trace는 요청 직렬화, HTTP 왕복, 응답 디코딩, 내부 단계 시간을 구분한다.
Server-Timing의 json_prepare/json_render는 JSON 응답 준비/직렬화 시간(ms)이다.
HTTP 왕복에는 서버 실행이 포함되므로 단계 시간을 중복 합산하지 않는다.
search_and_features는 독립 병렬 그룹이며 Q8은 응답 조립/혼합 시간을 포함한다.
추천 결과 캐시 미적중과 별개로 페르소나 적합도 중간 계산만 버전별 메모리 LRU(32개)에 재사용한다.
전체 후보·점수식·정렬 규칙은 유지한다. R1 trace는 이 중간 캐시 hit/miss를 별도로 기록한다.
게이트웨이에서 Redis 장애를 확인하면 내부 `X-Redis-Unavailable:1`을 전달해 같은 요청의 rec 재접속을 생략한다.
이 힌트는 요청 범위이며 기존 5초 재연결 cooldown 후 정상 조회를 다시 시도한다. 영구 장애 상태로 저장하지 않는다.

```powershell
.\.venv\Scripts\python.exe -X utf8 tools/m4_audit_env.py start
$env:M4_TEST_REDIS_URL='redis://127.0.0.1:6394/15'
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -X utf8 tools/m4_http_audit.py
.\.venv\Scripts\python.exe -X utf8 tools/m4_audit_env.py stop
```

검수는 별도 Redis DB15/접두사 및 복제 서비스8004를 사용한다. 장애 주입은 복제 컨테이너만
대상으로 하며 운영 MinIO/Redis를 중단하지 않는다. 테스트 Redis 통계를 초기화하지 않는다.
결과는 evaluation/reports/M4_REPORT.txt와 m4_http_audit.json, m4_tests.txt에 있다.

M5는 budget-set/outfit-swap만 추가한다. 발행 Catalog, cross-similarity, 이미지 API,
Features와 Work/Pipeline, request_policy를 재사용하고 코디 정책은 허용 지점 없음·상한0으로 설정한다.
2026-11-16 실연결 검수에서 키 읽기와 A3 텍스트·이미지 임베딩, 이미지 캐시0회를 확인했다.
A4 검색 해석은 시간 예산 내 타임아웃, 온보딩/A5는 공급자 요청 오류로 대체됐다.
당시 총6회 상한 소진 후 AI_DISABLED=1을 유지했다. 이는 과거 상태이며 현재는 승인된 로컬 AI ON이다. 상세 이력은 M4_LIVE_AI_REPORT.txt 참조.
과거 생성 모델 버전, 원천 Sharp와 현재 Pillow 전처리 차이 및 의미적 검색 품질은 여전히 별도 확인 사항이다.

## 관리 대시보드 6탭 계약 (2026-11-17)
관리 GET/POST 모두 X-Admin-Token 필수. 공통 정상/오류 request_id/catalog_version/trace 유지.
- GET /api/admin/catalog/flagged?page=1: page_size20, total 실제 집계, item_id 문자열 오름차순. 기존 catalog.flagged_items 첫200 정보와 counts는 유지.
- POST /api/admin/recommend-preview: preview_id, snapshot_id(optional), refresh_snapshot(false), persona_scores, recent_clicks, target_audience all/men/women, top_n1..100, optional5weights0..5. 내부 /admin-preview는 실제 R1~R5를 재사용하며 피처/추천캐시/노출/보상 기록 없음. snapshot은 rec 프로세스 내 최대64 비교 세션, 명시 refresh만 갱신. 없는 snapshot ID는 오류; 가용하지 않은 Redis를 정상 빈 snapshot으로 표시하지 않는다. rank_score=raw_score, final_score=표시score; 기존 R4/후보/탐색 분해 유지.
- POST /api/admin/onboarding-compare: 기존 onboarding 필드+allow_ai. rule_scores/final_scores/keyword_hits/ai_status/ai.records, pending 미저장. allow_ai=false면 규칙만 계산, true여도 기존 A4조건 유지.
- catalog.vector_coverage는 source/service별 같은 집합 분자/분모, human_error_rate는 optional HUMAN_VERIFICATION_FILE의 개별 ro CSV 검증. 파일없음 unverified, 형식오류 invalid, 표본없음 no_samples, 완료 verified. ATTR_MODE 자동 변경 없음.
- personas에는 표시용color/questions 추가. bandit/top은 상품명/가격/image_url/catalog_status 추가, item_count 의미 유지.
- stats.observation은 새 시작 이후 요청/단계/kind 중복제거 fallback, 같은 구간 공급자/요청비율. 미수신 AI수는 unknown. 기존 lifetime와 별도, admin/health/API(합성 포함) 범위 명시. ai_modes는 gateway/search actual health, ai_usage는 현/과거 원장 읽기 전용.
- reports는 완료 M6묶음 및 독립 ab-* / M6내ab.json 호환, 날짜UTC정규화 선택. 미측정/실패/버전불일치를 숨기지 않는다.

교체 응답에 current_set_components와 각 대안 delta_set_score를 추가했다. 같은 교체 시점 풀/유사도에서 기존 점수식으로 계산한 차이이며 이전 생성 응답 점수와 기준이 다를 수 있다. 원래 대안 순위·예산·필터는 변경하지 않는다.

관측 schema_version=2는 metrics:observation:v2:* 키를 사용한다. 개발 중 v1 키와 기존 lifetime 카운터는 삭제/초기화하지 않고 새 정책·의존성·unclassified 분류와 혼합하지 않는다. 입력 검증 실패 자체를 의존성 fallback으로 세지 않는다.

추천 캐시 적중 시 과거 internal_timing/internal_attempts/internal_retry_history는 cache_origin.transport에 보존한다. scope=cache_creation_only는 캐시 생성 시점의 출처이며 현재 요청의 상류 호출·시간이 아니다. 현재 요청은 request_id와 trace로 판단한다. 캐시 미적중의 internal_timing은 현재 상류 호출 정보다.

추천 지연 후속 계측: gateway의 추천·개인화 검색·코디·교체와 rec의 추천·재정렬·교차 유사도는
REQUEST_BOUNDARY JSON 로그에 같은 request_id, catalog_version, UTC 시작/종료, 경과 시간을 기록한다.
입력·사용자 ID·헤더·비밀값은 기록하지 않는다. 이 시간은 미들웨어 응답 헤더 준비 범위이며
브라우저 전체 HTTP 시간이나 CPU 계산 시간은 아니다. 부모/자식 시간을 합산하지 않는다.
시작 로그만 남으면 종료 미관측으로 다룬다. 과거 로그의 누락된 요청 ID는 소급 복원하지 않는다.

신상품 제거 정책: `v1-no-newness-20261119`. 기존 freshness_weight/newness_pref는 구형 입력 호환만 유지하며 ignored_fields로 표시하고 계산하지 않는다. 새 입력 UI는 핏·색·가격 문항과 네 가중치를 사용한다. 상품 원문의 신상 표현과 수집 날짜 출처는 신상품 판정 기능이 아니다.
