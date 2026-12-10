# Pickwear 코디 추천 서비스 — 설계 명세서 v2

## V1 후속 정책 개정: 신상품·최신성 제거 (2026-11-19)

정책 식별자 `v1-no-newness-20261119`. 랜덤 수집 카탈로그의 날짜는 출시일/신상품 근거가 아니다.
아래 계약은 4장의 날짜 파생, 5장 검색 동점, 6장 R1~R5, 7장 보충, 8장 취향,
10장 입력, 11장 평가, 12장 화면의 기존 신상품 조항을 대체한다. V2 흐름/API는 도입하지 않는다.
- 가중치는 personalization/price/diversity/exploration 네 가지, 범위0~5. 각 기존 기본값·PROFILE 값 유지.
  R3의 (0.6*candidate_norm+0.4*w_persona*persona_norm)/(0.6+0.4*w_persona)는 그대로다.
  가중치 합으로 재정규화하지 않는다. R2 fresh_boost, R4 0.002*w_fresh, R5 0.30*w_fresh*is_new 항은 제거한다.
- 날짜 기반 동점/조회/보충 순서는 item_id 문자열 오름차순으로 대체한다. 사용자 최근 클릭 순서는 유지한다.
- 페르소나 내부 ID·개수·색·비율과 나머지 규칙은 유지한다. new_item 규칙만 삭제하고,
  기존 rule_increment/score_smoothing과 전체 페르소나 합 정규화를 유지하여 모든 상품 점수를 재계산한다.
  기존 유효 벡터로 페르소나별 상위200개 평균 centroid를 재계산한다. 임베딩/FAISS/이웃/이미지는 재생성하지 않는다.
- 신규 발행 items에서는 추정 item_age_days/is_new_item을 제거한다. registered_at은 출처 기록으로만 보존하며 계산에 사용하지 않는다.
- 온보딩은 핏·색·가격 문항과 선택 자유 입력, 직접 비율 조절을 유지한다. newness 문항/최신성 키워드 가산은 제거한다.
  구형 freshness_weight/newness_pref는 유효한 과거 입력을 수용하되 계산에서 무시하고 ignored_fields/trace로 알린다.
  기존 저장 비율·대상·핏·클릭·밴딧은 삭제/재분석하지 않는다. '신상'이 포함된 상품명 원문은 보존한다.
- 신상품 UI/점수분해/이유코드/정렬을 제거한다. 나머지 V1 디자인·400ms 자동저장·코디 두 벌 허용 정책 유지.
- 정책/카탈로그/registry·프롬프트 버전으로 영향받는 결과/분석/설명 캐시를 분리한다. 임베딩 캐시·AI 원장 보존.
- 파생 전용 새 버전을 생성하고 기존 S8 실제 검증·정상 publish 절차로 발행한다. raw/원천/이전 버전은 변경하지 않는다.
  새 manifest의 registry SHA·정책을 로더에서 확인한다. 신상품 불변성, ID집합, 점수·centroid 정합성을 검증한다.


Nov 15, 2026 · @가은

## 0. 한눈에 보기

이 서비스는 무신사 상품 10,410건으로 검색·개인화 추천·예산 코디 추천을 제공한다. 설계의 중심은 AI가 아니라 **저장 → 큐레이션 → 색인 → 검색 → 조합 → 표시**로 이어지는 우리 소프트웨어 파이프라인이고, AI는 그 안의 다섯 지점에서만 부품으로 쓰인다.

**0.1 어디까지가 우리 소프트웨어인가**

```text
                      우리 소프트웨어                                   AI가 쓰이는 지점
[수집·저장]  원천 DB 읽기 → 이미지를 객체 저장소에 저장 → 이미지 검사·썸네일
[큐레이션]  속성 정규화 → 규칙 검사로 승인·보류·제외 분류                A1 속성 붙이기(수집 때 완료된 값을 검사)
[색인]      벡터 검증 → 벡터 색인 생성 → 버전 발행                      A2 상품 이미지 → 벡터
[검색]      입력 검증 → 규칙 파서 → 벡터 검색 → 조건 필터 → 결합         A3 검색어 → 벡터 / A4 규칙이 못 푼 해석
[추천]      후보 생성 → 규칙 랭킹 → 리랭크 → 탐색 슬롯                   (없음)
[코디]      슬롯 분류 → 예산 예약 조합 → 세트 점수                        (없음)
[표시]      응답 조립 + 처리 단계 기록 → 화면에 펼쳐 표시                  A5 추천 이유 문장(선택)
[운영]      이벤트 수집 → 캐시 무효화 → 밴딧 보상 → 지표 → 대시보드        (없음)
```

- 검색 요청 한 건의 AI 호출은 최대 3회(텍스트 A3·사진 A3·필요한 A4 각 1회)이고 캐시에 있으면 0회다. 추천과 코디 요청은 항상 0회다. 2026-11-27 결합 검색 보완 요청에 따른 후보 계약이며 운영 반영은 별도다.
- AI 키를 빼도 검색(키워드 방식)·추천·코디가 동작한다.
- 모든 응답은 어떤 단계를 거쳤는지(`trace`)를 담고, 화면이 그것을 보여 준다.

**0.2 요구된 것과 이 문서의 답**

| 요구 | 답 | 장 |
| --- | --- | --- |
| 어디서부터 어디까지 직접 하는지 보여 달라 | AI 호출 지점 5곳과 각각의 검증·대체 경로 | 2 |
| 소프트웨어 요구사항을 넣어라 | 기능 13개, 비기능 8개와 검증 방법 | 1 |
| 사진을 비정형 저장소에 넣어라 | 객체 저장소·상품 정보·벡터 색인의 세 저장소 | 3 |
| AI가 검색할 수 있는 공간을 만들어라 | 버전을 붙여 발행하는 벡터 색인 | 3, 4 |
| 처리 결과를 큐레이팅해라 | AI가 붙인 속성을 규칙으로 검사하는 8단계 수집 파이프라인 | 4 |
| 찾은 것을 다시 펼쳐 보여 달라 | 검색 공간에서 ID만 찾고 사진·상품 정보로 다시 결합해 보여 주는 9단계 검색(Q7). 처리 과정 패널은 요구된 것이 아니라 우리가 더한 설계 | 5, 12 |
| AI에 던지고 받는 것만 보인다 | 추천·코디는 AI 호출 0회, AI 없이 시연 | 6, 7, 14 |

**0.3 Claude Code에 넣는 방법**

1. 이 탭을 Markdown으로 내려받아 새 레포 루트에 `SPEC.md`로 둔다.
2. 참고 프로젝트(FitFind `multimodal-search-engine`)를 `reference/fitfind/`에 둔다. 점수식을 대조할 때만 읽는다.
3. 원천 DB를 `data/raw/catalog_candidate.sqlite`에 둔다.
4. 13장의 `CLAUDE.md` 내용을 레포 루트에 저장한다.
5. 13장의 마일스톤 프롬프트를 M0부터 하나씩 실행하고, 수용 기준을 통과하면 커밋한 뒤 다음으로 간다.

이 문서의 숫자(건수, 가중치, 임계값)는 실제 DB를 조사한 값과 참고 프로젝트 코드에서 읽은 값이다. 모두 모듈 상단에 이름 붙인 상수로 선언한다.

## 1. 요구사항

기능 요구사항 13개와 비기능 요구사항 8개다. 모든 항목은 자동 테스트나 스크립트로 확인할 수 있게 검증 방법을 붙였다.

| 번호 | 기능 요구사항 | 검증 | 장 |
| --- | --- | --- | --- |
| FR-01 | 상품 이미지를 객체 저장소에 저장하고 `item_id`로 조회한다 | `GET /api/images/{id}`가 200. `assets`의 ok 건수 = 저장 객체 수 | 3, 4 |
| FR-02 | 수집 파이프라인은 단계별 건수와 탈락 사유를 기록한다 | `manifest.json`에서 동일 집합을 전달하는 단계 사이의 in/out 정합성을 확인하고 상품·이미지·벡터별 입력 집합·출처·제외 건수를 구분 | 4 |
| FR-03 | AI가 붙인 속성을 규칙으로 검사해 승인·보류·제외로 분류한다 | `tests/test_curation.py`, 사유별 건수 출력 | 4 |
| FR-04 | 검색어에서 색상·종류·계절·핏·성별·가격을 AI 없이 추출한다 | `tests/test_query_parser.py` 예문 50개 | 5 |
| FR-05 | 벡터 검색 결과(ID)를 상품 정보·이미지와 결합해 반환한다 | 응답의 모든 상품에 필수 필드와 유효한 이미지 주소 | 5 |
| FR-06 | 사용자가 올린 이미지를 저장하고 비슷한 상품을 찾는다 | 업로드 → `uploads/`에 객체 생성 → 검색 결과 | 5 |
| FR-07 | 페르소나 비율과 세션 클릭으로 개인화 추천을 만든다 | M3·M4 수용 기준 | 6 |
| FR-08 | 예산 안에서 상의·바지·아우터 세트를 조합한다 | M5 수용 기준 | 7 |
| FR-09 | 모든 응답에 처리 단계 기록을 담고 화면에 표시한다 | 응답 스키마 테스트, 프론트 패널 | 5, 12 |
| FR-10 | 클릭·장바구니·구매 이벤트가 다음 추천에 반영된다 | 클릭 3건 뒤 추천 상위 10건이 바뀜 | 6, 10 |
| FR-11 | 대시보드에서 파이프라인 상태와 요청당 AI 호출 수를 본다 | M7 수용 기준 | 11 |
| FR-12 | 사용자가 고른 옷을 고정해 코디를 만들고, 예산이 모자라면 필요한 최소 금액을 알려 준다 | 고정 상품이 모든 세트에 포함됨. 예산 부족 요청에 budget\_shortfall 반환 | 7.8, 12 |
| FR-13 | 코디의 한 슬롯만 다른 옷으로 바꾸고 합계와 점수를 다시 계산한다 | 대안이 전부 예산 이하이고 이미 본 상품이 다시 나오지 않음 | 7.9, 12 |

| 번호 | 비기능 요구사항 | 기준 | 검증 |
| --- | --- | --- | --- |
| NFR-01 | AI 독립성 | AI 키가 없어도 검색(키워드)·추천·코디가 200을 반환 | `tools/smoke_test.sh --no-ai` |
| NFR-02 | AI 호출 상한 | 검색 요청당 3회 이하, 추천·코디 0회 | 호출 카운터 전후 비교 테스트 |
| NFR-03 | 응답 시간 | 추천 p95 200ms 이하, 코디(검색어 없음) p95 500ms 이하 | `reports/latency.json` |
| NFR-04 | AI 출력 검증 | 스키마에 안 맞는 AI 출력은 전부 폐기하고 대체 경로 사용 | 잘못된 출력을 넣는 단위 테스트 |
| NFR-05 | 재실행 안전성 | 수집 파이프라인을 두 번 돌려도 결과와 객체 수가 같다 | 2회 실행 후 manifest 비교 |
| NFR-06 | 장애 격리 | Redis·객체 저장소·검색 엔진 중 하나가 죽어도 나머지 기능은 응답 | 컨테이너를 하나씩 내리는 테스트 |
| NFR-07 | 추적 가능성 | 모든 응답에 `request_id`, `catalog_version`, `trace` | 응답 스키마 테스트 |
| NFR-08 | 원천 보호 | 원천 DB는 읽기 전용, 이미지 수집은 초당 2건 이하 | 코드 검토, 수집 로그 |

## 2. AI 경계

AI를 부르는 곳은 다섯 군데뿐이고, 전부 `common/ai_gateway.py` 한 모듈을 지난다. 이 모듈이 타임아웃, 출력 검증, 캐시, 호출 기록을 맡는다. 다른 파일에서는 AI SDK를 import하지 않는다.

| 번호 | AI가 하는 일 | 시점 | 출력 계약 | 우리 코드의 검증 | AI가 없을 때 |
| --- | --- | --- | --- | --- | --- |
| A1 | 상품 사진·정보에 속성 붙이기 | 수집 때 1회(이미 완료) | 정해진 값 목록(색상 19종, 핏 3종 등) | 4장의 큐레이션 검사, 표본 100건 사람 검증 | 저장된 값 사용 |
| A2 | 상품 이미지를 벡터로 변환 | 원천 생성 결과 가져오기(M1b 검증 완료) | float 768개 | 차원, NaN, 중복 ID 검사 후 L2 정규화 | 벡터 없는 상품은 속성 신호로만 추천 |
| A3 | 검색어·업로드 사진을 벡터로 변환 | 검색 요청 때 | float 768개 | 차원 검사, 7일 캐시, 타임아웃 3초 | 키워드 검색으로 대체 |
| A4 | 규칙으로 못 푼 검색어 해석, 온보딩 페르소나 점수 | 필요할 때만 | JSON 스키마(허용된 키와 값만) | 스키마에 안 맞으면 폐기, 허용 목록 밖의 값 제거, 타임아웃 5초 | 키워드 규칙 |
| A5 | 추천 이유 문장 다듬기 | 사용자가 버튼을 누를 때 | 문장 배열(개수 고정) | 개수·길이 검사 | 템플릿 문장 |

**`ai_gateway.py`가 제공하는 함수**

| 함수 | 쓰는 지점 | 동작 |
| --- | --- | --- |
| `embed_text(text) -> list[float]` | A3 | 캐시 조회 → 호출 → 차원 768 검사 → 캐시 저장. 실패 시 `AIUnavailable` 예외 |
| `embed_image(bytes) -> list[float]` | A3 | 위와 같음. 캐시 키는 이미지 sha256 |
| `complete_json(prompt, schema) -> dict` | A4 | 호출 → JSON 파싱 → 스키마 검증. 실패 시 `AIInvalidOutput` 또는 `AIUnavailable` |
| `complete_list(prompt, n, max_len) -> list[str]` | A5 | 호출 → 개수 n, 길이 검사 |

- 실제 공급자 시도마다(실패·재시도 포함) Redis `metrics:ai_calls:{A3|A4|A5}`를 1 올리고, 성공·실패·캐시 적중을 `metrics:ai_result:{지점}:{ok|fail|cache}`에 센다. 캐시 적중과 `AI_DISABLED=1`은 공급자 호출 0회다.
- 검색 요청의 실제 공급자 호출 상한은 내부 재시도를 합해 3회다. 텍스트 A3·사진 A3·규칙 residual을 읽는 A4는 입력이 독립적이므로 함께 시작한다. 규칙 해석이나 캐시만으로 처리한 지점은 공급자를 호출하지 않는다. 원자적 공통 원장 예약, 공유3초·응답 예약0.6초, SDK 재시도 금지를 유지한다. 마감/취소 뒤 새 공급자 호출을 시작하지 않으며 이미 시작한 transport의 종료와 응답 대체를 구분한다. 코디에는 허용 지점 없음/상한0을 지정한다.
- 요청별 상한과 `AI_DAILY_LIMIT`을 Redis에서 원자적으로 확인한다. Redis 장애로 공통 한도를 확인하지 못하면 실제 AI 호출을 생략한다. 캐시 키에는 모델·차원·입력 규약·입력 해시·출력 스키마를 포함한다.
- A5는 `/api/explain-results`에서만 호출하고 추천 API에서는 호출하지 않는다. 원천의 `model_and_version_verified=false`는 보존하며, 현재 질의 API 연동 검증과 과거 생성 모델 버전 검증을 구분한다.
- 2026-11-17 로컬 사용 승인: `local-use-20261117` 원장의 생성100·임베딩200 누적 한도와 UTC 일일 합산300을 함께 적용한다. 세션은 재시작/날짜 변경으로 초기화하지 않는다. 호출 수 상한이며 금액 상한은 아니다. 기존 검수 원장13/6은 보존한다. 검색 A4는 공유3초/예약0.6초 안에서 시도하고 실패 시 규칙 조건을 보존한다.
- A5의 `result_request_id`는 서버가 반환한 추천 근거 조회용이다. 같은 사용자·카탈로그·상품의 근거가 확인된 경우만 사용하며, 근거가 없으면 상품 요약으로 구분한다. 새 근거 계약/프롬프트는 별도 캐시 키로 구분하고 기존 캐시는 삭제하지 않는다.
- 호출부는 예외를 받으면 표의 "AI가 없을 때" 경로로 간다. 예외를 삼키고 빈 결과를 돌려주지 않는다.
- 임베딩 모델은 운영 DB의 상품 벡터를 만든 것과 같은 `gemini-embedding-2`(768차원)다. 호출 형식은 공식 문서를 확인해 구현한다.
- 프롬프트는 `common/prompts/` 아래 파일로 두고, 각 파일 옆에 출력 스키마(JSON Schema)를 둔다. 프롬프트를 바꾸면 스키마 테스트가 함께 돈다.
- A1과 A2는 이 레포에서 호출하지 않는다. 이미 만들어진 결과를 받아 검사만 한다.

## 3. 데이터와 저장소

원천은 SQLite 파일 하나이고, 서비스는 이것을 직접 읽지 않는다. 수집 파이프라인이 사진·상품 정보·벡터를 세 저장소로 나눠 담고, 서비스는 그 세 저장소만 읽는다.

**3.1 원천 DB (`data/raw/catalog_candidate.sqlite`)**

| 항목 | 실제 값 |
| --- | --- |
| 테이블 | `products` 10,410행(PK `id`). 수집 원문 JSON은 `catalog_raw_imports.payload`, 속성별 검증 상태는 `attribute_provenance` |
| 카테고리 `category` | `top` 3,470 · `pants` 3,473 · `outer` 3,467. 원피스·신발·액세서리 없음 |
| 중분류 `sub_category` | 표기가 정리되지 않은 337종 |
| 성별 `gender` | `women` 4,161 · `men` 3,606 · `unisex` 2,643 |
| 가격 `price` | 실제 판매가(원), 결측 0. 중앙값 상의 49,000 · 바지 62,190 · 아우터 109,000 |
| 정가 | raw payload의 `normal_price`. 할인율 중앙값 20% |
| 색상 `color_main` | 19종, 결측 0: `black, gray, navy, brown, blue, khaki, beige, white, ivory, skyblue, wine, green, pink, purple, red, yellow, mint, orange, silver` |
| 그 외 속성 | `season`(봄·여름·가을·겨울 조합), `fit`(regular·over·slim), `thickness`(thin·normal·thick), `length`, `sleeve`, `material`(86%), `color_sub`(16%) |
| 이미지·링크 | `image_url`(image.msscdn.net), `url` 결측 0 |
| 등록일 | 컬럼은 없고 `image_url` 경로에 8자리 날짜가 전 상품에 있음. 최신 2026-10-08 |
| 없는 것 | 리뷰·좋아요·판매량(인기도), 구매·클릭 로그, 스타일 태그, 벡터 |

- 속성은 전부 AI가 붙였고 검증 상태가 `source_provided_unverified`다.
- 동봉 원천 벡터는 10,282건(768차원 float32), 원천 상품 중 미보유는 128건이다. 요청 모델은 `gemini-embedding-2`이며 과거 생성 모델 버전 검증 미완료 표시는 유지한다. 발행 `v20261116-0441`의 서비스 상품은 10,246건, 서비스 벡터는 10,229건, 서비스 벡터 미보유는 17건이다. 미보유 상품도 기존 키워드·속성 경로에 포함한다.
- 인기도가 없으므로 이 설계에는 인기도를 쓰는 항이 하나도 없다.

**3.2 저장소 세 가지**

| 저장소 | 기술 | 저장하는 것 | 키 |
| --- | --- | --- | --- |
| 객체 저장소(비정형) | MinIO, S3 호환 API, 버킷 `pickwear` | 상품 이미지 원본·썸네일, 사용자가 올린 검색 이미지, 파이프라인 실행 기록 | `images/original/{item_id}.jpg`, `images/thumb/{item_id}.webp`, `uploads/{yyyymmdd}/{uuid}.jpg`, `runs/{run_id}/manifest.json` |
| 상품 정보(정형) | `data/processed/items.parquet`, `assets.parquet` | 상품 속성, 큐레이션 상태, 이미지 파일 정보 | `item_id` |
| 벡터 색인 | `data/index/{catalog_version}/faiss.index`, `item_embeddings.npy`, `item_ids.json`, `item_neighbors.parquet` | 상품 이미지 벡터 768차원, 상품별 유사 상품 40개 | 행 번호 ↔ `item_id` |

- 세 저장소를 잇는 키는 `item_id` 하나다. 문자열 그대로 쓰고 숫자로 바꾸거나 0을 채우지 않는다.
- 프론트는 무신사 이미지 주소를 직접 부르지 않는다. 게이트웨이 `GET /api/images/{item_id}?size=thumb`(또는 `original`)이 객체 저장소에서 읽어 전달하고 `Cache-Control: max-age=86400`을 붙인다. 바이너리 응답의 메타데이터는 X-Request-ID, X-Catalog-Version, X-Trace 헤더로 전달한다. X-Trace는 UTF-8 JSON 배열의 URL-safe Base64이며 오류는 JSON 계약을 유지한다. uploads/의 7일 삭제 수명 규칙은 상품 이미지와 runs/에 적용하지 않는다.
- `uploads/`는 버킷 수명 규칙으로 7일 뒤 삭제한다.
- 색인은 버전 폴더에 만들고 `data/index/current`(버전 이름이 적힌 텍스트 파일)를 바꿔 발행한다. 서비스는 시작할 때 `current`가 가리키는 버전을 읽는다.

**3.3 저장소를 나눈 이유**

세 데이터는 크기, 읽는 방식, 바뀌는 시점이 서로 다르다.

|  | 이미지 | 상품 정보 | 벡터 |
| --- | --- | --- | --- |
| 크기 | 장당 약 0.1\~0.3MB, 전체 약 1\~3GB | 전체 수 MB | 원천 10,282 × 768 × 4바이트 = 약 31.6MB; 발행 색인 벡터 10,229건 |
| 읽는 방식 | 브라우저가 한 장을 통째로 받는다 | 조건으로 거르고 ID로 찾는다 | "가장 가까운 150개"를 찾는다 |
| 바뀌는 때 | 거의 안 바뀐다 | 속성을 바로잡거나 검사 규칙을 바꿀 때 | 임베딩 모델을 바꾸거나 상품이 늘 때 |
| 없으면 | 사진만 안 보인다 | 서비스 전체가 멈춘다 | 검색이 키워드 방식으로 내려간다 |

- **벡터를 따로 두는 이유(강함)**: 일반 DB 색인은 "같다·크다·작다"를 찾고 "768차원에서 가까운 것"은 못 찾는다. 벡터 색인은 반대로 "10만 원 이하 남성"을 못 거른다. 그래서 벡터 색인이 ID를 뽑고 상품 정보가 거르는 두 단계가 된다.
- **사진을 따로 두는 이유(강함)**: 상품 정보는 서비스 세 개가 시작할 때 메모리에 올린다. 사진이 같은 곳에 있으면 수 MB가 수 GB가 된다. 사진은 필터나 조인을 쓰지 않으면서 저장소만 무겁게 만든다.
- **폴더가 아닌 객체 저장소를 쓰는 이유(이 규모에서는 약함)**: 1만 건에서 폴더와 성능 차이는 없다. 선택한 근거는 세 가지다. 무신사 주소는 브라우저에서 안 뜨거나 죽는 경우가 있어 우리가 저장하고 제공해야 한다. 실행 중에 생기는 업로드 이미지의 수명을 저장소 규칙으로 관리한다. 컨테이너들이 폴더를 공유하지 않고 API로 접근한다.
- **따로 갱신**: 임베딩 모델을 바꾸면 색인만 새 버전으로 만들어 교체한다. 사진과 상품 정보는 손대지 않는다.
- **나눈 대가와 대비**: 세 곳의 내용이 어긋날 수 있다. 키를 `item_id`로 통일하고, `assets.status`로 이미지 유무를 기록하고, 발행 전에 세 저장소의 건수를 대조하고, 색인을 버전 단위로 한 번에 교체한다.

**3.4 상품 정보 스키마 (`items.parquet`)**

| 컬럼 | 타입 | 만드는 법 |
| --- | --- | --- |
| `item_id` | str | `products.id` |
| `name`, `brand` | str | 그대로 |
| `gender` | str | `men` · `women` · `unisex` 그대로 |
| `category_l1` | str | `category` 그대로 (`top` · `pants` · `outer`) |
| `category_l2` | str | `sub_category`를 4.3의 26개 그룹 + 상의 기타, 총 27개 라벨에 매핑 |
| `sub_category_raw` | str | `sub_category` 원문 |
| `slot` | str | `top → top`, `pants → bottom`, `outer → outer` |
| `color`, `color_sub` | str | `color_main`, `color_sub` 그대로 |
| `price` | int | `price` |
| `list_price` | int | raw payload의 `normal_price` |
| `discount_rate` | float | `1 − price / list_price` |
| `season` | list\[str\] | `"fall;winter"` → `["fall", "winter"]` |
| `fit`, `thickness`, `length`, `sleeve` | str | 그대로 (`length` 결측 8건) |
| `material` | list\[str\] | `;`로 분리 (실측 결측 1,449건은 빈 리스트) |
| `product_url` | str | `url` |
| `source_image_url` | str | `image_url` (수집 때만 사용) |
| `registered_at` | date | `image_url`에서 정규식 `/(20\d{6})/` |
| `is_bundle` | bool | 상품명에 세트·셋업·SET·PACK·1+1 (266건) |
| `price_checked_at` | date | 그대로 |
| `search_text` | str | `brand + name + 대분류 한글 + category_l2 + 색상 한글 + fit 한글 + season 한글`을 이은 소문자 문자열 |
| `has_image` | bool | `assets.status = ok` |
| `has_embedding` | bool | 가져온 벡터에 있는지 |
| `curation_status` | str | `approved` · `flagged` · `rejected` (4.4) |
| `curation_reasons` | list\[str\] | 검사 사유 |

`assets.parquet` 컬럼: `item_id, object_key, thumb_key, sha256, width, height, bytes, content_type, status(ok · not_found · invalid · pending), fetched_at, source_url`.

상품명의 27%가 영문뿐이라 상품명만으로는 한국어 검색어와 맞지 않는다. 그래서 `search_text`에 한국어 라벨을 붙인다.

**3.4a 수동 가격 갱신 후보 (2026-11-24 추가)**

- 원천 DB와 기존 발행본은 수정하지 않는다. 사람이 확인한 판매가·정가·표시 할인율·확인일·상품 URL·근거 파일 SHA를 입력하고, 조회 실패는 실패로 기록하여 마지막 값/확인일을 유지한다. 자동 상품 페이지 수집은 하지 않는다.
- 먼저 이전/이후 변경표를 검토한다. 확인된 입력과 기준 발행본의 해시를 고정한 뒤 새 `vYYYYMMDD-HHMM` 후보를 만든다. 미확인·미래 날짜·중복 ID·가격/할인 불일치·근거 누락은 거부한다.
- 상품 ID·속성·이미지·벡터·색인은 재사용한다. 가격 변경에 영향을 받는 전체 페르소나 점수·분류별 가격 경계·대표 상품·centroid는 기존 식으로 재계산한다. 점수식/registry/정책은 바꾸지 않는다.
- 새 후보에서 카드/가격 조건/점수/코디/교체 금액을 검증한 후, 검토한 변경표 SHA와 예상 current가 일치할 때만 발행한다. 역할별 데이터와 실행 버전을 함께 맞추며 재기동 전까지 기존 프로세스는 이전 snapshot을 읽는다. 이전 발행본으로 current/processed를 복귀할 수 있게 한다.
- 가격 갱신 뒤에도 이전 코드가 열린 브라우저에서는 교체 가격이 섞이지 않도록 새로고침을 요구한다. 카탈로그 전환 보호를 지원하는 고객 화면은 교체 요청에 지원 헤더를 보내고, 응답 버전이 기존 코디와 다르면 코디를 다시 읽는다. 서버 간 관리 요청의 기존 계약은 유지한다.
- 실패·검증용 가상 입력은 실제 확인 가격으로 발행하지 않는다. 시험용 입력은 별도 표시한 격리 데이터 폴더에서만 활성화할 수 있다. 이전 카탈로그 평가 수치는 새 카탈로그 평가로 승격하지 않는다.
- 매일 저녁 예약 작업은 확인된 입력을 검증하고 후보/변경표를 준비하는 단계로 분리한다. 가격 출처와 수동 갱신·복귀 검증, Railway 역할별 배포 연계가 준비되기 전 운영 예약/자동 발행은 적용하지 않는다.

**3.5 속성의 신뢰 수준 (`ATTR_MODE_*`)**

속성이 검증되지 않았으므로 속성마다 어떻게 쓸지를 설정값으로 둔다. 무작위 100건을 사람이 검증한 오류율로 정한다.

| 오류율 | 설정 | 쓰임 |
| --- | --- | --- |
| 5% 이하 | `filter` | 필터와 규칙에 그대로 사용 |
| 5% 초과 15% 이하 | `soft` | 필터로는 쓰지 않고 점수 가산으로만 사용 |
| 15% 초과 | `off` | 사용하지 않음 |

검증 전 기본값은 `CATEGORY=filter`, `GENDER=filter`, `SUB_CATEGORY=filter`, `COLOR_MAIN=soft`, `SEASON=soft`, `FIT=soft`다. 각 모드에서의 동작은 속성을 쓰는 장(5\~7장)에 적는다. 검증 결과는 `data/raw/human_verification.csv`로 두고 대시보드에 표시한다.

## 4. 수집·큐레이션 파이프라인

원천 DB의 10,410건을 여덟 단계로 처리해 세 저장소를 채운다. 각 단계는 함수 하나이고, 다시 실행해도 같은 결과가 나오며(이미 처리한 상품은 건너뛴다), 들어온 건수·나간 건수·탈락 사유를 기록한다.

**4.1 단계**

| 단계 | 이름 | 하는 일 | 탈락·표시 | 산출물 |
| --- | --- | --- | --- | --- |
| S1 | 추출 | 원천 SQLite를 읽기 전용(`mode=ro`)으로 열어 `products`와 raw payload를 읽는다 | — | 메모리의 행 목록 |
| S2 | 이미지 저장 | 이미지를 받아 객체 저장소 `images/original/`에 넣는다 | 404는 `not_found` | `assets.parquet` |
| S3 | 이미지 검사 | 디코딩되는지, 짧은 변이 200px 이상인지 확인하고 300px WebP 썸네일을 만든다 | 깨졌거나 작으면 `invalid` | `images/thumb/`, `assets.parquet` |
| S4 | 속성 정규화 | 3.4의 컬럼을 만든다: 중분류 27종(26개 + 상의 기타), 목록화, 등록일, 할인율, 묶음 표시, `search_text`, 페르소나 적합도(8.3) | — | `items.parquet`(임시), `item_persona_scores.parquet` |
| S5 | 큐레이션 | 4.4의 검사로 `curation_status`와 사유를 붙인다 | `rejected`, `flagged` | `items.parquet` |
| S6 | 벡터 가져오기 | 운영 DB에서 내보낸 벡터를 검증하고 L2 정규화한다 | 차원 불일치·NaN·중복·카탈로그에 없는 ID | `item_embeddings.npy`, `item_ids.json` |
| S7 | 색인 | `approved`·`flagged`이면서 벡터가 있는 상품으로 색인과 이웃 표를 만든다 | — | `faiss.index`, `item_neighbors.parquet` |
| S8 | 발행 | 건수 검증을 통과하면 `data/index/current`를 새 버전으로 바꾼다 | 검증 실패 시 발행 중단 | `current`, `manifest.json` |

**4.2 단계별 규칙**

- S2: 초당 2건 이하로 요청한다. 이미 저장된 객체는 건너뛴다. 실패는 3회 재시도(1초, 2초, 4초 간격) 후 상태에 기록한다. 받은 파일의 sha256, 크기, 형식을 남긴다. `--limit N`으로 일부만 돌릴 수 있고, `--from-dir <폴더>`를 주면 네트워크 대신 로컬에 받아 둔 `{item_id}.jpg|png`를 올린다.
- S6: 임베딩 API를 호출하지 않는다. `data/raw/embeddings/item_ids.json` + `item_embeddings.npy`를 읽어 차원 768, ID 중복 0, NaN 없음, 모든 ID가 `products.id`에 존재함을 확인한다. 파일이 없으면 경고를 내고 `has_embedding`을 전부 false로 둔 채 진행한다.
- S6의 입력 파일은 운영 DB에서 내보낸다. 완료되어 고정된 실행(run) 하나만 내보낸다. 내보내기 도구는 이미 있는 `export_embeddings.py`를 `tools/`에 둔다.
- S7: 이웃 표는 상품별로 자기 자신을 뺀 코사인 유사도 상위 40개(`item_id, neighbor_id, similarity, rank`)다.
- S8 건수 검증: `items`의 `has_image = true` 건수 = `assets`의 `ok` 건수 = 객체 저장소의 원본 객체 수. 색인 크기 = `item_ids.json` 길이. 서비스 대상(`approved` + `flagged`)이 직전 버전의 90% 이상.
- 버전 이름은 `v{yyyymmdd}-{HHMM}`이다.

**4.3 중분류 정규화 (`common/category_l2.py`)**

`sub_category` 337종을 26개 그룹과 "상의 기타"로 묶는다. 같은 대분류 안에서 표의 위에서 아래 순서로 키워드 포함 여부를 검사하고 처음 맞는 그룹을 쓴다. 순서가 중요하다("티셔츠"가 "셔츠"보다 먼저 걸려야 한다).

단, 플리스/무스탕의 "퍼" 키워드는 "점퍼" 안의 "퍼"만으로는 매칭하지 않는다. "점퍼" 밖의 실제 "퍼" 표현 및 "플리스"·"무스탕" 키워드는 그대로 매칭하며, 다른 키워드의 우선순위는 바꾸지 않는다.

| 대분류 | `category_l2` | 키워드 | 상품 수 |
| --- | --- | --- | --- |
| top | 후드 | 후드 | 510 |
| top | 맨투맨/스웨트셔츠 | 맨투맨, 스웨트 | 350 |
| top | 니트/스웨터 | 니트, 스웨터, 가디건, 풀오버, 터틀넥, 크루넥 | 591 |
| top | 긴소매 티셔츠 | 긴소매, 긴팔, 롱슬리브, 래글런 | 228 |
| top | 카라/헨리넥 | 카라, 폴로, 피케, 헨리 | 160 |
| top | 민소매 | 민소매, 나시, 슬리브리스, 탱크, 베스트, 뷔스티에, 캐미, 홀터, 오프숄더, 브라 | 84 |
| top | 티셔츠 | 티셔츠, 반팔, 반소매, 티 | 1,067 |
| top | 셔츠/블라우스 | 셔츠, 블라우스 | 415 |
| top | 집업/트랙탑 | 집업, 트랙, 저지, 피스테, 플리스, 아노락 | 45 |
| top | 상의 기타 | (나머지) | 20 |
| pants | 데님 | 데님, 청바지, 진 | 815 |
| pants | 카고/워크 | 카고, 퍼티그, 파라슈트, 카펜터, 워크, 더블니, 유틸리티, 페인터 | 452 |
| pants | 슬랙스 | 슬랙스, 슬렉스, 수트, 정장, 트라우저 | 274 |
| pants | 스웨트/트레이닝 | 스웨트, 트레이닝, 조거, 트랙, 플리스, 저지, 츄리닝 | 769 |
| pants | 쇼츠 | 쇼츠, 반바지, 숏, 버뮤다, 하프 | 195 |
| pants | 레깅스 | 레깅스 | 70 |
| pants | 스커트팬츠 | 스커트, 치마 | 22 |
| pants | 코튼/기타 팬츠 | (나머지) | 876 |
| outer | 패딩 | 패딩, 다운, 푸퍼, 파카 | 477 |
| outer | 코트 | 코트, 트렌치 | 180 |
| outer | 블레이저 | 블레이저, 블레이져, 수트 | 67 |
| outer | 가디건 | 가디건 | 264 |
| outer | 후드집업 | 후드집업, 후드, 집업 | 853 |
| outer | 플리스/무스탕 | 플리스, 무스탕, 퍼 | 179 |
| outer | 윈드브레이커 | 윈드브레이커, 바람막이, 아노락, 트랙 | 218 |
| outer | 레더 재킷 | 레더, 가죽, 바이커 | 74 |
| outer | 재킷/점퍼 | (나머지) | 1,155 |

상품 수는 실제 DB에 이 규칙을 적용한 결과다. 구현이 ±2% 안의 수를 내야 한다.

**4.4 큐레이션 검사 (S5)**

AI가 붙인 속성을 우리 규칙으로 다시 확인하는 단계다. 검사 하나가 함수 하나이고 `(status, reason)`을 돌려준다. 가장 무거운 상태(`rejected` > `flagged` > `approved`)가 최종값이 되고 사유는 전부 모은다.

| 검사 | 조건 | 결과 | 서비스에서의 처리 |
| --- | --- | --- | --- |
| 이미지 없음 | `assets.status`가 `not_found` 또는 `invalid` | `rejected: no_image` | 어디에도 나오지 않음 |
| 필수 속성 범위 | `category`, `gender`, `color`, `fit`이 허용 목록 밖이거나 `price ≤ 0` | `rejected: invalid_attribute` | 어디에도 나오지 않음 |
| 색상 불일치 | 상품명에 색상 단어가 하나 이상 있는데 그중 어느 것도 `color`·`color_sub`와 같지 않음 | `flagged: color_mismatch` | 색상 제약·보색 규칙에서 제외 |
| 종류 불일치 | 상품명의 종류 키워드가 가리키는 대분류가 `category`와 다름 | `flagged: category_mismatch` | 코디 조합에서 제외 |
| 기장 충돌 | `attribute_provenance`에서 `length` 상태가 `retained_current_conflict` 또는 `conflicting_source`(96건) | `flagged: length_conflict` | `length`를 쓰는 규칙에서 제외 |
| 중분류 미매핑 | `category_l2`가 "상의 기타" | `flagged: l2_unmapped` | 종류 제약에서 제외 |
| 묶음 상품 | `is_bundle` | `flagged: bundle` | 코디 조합에서 제외 |
| 그 외 | 위에 해당 없음 | `approved` | 전부 사용 |

- S2를 일부만 돌린 상태(`assets.status = pending`)의 상품은 개발 중에만 `flagged: image_pending`으로 두고 서비스에 포함한다. 이미지는 회색 자리 표시로 나온다.
- 색상 단어 사전과 종류 키워드는 5장의 규칙 파서와 같은 것을 쓴다.
- 검사 기준을 바꾸면 S5부터 다시 돌린다. 이미지를 다시 받지 않는다.

**4.5 실행 기록 (`manifest.json`)**

```json
{
  "run_id": "20261120-1430",
  "catalog_version": "v20261120-1430",
  "stages": [
    {"stage": "S1", "name": "extract", "in": 10410, "out": 10410, "dropped": 0, "seconds": 1.2},
    {"stage": "S2", "name": "store_images", "in": 10410, "out": 10320, "dropped": 90,
     "reasons": {"not_found": 88, "timeout": 2}, "skipped_existing": 10100, "seconds": 140.0},
    {"stage": "S5", "name": "curate", "in": 10410, "out": 10410, "dropped": 0,
     "status": {"approved": 9400, "flagged": 920, "rejected": 90},
     "reasons": {"color_mismatch": 510, "bundle": 266, "length_conflict": 96}}
  ],
  "consistency": {"items_with_image": 10320, "assets_ok": 10320, "objects_original": 10320,
                  "index_size": 10320, "passed": true},
  "published": true
}
```

위 숫자는 형식을 보이기 위한 예시다. 실제 값은 실행 결과로 채워진다. 파일은 객체 저장소 `runs/{run_id}/manifest.json`과 `data/index/{version}/manifest.json` 두 곳에 둔다.

## 5. 검색 파이프라인

검색은 아홉 단계다. 벡터 색인은 상품 ID와 점수만 돌려주고, 화면에 보이는 상품 카드는 Q7에서 상품 정보와 이미지 주소를 다시 결합해 만든다. 단계마다 걸린 시간과 건수를 `trace`로 남겨 응답에 싣는다.

**5.1 단계**

| 단계 | 이름 | 하는 일 | AI | 위치 |
| --- | --- | --- | --- | --- |
| Q1 | 입력 검증 | 검색어 200자 이하, 이미지 5MB 이하·jpg/png만, `top_k` 1\~200 | — | search-engine |
| Q2 | 규칙 파서 | 검색어에서 조건을 뽑아 `ParsedQuery`를 만든다. 못 읽은 부분은 `residual`에 남긴다 | — | search-engine |
| Q3 | 보조 해석 | `residual`에 의미 있는 단어가 2개 이상 남았을 때만 호출해 빈 필드를 채운다 | A4 | search-engine |
| Q4 | 벡터화 | 검색어와 업로드 이미지를 768차원 벡터로 바꾼다. 캐시 우선 | A3 | search-engine |
| Q5 | 벡터 검색 | 색인에서 상위 150개의 `(item_id, vector_score)` | — | search-engine |
| Q6 | 조건 필터 | 성별, 가격 범위, 계절, 큐레이션 상태로 거르고 키워드 가산을 더해 정렬한다 | — | search-engine |
| Q7 | 결합 | `item_id`로 상품 정보를 붙이고 이미지 주소(`/api/images/{item_id}?size=thumb`)를 만든다 | — | search-engine |
| Q8 | 개인화 재정렬 | 6장의 랭킹·리랭크를 거쳐 검색 점수와 섞는다(5.6) | — | gateway → rec-models |
| Q9 | 응답 조립 | 결과, `parsed_query`, `trace`, `request_id`, `catalog_version` | — | gateway |

내부 실행은 Q1 → Q2 → (Q4의 텍스트·사진 및 필요한 Q3 병렬) → Q5 → Q6 → Q7이다. Q3는 규칙의 빈 필드만 채운다. 두 결과를 후보 검색 전에 결합하며 A4 실패 시 유효 벡터와 규칙 조건을 보존한다. trace 표의 기존 Q4/Q3 순서를 유지하되 parallel_group과 실제 시작/종료 시간을 기록하며 중첩 시간은 더하지 않는다. 요청당 상한은 3회이며 마감·모델·벡터 평균·점수식은 유지한다.

- Q4가 실패하거나 AI 키가 없거나 색인이 비어 있으면 Q5를 키워드 검색(5.4)으로 바꾼다. 응답에 `search_mode: "keyword"`, 해당 단계의 `source: "fallback"`을 표시한다. 이미지만 보낸 요청은 이 경우 503이다.
- Q3가 실패하면 Q2의 결과만으로 진행한다.
- 업로드 이미지는 Q1 뒤에 객체 저장소 `uploads/`에 저장하고 응답에 `upload_id`를 돌려준다.

**5.2 `ParsedQuery`**

```json
{
  "raw": "검정 오버핏 자켓 10만원 이하",
  "colors": ["black"],
  "categories_l2": ["재킷/점퍼"],
  "category_l1": "outer",
  "season": null,
  "fit": "over",
  "gender": null,
  "price_min": null,
  "price_max": 100000,
  "situation": null,
  "preferred_terms": [],
  "avoid_terms": [],
  "residual": "",
  "sources": {"colors": "rule", "categories_l2": "rule", "fit": "rule", "price_max": "rule"}
}
```

`sources`에는 필드마다 규칙이 채웠는지(`rule`) AI가 채웠는지(`llm`)를 남긴다. 화면이 이것으로 구분해 보여 준다.

**5.3 규칙 파서 (Q2, `search_engine/query_parser.py`)**

AI를 부르지 않는다. 검색어를 소문자로 바꾸고 아래 순서로 읽는다. 읽은 부분은 검색어에서 지우고, 끝까지 남은 것이 `residual`이다.

| 순서 | 필드 | 읽는 방법 | 예 |
| --- | --- | --- | --- |
| 1 | 가격 | 정규식. "N만원 이하·미만·까지" → `price_max`, "N만원 이상" → `price_min`, "N\~M만원" → 둘 다, "N만원대" → N만 이상 N만+9,999 이하 | "5\~10만원" → 50000, 100000 |
| 2 | 성별 | 사전: 남자·남성·맨즈 → men, 여자·여성·우먼 → women | "남자 니트" |
| 3 | 색상 | `COLOR_QUERY_TERMS`: 19종 각각의 한글·영문 표기 | gray = 그레이, 회색, 차콜 / navy = 네이비, 남색 / ivory = 아이보리, 크림 / wine = 와인, 버건디 |
| 4 | 종류 | `PRODUCT_QUERY_TERMS`: 4.3의 키워드 + 동의어(자켓 = 재킷, 청바지 = 데님). 구체 그룹이 잡히면 일반 그룹은 버린다(후드집업 > 후드, 레더 재킷 > 재킷/점퍼) | "가죽자켓" → 레더 재킷 |
| 5 | 핏 | 오버핏·루즈·박시 → over, 슬림·타이트 → slim, 레귤러·정핏 → regular |  |
| 6 | 계절 | 봄·여름·가을·겨울, 한여름·한겨울, SS → spring+summer, FW → fall+winter |  |
| 7 | 상황 | `SITUATION_TERMS`: 상황어 → 선호·회피 종류와 관심 카테고리 | 데이트·소개팅 → 선호 \[셔츠/블라우스, 니트/스웨터, 슬랙스, 코트\], 회피 \[스웨트/트레이닝\] |

- 상황어 사전은 출근·면접, 데이트·소개팅, 운동·헬스, 여행, 결혼식 하객, 캠핑·페스티벌, 집앞·편한 차림의 7개로 시작한다.
- 의미 없는 단어(옷, 추천, 좀, 것, 입을, 찾아줘 등)는 `residual`에서 지운다.
- `ATTR_MODE`가 `off`인 속성은 파서가 읽어도 Q6에서 쓰지 않는다.

**보조 해석(Q3)의 계약**: 입력은 `residual`과 아직 비어 있는 필드의 허용 값 목록이다. 작은 공급자 출력 `{conditions:[{field,value}], unresolved:[원문 표현]}`을 검증한 뒤 기존 공개 `ParsedQuery`의 `categories_l2/colors/season/fit/preferred_terms/avoid_terms`에 병합한다. 규칙 가격·대상 및 이미 채운 필드는 덮어쓰지 않는다. 필드별 허용 값 검사를 다시 수행하고 사진의 실측 근거 없이 상대적인 통·핏 차이를 절대 slim/over로 바꾸지 않는다. Q3에 실제 추가 조건과 미확인 표현, Q6에 실제 필터/순위 적용 위치를 기록한다. 성공 결과는 입력·모델·스키마 해시로 7일 캐시한다. 상대 기장·포켓·착용 편의는 확인했다고 표시하지 않는다.

**5.4 벡터 검색과 키워드 검색 (Q5)**

- 벡터 검색: 검색어 벡터(이미지도 있으면 두 벡터의 평균을 정규화)와 상품 이미지 벡터의 내적 상위 150개. 상품 벡터는 이미지에서만 만들어졌으므로 글과 사진을 비교하는 검색이다.
- 키워드 검색(대체 경로): `search_text`에 대해 `점수 = 2 × (종류 일치) + 1.5 × (색상 일치) + 1 × (검색어 토큰이 포함된 수)`. 상위 150개, 동점은 `item_id` 오름차순.
- 벡터가 없는 상품은 벡터 검색에 나오지 않는다. 파서가 종류나 색상을 읽었으면 키워드 검색 상위 50개를 후보에 합친다(`vector_score = 0`).

**5.5 조건 필터와 정렬 (Q6)**

1. 남기는 조건: `curation_status`가 `rejected`가 아님. `gender`가 요청 대상 또는 unisex(`ATTR_MODE_GENDER=filter`일 때). 가격이 `price_min`\~`price_max` 안. 계절 포함(`ATTR_MODE_SEASON=filter`일 때).
2. 필터 후 `top_k` 미만이면 계절 조건을 풀고, 그래도 모자라면 성별 조건을 푼다. 푼 조건은 `trace`에 `relaxed`로 적는다. 가격 조건은 풀지 않는다.
3. 정렬 점수 = `vector_score + 0.15 × (종류 일치) + 0.10 × (색상 일치) + 0.05 × (핏 일치) + 0.05 × (계절 일치, soft일 때)`. `color_mismatch` 상품은 색상 가산을 받지 않는다.
4. 종류와 색상을 모두 만족하는 상품이 `top_k`개 이상이고, 이 조건에 사용하는 종류 속성(`CATEGORY` 또는 `SUB_CATEGORY`)과 `COLOR_MAIN`이 모두 `filter`일 때만 그것만 남긴다.

3.5의 모드 의미를 우선한다. `soft` 속성은 위에 명시된 점수 가산에만 쓰며 필터·일치 상품만 남기는 조건에는 쓰지 않는다. `off` 속성은 해당 속성의 필터와 가산(키워드 검색의 해당 속성 신호 포함)에 쓰지 않는다. `color_mismatch`는 색상 제약과 색상 가산에서, `l2_unmapped`는 중분류 제약에서 제외한다. 여기 적힌 가중치나 필터 외의 정책은 추가하지 않는다.

**5.6 개인화 재정렬 (Q8)**

게이트웨이가 Q7의 결과를 rec-models `/rerank-candidates`로 보내 개인화 점수를 받고, 슬라이더 `s`(0\~1, 기본 0.7)로 섞는다. 검색 의도가 항상 우세하고 개인화는 최대 40%까지만 섞인다.

```text
personal_blend = 0.08 + 0.32 * s
combined = (1 - personal_blend) * (search_score / max_search)
         + personal_blend * (personal_score / max_personal)
         + 0.25   # 검색어의 종류·색상 조건을 모두 만족하는 상품만
```

응답에는 유사도순 목록과 개인화순 목록을 함께 싣는다.

**5.7 처리 과정 기록 (`trace`)**

```json
"trace": [
  {"stage": "Q2", "name": "규칙 파서", "ms": 1, "in": 1, "out": 1, "source": "rule", "note": "조건 4개 읽음"},
  {"stage": "Q3", "name": "보조 해석", "ms": 0, "in": 1, "out": 1, "source": "skipped", "note": "남은 단어 없음"},
  {"stage": "Q4", "name": "벡터화", "ms": 3, "in": 1, "out": 1, "source": "cache"},
  {"stage": "Q5", "name": "벡터 검색", "ms": 12, "in": 10318, "out": 150, "source": "index"},
  {"stage": "Q6", "name": "조건 필터", "ms": 2, "in": 150, "out": 64, "source": "rule", "relaxed": []},
  {"stage": "Q7", "name": "결합", "ms": 1, "in": 64, "out": 64, "source": "store"},
  {"stage": "Q8", "name": "개인화 재정렬", "ms": 18, "in": 64, "out": 10, "source": "rule"}
]
```

- `source`는 `rule · llm · cache · index · store · fallback · skipped` 중 하나다.
- 추천과 코디 응답도 같은 형식의 `trace`를 싣는다(단계 이름은 6·7장).
- 각 단계는 함수 하나이고, 단계를 차례로 부르며 시간과 건수를 모으는 실행기(`common/pipeline.py`)를 검색·추천·코디가 함께 쓴다.

2026-11-24 고객 안내 보완: Q6의 `conditions`에는 최종 적용된 `filters`, 점수 가산에 쓰인 `ranking`, 비활성 속성인 `ignored`를 값과 함께 기록한다. 완화된 성별·계절은 필수 필터에서 제외하고 기존 `relaxed`로 설명한다. 종류·색상은 `joint_filter_applied=true`일 때만 결합 필터로 표시한다. 읽은 조건을 필수 필터로 추정하지 않는다. 조건 메타데이터는 기존 필터·점수 계산 결과를 설명하며 계산식을 바꾸지 않는다.

2026-11-27 격리 안내 후보: 명시적 색 제외 표현(`카키는 빼고` 등)이 현재 지원되지 않으면 Q6 `conditions.unsupported`에 `color_exclusion_not_supported`, 색상, 원문 표현을 기록하고 화면에 미적용을 알린다. 이 진단은 기존 양의 색상 인식·후보 검색·점수를 바꾸거나 제외 필터를 추가하지 않는다. 필드가 없는 구형 응답에서는 새 경고를 추정하지 않는다. Railway 운영 반영과 제외 정책 도입은 별도다.

사진 단독 검색의 `image_embedding_unavailable`은 완료된 대체 불가 결과다. Q4에 비밀값 없는 허용된 `failure_reason`을 남기고 gateway는 최초 오류·trace를 보존하여503으로 전달한다. 이 완료 응답을 AI 금지 요청으로 다시 보내 원인을 잃지 않는다. 그 외 전송 장애의 공유 예산·재시도 계약은 유지한다. 화면은 한도·설정·공급자 실패가 확인된 경우에만 원인을 구분하고, 사진 제거 후 검색어 입력 동작을 제공한다.

고객 결과 상단에는 실제 사용한 조건, 보조 해석 대체 여부, 현재 결과의 취향 기준과 저장 상태, 기존 취향 서랍으로 가는 동작을 표시한다. 별도 조건으로 해석되지 않은 잔여 문장도 원문 벡터화·키워드 검색에는 쓰일 수 있음을 구분한다. 정렬 전환은 기존 두 응답 목록만 바꾸며 취향을 저장하지 않는다. 자유 문장은 선택 입력으로 유지한다.

같은 날 배포 전 보완: Q4에 `input_types`와 성공 벡터에 실제 포함된 `vector_inputs`를 추가한다. Q5가 색인을 사용한 경우에만 원문 벡터 사용을 안내하며, 결합 입력이 키워드로 대체되면 사진 미반영을 표시한다. 구형 응답에 Q6 구분 정보가 없으면 추정하지 않고 ‘구분 정보 없음’으로 표시한다. 고객용 보조 해석 대체 설명은 결과 상단 한 곳에 두고 기술 코드는 접힌 처리 상세에 보존한다. 취향 복원 확인 후 첫 결과를 요청하며, 편집 중 비율과 서버가 확정한 저장 비율 및 결과 요청 당시 비율을 구분한다. 저장 성공 응답의 정규화된 비율을 표시하되 정규화 규칙은 변경하지 않는다. 응답이 기본 취향 대체를 명시하면 저장 취향으로 계산했다고 표시하지 않는다.

기본 취향과 장애는 구분한다. `persona_source=default`는 정상 신규 사용자에게도 반환되므로 이 값이나 브라우저의 과거 저장 이력만으로 장애를 추정하지 않는다. 사용자 피처 조회 `features` 단계의 `source/status=fallback`이 확인된 경우에만 조회 실패와 기본값 임시 적용을 안내한다. 다른 Redis 캐시·노출 기록 실패만으로 취향 조회 실패라고 표시하지 않는다. 정상 기본 응답은 ‘기본값(미저장)’, 확인된 조회 장애는 ‘기본값(임시 적용)’으로 구분하며 저장값 삭제를 의미하지 않는다.

## 6. 추천 파이프라인

개인화 추천은 다섯 단계이고 AI를 부르지 않는다. 구매 이력과 인기도가 없으므로 개인화 신호는 온보딩 페르소나, 세션 클릭, 검색어 조건, 밴딧 보상 네 가지다. 점수 상수는 참고 프로젝트의 값을 따랐다.

| 단계 | 이름 | 하는 일 | 파일 |
| --- | --- | --- | --- |
| R1 | 페르소나 반영 | 페르소나 비율로 관심 카테고리 하한과 가중치 4종을 정한다 | `recommend_service.py` |
| R2 | 후보 생성 | 신호별 점수를 누적해 후보 P개를 만든다 | `candidate_service.py` |
| R3 | 규칙 랭킹 | 후보 점수와 페르소나 적합도를 합쳐 순위를 매긴다 | `ranking_service.py` |
| R4 | 리랭크 | 가격·다양성으로 미세 조정하고 다양성 가드를 적용한다 | `rerank_bridge.py` |
| R5 | 탐색 슬롯 | 낯선 상품을 정해진 자리에 끼워 넣고 노출을 기록한다 | `rerank_bridge.py`, `bandit_store.py` |

**6.1 입력**

`user_id`, `top_n`(1\~100, 기본 10), `recent_clicks`(최신순), `session_interest`{카테고리: 점수}, `preferred_terms`, `avoid_terms`, `persona_hint`, `persona_scores`{페르소나: 점수}, `target_audience`(all·men·women), `preferred_fit`(선택), 가중치 4종(각 0.0\~5.0, 선택).

- 대상 카탈로그는 `curation_status`가 `approved` 또는 `flagged`인 상품이다.
- `target_audience = men`이면 `gender ∈ {men, unisex}`, `women`이면 `{women, unisex}`만 본다(`ATTR_MODE_GENDER=filter`). `soft`면 필터 대신 일치 상품에 후보 점수 +3.0, `off`면 무시한다.

**6.2 R1 페르소나 반영**

1. `persona_scores`에서 유효한 키만 남기고 합이 1이 되게 정규화해 비율 `r_p`를 만든다. 비어 있고 `persona_hint`가 유효하면 `{hint: 1.0}`.
2. 관심사 하한: `blended[c] = Σ_p r_p × INTEREST[p][c]`, `session_interest[c] = max(blended[c], 기존값)`. `INTEREST`는 8.2의 표다.
3. 가중치: 각 가중치 k에 대해 `w_k = Σ_p r_p × PROFILE[p].get(k, 1.0)`. 요청으로 들어온 가중치가 있으면 그 값으로 덮어쓴다. 최종값은 응답 `applied_weights`에 싣는다.
4. 페르소나 적합도: `persona_fit(item) = Σ_p r_p × item_persona_score[item][p]`.

| 페르소나 `PROFILE` | personalization | price | diversity | exploration |
| --- | --- | --- | --- | --- |
| trendsetter | 1.0 | 1.0 | 1.4 | 1.6 |
| practical | 1.3 | 1.5 | 0.8 | 0.5 |
| value | 1.2 | 2.2 | 1.0 | 0.5 |
| basic | 1.7 | 1.0 | 0.4 | 0.2 |
| quality | 1.4 | 1.0 | 1.5 | 0.4 |
| color\_point | 1.4 | 1.0 | 0.8 | 0.8 |

표에 없는 키는 1.0으로 본다. 유효한 페르소나 비율이 없고 가중치도 생략됐다면 가중치 4종은 모두 기본값 1.0이다. 명시적으로 전달한 0도 덮어쓰기 값으로 유지한다.

**6.3 R2 후보 생성**

후보 풀 크기 `P = max(75, int(top_n × 1.5))`, 신호별 조회 한도 `L = 2P`. 인덱스(`category_l2_to_ids`, `category_l1_to_ids`, `color_to_ids`, `brand_to_ids`)는 시작 시 `item_id` 오름차순으로 만들어 둔다.

콜드 스타트는 R1의 관심사 하한 주입 전 원래 입력의 클릭·관심사·검색어 용어가 모두 없는지로 판정한다. 콜드 스타트면 `persona_fit` 상위 P개를 `candidate_score = persona_fit`로 반환하고 이유는 `cold_start_persona`다. 페르소나도 없으면 `item_id` 오름차순 P개다.

그 외에는 상품별 점수를 아래 순서로 누적한다.

| 순서 | 신호 | 점수 | 이유 코드(우선순위) |
| --- | --- | --- | --- |
| 1 | 최근 클릭 3개 각각의 유사 상품 상위 40개(이웃 표, 벡터가 있는 상품만) | + 8.0 × 코사인 유사도 | `similar_to_recent` (60) |
| 2 | 클릭 상품과 같은 `category_l2` | + 3.0 | — |
| 3 | 클릭 상품과 같은 `category_l1` | + 2.0 | — |
| 4 | 클릭 상품과 같은 `color` (`ATTR_MODE_COLOR_MAIN=off`면 생략) | + 1.0 | — |
| 5 | 클릭 상품과 같은 `brand` | + 1.5 | — |
| 6 | `search_text`에 선호 용어 포함 | + 7.0 × 일치 수 | `query_intent_match` (70) |
| 7 | `search_text`에 회피 용어 포함 | − 9.0 × 일치 수 | — |
| 8 | 관심사 키 = `category_l2` | + 4.0 × 관심 점수 | — |
| 9 | 관심사 키 = `category_l1` | + 2.0 × 관심 점수 | — |
| 10 | 선호 핏과 `fit` 일치 | + 2.0 (`ATTR_MODE_FIT=soft`면 + 1.0, `off`면 0) | — |
| 11 | 클릭한 상품 제외 | 가산 없음 | — |
| 12 | P개 미만이면 `persona_fit` 내림차순으로 채움 | persona\_fit | `cold_start_persona` (5) |
| 13 | 사용자 벡터와 가까운 상품 상위 `int(P × 0.5)`개 | + 2.0 / (순위+1) + 0.01 × max(유사도, 0) | `embedding_candidate` (20) |
| 14 | 커버리지 탐색 상품 최대 `min(500, P)`개 | + max(0.01, 0.2 / 순위) | `coverage_exploration` (10) |

- 2\~5번에서 점수를 받으면 `matches_recent_click_signal`, 8\~9번은 `matches_session_interest`, 6번은 `matches_query_intent`, 7번은 `matches_query_avoid`를 True로 표시한다.
- 사용자 벡터: 최근 클릭 중 벡터가 있는 상품의 벡터를 가중 평균(최신부터 `0.8^i`)하고 L2 정규화한다. 없으면 `Σ_p r_p × persona_centroid[p]`를 쓴다. `persona_centroid[p]`는 벡터가 있는 상품 중 그 페르소나 점수 상위 200개의 평균 벡터다. 둘 다 없으면 13번을 건너뛴다.
- 커버리지 탐색: 대상 카탈로그 전체(`item_id` 오름차순)를 풀로 잡는다. `seed = int(sha256(user_id).hexdigest()[:16], 16)`, `offset = seed % len(pool)`, `step = seed % (len(pool)-1) + 1`(풀 크기와 서로소가 될 때까지 +1)으로 건너뛰며 고르되 `category_l2`당 20개를 넘지 않는다. 같은 사용자는 항상 같은 탐색 후보를 받는다.
- 최종 P개 선택 순서: 6번 일치 상품(점수 > 0) → 1번 → 13번 → 14번 → 나머지를 `candidate_score` 내림차순(동점이면 `item_id` 오름차순).
- 반환: 상품 필드 + `candidate_score`, `candidate_reason`, `persona_fit`, 네 개의 `matches_*`.

**6.4 R3 규칙 랭킹**

```text
p     = (0.6 * minmax(candidate_score) + 0.4 * w_pers * minmax(persona_fit)) / (0.6 + 0.4 * w_pers)
score = p + 0.08 * hits_preferred - 0.12 * hits_avoid
```

- `minmax`는 후보 풀 안에서의 정규화다. 대상 값이 모두 같으면 정규화 결과는 모두 0이며, 빈 후보의 결과는 빈 목록이다. 페르소나 비율이 없으면 `minmax(persona_fit)`는 전부 0이다.
- `w_pers`는 `personalization_weight`(기본 1.0). 0이면 후보 점수만으로 정렬한다.
- 계산 중 예외가 나면 `score = minmax(candidate_score)`로 대체한다.
- 이유 코드는 첫 번째로 참인 것: `query_intent_match` → `cold_start_persona` → `session_interest_match` → `recent_click_similarity` → `ranking_score`.
- 학습 모델은 쓰지 않는다. 학습할 구매·클릭 정답이 없기 때문이다.

**6.5 R4 리랭크**

가중치는 diversity, price, exploration이고 기본값은 모두 1, 범위는 0\~5다. 카테고리 기준은 `category_l2`다(대분류가 3종뿐이라 대분류로는 다양성을 잴 수 없다).

1. `score` 내림차순, `item_id` 오름차순으로 정렬한다.
2. 상위 `min(N, 3 × top_n)`개를 풀로 잡고, 풀 안에서 정규화한 `price_norm`과 `category_l2` 내 순번 `cat_rank`(0부터)를 구해 `soft`를 계산한다.
3. `base ≥ max(base) − 0.01`인 상품만 `soft` 순으로 재정렬하고 나머지는 `base` 순으로 뒤에 붙인다. 점수 차가 큰 상품의 순서는 바꾸지 않는다.
4. 다양성 가드: 같은 `category_l2`가 3개 연속되지 않게 앞에서부터 채운다. 가능한 상품이 없으면 다음 상품을 그대로 넣는다. 이렇게 `top_n − 탐색 슬롯 수`개를 확정한다.

```text
soft = base
     - cat_rank * 0.003 * w_div
     - price_norm * 0.002 * (w_price - 1)      # w_price > 1 일 때만
```

**6.6 R5 탐색 슬롯과 밴딧**

- 탐색 슬롯 수: `top_n ≤ 2`이면 0. 아니면 `min(max(1, round(top_n × EXPLORATION_RATIO × w_expl)), 30, top_n − 1)`. `w_expl = 0`이면 0. `EXPLORATION_RATIO` 기본값은 0.6이고 환경변수로 바꾼다.
- 탐색 후보: 주 결과에 없는 모든 후보에 아래 점수를 매겨 상위를 뽑는다.

```text
exploration_score =
    0.25 * score_norm
  - 0.20 * w_div   * (주 결과에 이미 있는 같은 category_l2 개수)
  - 0.20 * max(w_price - 1, 0) * price_norm
  + 2.00 * w_expl  * (candidate_reason == "coverage_exploration")
  + 0.60 * w_expl  * ucb_norm
  + 0.20 * w_expl  * random()
```

- 이유 코드: 기본 `mab_exploration`, UCB 점수가 0보다 크면 `bandit_reward_exploration`, 그 외는 기본 이유를 유지한다. 두 경우 모두 `is_exploration = True`.
- 난수 시드는 `sha256(user_id | recent_clicks[:5] | session_interest | terms)`로 고정한다. 같은 입력이면 같은 결과가 나온다.
- 삽입 위치(0부터 세는 인덱스): 슬롯 1개면 `max(top_n // 3, 1)`. 여러 개면 `round(top_n / (슬롯 수 + 1) × i)`, i = 1..슬롯 수. 0번 자리에는 넣지 않고 겹치면 옆으로 민다.
- 삽입 후 다양성 가드를 한 번 더 적용하고, 표시용 점수를 `score / max(score)`로 만든다. 분모가 0이면 표시값은 0이며 정렬에 사용한 원점수는 별도 보존한다.
- 밴딧: 추천을 반환할 때 상품별 노출 수를 Redis에 기록한다. 이벤트 보상은 view 0.05, click 1.0, cart 2.0, purchase 4.0이다.

```latex
ucb_i = \frac{reward_i}{\max(impressions_i, 1)} + 0.35 \sqrt{\frac{\ln(total\_impressions + 1)}{impressions_i + 1}}
```

- `reward_i ≤ 0`이면 `ucb_i = 0`. `total_impressions = max(전역 카운터, 후보들의 노출 합)`. 상품 단위 밴딧이고 사용자별로 나누지 않는다.
- Redis가 죽어 있으면 기록과 조회를 건너뛰고 추천은 정상 반환한다(연결 타임아웃 0.25초). `bandit:item:{id}`에는 노출·클릭 수와 별도로 누적 보상 `reward`를 저장하며, 노출 기록은 보상 누적과 분리한다.
- 빈 후보는 빈 결과를 반환한다. 후보 1개에서는 커버리지 순회 step을 1로 두어 나머지 연산의 0 분모를 피한다. 이 경우에도 후보 밖 상품은 추가하지 않는다.

**6.7 응답**

```json
{
  "request_id": "...", "catalog_version": "v20261120-1430", "user_id": "u1",
  "recommendations": [{
    "product_id": "3912345", "rank": 1, "score": 1.0, "reason": "session_interest_match", "is_exploration": false,
    "name": "...", "brand": "...", "category": "니트/스웨터", "main_category": "top", "slot": "top",
    "color": "black", "gender": "unisex", "fit": "regular", "season": ["fall", "winter"], "price": 39000,
    "image_url": "/api/images/3912345?size=thumb", "product_url": "https://www.musinsa.com/products/3912345"
  }],
  "applied_weights": {"personalization": 1.26, "price": 1.78, "diversity": 0.88, "exploration": 0.5},
  "persona": "practical", "persona_scores": {"practical": 60, "value": 40},
  "model_type": "rule",
  "trace": [{"stage": "R2", "name": "후보 생성", "ms": 12, "in": 10318, "out": 75, "source": "rule"}]
}
```

`POST /rerank-candidates`는 검색 결과를 R3\~R5로 재정렬한다. 입력 후보의 `candidate_score`는 검색 점수(없으면 `max(0.01, 1/순위)`), `candidate_reason`은 `search_candidate`다.

## 7. 코디 조합

코디 추천은 후보를 상의·바지·아우터 슬롯으로 나눈 뒤 예산 안에서 한 슬롯에 한 상품씩 고르는 조합이고, 완성된 세트는 네 요소의 가중 합으로 점수를 매긴다. AI를 부르지 않는다. 구현 위치는 `api_gateway/outfit.py`이고 `build_outfit_sets()`는 HTTP 없이 테스트할 수 있는 순수 함수다.

| 단계 | 이름 | 하는 일 |
| --- | --- | --- |
| O1 | 후보 모으기 | 검색어가 있으면 검색 150개, 없으면 개인화 추천 50개 |
| O2 | 조건 적용 | 성별, 예산, 묶음 상품·종류 불일치 제외, 계절 |
| O3 | 슬롯 분류와 보충 | 슬롯별 풀을 만들고 모자라면 카탈로그에서 채운다 |
| O4 | 상품 점수 | 풀의 각 상품에 점수를 매기고 정렬한다 |
| O5 | 세트 조합 | 예산을 남겨 두며 슬롯마다 하나씩 고른다 |
| O6 | 세트 점수 | 네 요소로 점수를 내고 정렬한다 |

**7.1 입력과 템플릿**

입력: `user_id`, `budget`(원), `set_count`(1\~5, 기본 3), `query`(선택), `target_audience`, `season`(spring·summer·fall·winter, 선택), `include_outer`(auto·yes·no, 기본 auto).

```python
OUTFIT_TEMPLATES = {
    "with_outer": ["top", "bottom", "outer"],
    "no_outer":   ["top", "bottom"],
}
# include_outer = "yes"  → with_outer
# include_outer = "no"   → no_outer
# include_outer = "auto" → season == "summer" 이면 no_outer, 아니면 with_outer
```

카탈로그에 상의·바지·아우터뿐이라 템플릿은 두 개다. 여름용 아우터는 353건뿐이라 여름에는 자동으로 뺀다. 슬롯은 `category`를 그대로 쓴다(`top → top`, `pants → bottom`, `outer → outer`).

**7.2 O1\~O2 후보 준비**

1. Redis에서 사용자 피처(최근 클릭, 관심 카테고리, 페르소나 비율)를 읽는다.
2. 검색어가 있으면 5장의 Q1\~Q7을 `top_k = 150`으로 실행한다. `ParsedQuery`의 색상과 종류가 제약이 된다.
3. 앵커 후보 = 종류·색상 모두 일치하는 결과. 없으면 종류만 일치, 그래도 없으면 색상 일치 상위 10개, 그래도 없으면 검색 상위 10개.
4. 보완 후보 = 앵커가 아닌 결과 중 앵커와 다른 슬롯이고 보색 규칙(7.6)에 맞는 상품. 6개 미만이면 색상 조건을 푼다. `(보색 일치 여부, 검색 점수)` 내림차순으로 정렬한다.
5. 검색어가 없으면 rec-models `/recommend`를 `top_n = 50`으로 호출한 결과를 앵커이자 보완 후보로 쓴다.
6. 공통 조건: `curation_reasons`에 `bundle`이나 `category_mismatch`가 없음. `target_audience`에 맞는 `gender`. `price ≤ budget`. `season`이 주어지고 `ATTR_MODE_SEASON=filter`이면 그 계절을 포함.
7. 남은 후보가 2개 미만이면 HTTP 400 `"예산 내 추천 가능한 상품이 부족합니다"`.
8. 벡터가 있는 상위 20개의 ID로 search-engine `POST /cross-similarity`를 호출해 `{id: {id: 코사인 유사도}}`를 받는다. 실패하면 빈 행렬로 진행한다.

**7.3 O3\~O4 슬롯 풀과 상품 점수**

1. 후보를 점수 내림차순으로 돌며 `slot`별 풀에 넣는다.
2. 풀이 3개 미만인 슬롯은 카탈로그에서 15개가 될 때까지 보충한다. 보충 상품은 7.2의 6번 조건을 만족해야 하고 원점수는 0.12다. 보충 순서는 사용자의 `persona_fit` 내림차순, 페르소나가 없으면 `item_id` 오름차순이다.
3. 모든 풀 상품에 상품 점수를 매기고 풀을 점수 내림차순으로 정렬한다.

```text
item_score = 0.12                                   # 원점수가 0 이하일 때
           = 0.35 + 0.35 * (raw / max_raw)          # 원점수가 양수일 때
  + 0.12  (앵커 후보)  또는  + 0.08  (보완 후보)
  + 0.10  (검색어의 종류와 일치)
  + 0.05  (검색어의 색상과 일치. ATTR_MODE_COLOR_MAIN=off 이거나 color_mismatch 상품이면 0)
  + 0.05  (요청한 season 을 포함. ATTR_MODE_SEASON=soft 일 때만)
  + 0.03  (target_audience 와 gender 가 정확히 일치. unisex 는 제외)
최종값은 [0.05, 1.0]으로 자르고 소수 6자리로 반올림
```

**7.4 O5 세트 조합**

1. 템플릿의 슬롯 순서(top → bottom → outer)대로, 풀에서 아래를 모두 만족하는 첫 상품을 고른다.
   - 다른 세트에 쓰이지 않았다.
   - **예산 예약**: `누적 가격 + price + (아직 안 채운 슬롯들의 풀 내 미사용 최저가 합) ≤ budget`.
   - `ATTR_MODE_SEASON=filter`이면 세트의 첫 상품과 `season`이 하나 이상 겹친다.
2. 맞는 상품이 없으면 그 슬롯은 비운다. `with_outer`에서 아우터가 비면 2벌 세트가 된다.
3. 고른 상품이 2개 이상이면 세트로 확정하고 사용 목록에 넣는다. 2개 미만이면 멈춘다(요청보다 적은 세트를 반환할 수 있다).
4. 다음 세트를 만들기 전에, 앞 세트들에서 쓴 `category_l2`와 같은 상품의 점수에서 0.10을 빼고 풀을 다시 정렬한다. 세트끼리 달라지게 하기 위해서다.
5. `set_count`개가 될 때까지 반복한다.

예산 예약이 필요한 이유: 아우터가 가장 비싸다(중앙값 합 220,190원 중 109,000원). 예약 없이 상의·바지를 먼저 고르면 아우터 살 돈이 남지 않는다. 무작위로 고른 3벌이 예산에 들어오는 비율은 15만 원 11%, 20만 원 31%, 30만 원 68%다.

**7.5 O6 세트 점수**

```latex
set\_score = 0.45 \cdot \overline{item\_score} + 0.25 \cdot compatibility + 0.20 \cdot query\_match + 0.10 \cdot budget\_fit
```

| 요소 | 계산 |
| --- | --- |
| `item_score` 평균 | 세트 상품들의 7.3 점수 평균 |
| `compatibility` | 세트 내 모든 상품 쌍의 벡터 유사도(0\~1로 자름) 평균. 값이 있는 쌍이 하나도 없으면 `item_score 평균 × 0.7` |
| `query_match` | 종류·색상 제약이 없으면 0.65. 있으면 상품별 `일치한 제약 수 / 제약 수`의 평균 |
| `budget_fit` | `usage = min(합계 / budget, 1)`. `usage ≤ 0.85`이면 `usage / 0.85`, 아니면 `max(0.7, 1 − (usage − 0.85) / 0.15 × 0.3)` |

- `set_score`는 \[0.01, 1.0\]으로 자르고 내림차순으로 정렬해 반환한다.
- 세트의 각 상품에 `set_score, item_score, compatibility_score, query_match_score, budget_fit_score, set_total_price`를 붙인다. 화면이 점수 분해를 보여 준다.
- `compatibility`는 어울림을 직접 재지 않고 이미지가 비슷한 분위기인지를 잰다. 색상 조화를 섞을 수 있게 `OUTFIT_COLOR_HARMONY_LAMBDA`(기본 0)를 둔다: `compatibility = (1−λ) × 유사도 + λ × (쌍이 보색 규칙에 맞으면 1, 아니면 0의 평균)`.

**7.6 보색 규칙 (`common/colors.py`)**

- 무채색 계열 `black, gray, white, ivory, beige, navy`는 모든 색과 어울린다고 본다.
- 같은 색끼리는 어울린다고 본다.
- 추가 조합: brown–khaki–green, blue–skyblue, wine–pink–purple, mint–skyblue, yellow–orange–brown, red–wine.
- 그 외 유채색끼리는 어울리지 않는다고 본다.
- `ATTR_MODE_COLOR_MAIN=off`이면 보색 규칙을 쓰지 않는다.

**7.7 응답**

```json
{
  "request_id": "...", "catalog_version": "...", "budget": 200000, "set_count": 3, "template": "with_outer",
  "sets": [[
    {"product_id": "3912345", "slot": "top", "name": "...", "price": 39000, "season": ["fall", "winter"],
     "image_url": "/api/images/3912345?size=thumb", "product_url": "...",
     "set_score": 0.71, "item_score": 0.82, "compatibility_score": 0.55,
     "query_match_score": 0.65, "budget_fit_score": 0.93, "set_total_price": 158000}
  ]],
  "parsed_query": {},
  "trace": [{"stage": "O5", "name": "세트 조합", "ms": 4, "in": 45, "out": 9, "source": "rule"}]
}
```

**7.8 고른 옷을 고정한 조합**

사용자가 찾기 화면에서 "이 옷으로 코디"를 누르면 `/api/budget-set`에 `anchor_item_id`가 들어온다. 이때는 7.2\~7.5를 아래처럼 바꿔 적용한다. `anchor_item_id`가 없으면 7.2\~7.5 그대로다.

1. 고정 상품을 카탈로그에서 읽는다. 없거나 묶음 상품이면 HTTP 400.
2. 템플릿에서 고정 상품의 슬롯은 채워진 것으로 본다. 고정 상품이 아우터면 `include_outer`와 상관없이 `with_outer`를 쓴다.
3. 고정 상품 가격이 예산을 넘거나, `고정 상품 가격 + 남은 슬롯의 조건 내 최저가 합`이 예산을 넘으면 세트를 만들지 않는다. HTTP 200으로 `sets: []`와 `budget_shortfall: {anchor_price, min_required}`를 반환한다. 화면은 "이 옷으로 코디하려면 최소 N원이 필요합니다"를 보여 준다.
4. 후보: rec-models `/recommend`를 `top_n = 100`으로 호출하고, 검색어가 있으면 검색 150개를 합친다. 고정 상품과 같은 슬롯은 버린다. 7.2의 6번 공통 조건을 적용하되 가격 조건은 `price ≤ budget − 고정 상품 가격`이다.
5. 후보마다 고정 상품과의 어울림 `anchor_fit`을 계산하고, 7.3의 상품 점수에서 "앵커 후보 +0.12 / 보완 후보 +0.08" 대신 `+ 0.15 × anchor_fit`을 더한다.
6. 조합은 7.4와 같다. 다만 고정 상품은 모든 세트에 들어가고("다른 세트에 쓰이지 않았다" 검사에서 제외), 누적 가격은 고정 상품 가격에서 시작하며, 계절 겹침은 고정 상품을 기준으로 본다.
7. 세트 점수는 7.5 그대로다. 응답의 각 상품에 `locked`(고정 상품이면 true)를 붙인다.

```text
anchor_fit = 0.5 * color_harmony     # 보색 규칙(7.6)에 맞으면 1, 아니면 0. ATTR_MODE_COLOR_MAIN=off 이면 0.5
           + 0.3 * vector_sim        # 두 상품 모두 벡터가 있으면 코사인 유사도(0~1), 하나라도 없으면 0.5
           + 0.2 * season_overlap    # season 이 하나 이상 겹치면 1, 아니면 0
```

벡터가 없는 상품은 `vector_sim`이 0.5로 고정되므로 색상과 계절로만 순서가 갈린다. 임베딩이 끝나기 전에도 동작한다.

**7.9 슬롯 교체 (`POST /api/outfit/swap`)**

코디 보드에서 한 슬롯의 옷만 바꾸는 호출이다. 세트를 다시 만들지 않고 그 슬롯의 대안만 돌려준다. AI를 부르지 않는다.

| 입력 | 뜻 |
| --- | --- |
| `user_id`, `budget`, `season`, `target_audience` | 코디 요청과 같은 값 |
| `item_ids` | 지금 세트의 상품들 |
| `swap_slot` | 바꿀 슬롯(top · bottom · outer) |
| `exclude_item_ids` | 이 슬롯에서 이미 본 상품들. 다시 보여 주지 않는다 |
| `limit` | 대안 개수, 기본 6 |

1. `swap_slot`이 아닌 상품은 그대로 둔다. 유지 상품 가격의 합을 구한다.
2. 후보 풀은 직전 코디 요청이 Redis에 남긴 슬롯별 풀(`cache:outfit_pool:{user_id}`, 10분)에서 읽는다. 없으면 7.3의 방법으로 다시 만든다.
3. 조건: `price ≤ budget − 유지 상품 합`, 제외 목록에 없음, `ATTR_MODE_SEASON=filter`이면 유지 상품과 계절이 겹침.
4. 조건을 통과한 후보 각각을 넣었을 때의 세트 전체 점수(7.5)와 합계를 다시 계산한다.
5. 세트 점수 내림차순으로 `limit`개를 반환한다. 하나도 없으면 빈 목록과 이유(`budget` 또는 `no_candidates`)를 반환한다.

```json
{
  "request_id": "...", "swap_slot": "bottom",
  "alternatives": [
    {"product_id": "4011223", "name": "...", "price": 52000, "image_url": "/api/images/4011223?size=thumb",
     "set_total_price": 171000, "delta_price": -10190, "set_score": 0.69,
     "item_score": 0.74, "compatibility_score": 0.58, "query_match_score": 0.65, "budget_fit_score": 0.99}
  ],
  "empty_reason": null,
  "trace": [{"stage": "O5", "name": "슬롯 교체", "ms": 3, "in": 15, "out": 6, "source": "rule"}]
}
```

교체로 빠진 상품은 다시 보여 주지 않을 뿐이고 추천 점수에는 반영하지 않는다. 목표 응답 시간은 p95 100ms다.

### 7.10 여름·겨울 상의 보완 후보 (2026-11-27, 격리 검수)

사용자의 계절 반영 수정 요청으로 만든 후보이며 Railway 반영은 비교 확인 후 별도로 진행한다. 7.3·7.5의 숫자 점수식과 가격·성별·고정 제약은 유지하고 다음 순서 기준을 추가한다.

- `season=summer/winter`이고 `ATTR_MODE_SEASON`이 off가 아닐 때, 상의를 계절·소매·두께·세부 품목으로 우선/호환/미확인/충돌 등급으로 구분한다. 여름은 두꺼운 상의보다 짧은 소매나 얇은 상의, 겨울은 반팔보다 긴팔을 우대한다. 보통 두께 니트·맨투맨·후드는 겨울 태그도 있어야 겨울 우선 등급이다. 여름용 쿨 니트라는 품목만으로 겨울 적합을 확정하지 않는다. 실제 보온·착용 적합성 측정값은 아니다.
- O3는 고정 상품 및 남은 슬롯의 최저가를 예약한 상의 예산 안에서 우선 후보가 3개 미만이면, 공통 조건에 맞는 계절 후보를 카탈로그에서 최대 15개 범위로 보충한다. 고정 상품의 명시적 계절 요청은 O1 표본이 비어도 O3 보충을 시도한다. 기존 대체 후보를 일괄 제거하지 않는다.
- O4/O5 상의 선택과 O6 세트 정렬에서 이 등급을 기존 점수보다 먼저 비교한다. 같은 등급 안에서는 기존 점수와 동점 규칙을 사용한다. 상의 없는 세트는 상의가 있는 세트 뒤에 둔다. 봄·가을·계절 미지정과 SEASON off는 기존 순서를 유지한다.
- 상의 교체도 같은 등급을 사용하며, 유지 상품 가격을 제외한 실제 잔액으로 후보를 보충한다. 이미 본 상품·현재 상품은 제외한다. 캐시 풀은 카탈로그·피처·대상·계절뿐 아니라 예산·고정 상품·계절 정책 버전도 대조한다. 맞지 않으면 재구성한다.
- 선택한 계절과 고정 상품의 태그가 다르더라도 기본 soft 모드에서는 고정을 유지한다. `season_context`에 충돌, 상의 가용 예산·적합 후보 수, 확인한 최소 예산, 상의가 없거나 대체 기준을 쓴 세트 수를 담는다. 상품의 `season_suitability`와 `O_season` trace는 순서의 근거이며 별도의 점수식으로 표시하지 않는다.
- 고객이 계절·예산 등을 바꾸면 이전 교체 대안·교체 요약을 비우고, 새 코디를 명시적으로 요청하기 전에는 이전 세트 교체를 막는다. 늦은 응답은 현재 코디를 덮어쓰지 않는다. 예산이 부족하면 다른 세트·아우터 제외·예산 변경 중 실제 가능한 행동을 안내한다.

### 7.11 착장 완결성·첫 세트 선택 (2026-12-01 Railway 반영)

사용자의 배포 후 품질 보완 요청과 달라진 코디 4건의 실제 판단 후 Railway gateway/frontend 소스 `7dbae10`에 반영했다. `OUTFIT_SELECTION_POLICY=complete-first-v1`일 때만 적용하며, 미설정은 기존 `greedy-diversity-v1`이다. rec/search는 b0f8fe2·라벨24개를 유지했다. 외부 확인과 복귀 기준은 `docs/RAILWAY_OUTFIT_COMPLETENESS_RELEASE_20261201.md`에 기록한다.

- 한 슬롯 한 상품 계약을 유지한다. 상의로 등록된 `베스트` 중 민소매·니트/스웨터 구조이며, 상품 정보에 결합된 실제 이미지 관찰에서 열린 목과 별도 이너가 확인된 상품만 레이어가 미해결된 것으로 다룬다. `persona/policies/outfit_roles_20261201.json`에 이미지 해시·등록 정보·관찰 주체를 남긴다. 미관찰 니트 베스트·하이넥·일반 민소매·카디건·아우터 베스트 전체를 배제하지 않는다. 상품을 검색이나 스타일 라벨에서 삭제하지 않는다. 이런 상의를 고정하면 고정을 임의 교체하지 않고 이너 미포함 사유와 빈 세트를 반환한다. 단독 착용 가능 여부나 사람 착용 의향을 전수 판정했다는 뜻이 아니다.
- O2/O3와 교체의 동일 자격 검사에서 알려진 레이어 누락을 차단한다. 새 코디는 상의·바지 모두 있어야 한다. 아우터 `yes`는 조용히 빼지 않는다. `auto`에서 완전한 세 벌이 불가능하면 상의·바지 조합을 확인하고 아우터 생략을 응답에 명시한다. 요청한 3안을 채우기 위해 상품을 반복하거나 상의를 비우지 않는다.
- O5는 현재 슬롯 풀의 예산·대상·고정·계절 조건에 맞는 조합을 평가한다. 첫 안은 기존 계절 우선 등급 안에서 기존 7.5 세트 점수가 가장 높은 유효 조합을 선택한다. 2안 이후만 이미 사용한 비고정 상품을 제외하고 종류 중복 선택 벌점 0.10을 적용한다. 벌점은 선택 기준으로 분리 기록하며 상품/세트 점수 자체를 변조하지 않는다. 첫 안은 요청 세트 수에 따라 달라지지 않는다.
- 기존 단품/조합 점수식과 스타일 보너스 0.02는 유지한다. 높은 점수는 착용 적합성 정답이 아니며, 직접 스타일 근거 감소·가격·구성 손실을 별도로 기록한다.
- `outfit_context`와 trace에 정책·기본 슬롯·레이어 미해결·아우터 생략·다양화 전 최고 조합·후속 선택을 기록한다. 등록 정보 기반 검사의 범위이며 사진 속 다른 옷이나 사용자의 보유 옷을 구매 구성으로 가정하지 않는다.
- Redis 코디 스냅샷에 `outfit_policy_version`을 넣는다. 정책이 달라진 스타일 모드의 기존 교체는 409 `style_outfit_context_expired`로 차단하고 기존 프런트 복구 경로를 사용한다. 저장된 스타일·검색 캐시·라벨 버전은 바꾸지 않는다.

### 7.12 스타일 선택·탐색 경계 후속 후보 (2026-12-01, 운영 비활성)

사용자의 배포 후 후속 요청으로 `complete-style-v2`를 격리 비교한다. 운영 `complete-first-v1`과 점수식·보너스 0.02는 그대로 보존한다. 18조건 중 풀 직접 근거 13, 첫 새 슬롯 직접 근거 4, 나머지 9조건 모두 유효 대안은 있으나 O5 점수가 낮았다. 집계는 정확도나 착용 만족도가 아니다.

- 첫 안만 같은 상의 계절 등급에서 기존 최고 조합과 세트 점수 차이가 최대 0.01인 직접 근거 대안을 우선 검토한다. 고정 상품만의 근거는 해당되지 않으며 두 스타일은 OR다. 새 슬롯의 등록 계절 충돌을 늘리지 않는다. 조건·완결성·예산을 모두 지킨다. 점수 차이 상한은 명시적 선택 우선순위의 제한된 검토값이며 품질 오차/확률이 아니다. 대안이 없거나 손실이 크면 기존 첫 안을 유지한다. 2·3안은 기존 후속 다양화 규칙을 유지한다.
- 교체 첫 대안에도 같은 점수 손실 상한·계절 등급·등록 충돌 기준으로 교체 상품의 직접 근거를 우대한다. 고정·나머지 상품·예산은 유지한다. 미분류를 불일치 또는 중립으로 바꾸지 않는다.
- v2 조합 평가 한도는 최대 20,000 조합과 O5 2초다. 슬롯 풀은 잘라 조건이나 근거를 숨기지 않는다. 한도 초과 시 부분 계산을 최선처럼 반환하지 않고 빈 결과와 `selection_limit_reached` 및 고정/조건을 좁히는 행동을 안내한다. 이는 O5 계산 한도이며 API 전체 왕복/운영체제 메모리의 강제 한도가 아니다. 조합 수 한도로 보관하는 후보 객체 수를 제한한다.
- 계절 충돌은 실제 적용된 각 상품의 등록 계절·소매·두께를 함께 설명한다. 고정 유지와 다른 상품 찾기는 명시적 행동이며 고정을 자동 해제하지 않는다. 교체 후 실제 행을 기준으로 안내를 갱신한다. 상의 우선 등급을 전체 코디의 겨울 적합성으로 표현하지 않는다.
- 연속 교체는 원래 코디 스냅샷 요청 ID를 유지하고 새 교체 요청 ID는 별도 처리 기록으로 둔다. 현재 상품·적용됨과 다음 대안을 구분한다. 변경된 결과의 사람 판단과 최종 묶음 확인 전 Railway 반영은 하지 않는다.

### 7.13 명시한 얇은 긴팔과 조건별 후보 보충 (2026-12-01, V1 유지 운영 반영)

후속 운영 상태: 실제 여성2조건 판단과 V1 유지 승인에 따라 gateway/frontend `1c80b30`에 반영했다. `top_requirement`·후보 보충·조건 문맥만 활성이고 코디 선택은 `complete-first-v1` 유지다. 아래 후보 설계 근거는 보존하며 V2-r2는 미활성이다. 실제 배포·검수·복귀는 `docs/RAILWAY_THIN_TOP_RELEASE_20261201.md`와 별도 운영 release manifest를 따른다.

사용자의 얇은 긴팔 후속 개발 요청으로 만든 검수 후보다. 현재 운영 `complete-first-v1`과 승인 전 `complete-style-v2` 활성화는 구분한다.

- `/api/budget-set`, `/api/outfit/swap`의 선택 필드 `top_requirement`는 `null` 또는 `thin_long_sleeve`만 허용한다. 생략은 기존 동작이다. 화면의 작은 상의 조건 선택이 전달하며 자연어 해석 성공으로 기록하지 않는다. 상품의 등록 `sleeve=long`과 `thickness=thin`을 모두 요구한다. 누락/보통 두께를 상품명·이미지 인상으로 채우지 않는다.
- 명시 상의 조건은 일반 계절 순위보다 먼저 적용한다. 대상·예산·구매 단위·레이어·기존 제외·중복 조건을 통과한 일치 상품을 기존 카탈로그에서 요청당 최대15개 추가한다. 별도 선택이 없으면 보충하지 않는다. 기본 겨울 선호나 단품·세트 점수식을 변경하지 않는다.
- 교체는 현재 바지·아우터 등 유지 상품의 실제 가격 합을 예산에서 빼 상의 한도를 계산한다. 고정·현재 코디는 조건 선택만으로 바뀌지 않는다. 첫/다음 교체 모두 동일 조건을 검사한다. 조건 없음/변경/해제는 원본 스냅샷을 덮지 않는 별도 풀로 처리한다. ID·원본 코디 ID·현재 상품/제외 ID·피처·정책 revision·라벨·카탈로그·조건 버전·대상·계절·예산을 캐시 문맥에 포함한다.
- 새 코디의 아우터 자동 조건에서 상의 예산이 부족하면 기존 자동 제외 흐름이 가능한 상의 예산도 확인한다. 명시적 새 코디 요청에만 적용하며, 교체에서는 유지한 아우터의 가격을 빼거나 아우터를 제거하지 않는다.
- V2 검토 revision `complete-style-v2-r2`는 교체 전후 유지 상품까지 포함한 전체 세트 점수·계절 등급·충돌 슬롯으로 비교한다. 직접 근거는 새 교체 상품만 인정한다. 세트 점수 손실 최대0.01은 품질 손실1%가 아니며 기존0.02 보너스와 OR 계약은 유지한다.
- V2 또는 명시 상의 조건을 사용하는 O5는 최대20,000조합·2초 제한을 적용한다. 초과 시 빈 결과와 제한 사유를 반환하며 부분 탐색을 최선으로 반환하지 않는다. 전체 HTTP/메모리 제한과 구분한다.
- 대안이 없으면 등록 일치 없음·예산 부족·현재 풀 미포함을 구분한다. 고정한 상의가 조건과 충돌해도 자동 해제하지 않는다. 고정 바지·아우터의 계절 충돌은 별도 표시하며 얇은 긴팔의 겨울 보온성을 보장하지 않는다.

## 8. 사용자 선택 항목과 페르소나 6종

사용자가 조절할 수 있는 값은 19가지이고, 전부 요청 파라미터로 전달되어 5\~7장의 계산에 직접 들어간다. 취향 질문은 이 DB의 컬럼(핏, 색상, 가격, 등록일)에 바로 대응하는 것만 둔다.

**8.1 조절 항목**

| 위치 | 항목 | 값 | 기본값 | 전달 위치 | 영향 |
| --- | --- | --- | --- | --- | --- |
| 취향 서랍 | 쇼핑 대상 | 전체 · 여성 · 남성 | 전체 | 모든 API의 `target_audience` | 성별 조건. 공용 상품은 항상 포함 |
| 취향 서랍 | 핏 | 슬림 · 레귤러 · 오버 · 상관없음 | 상관없음 | `fit_pref`, 추천의 `preferred_fit` | 페르소나 점수, 후보 점수 가산 |
| 취향 서랍 | 색 | 무채색 위주 · 색 있는 옷도 좋음 · 상관없음 | 상관없음 | `color_pref` | 페르소나 점수 |
| 취향 서랍 | 가격 성향 | 저렴하게 · 적당히 · 좋으면 비싸도 · 상관없음 | 상관없음 | `price_pref` | 페르소나 점수 |
| 취향 서랍 | 취향 자유 입력(선택) | 텍스트 | — | `/api/onboarding` `description` | 페르소나 점수 |
| 취향 서랍 | 페르소나별 비율 슬라이더 6개 | 0\~100, 합 100 | 분석 결과 | `/api/onboarding/select` `persona_scores` | 관심사 하한, 페르소나 적합도, 가중치 혼합 |
| 취향 서랍(고급) | 추천 가중치 4종 | 각 0.0\~5.0 | 페르소나 혼합값 | `/api/recommend` `*_weight` | 6.4\~6.6 |
| 찾기 | 검색어 | 텍스트 | — | `query` | 검색, 추천의 선호 용어 |
| 찾기 | 사진 올리기 | jpg · png | — | `image_base64` | 이미지 검색 |
| 찾기 | 개인화 강도 | 0\~100% | 70% | `personalization_weight`(0\~1) | 검색 점수와 개인화 점수의 혼합(5.6) |
| 찾기 | 결과 개수 | 1\~50 | 12 | `top_n` | — |
| 찾기 | 결과 보기 | 유사도순 · 개인화순 | 개인화순 | 프론트 전환 | 같은 응답의 두 목록 전환 |
| 코디 보드 | 예산 | 원 (15만·20만·30만·50만 버튼) | 200,000 | `budget` | 예산 조건, `budget_fit` |
| 코디 보드 | 세트 수 | 1\~5 | 3 | `set_count` | 세트 개수 |
| 코디 보드 | 계절 | 전체 · 봄 · 여름 · 가을 · 겨울 | 전체 | `season` | 계절 조건, 아우터 자동 판단 |
| 코디 보드 | 아우터 포함 | 자동 · 포함 · 제외 | 자동 | `include_outer` | 템플릿 선택 |
| 코디 보드 | 고정한 옷 | 찾기 화면에서 고른 상품 1개 | 없음 | `anchor_item_id` | 7.8 |
| 코디 보드 | 슬롯 교체 | 슬롯별 "다른 옷으로" | — | `/api/outfit/swap` | 7.9 |

참고 프로젝트의 취향 화면에서 바꾼 점:

| 참고 프로젝트 | 이 프로젝트 | 이유 |
| --- | --- | --- |
| 대상에 키즈 포함 | 전체 · 여성 · 남성 | DB에 키즈 상품이 없다(여성 4,161 · 남성 3,606 · 공용 2,643) |
| 스타일 6종(casual, minimal, street, sporty, feminine, classic) | 핏 · 색 · 가격 3문항 | DB에 스타일 태그가 없어 선택이 상품과 직접 연결되지 않는다. 세 문항은 컬럼에 바로 대응한다 |
| 사용자 ID 입력칸 | 없음(자동 생성) | 사용자가 알 필요가 없는 값 |
| 취향 설정이 필수 단계 | 건너뛸 수 있는 서랍 | 바로 찾기부터 시작할 수 있게 |
| 자유 입력을 AI가 해석해 점수 산출 | 문항은 규칙으로 계산, 자유 입력은 선택 | AI 없이 취향이 정해진다 |

| 가중치 | 올리면 |
| --- | --- |
| `personalization_weight` | 페르소나 적합도가 높은 상품이 위로 온다 |
| `price_weight` | 1 초과분만큼 비싼 상품이 내려간다 |
| `diversity_weight` | 같은 종류가 연속해서 나오지 않는다 |
| `exploration_weight` | 탐색 슬롯이 늘고 낯선 상품이 더 들어온다 |

**8.2 페르소나 6종 (`persona/persona_registry.json`)**

페르소나는 "어떤 옷을 고르는 편인가"를 6가지 취향 유형의 비율(합 100)로 나타낸 것이다. 여섯 유형 모두 상품 속성만으로 정의된다. 구매 이력이 있어야 알 수 있는 유형은 두지 않는다.

| 키 | 이름 | 뜻 | 관심 카테고리 `INTEREST` | 상품 적합도 규칙 (만족할 때마다 +1) |
| --- | --- | --- | --- | --- |
| trendsetter | 트렌드형 | 유행하는 실루엣 | outer 8, 카고/워크 6, 윈드브레이커 6 | `fit = over` · `category_l2`가 카고/워크, 윈드브레이커, 레더 재킷 |
| practical | 실용형 | 어디에나 입기 쉬운 무난한 옷 | top 8, pants 8, 슬랙스 5 | 색상이 black·gray·navy·white·beige·ivory · `season` 3개 이상 · `fit = regular` |
| value | 가성비형 | 같은 종류 안에서 싼 옷, 할인 폭이 큰 옷 | top 9, pants 7 | `category_l2` 내 가격 하위 30% · `discount_rate ≥ 0.30` |
| basic | 기본템 선호형 | 티셔츠·데님 같은 기본 아이템 | top 9, pants 9 | `category_l2`가 티셔츠, 데님, 슬랙스, 맨투맨/스웨트셔츠, 후드집업 · 상품명에 베이직, 에센셜, 무지, 기본, 스탠다드, 플레인, 솔리드(영문 표기 포함) 중 하나(574건) |
| quality | 품질 중시형 | 값이 나가더라도 소재가 좋은 옷 | outer 8, 코트 5, 니트/스웨터 5 | `category_l2` 내 가격 상위 30% · `material`에 wool, cashmere, leather, linen, alpaca 중 하나 |
| color\_point | 컬러 포인트형 | 색이 있는 옷, 배색이 들어간 옷 | top 9, 니트/스웨터 5 | 색상이 red·pink·purple·yellow·mint·orange·green·skyblue·wine(1,031건) · `color_sub`가 있음(1,644건) |

참고 프로젝트의 9종은 H&M 구매 이력에서 계산한 구매 행동 유형이다(하루에 여러 개 산다, 같은 상품을 다시 산다, 한 부서에 구매가 몰린다 등). 이 DB에는 구매 이력이 없으므로 아래처럼 정리했다.

| 참고 프로젝트 | 원래 정의에 필요한 것 | 이 프로젝트 |
| --- | --- | --- |
| 트렌드세터 | 구매 이력 + 상품 속성 | 트렌드형(속성 부분만) |
| 실용주의자 | 상품 속성 | 실용형 |
| 가성비추구형 | 가격 | 가성비형 |
| 반복구매형 | 같은 상품 재구매 비중 | 두지 않음. "기본템을 고른다"는 부분만 기본템 선호형으로 |
| 신중탐색형 | 구매 간격, 구매 횟수 | 두지 않음. 새 유형인 품질 중시형을 둠 |
| 충동구매형 | 하루 다건 구매 | 두지 않음 |
| 색상집중형 | 한 색상에 구매가 몰린 정도 | 두지 않음. 새 유형인 컬러 포인트형을 둠 |
| 카테고리집중형 | 한 종류에 구매가 몰린 정도 | 두지 않음. 클릭한 상품의 종류를 올리는 후보 신호(6.3)가 대신함 |
| 브랜드충성형 | 한 부서에 구매가 몰린 정도 | 두지 않음. 클릭한 상품의 브랜드를 올리는 후보 신호(6.3)가 대신함 |

**8.3 상품 페르소나 적합도 (`item_persona_scores.parquet`)**

상품마다 6개 점수를 만든다. 위 표의 규칙을 만족할 때마다 +1, 각 점수에 0.1을 더한 뒤 합이 1이 되게 나눈다. 이 규칙은 데이터에서 학습한 값이 아니라 사람이 정한 값이다. 팀이 검토해 고치고, 대시보드에서 페르소나별 결과를 비교해 조정한다. 색상 규칙을 쓰는 실용형과 컬러 포인트형은 색상 속성 검증 결과(14.2)에 영향을 받는다.

**8.4 취향 점수 계산**

취향 서랍의 세 문항은 규칙으로 계산한다. AI를 부르지 않는다.

| 문항 | 선택 | 페르소나 가산 |
| --- | --- | --- |
| 핏 | 레귤러 | practical +15 |
| 핏 | 오버 | trendsetter +15 |
| 핏 | 슬림, 상관없음 | 없음 (슬림은 `preferred_fit`으로만 쓴다) |
| 색 | 무채색 위주 | practical +20, basic +10 |
| 색 | 색 있는 옷도 좋음 | color\_point +30 |
| 가격 성향 | 저렴하게 | value +30 |
| 가격 성향 | 적당히 | practical +15, basic +10 |
| 가격 성향 | 좋으면 비싸도 | quality +30 |

가격 성향은 절대 금액이 아니라 같은 종류 안에서의 상대 위치다. 화면에는 참고용으로 "상의 기준 약 3.8만 원 이하 / 6.6만 원 이상"을 적는다(상의 가격의 하위 30% 37,700원, 상위 30% 65,550원. 바지는 44,500원과 88,400원, 아우터는 69,900원과 155,440원).

자유 입력이 있으면 아래 키워드가 나올 때마다 해당 페르소나에 +18을 더한다.

| 페르소나 | 키워드 |
| --- | --- |
| trendsetter | 트렌드, 유행, 힙, 스트릿 |
| practical | 실용, 출근, 편한, 활용, 미니멀, 데일리, 무난 |
| value | 가성비, 할인, 세일, 저렴, 가격 |
| basic | 기본, 베이직, 무지, 심플, 꾸준 |
| quality | 소재, 품질, 고급, 오래, 울, 캐시미어 |
| color\_point | 색, 컬러, 포인트, 화사, 파랑, 빨강, 핑크 |

- AI 경로(A4): 자유 입력이 있는데 위 키워드가 하나도 걸리지 않을 때만 부른다. 6개 키의 JSON(합 100, 값은 0\~100 정수)을 받아 문항 점수(합 100으로 정규화)와 평균한다. 실패하거나 AI가 꺼져 있으면 문항 점수만 쓴다. 응답의 `source`에 `rule` 또는 `rule+ai`를 적는다.
- 정규화: 음수는 0. 합이 0이면(모두 "상관없음"이고 자유 입력도 없음) 기본값 `{practical 35, basic 25, value 20, trendsetter 20}`. 아니면 합 100으로 반올림하고 오차는 최고 점수 페르소나에 더한다.
- 취향을 건너뛴 사용자: 저장된 페르소나 점수가 없으면 gateway가 위 기본값을 `persona_scores`로 넣어 rec-models를 호출한다. 따라서 추천은 항상 페르소나 비율을 가진 채로 실행된다. 응답에 `persona_source: "default"`를 적어 화면이 "취향 미설정"을 표시하게 한다.
- 확정(`/api/onboarding/select`): `session_interest[c] = round(Σ_p score_p / 100 × INTEREST[p][c])`, 0은 버린다. 페르소나 점수는 30일, 관심사는 7일 보관하고 그 사용자의 추천 캐시를 지운다. 슬라이더를 움직일 때도 같은 호출을 쓴다.

### 8.5 유형 설명과 적용 비율의 표시 계약 (2026-11-28, 격리 후보)

- 수치 규칙·내부 키·발행 점수는 `persona/persona_registry.json`을 그대로 사용한다. 발행 manifest의 registry SHA 검증도 유지한다.
- 사용자에게 보여 주는 이름·설명은 서버의 `persona/presentation.json`에서 보완하여 `/api/personas`로 전달한다. 계산 규칙·PROFILE·관심사에는 이 파일을 사용하지 않는다. 표시 파일이 없거나 잘못되면 기존 registry 문구로 돌아간다.
- 내부 `quality`의 표시 이름은 **소재·가격 선호형**이다. 같은 `category_l2`의 높은 가격대와 등록 소재를 사용하며 실제 원단 품질을 측정하지 않는다. 트렌드형은 오버핏·지정 품목 속성이고 유행 통계가 아니다. 기본템의 상품명 규칙은 실제 무늬 검증이 아니며, 보조색 등록은 눈으로 확인한 배색과 구분한다.
- 기본 추천·개인화 검색·코디·교체 응답에 실제 읽은 `applied_persona_scores`(0~100 비율), `persona_source`, `feature_version`을 전달한다. 화면은 결과에 적용된 비율을 현재 입력칸에서 추정하지 않는다. 구형 응답에 해당 필드가 없으면 구분 정보 없음으로 표시한다.
- 다른 탭의 확정값을 읽어 비율이 달라지면 이전 교체 대안을 폐기한다. 고른 코디와 고정 상품은 유지하며 새 설정으로 코디 받기를 명시적으로 실행한다.
- 고급 수동 가중치는 현재 고객 앱의 `/api/recommend`에만 전달한다. 해당 항목은 PROFILE 혼합값보다 우선한다. 개인화 검색의 `personalization_weight`는 별도의 검색 혼합 강도이고, 코디·교체에는 고급 수동 가중치를 보내지 않는다.
- 이 후보의 수치 검수와 한계는 `docs/V1_PERSONA_AUDIT_20261128.md`에 기록한다. 운영 반영은 별도이며 이번에는 가격·점수식·조합 규칙을 변경하지 않는다.

## 9. 아키텍처와 장애 대응

목표 구성은 상시 컨테이너 9개와 별도 data-pipeline 작업이며, 어느 하나가 멈춰도(AI 포함) 나머지가 대체 동작으로 응답한다. `docker compose up` 한 번으로 전부 뜬다. 데이터 파이프라인(4장)은 상시 서비스가 아니라 `docker compose run data-pipeline`으로 실행하는 일회성 작업이다.

**9.1 컨테이너**

| 컨테이너 | 포트 | 역할 | AI 호출 |
| --- | --- | --- | --- |
| frontend | 3000 | React 화면. gateway만 호출한다 | 없음 |
| api-gateway | 8000 | 외부 API, 온보딩, 코디 조합, 이벤트 수집, 이미지 제공, 캐시 | A4, A5 (ai\_gateway 경유) |
| search-engine | 8002 | 검색어 해석(규칙), 벡터·키워드 검색, 교차 유사도 | A3, A4(Q3) (ai\_gateway 경유) |
| rec-models | 8003 | 후보 생성, 규칙 랭킹, 리랭크, 탐색 | 없음 |
| redis | 6379 | 사용자 피처, 캐시, 밴딧 통계, 이벤트, 지표 | 없음 |
| minio | 9000, 9001 | 객체 저장소. 상품 이미지와 업로드 이미지 | 없음 |
| dashboard | 8501 | Streamlit 운영 대시보드 | 없음 |
| ct-pipeline | 없음 | 60초마다 상태 점검, 평가 재생성 트리거 | 없음 |
| simulator | 없음 | 가상 사용자 트래픽 생성(시연·부하용) | 없음 |

**9.2 환경변수**

```text
# 공통 (모든 서비스)
APP_NAME=Pickwear
DATA_DIR=/data                  # 아래에 raw/, processed/, index/ 가 있다 (3.2)
AI_DISABLED=0                   # 1 이면 ai_gateway 가 모든 호출을 즉시 실패 처리한다 (--no-ai 시연)
ATTR_MODE_CATEGORY=filter
ATTR_MODE_GENDER=filter
ATTR_MODE_SUB_CATEGORY=filter
ATTR_MODE_COLOR_MAIN=soft
ATTR_MODE_SEASON=soft
ATTR_MODE_FIT=soft

# AI (api-gateway 와 search-engine 만. 둘 다 common/ai_gateway.py 가 읽는다)
GENERATION_MODEL=gemini-3.1-flash-lite  # A4/A5: 2026-11-17 사용자 승인 변경. 3.6 고수요503/timeout 후 제한 내 실검수 통과. 자동 모델 전환 없음.
GENERATION_THINKING_LEVEL=MINIMAL  # 3.6 Flash 공식 지원 최소 추론; include_thoughts=false. 시간·호출 상한은 유지한다.
LLM_PROVIDER=gemini             # none 이면 AI 를 부르지 않는다
LLM_API_KEY=
QUERY_EMBEDDING_MODEL=gemini-embedding-2
EMBEDDING_DIM=768
AI_DAILY_LIMIT=2000

# 객체 저장소 (api-gateway, data-pipeline)
OBJECT_STORE_ENDPOINT=http://minio:9000
OBJECT_STORE_BUCKET=pickwear     # 키 구조는 3.2: images/original/, images/thumb/, uploads/, runs/
OBJECT_STORE_ACCESS_KEY=
OBJECT_STORE_SECRET_KEY=

# api-gateway
REDIS_URL=redis://redis:6379/0
SEARCH_ENGINE_URL=http://search-engine:8002
REC_MODELS_URL=http://rec-models:8003
EVAL_REPORTS_DIR=/app/evaluation/reports
OUTFIT_COLOR_HARMONY_LAMBDA=0
CORS_ORIGINS=http://localhost:5173
ADMIN_TOKEN=

# rec-models
REDIS_URL=redis://redis:6379/0
RANKER=rule
EXPLORATION_RATIO=0.6
BANDIT_UCB_ALPHA=0.35

# dashboard
API_GATEWAY_URL=http://api-gateway:8000
ADMIN_TOKEN=

# ct-pipeline
REDIS_URL=redis://redis:6379/0
API_GATEWAY_URL=http://api-gateway:8000
CT_INTERVAL_SEC=60
CT_EVAL_EVERY_EVENTS=10000
CT_RUN_EVAL=0

# simulator
API_GATEWAY_URL=http://api-gateway:8000
SIM_USER_POOL=1000
SIM_RPS=5
SIM_DURATION_SEC=300

# frontend (배포용)
SITE_PASSWORD=
```

**9.3 디렉터리**

```text
pickwear/
  CLAUDE.md  SPEC.md  README.md  docker-compose.yml  docker-compose.prod.yml  .env.example
  common/           ai_gateway.py  prompts/  category_l2.py  query_terms.py  colors.py
                    schema.py  object_store.py  pipeline.py
  data_pipeline/    s1_extract.py ... s8_publish.py  run_all.py  curation.py  persona_scores.py
  search_engine/    app.py  query_parser.py  vector_index.py  keyword_index.py  filters.py
  rec_models/       app.py  recommend_service.py  candidate_service.py  ranking_service.py
                    rerank_bridge.py  bandit_store.py
  api_gateway/      app.py  routers/  outfit.py  onboarding.py  feature_store.py  images.py
  persona/          persona_registry.json
  frontend/         src/  (api.ts, types.ts, config.ts)
  dashboard/        streamlit_app.py
  ct_pipeline/      monitor.py
  simulator/        main.py
  evaluation/       run_eval.py  search_eval_set.jsonl  reports/
  tools/            smoke_test.sh  inspect_db.py  export_embeddings.py  export_bundle.sh  import_bundle.sh
  tests/
  data/
    raw/            catalog_candidate.sqlite  embeddings/(item_ids.json, item_embeddings.npy)  human_verification.csv   # 읽기 전용
    processed/      items.parquet  assets.parquet  item_persona_scores.parquet
    index/          {catalog_version}/(faiss.index, item_embeddings.npy, item_ids.json, item_neighbors.parquet, manifest.json)  current
```

- `common/category_l2.py`(4.3)와 `common/query_terms.py`(색상·종류·핏·계절·상황 사전, 5.3)는 수집 파이프라인과 검색 엔진이 함께 쓴다.
- `common/pipeline.py`는 단계를 차례로 부르며 trace를 모으는 실행기다(5.7).
- 컨테이너에서는 `data/`를 `/data`로 마운트한다. 서비스는 `processed/`와 `index/`만 읽고, `raw/`는 데이터 파이프라인만 읽는다.

**9.4 장애 대응**

| 무엇이 멈추면 | 대체 동작 | 응답에 남는 표시 |
| --- | --- | --- |
| AI 임베딩(A3) | 키워드 검색만으로 결과를 만든다 | trace의 Q 단계 `source = fallback, search_mode = keyword` |
| AI 해석(A4) | 규칙 파서 결과만 쓴다. 온보딩은 규칙 경로(8.4) | `source = rule` |
| AI 문장(A5) | 점수 분해에서 만든 고정 문구("가격대가 맞아요" 등)를 쓴다 | `reason_source = template` |
| search-engine | 추천은 정상. 검색은 503과 안내 문구. 코디는 추천 후보로 조합 | `degraded = ["search"]` |
| rec-models | gateway가 페르소나 적합도 순 목록을 직접 만든다 | `degraded = ["rec"]` |
| redis | 피처 없이 콜드 스타트로 응답. 캐시·이벤트 기록은 건너뛴다 | `degraded = ["redis"]` |
| minio | 이미지 자리에 회색 자리표시와 상품명. 업로드 검색은 503 | 프론트가 `image_error` 이벤트 전송 |
| 교차 유사도 호출 | 빈 행렬로 진행(7.5의 대체 계산) | trace O1의 `note` |

- 내부 호출 제한 시간: 검색 3초, 추천 2초는 각각 재시도 1회를 포함하는 공유 시간 예산이다. 검색의 개별 AI 상한(벡터 변환 3초, 해석 5초)보다 남은 요청 시간이 짧으면 남은 시간만 기다린다. 검색은 대체 검색·응답 반환을 위해 0.6초를 예약한다. 게이트웨이의 검색 재시도는 같은 요청 ID·마감 시각을 전달하고 추가 AI 호출을 허용하지 않는다.
- 모든 응답에 `request_id`, `catalog_version`, `trace`가 들어간다. 대체 동작이 있었으면 `degraded`가 추가된다.

## 10. API와 Redis

외부에 열리는 API는 전부 api-gateway(8000)에 있고, 서비스 상태는 Redis 키에 모인다. 요청·응답 스키마는 `common/schema.py`의 Pydantic 모델로 정의한다.

**10.1 사용자용 API**

| 메서드와 경로 | 주요 입력 | 하는 일 |
| --- | --- | --- |
| POST `/api/onboarding` | user\_id, target\_audience, fit\_pref, color\_pref, price\_pref, description(선택) | 페르소나 6종 점수 분석(8.4). 결과를 10분간 임시 보관 |
| POST `/api/onboarding/select` | user\_id, persona, persona\_scores | 페르소나 확정, 관심사 저장, 추천 캐시 삭제 |
| POST `/api/search` | query 또는 image\_base64, top\_k, target\_audience | 검색 파이프라인 Q1\~Q9 (개인화 없음) |
| POST `/api/personalized-search` | 위 항목 + user\_id, personalization\_weight | 유사도순과 개인화순 두 목록을 함께 반환 |
| GET `/api/recommend` | user\_id, top\_n, target\_audience, preferred\_fit, 가중치 4종 | 추천 파이프라인 R1\~R5 |
| POST `/api/budget-set` | user\_id, budget, set\_count, query, target\_audience, season, include\_outer, anchor\_item\_id | 코디 조합 O1\~O6 |
| POST `/api/explain-results` | user\_id, item\_ids, context | 추천 이유 문장(A5). 실패하면 고정 문구 |
| POST `/api/events` | user\_id, event\_type, item\_id, query, request\_id | 행동 기록. click·view·cart·purchase·search·outfit\_pick·image\_error |
| GET `/api/features/{user_id}` | 없음 | 저장된 사용자 피처 조회(디버그·대시보드용) |
| GET `/api/items/{item_id}` | 없음 | 상품 상세 |
| GET `/api/images/{item_id}` | size = thumb 또는 original | 객체 저장소의 이미지를 전달. 없으면 404 |
| GET `/health` | 없음 | 각 의존 서비스 상태 |
| GET /api/personas | 없음 | persona\_registry.json의 페르소나 목록(키, 이름, 설명, 관심 카테고리, 가중치 표). 프론트와 대시보드가 이 목록으로 슬라이더와 막대를 그린다 |
| POST /api/outfit/swap | user\_id, budget, item\_ids, swap\_slot, exclude\_item\_ids, limit, season, target\_audience | 코디 보드의 한 슬롯만 바꾸는 대안 목록(7.9). AI 호출 없음 |

**10.2 관리용 API (대시보드 전용)**

| 경로 | 반환 |
| --- | --- |
| GET `/api/admin/stats` | 이벤트 수, 엔드포인트별 지연, 캐시 적중률, AI 호출 수(A3\~A5), 요청당 AI 호출 평균 |
| GET `/api/admin/events/recent` | 최근 이벤트 목록 |
| GET `/api/admin/bandit/top` | 노출·클릭 상위 상품과 UCB 값 |
| GET `/api/admin/catalog` | manifest.json 내용과 큐레이션 사유별 건수 |
| GET /api/admin/ct | CT 상태: 이벤트 누적 수, 마지막 평가 시점, 버전, 경보 목록 |
| GET /api/admin/reports/{name} | evaluation/reports/ 아래의 평가 결과 JSON. name은 recommendation, outfit, search, latency, ab 중 하나. 파일이 없으면 404와 "평가를 먼저 실행하세요" 안내 |
| (/api/admin/catalog 추가 항목) | 페르소나별 대표 상품 수와 8.2 규칙별 해당 상품 수. gateway가 시작할 때 item\_persona\_scores.parquet에서 계산한다 |

관리 API 추가 계약(2026-11-17):
- GET `/api/admin/catalog/flagged?page=`: flagged 전체를 문자열 item_id 오름차순으로 page_size=20 조회. total/page/page_size와 상품명·사유·gateway 썸네일·상품 링크, 잘못된 page는422.
- POST `/api/admin/recommend-preview`: preview_id, persona_scores, optional 4종 가중치, recent_clicks, target_audience, top_n, snapshot_id/refresh_snapshot. 내부 실제 추천 계산 재사용, 사용자 피처/pending/추천 캐시 접근과 노출·클릭·보상 기록 금지. 같은 비교 세션은 같은 읽기 전용 밴딧 스냅샷을 유지하며 명시 갱신만 허용한다. 식별자·시각·카탈로그·가용 상태를 반환하고 만료/재시작 후 없는 ID는 오류로 반환한다. 운영 시드 공식은 유지한다.
- POST `/api/admin/onboarding-compare`: 기존 온보딩 입력과 선택적 allow_ai(기본 true). rule_scores/final_scores/keyword_hits/AI records 반환, 사용자 피처/pending 저장 금지. 명시 버튼만 실행, 자유 입력+규칙 키워드 없음 조건에서만 A4. allow_ai=false는 규칙 전용 비교이며 운영 모드를 변경하지 않는다.
- catalog는 기존 counts를 보존하고 vector_coverage 원천/서비스 집합, 사람 검증 상태·속성별 표본/오류율·출처를 추가한다. 검증 자료가 실제 제공된 경우에만 개별 CSV ro 전달; data/raw/SQLite 접근 금지. CSV는 catalog_version,item_id,attribute,correct,reviewer,reviewed_at,verification_version을 포함하며 없음/형식 오류/표본 없음/완료를 구분한다.
- personas는 규칙과 무관한 표현용 color 추가. bandit/top은 기존 item_count(밴딧 키 수) 의미 보존 및 상품/이미지/카탈로그 가용 상태 추가.
- 점수 별칭 rank_score=raw_score(R3), final_score=score(표시값). soft_score/rerank_components(R4), candidate_components/signals/matches_* 및 탐색 근거 보존. 표시 점수가 배치 순서를 단독 결정하지 않는다.
- 교체 응답은 기존 계산식으로 현재 교체 풀·유사도 기준 current_set_components와 대안 delta_set_score를 함께 제공한다. 이전 생성 시점의 점수와 기준이 다를 수 있음을 명시하며 기존 대안 순위·점수식은 유지한다.
- 모든 관리 정상/오류 응답은 X-Admin-Token 인증, request_id/catalog_version/trace를 유지한다. 새 POST의 사용자 상태 부작용을 일반 업무 API 실행 후 복구하는 방식으로 구현하지 않는다.

**10.3 이벤트가 바꾸는 것**

| 이벤트 | Redis 변화 |
| --- | --- |
| click | 최근 클릭 목록 앞에 추가(20개 유지), 클릭 수 +1, 관심사에서 그 상품의 category·category\_l2 +1, 밴딧 클릭 +1 |
| cart | 관심사 +2, 밴딧 클릭 +1 |
| purchase | 관심사 +3, 밴딧 클릭 +1 |
| view | 밴딧 노출 +1 (추천 응답 시 서버가 자동 기록하는 노출과 별개) |
| search | 검색어를 최근 이벤트에 기록 |
| image\_error | `catalog:image_errors`에 item\_id 추가 |
| outfit\_pick | "이 옷으로 코디"를 누른 상품. 관심사 +2, 밴딧 클릭 +1 (장바구니와 같은 세기) |

click·cart·purchase·outfit_pick·취향 확정 시 `user:{id}:feature_version`을 증가시킨다. 추천 캐시 키는 catalog_version·feature_version·가중치·대상·핏·top_n 및 실제 추천 입력을 포함한다. 이전 버전의 캐시는 즉시 사용 대상에서 제외하고 TTL로 만료한다. 기본 취향을 사용하는 것만으로 취향을 확정 저장하지 않는다.
누적 보상은 view 0.05, click 1.0, cart 2.0, purchase 4.0, outfit_pick 2.0이며 노출·클릭 수와 별도 reward 필드에 누적한다. 이벤트의 request_id는 참조한 결과 요청이며 현재 HTTP request_id와 구분한다. 선택적 event_id는 사용자별 24시간 중복 처리를 막는다.
외부 추천·개인화 검색의 노출 기록 주체는 게이트웨이다. 내부 추천 요청은 record_impressions=false로 보내며, 최종 응답의 고유 ID를 현재 HTTP 요청 ID 기준으로 한 번 기록한다. 캐시 미스·히트 모두 기록하되 내부 재시도는 기록하지 않는다. 캐시 응답에는 새 request_id와 실제 캐시 trace를 만들고 과거 R1~R5 실행 trace를 재사용하지 않는다.

**10.4 Redis 키**

| 키 | 형태 | 보관 | 내용 |
| --- | --- | --- | --- |
| `user:{id}:recent_clicks` | list | 20개, 7일 | 최근 클릭 상품 |
| `user:{id}:click_count` | string | 7일 | 누적 클릭 수 |
| `user:{id}:session_interest` | hash | 7일 | 관심 카테고리 점수 |
| `user:{id}:persona_scores` | hash | 30일 | 페르소나 6종 비율 |
| `onboarding_scores:{id}` | string | 10분 | 분석 직후 임시 점수 |
| `cache:onboarding:{hash}` | string | 1시간 | 같은 입력의 분석 결과 |
| `cache:recommend:{id}:{hash}` | string | 5분 | 버전·피처 버전·정규화된 입력·속성 모드의 해시. 요청 메타데이터 제외 |
| `user:{id}:feature_version` | string | 없음 | 피처 변경마다 증가하는 캐시 세대 |
| `user:{id}:preferences` | string | 30일 | 확정한 대상·선호 핏 |
| `event:dedup:{user}:{event_id}` | string | 24시간 | 이벤트 중복 처리 방지 |
| `impression:request:{request_id}` | string | 24시간 | 응답 노출 중복 처리 방지 |
| `ai:request:{request_id}:calls` | string | 2일 | 내부 재시도를 포함한 공급자 시도 수 |
| `ai:daily:{UTC_YYYYMMDD}` | string | 2일 | 공통 일일 공급자 시도 수 |
| `cache:search_intent:{hash}` | string | AI 결과 7일, 규칙 결과 1시간 | 검색어 해석 |
| `cache:query_embedding:{hash}` | string | 7일 | 검색어 벡터 |
| `bandit:item:{id}` | hash | 없음 | 노출 수, 클릭 수, 누적 보상 reward |
| `bandit:global:impressions` | string | 없음 | 전체 노출 수 |
| `bandit:user:{id}:recent_impressions` | list | 30일 | 최근 노출 상품 |
| `events:recent` | list | 1,000개 | 최근 이벤트 |
| `events:count:{type}` | string | 없음 | 유형별 이벤트 수 |
| `metrics:latency:{endpoint}` | list | 1,000개 | 응답 시간(ms) |
| `metrics:cache:hit`, `metrics:cache:miss` | string | 없음 | 캐시 적중·실패 수 |
| `metrics:ai_calls:{A3..A5}` | string | 없음 | 지점별 AI 호출 수 |
| `metrics:requests` | string | 없음 | 전체 요청 수(요청당 AI 호출 계산용) |
| `ct:event_count`, `ct:last_retrain_count`, `ct:model_version`, `ct:alerts` | string, list | 없음 | CT 상태 |
| `catalog:image_errors` | set | 없음 | 화면에서 이미지가 깨진 상품 |
| cache:outfit\_pool:{user\_id} | string | 10분 | 직전 코디 요청의 슬롯별 후보 풀과 점수. 슬롯 교체가 다시 계산하지 않고 읽는다 |

새 운영 관측은 metrics:observation:v2 시작 시각부터 기록한다. 개발 중 이전 관측 키는 보존하고 새 분류 정의와 합치지 않는다. fallback은 요청·단계별 중복 제거하여 policy/dependency로 구분하고 과거 누적값을 추정하지 않는다. 요청당 AI 평균은 같은 관측 구간의 요청 수와 응답에 연결된 실제 공급자 시도를 사용하며 기록을 받지 못한 응답이 있으면 불완전으로 표시한다. 기존 lifetime 카운터와 혼합하지 않는다. 관리/일반/합성 트래픽 범위를 표시하며 격리 평가 namespace는 별도다. stats에 gateway/search의 실제 AI 모드·조회 실패 상태를 제공한다.

## 11. 대시보드, 평가 지표, CT, 시뮬레이터

대시보드는 "서비스가 지금 어떻게 돌고 있는가"와 "파이프라인이 데이터를 어떻게 걸렀는가"를 숫자로 보여 주는 화면이다. Streamlit으로 만들고 gateway의 관리용 API와 `evaluation/reports/`의 JSON을 읽는다. 둘 다 gateway를 통해서만 읽는다.

**11.1 탭 6개 (2026-11-17 승인 개편)**

| 순서/탭 | 기존 요소의 이동과 표시 | API |
| --- | --- | --- |
| 1 데이터 파이프라인 | 기존 파이프라인 전체: 집합별 상품/벡터, S1~S8 단위, 큐레이션, 사람 검증, flagged 페이지 | admin/catalog, catalog/flagged |
| 2 검색 | 기존 검색 지표: 조건 일치 MRR/HitRate@10, 검토 상태/미측정 사유. 지연은 지표 탭으로 안내 | admin/reports/search |
| 3 추천·페르소나 | 추천 입력/상품/모든 점수/trace + 온보딩 규칙/최종 비교·대표 수·규칙별 수 | admin/recommend-preview, onboarding-compare, catalog, personas |
| 4 코디 | 기존 코디 모든 입력/생성/고정/교체/대안/점수/trace. 세트·슬롯별 제외 목록 | budget-set, outfit/swap, events |
| 5 지표 | 기존 추천·코디 지표 및 검색 지연 + A/B 전체 정보 | admin/reports/recommendation,outfit,latency,ab |
| 6 운영 | 기존 CT 맨 위, 라이브 지표/최근 이벤트 가운데, 밴딧 상위 하단 | admin/ct,stats,events/recent,bandit/top |

기존 요소의 전량 이관 기준은 DASHBOARD_STAGE0_REPORT_20261117.md A절이다. 요약 카드→주요 결과→상세 표/trace 순서로 구성하고 응답 원문은 다운로드로 보존한다. 활성 탭만 조회하며 숨은 탭/자동 재실행은 AI·평가를 실행하지 않는다. 페르소나는 API의 동적 목록·표현 색상을 사용한다. 대시보드는 gateway API만 호출하고 이미지도 OperatorClient가 바이너리를 받아 Streamlit에 전달한다. 비밀값/내부 서비스 URL을 브라우저에 전달하지 않는다.

표현 후속(2026-11-17): 제공된 React 시안은 밝은 패널·짙은 녹색 강조·글꼴·배치만 참고한다. Streamlit8501과 활성6탭을 유지하고 공통 정보는 접을 수 있는 사이드바에 둔다. 예시 상품·수치·시연 상태 전환·브라우저 계산은 이식하지 않는다. 점수는 API 값의 표시 형식만 바꾸며 전체 응답/trace 필드는 상세에서 보존한다. 같은 출처의 폰트는 라이선스와 함께 정적 자산으로 제공하되 상품 사진은 기존 gateway 경로만 사용한다.

벡터 보유율은 원천/서비스 각각 같은 집합 분자·분모로 계산한다. 50% 미만은 표시용 주의 배지이며 ATTR_MODE나 서비스 정책을 바꾸지 않는다. 상품·이미지·벡터·이웃 행을 섞은 전환율은 계산하지 않는다. 사람 검증 자료가 없으면 unverified/null이며 오류율0으로 대체하지 않는다. 대표 상품은 서비스 상품별 최대 적합도이며 동률을 각 페르소나에 집계한다. 규칙 해당 수는 원천 전체 집합이다.

**11.2 평가 지표**

구매·클릭 정답이 없으므로 정답 없이 계산되는 지표만 쓴다. `evaluation/run_eval.py`가 계산해 JSON으로 쓴다.

| 지표 | 계산 | 목표 |
| --- | --- | --- |
| Coverage@50 | 가상 사용자 200명의 추천 상위 50개에 한 번이라도 등장한 상품 수 / 전체 상품 수 | 0.20 이상 |
| 중분류 다양성@10 | 상위 10개 안의 서로 다른 category\_l2 수의 평균 | 4 이상 |
| 페르소나 반응도 | 페르소나만 바꿨을 때 상위 20개가 겹치지 않는 비율(1 − Jaccard)의 평균 | 0.5 이상 |
| 코디 유효율 | 반환된 세트 중 예산 이하이고 슬롯이 겹치지 않으며 2벌 이상인 세트의 비율 | 0.95 이상 |
| 지연 p95 | 추천·검색 엔드포인트의 95번째 백분위 응답 시간(캐시 미적중, AI 제외) | 200ms 이하 |
| 코디 지연 p95 | 코디 생성(검색어 없음)의 95번째 백분위 응답 시간 | NFR-03과 같은 500ms 이하 |
| 검색 MRR, HitRate@10 | 팀이 직접 만든 평가셋 30\~50개(검색어와 정답 조건)로 계산 | vector·keyword·hybrid 비교 |
| 요청당 AI 호출 수 | AI 호출 합계 / 전체 요청 수 | 1 이하, `--no-ai`에서는 0 |

검색 평가셋(`search_eval_set.jsonl`)의 한 줄은 `{"query": "검정 와이드 슬랙스", "expect": {"category_l2": "슬랙스", "color_main": "black"}}` 형태다. 상위 결과가 `expect` 조건을 만족하면 정답으로 센다.

A/B는 기본 A=4가중치 모두1, B=나머지 동일/exploration=0으로 탐색 슬롯 사용/미사용을 비교한다. R2 커버리지 탐색은 유지한다. 같은200개 시나리오·카탈로그·시드 입력·밴딧 스냅샷에서 Coverage/다양성을 계산하고 각 설정의 상위20개 페르소나 반응도 비중복 쌍평균을 함께 기록한다. 설정은 CLI로 지정하며 run_ab.py를 재사용한다. 새 고유 완료 회차의 ab.json/metadata를 보존하고 기존 독립 ab-* 및 M6 구조를 지원한다. 날짜는 UTC로 정규화해 비교한다. 부분/-host는 완료 결과로 선택하지 않는다.
지연 목표: 추천/검색/개인화200ms, 검색어 없는 코디500ms, 교체100ms. AI 포함 여부/응답 캐시/중간 캐시/표본/환경을 함께 표시한다. 과거 실패를 다른 회차와 혼합해 숨기지 않는다. 초안 검색은 정식 정확도나 사진 품질 검증이 아니다.

**11.3 CT 파이프라인 (`ct_pipeline/monitor.py`)**

참고 프로젝트의 CT는 모델을 다시 학습시켰다. 이 프로젝트에는 학습 모델이 없으므로 CT는 "점검과 평가 재생성"만 맡는다.

- 60초마다 `/health`와 Redis 지표를 읽는다.
- 경보 조건: 지연 p95가 300ms 초과, 캐시 적중률 20% 미만, AI 실패율 30% 초과, `catalog:image_errors`가 50건 초과. 경보는 `ct:alerts`에 쌓고 대시보드가 보여 준다.
- 이벤트가 10,000건 늘 때마다 `ct:model_version`을 올리고, `CT_RUN_EVAL=1`이면 `run_eval.py`를 다시 실행한다.

CT 버전은 catalog_version과 별개 논리 버전이다. 마지막 완료 평가만 완료 시각으로 표시하고 null은0으로 바꾸지 않는다. 경보 목록 수는 보존된 최근 경보 수이며 전체 장애 수가 아니다. 운영 CT_RUN_EVAL=0은 개편으로 변경하지 않는다.

**11.4 시뮬레이터 (`simulator/main.py`)**

- 가상 사용자 1,000명을 6개 페르소나에 고르게 배정하고 온보딩 → 추천 → 클릭 → 코디 요청을 반복한다.
- 클릭 확률은 상품의 그 페르소나 적합도에 비례한다(상위 노출일수록 가중).
- 용도는 부하 생성과 대시보드 시연이다. 시뮬레이터가 만든 클릭은 평가 지표의 정답으로 쓰지 않는다. 규칙으로 만든 클릭으로 규칙을 평가하면 의미가 없기 때문이다.
- `SIM_RPS`(기본 5)와 `SIM_DURATION_SEC`으로 속도와 길이를 정한다.

화면 흐름(12장)에 맞춰 아래를 함께 반영한다.

- 시뮬레이터: 가상 사용자 흐름에 "추천에서 옷 하나를 골라 고정 코디 요청 → 슬롯 교체 1\~2회"를 넣는다.
- 코디 유효율(11.2): 옷을 고정한 요청과 고정하지 않은 요청을 따로 집계한다. 고정 요청에서는 "고정 상품이 모든 세트에 들어 있다"가 유효 조건에 추가된다.
- 대시보드 코디 플레이그라운드: 고정 상품 ID 입력칸과 슬롯 교체 시험 버튼을 둔다.
- 라이브 운영 탭: 이벤트 수에 `outfit_pick`을, 지연 표에 `/api/outfit/swap`을 포함한다.

## 12. 프론트엔드

화면은 "마음에 드는 옷을 찾고, 그 옷으로 예산 안의 코디를 완성한다"는 한 가지 흐름으로 만든다. 코디 보드가 목적지이고, 결과와 함께 "어떤 단계를 거쳐 찾았는가"를 펼쳐 보여 준다. React + Vite + TypeScript로 만들고 gateway만 호출한다.

**12.1 구성**

2026-11-27 사용자 설정 배치 후보 — 독립된 1단계와 1/2/3 단계 표시를 유지한다. 쇼핑 대상 → 핏 → 색 → 가격 성향은 한 열의 네 행이며 데스크톱은 항목명 왼쪽/선택 버튼 오른쪽, 모바일은 위/아래로 배치한다. ‘추천 유형과 비율’ 아래 주로/함께 반영할 유형과 반영 비율은 각각 한 행의 버튼이다. 100:0·70:30·50:50은 명시적으로 누를 때 기존 비율 저장 동작을 사용하며, 직접 조절·분석에서 나온 다른 비율을 자동 변환하지 않는다. 함께 반영할 유형 없음은 100:0만 적용할 수 있다. API의 확정 비율을 현재 값으로 표시하고, 50:50의 주/함께 표시 순서는 해당 확정 비율과 일치할 때만 브라우저 보조 기록으로 복원한다. 직접 조절·자유 문장·고급 가중치는 접힌 영역에 보존한다. 운영 반영은 이 미리보기 확인 후 별도로 진행한다.

2026-11-27 사용자 정정 — 사이트 진입은 원래 소개 첫 화면으로 복원하며 ‘시작하기’ 이후 ① 사용자 설정 → ② 상품 찾기 → ③ 완료로 진행한다. 설정은 독립된 화면이며 옆 설정 슬롯/모달을 사용하지 않는다. 번호는 읽기 전용이고 완료된 단계도 숫자를 유지한다. 상품 단독 선택 또는 실제 반환 코디를 사용자가 선택 완료하면 3단계에 해당 상품·가격·코디 합계를 표시한다. 완료는 구매/주문 또는 서버의 장바구니 저장을 뜻하지 않으며 브라우저의 선택 기록이다. 기존 저장 대기·실패 재시도·검색 복원과 API 계산은 유지한다. 새 방문은 소개 화면, 같은 탭 새로고침은 진행 상태와 검색/선택 기록을 복원한다. 아래의 2단계 진입 규정보다 이 정정을 우선한다.

2026-11-27 후속 사용자 지시 — 고객 진입은 독립된 ① 사용자 설정 → ② 옷 찾기 순서로 한다. 1단계에는 검색·상품·코디 패널을 노출하지 않으며 기존 설정 창/서랍으로 진입하지 않는다. 두 단계 번호는 같은 위치의 읽기 전용 진행 표시이고, 현재 번호만 남색 원/흰 숫자로 강조한다. 기본값도 ‘옷 찾기 →’로 이동하며, 편집한 설정은 기존 자동 저장의 성공을 기다린다. 이동 버튼은 중복 저장을 요청하지 않고 실패 시 1단계에서 입력·재시도를 유지한다. 새 주소/첫 방문은 1단계, 같은 탭의 새로고침은 완료된 단계와 검색 입력·사진·정렬·비교 선택을 브라우저 저장소에서 복원한다. 결과는 저장된 서버 취향을 읽은 뒤 기존 API로 다시 조회한다. 서버가 저장하는 대상·핏·유형 비율을 권위 값으로 삼고, 색·가격 문항 선택은 그 확인값과 일치할 때만 같은 브라우저의 보조 기록을 복원한다. 아래의 이전 첫 화면·설정 창 설명보다 이 후속 지시를 우선한다.

2026-11-27 사용자 승인 디자인 이식: `Review Attached Content.zip`은 시각 기준으로만 사용한다. 운영 진입점은 `src/customer/Customer.tsx`이며 예시 상품·브라우저 점수/코디 계산·Figma 설정은 사용하지 않는다. 첫 화면의 ‘바로 옷 찾기’와 선택적인 사용자 설정을 제공한다. 설정은 쇼핑 대상(전체/여성/남성) → 핏 → 색 → 가격 순서이며, 대상·핏·유형 비율은 기존 저장 계약으로 복원한다. 색/가격 문항은 비율 계산용이고 상품 가격 상한·코디 합계 예산과 구분한다. 데스크톱은 검색과 코디를 나란히, 모바일은 결과 상태를 유지하며 전환한다. 이후 12장의 이전 화면 배치·즉시 코디 갱신 설명보다 이 항목을 우선한다.

사진과 검색어는 같은 영역에서 편집하고 명시적인 검색 제출 때 결과 요청을 확정한다. 유사도/관련도와 설정 반영 정렬은 기존 API의 두 결과 목록을 사용한다. 취향 저장 성공 후 검색은 갱신하되 이미 고르거나 교체한 코디는 유지한다. 코디는 별도의 확정 입력 snapshot과 기존 reducer를 사용하며 예산·계절·취향을 바꾼 뒤 ‘새 설정으로 코디 받기’로만 다시 조합한다. 슬롯 교체는 해당 확정 코디의 예산과 입력을 사용하고, 이전 요청의 늦은 응답·카탈로그 버전 불일치는 기존 보호 계약을 따른다. 새로고침 복원은 취향에 적용되며 코디는 현재 탭에서만 유지됨을 안내한다.

2026-11-18 고객 화면 디자인 적용: 「Pickwear 화면 디자인.zip」의 색·서체·간격·카드 및 오른쪽 서랍을 참고한다. 시안 선택 메뉴와 예시 데이터/점수 계산은 제외한다. 실제 화면은 기존 두 개이며 400ms 자동 저장·요청 순서·API 계약을 유지한다. 추가 설정은 접힌 영역에 보존하고 서랍은 최대 440px, 좁은 화면에서는 뷰포트 너비로 제한한다.

실제 화면은 두 개(찾기, 코디 보드)이고, 입력 바와 취향 서랍은 두 화면 위에 공통으로 얹는다.

| 요소 | 종류 | 내용 |
| --- | --- | --- |
| 입력 바 | 공통(상단 고정) | 문장 입력창, 사진 올리기, 예산 버튼(15만·20만·30만·50만), 취향 요약 칩 |
| 찾기 | 화면 | 왼쪽: 상품 카드 격자. 오른쪽: "어떻게 찾았나" 패널. 검색어가 없으면 개인화 추천을 보여 준다 |
| 코디 보드 | 화면 | 슬롯 2\~3칸, 예산 막대, 세트 점수 분해, 세트 안 탭 |
| 취향 서랍 | 공통(오른쪽에서 열림) | 취향 문항 4개, 페르소나 슬라이더 6개, 고급 가중치 |

**12.2 흐름**

1. 처음 들어오면 입력 바와 개인화 추천(기본 취향)이 보인다. 저장된 `user_id`가 없으면 자동으로 만든다. 취향 요약 칩에 "취향 미설정 · 설정하기"가 뜨고, 설정은 건너뛸 수 있다.
2. 문장을 입력하거나 사진을 올리면 찾기 화면에 단품 결과와 처리 과정이 나온다(`/api/personalized-search`).
3. 상품 카드의 "이 옷으로 코디"를 누르면 `outfit_pick` 이벤트를 보내고 코디 보드로 이동한다(`/api/budget-set`에 `anchor_item_id`).
4. 코디 보드에서 고른 옷은 고정되고 나머지 슬롯이 채워진다. 슬롯의 "다른 옷으로"를 누르면 대안 6개가 펼쳐지고(`/api/outfit/swap`), 하나를 고르면 합계와 점수가 바뀐다.
5. 입력 바에서 예산만 정하고 "코디 추천받기"를 누르면 옷을 고르지 않고 바로 코디 보드로 간다(`anchor_item_id` 없음, 7.2\~7.5).
6. 어느 화면에서든 취향 요약 칩을 누르면 서랍이 열리고, 값을 바꾸면 보고 있던 결과가 다시 계산된다.

**12.3 "어떻게 찾았나" 패널**

응답의 `parsed_query`와 `trace`를 그대로 그린다. 피드백의 "찾은 것을 다시 펼쳐 사용자에게 보여 준다"는 검색 공간에서 찾은 ID를 사진과 상품 정보로 되돌려 보여 주는 것(5장의 Q7)을 가리킨다. 이 패널은 그 과정이 실제로 일어났음을 보이려고 우리가 더한 것이다. 찾기와 코디 보드 양쪽에 있다.

- 읽은 조건: 칩으로 표시한다. 규칙이 읽은 조건에는 "규칙" 꼬리표, AI가 읽은 조건에는 "AI" 꼬리표를 붙인다.
- 단계 표: trace의 각 줄을 `단계 · 이름 · 들어온 건수 → 나간 건수 · 걸린 시간 · 출처`로 보여 준다. 출처는 5.7의 값(rule · llm · cache · index · store · fallback · skipped)이고, 화면에는 규칙 · AI · 캐시 · 벡터 색인 · 저장소 · 대체 · 건너뜀으로 바꿔 표시한다.
- 요약 한 줄: "10,410개 중 조건 필터로 412개, 벡터 검색으로 150개, 개인화 재정렬 후 12개. AI 호출 1회(검색어 벡터)."
- `degraded`가 있으면 패널 위에 "일부 기능이 대체 동작 중" 띠를 띄운다.

**12.4 상품 카드**

- 이미지(`/api/images/{id}?size=thumb`), 브랜드, 상품명, 가격과 가격 확인 시점("가격 확인 2026-10").
- 점수 분해 막대(후보·페르소나·탐색)와 이유 코드를 한글로 바꾼 꼬리표("관심 종류와 일치", "최근 본 옷과 비슷" 등). AI가 쓴 문장은 기본으로 보여 주지 않는다.
- "이유 문장 보기"를 누른 카드에만 `/api/explain-results`(A5)를 호출해 한 줄을 보여 준다. 실패하면 고정 문구를 쓴다.
- 버튼 두 개: "이 옷으로 코디"(코디 보드로 이동), "상품 보기"(click 이벤트를 보내고 무신사 페이지를 새 탭으로).
- 이미지 로딩에 실패하면 회색 자리표시를 그리고 image\_error 이벤트를 한 번 보낸다.

**12.5 코디 보드**

| 요소 | 내용 |
| --- | --- |
| 슬롯 칸 | 상의 · 바지 · 아우터. 칸마다 상품 이미지, 이름, 가격. 고정한 옷에는 "고정" 표시, 나머지에는 "다른 옷으로" 버튼 |
| 대안 줄 | "다른 옷으로"를 누른 슬롯 아래에 대안 6개. 각 대안에 합계 변화("−10,190원")와 세트 점수. "더 보기"는 이미 본 상품을 제외하고 다시 호출 |
| 예산 막대 | 합계 / 예산. 85%까지는 기본색, 그 위는 주의색. 남은 금액 표시. 옷을 바꾸면 즉시 갱신 |
| 점수 분해 | 세트 점수와 네 막대(상품 · 어울림 · 검색어 일치 · 예산). 각 막대에 계산 근거 한 줄 |
| 세트 안 탭 | 1안 · 2안 · 3안. 고정한 옷은 모든 안에 같이 들어간다 |
| 조건 줄 | 계절, 아우터 포함, 세트 수. 바꾸면 다시 조합 |
| 예산 부족 안내 | `budget_shortfall`이 오면 "이 옷으로 코디하려면 최소 N원이 필요합니다"와 예산 올리기 버튼 |

슬롯 교체가 보여 주는 것: 옷 하나를 바꾸면 남은 예산, 어울림, 세트 점수가 규칙으로 다시 계산된다. 시연에서 "처리 결과를 큐레이팅한다"를 보여 주는 장면이다.

**12.6 취향 서랍**

- 맨 위 한 줄 요약: "실용형 40 · 가성비형 30 · 기본템 20 · 그 외 10".
- 취향 문항 4개(8.1): 칩으로 고른다. 고를 때마다 `/api/onboarding`으로 점수를 다시 받아 슬라이더에 반영한다. 자유 입력칸은 접혀 있다.
- 페르소나 슬라이더 6개: 이름과 뜻 한 줄은 `/api/personas`에서 받는다. 하나를 올리면 나머지가 비례해서 줄어 합 100을 유지한다.
- 손을 떼고 400ms 뒤 `/api/onboarding/select`로 저장하고, 보고 있던 결과를 다시 부른다. 코디 보드에서는 고정한 옷을 유지한 채 다시 조합한다.
- 순위가 올라간 카드에 "↑ 3" 표시를 2초간 보여 준다. 화면이 이전 결과와 새 결과의 순서를 비교해서 계산한다.
- 고급(접힘): 추천 가중치 4종.
- 점수가 규칙으로 계산됐는지 AI가 섞였는지(`source`)를 서랍 아래에 표시한다.

**12.7 상태와 호출**

- 상태는 `useReducer` 하나로 관리한다: user, persona, controls, results, board(세트들, 고정 상품, 슬롯별 이미 본 상품), trace.
- 조절 항목이 바뀌면 400ms 뒤에 다시 호출한다(연속 입력 묶기).
- API 함수는 `src/api.ts`에 모으고 응답 타입은 `src/types.ts`에 `common/schema.py`와 같은 이름으로 둔다.
- 페르소나의 키·이름·설명은 앱 시작 시 `/api/personas`에서 받는다. 화면 코드에 페르소나 이름이나 개수를 적어 두지 않는다.
- 우선순위: 찾기와 과정 패널, "이 옷으로 코디", 코디 보드의 예산 막대와 점수 분해가 먼저다. 슬롯 교체와 서랍의 즉시 반영이 그다음이고, 순위 변화 표시는 마지막이다.

## 13. 구현 순서: 마일스톤별 Claude Code 프롬프트와 수용 기준

마일스톤 하나를 한 번의 Claude Code 작업으로 맡기고, 수용 기준을 통과하면 다음으로 넘어간다. 이 문서를 `SPEC.md`로, 13.1을 `CLAUDE.md`로 저장소 최상위에 둔다.

**13.1 CLAUDE.md**

```markdown
# Pickwear — 작업 규칙

## 배경 (모든 판단의 기준)

- 원래 기획은 사용자의 문장을 AI API에 보내 해석과 코디 추천을 통째로 받아 보여 주는 서비스였다. "API를 호출해서 받은 것을 보여 주기만 하면 소프트웨어로서 설계한 부분이 없다"는 평가를 받았다.
- AI를 쓰지 말라는 뜻이 아니다. AI API 호출만으로 서비스를 만들지 말라는 뜻이다.
- 그래서 서비스의 뼈대는 우리가 설계한 소프트웨어다: 사진을 객체 저장소에 두는 수집·저장·큐레이션 파이프라인, 벡터 색인(검색 공간), 규칙 기반 검색어 해석과 조건 필터, 찾은 상품 번호를 사진·상품 정보로 되돌려 보여 주는 결합 단계, 규칙 랭킹, 예산 코디 조합.
- AI는 SPEC 2장의 다섯 지점에서 부품으로 쓴다. 이 다섯 지점은 제대로 구현한다. SPEC에 없는 AI 호출을 새로 추가하지 않는다.
- 어떤 단계 전체를 AI API 한 번 호출로 대체하면 간단해 보여도 그렇게 하지 않는다. SPEC의 방식대로 구현하거나 멈추고 묻는다.
- 우리가 정한 설계 두 가지: 각 단계의 처리 기록(trace)을 남겨 화면에서 확인할 수 있게 한다. AI_DISABLED=1에서도 검색·추천·코디가 동작한다.

## 규칙

1. SPEC.md가 기준이다. SPEC과 다르게 구현해야 하면 먼저 이유를 말하고 멈춘다.
2. 상품 id는 문자열 그대로 쓴다. 숫자로 바꾸거나 새 번호를 매기지 않는다.
3. 가중치·임계값 같은 상수는 모듈 맨 위에 이름을 붙여 둔다. 식 안에 숫자를 직접 쓰지 않는다.
4. 파일 하나는 500줄 이하. 넘으면 나눈다.
5. 기능을 추가하면 tests/에 테스트를 함께 추가한다.
6. 외부 호출(AI, 다른 서비스, Redis, 객체 저장소)이 실패하면 SPEC 9.4의 대체 동작으로 응답한다. 예외를 그대로 내보내지 않는다.
7. AI SDK는 common/ai_gateway.py 안에서만 import 한다. 다른 파일에서 AI를 직접 부르지 않는다.
8. 모든 API 응답에 trace, request_id, catalog_version을 넣는다.
9. 원천 DB(data/raw/)는 읽기 전용으로 연다. 쓰지 않는다.
10. 무신사로 나가는 요청은 S2(이미지 저장)뿐이고 초당 2건 이하다. 상품 페이지를 긁지 않는다.
11. 데이터 파이프라인은 임베딩 API를 부르지 않는다. 벡터는 내보낸 파일에서 읽는다.
12. 모델 학습 코드, 가상 클릭으로 정답을 만드는 코드를 쓰지 않는다.
13. 비밀값은 .env에서만 읽는다. 코드와 로그에 남기지 않는다.
14. 화면은 점수를 계산하지 않는다. 상품, 점수, 처리 과정은 전부 API 응답에서 받는다.
15. 페르소나의 이름과 개수를 코드에 적지 않는다. persona/persona_registry.json과 /api/personas에서 읽는다.
16. 한 마일스톤이 끝나면 SPEC 13.2의 수용 기준을 실제로 실행해 결과를 보여 준다. 통과하지 못한 항목은 통과했다고 말하지 않는다.
17. 서비스 이름은 화면에서는 src/config.ts의 APP_NAME, 백엔드에서는 환경변수 APP_NAME 한 곳에서만 읽는다. 다른 곳에 "Pickwear"를 직접 적지 않는다.
```

**13.2 마일스톤**

| 단계 | 만드는 것 | 수용 기준 |
| --- | --- | --- |
| M0 | DB 조사 스크립트(`tools/inspect_db.py`) | 행 수 10,410, 카테고리별 건수, 색상 19종이 3장의 숫자와 일치 |
| M1a | 수집·저장: 원천 추출, 이미지 저장(MinIO), assets.parquet | 이미지 저장 성공률과 실패 목록이 manifest에 기록됨. 재실행 시 이미 받은 것은 건너뜀 |
| M1b | 정규화·큐레이션·색인·발행: items.parquet, 벡터 색인, 키워드 색인, manifest.json | category\_l2 건수가 4장 표와 일치. 묶음 266건 표시. 단계별 건수 깔때기 출력 |
| M2 | search-engine: 규칙 파서, 벡터·키워드 검색, 조건 필터, 교차 유사도, trace | "검정 와이드 슬랙스"가 AI 없이 색상(black)·종류(슬랙스)로 해석되고, DB의 핏 값(슬림·레귤러·오버)에 없는 "와이드"는 키워드 검색어로 남음. AI 키 없이도 키워드 결과 반환 |
| M3 | rec-models: 후보, 규칙 랭킹, 리랭크, 탐색 | 페르소나를 바꾸면 상위 20개가 달라짐. 클릭 없는 사용자도 결과 반환. p95 200ms 이하 |
| M4 | api-gateway, ai\_gateway, 온보딩, 이벤트, 이미지 제공 | 10.1의 API가 응답(코디 두 개는 M5에서). 클릭 후 추천 결과가 바뀜. `grep`으로 AI SDK import가 ai\_gateway.py에만 있음을 확인 |
| M5 | 코디 조합(`outfit.py`) | 20만 원 요청에 세트 3개, 전부 예산 이하. 묶음 상품 없음. 옷을 고정하면 모든 세트에 그 옷이 들어감. 슬롯 교체 대안이 전부 예산 이하. 단위 테스트 20개 이상 |
| M6 | 평가 스크립트와 리포트 | 11.2의 지표가 JSON으로 생성됨 |
| M7 | 관리 API, 대시보드, CT, 시뮬레이터 | 탭 6개에 기존 전체 기능·정보가 유지됨. 시뮬레이터를 돌리면 라이브 운영 탭의 숫자가 움직임 |
| M8 | 프론트엔드 | 찾기 → 옷 고르기 → 코디 보드 → 슬롯 교체 흐름 완주. 취향 서랍의 슬라이더를 움직이면 결과가 바뀜. "어떻게 찾았나" 패널에 단계와 건수 표시 |
| M9 | 통합: docker-compose, `tools/smoke_test.sh` | `smoke_test.sh --no-ai`가 통과하고 누적 지표 초기화 없이 검수 구간 공급자 호출 차분 0 또는 격리 실행 0 |

시간이 모자라면 M1a → M1b → M2 → M5 → 프론트의 trace 표시 → `--no-ai` 시연 순으로 먼저 끝낸다. 피드백에 직접 답하는 부분이기 때문이다. M6·M7은 그다음이다.

**13.3 프롬프트**

각 프롬프트는 새 작업을 시작할 때 그대로 붙여 넣는다.

```text
[M0] SPEC.md 3장을 읽고 tools/inspect_db.py를 만들어 줘. data/raw/catalog_candidate.sqlite를
읽기 전용으로 열어 테이블·컬럼·행 수, category·gender·color_main·fit 분포, 가격 중앙값,
묶음 상품 수를 출력해. 신상품 수는 산출하지 않는다.
SPEC 3장의 숫자와 다른 것이 있으면 목록으로 알려 주고 멈춰.
```

```text
[M1a] SPEC.md 3.2와 4장의 S1~S3을 data_pipeline/에 구현해 줘. common/object_store.py로 MinIO에 연결하고
버킷 pickwear에 원본은 images/original/{item_id}.jpg, 썸네일은 images/thumb/{item_id}.webp 로 저장해.
요청은 초당 2건 이하, 실패는 3회까지 재시도 후 상태에 기록, 이미 있는 객체는 건너뛰어.
--limit N 과 --from-dir <폴더> 옵션을 지원해(4.2).
결과를 data/processed/assets.parquet과 manifest.json의 해당 항목에 써. 먼저 --limit 50 으로 돌려 결과를 보여 줘.
```

```text
[M1b] SPEC.md 4장의 S4~S8을 구현해 줘. common/category_l2.py에 4.3의 규칙을, data_pipeline/curation.py에
4.4의 큐레이션 검사를 순수 함수로 두고 각각 테스트를 써. 8.2~8.3의 item_persona_scores.parquet도 S4에서 만들어.
임베딩 API는 부르지 마. 벡터는 data/raw/embeddings/item_ids.json 과 item_embeddings.npy 에서 읽어.
먼저 그 파일의 행 수와 벡터 차원을 출력해 보여 주고, 파일이 없으면 멈추지 말고
전 상품을 has_embedding=false로 두고 키워드 색인만 만들어.
끝나면 단계별 건수 깔때기와 category_l2 건수를 출력하고 SPEC 4.3 표와 비교해 줘.
```

```text
[M2] SPEC.md 5장대로 search_engine/을 구현해 줘. query_parser.py는 AI 없이 사전과 규칙만으로
ParsedQuery를 만든다. 벡터 검색, 키워드 검색, 조건 필터, 혼합, /cross-similarity를 만들고
모든 단계가 trace에 건수·시간·출처를 남기게 해. AI_DISABLED=1 일 때 키워드 경로로
결과가 나오는 테스트를 포함해.
```

```text
[M3] SPEC.md 6장과 8.2~8.3대로 rec_models/를 구현해 줘. 학습 모델은 없다. 후보 신호 표,
규칙 랭킹 식, 리랭크, 탐색 점수식을 상수와 함께 그대로 옮겨. item_persona_scores.parquet을
만드는 스크립트도 포함해. 페르소나 6종 각각에 대해 상위 20개를 출력해 서로 다른지 보여 줘.
```

```text
[M4] SPEC.md 2장, 8.4, 9장, 10장대로 common/ai_gateway.py와 api_gateway/를 구현해 줘.
ai_gateway는 embed_text, embed_image, complete_json, complete_list 네 함수만 내보내고
호출마다 metrics:ai_calls를 올린다. 10.1의 API(코디 두 개는 M5에서 만든다), 이벤트 처리(10.3), 캐시(10.4), 이미지 제공,
9.4의 대체 동작을 전부 넣어. 끝나면 AI SDK import 위치를 grep으로 확인해 보여 줘.
```

```text
[M5] SPEC.md 7장대로 api_gateway/outfit.py를 구현해 줘. build_outfit_sets()는 HTTP와 Redis를
모르는 순수 함수로 만들고, 예산 예약, 계절 겹침, 묶음 제외, 세트 간 다양화, 세트 점수 네 요소,
보색 규칙에 대한 단위 테스트를 20개 이상 써. 7.8의 고정 모드(anchor_item_id, 예산 부족 응답)와 7.9의 슬롯 교체도 같은 파일에 구현하고 테스트해.
/api/budget-set과 /api/outfit/swap에 연결하고 15만·20만·30만·50만 원
요청 결과를 표로 보여 줘.
```

```text
[M6] SPEC.md 11.2대로 evaluation/run_eval.py를 만들어 줘. 지표마다 함수 하나, 결과는
reports/ 아래 JSON. 검색 평가셋 예시 10줄을 search_eval_set.jsonl에 만들어 두고
나머지는 내가 채울 수 있게 형식을 설명해 줘.
```

```text
[M7] SPEC.md 10.2, 11장대로 관리 API, dashboard/streamlit_app.py(탭 6개), ct_pipeline/monitor.py,
simulator/main.py를 구현해 줘. 대시보드는 gateway API만 호출한다(/api/personas와 10.2 전부). Redis나 파일을 직접 읽지 않는다.
페르소나 목록은 /api/personas에서 받아 그리고 코드에 이름이나 개수를 적지 않는다.
```

```text
[M8] SPEC.md 8.1, 12장대로 frontend/를 구현해 줘. 화면 2개(찾기, 코디 보드)와 입력 바, 취향 서랍, 8.1의 조절 항목 19가지,
상품 카드의 "이 옷으로 코디", 코디 보드의 슬롯 교체와 예산 막대,
"어떻게 찾았나" 패널(parsed_query 칩과 trace 단계 표), 상품 카드와 코디 보드의 점수 분해 막대.
이미지는 /api/images/{id} 에서만 가져오고 실패하면 자리표시와 image_error 이벤트.
```

```text
[M9] docker-compose.yml(컨테이너 9개와 data-pipeline 작업), .env.example, tools/smoke_test.sh를
만들어 줘. smoke_test.sh는 온보딩 → 추천 → 클릭 → 추천 변화 확인 → 검색 → 코디 → 옷 고정 코디 → 슬롯 교체 순으로 호출하고
--no-ai 옵션이면 AI_DISABLED=1로 띄우고 기존 누적 지표를 초기화하지 않는다. 검수 구간의 metrics:ai_calls 전후 차분이 0인지 또는 격리 실행의 공급자 호출이 0인지 요청 원장과 함께 검사한다.
```

## 14. 시연 순서, 남은 확인, 리스크, 참고 프로젝트와 다른 점

**14.1 시연 순서 (약 7분)**

시연은 "AI 없이도 돈다"를 먼저 보여 주고 AI를 켜는 순서로 한다.

| 순서 | 보여 주는 것 | 답하는 피드백 |
| --- | --- | --- |
| 1 | AI 경계 그림(0장)과 요구사항 표(1장) | 어디서부터 어디까지 직접 하는가 |
| 2 | 대시보드의 데이터 파이프라인 탭: 10,410건이 단계별로 걸러지는 깔때기, 큐레이션 사유, MinIO 콘솔의 이미지 | 사진을 비정형 저장소에 넣고 큐레이팅 |
| 3 | `smoke_test.sh --no-ai` 실행: AI 호출 0으로 검색·추천·코디가 전부 응답 | AI에 던지고 받는 것만 있지 않다 |
| 4 | AI를 켜고 문장으로 검색한 뒤 "어떻게 찾았나" 패널로 단계별 건수와 AI 호출 1회 확인 | 찾은 것을 다시 펼쳐 보여 준다(결과 카드). 직접 만든 범위를 보인다(과정 패널) |
| 5 | 상품 몇 개 클릭 → 추천이 바뀌는 것, 취향 서랍의 슬라이더를 움직여 결과가 바로 달라지는 것 | 소프트웨어 파이프라인 |
| 6 | 옷 하나를 골라 코디 보드로 이동(예산 20만 원). 슬롯을 교체하면 합계와 점수 분해가 다시 계산되는 것. 예산을 15만 원으로 낮춰 2벌 세트로 바뀌는 것 | 처리 결과 큐레이팅 |
| 7 | 대시보드 라이브 운영 탭: 지연, 캐시 적중률, 요청당 AI 호출 수. 시뮬레이터를 켜 숫자가 움직이는 것 | 서비스형 백엔드 |

**14.2 남은 확인**

| 항목 | 누가 | 결과에 따라 바뀌는 것 |
| --- | --- | --- |
| 속성 100건 사람 검증 | 팀 | 컬럼별 `ATTR_MODE_*` 값(오류율 5% 이하 filter, 5\~15% soft, 15% 초과 off) |
| Supabase 스키마 조회(`supabase_inspection.sql`) | DB 작업 담당 | 벡터 테이블·컬럼 이름, 정규화 여부. 내보내기 스크립트 설정 |
| 벡터 입력·발행 현황 | M1b 최종 검증 완료 | 원천 10,282건/미보유128건. 서비스 10,246건 중 벡터10,229건/미보유17건. 과거 모델 버전·현재 질의와의 의미적 호환성은 별도 검증 대상 |
| 이미지 수집 방식 | 팀 | 이미 받아 둔 이미지가 있으면 그것을 MinIO에 올리고, 없으면 S2가 내려받는다(약 1시간 반) |
| LLM 키와 한도 | 팀 | A3\~A5 사용 여부. 없어도 `--no-ai` 경로로 시연 가능 |

**14.3 리스크**

| 리스크 | 영향 | 대응 |
| --- | --- | --- |
| 임베딩이 끝나지 않음 | 벡터 검색 대상이 적어 검색 품질 저하 | 키워드 검색과 조건 필터가 전체를 덮는다. `has_embedding`으로 구분해 추천·코디는 정상 |
| 속성 오류율이 높음 | 필터가 맞는 상품을 버리거나 틀린 상품을 통과시킴 | `ATTR_MODE`를 soft나 off로 내린다. 큐레이션에서 색상·종류 불일치 표시 |
| 이미지 주소 만료(표본 15개 중 3개 404) | 카드에 이미지가 안 뜸 | 수집 시점에 객체 저장소에 복사. 최종 수집 실패(not_found·invalid)는 4.4에 따라 서비스에서 제외하고 실패 목록은 manifest에 보존한다 |
| 페르소나 규칙이 자의적이라는 지적 | 추천 근거 약함 | 규칙임을 명시하고(8.3), 페르소나 반응도 지표와 대시보드 비교로 조정 과정을 보여 준다 |
| 어울림 점수가 이미지 유사도일 뿐 | 비슷한 옷끼리 묶일 수 있음 | 슬롯이 다르므로 같은 종류는 묶이지 않는다. 보색 규칙을 섞는 `OUTFIT_COLOR_HARMONY_LAMBDA` 제공 |
| 가격이 스냅샷 | 실제 가격과 다름 | 가격 확인일 표시, 상품 페이지 링크 제공 |
| 일정 부족 | 전체 미완성 | 13.2의 우선순위(M1a → M1b → M2 → M5 → trace 표시 → `--no-ai`) |
| 판매량·리뷰가 없어 인기도를 쓸 수 없음 | 취향에는 맞지만 실제로 잘 팔리는 상품인지는 판단하지 못함 | 한계로 명시한다. 서비스 안에서 쌓이는 상품별 노출·클릭 통계(밴딧)가 그 역할을 이어받는다 |

**14.4 참고 프로젝트(FitFind)와 다른 점**

| 항목 | 참고 프로젝트 | 이 프로젝트 | 이유 |
| --- | --- | --- | --- |
| 데이터 | 구매 이력이 있는 공개 데이터셋 | 무신사 상품 10,410건, 행동 기록 없음 | 직접 수집한 DB |
| 랭킹 | 구매 이력으로 학습한 모델 | 규칙 랭킹(후보 점수와 페르소나 적합도) | 학습할 정답이 없다 |
| 인기도 | 판매량·인기 점수 사용 | 사용하지 않음. 가중치 7종에서 4종으로 | 판매량·좋아요·리뷰가 없다 |
| 콜드 스타트 | 인기 상품 | 페르소나 적합도 순 | 위와 같다 |
| 페르소나 | 구매 통계에서 뽑은 관심사 | 상품 속성으로 정의할 수 있는 6종으로 재설계(8.2) | 구매 통계가 없다 |
| 코디 템플릿 | 신발·가방 등 포함 여러 슬롯 | 상의·바지·아우터, 템플릿 2개 | 카테고리가 3개뿐 |
| 예산 처리 | 순서대로 고르는 그리디 | 남은 슬롯 최저가를 남겨 두는 예산 예약 | 아우터가 비싸 뒤 슬롯이 비는 문제 |
| 평가 | 구매 정답 기반 Recall, NDCG | 정답 없이 계산되는 지표(11.2) | 정답이 없다 |
| CT | 주기적 재학습 | 점검과 평가 재생성 | 학습 모델이 없다 |
| 이미지 | 외부 주소 직접 사용 | 객체 저장소에 복사해 직접 제공 | 주소 만료, 교수 피드백 |
| AI 사용 | 여러 서비스에서 직접 호출 | `ai_gateway` 한 곳, 5개 지점, 호출 수 계측 | 교수 피드백 |
| 처리 과정 표시 | 없음 | 모든 응답의 trace와 화면 패널 | 교수 피드백 |
| 데이터 파이프라인 | 준비된 데이터 적재 | 수집·정규화·큐레이션·색인·발행 8단계와 manifest | 교수 피드백 |

그대로 가져온 것: 서비스 분리 구조(gateway·검색·추천·Redis·대시보드·CT·시뮬레이터), 후보 → 랭킹 → 리랭크·탐색 3단 구조, UCB 탐색, 세트 점수의 네 요소와 가중치(0.45·0.25·0.20·0.10), 이벤트가 피처와 캐시를 바꾸는 방식.

**14.5 확정 상태 (2026-11-15)**

이 문서의 설계는 확정이다. 14.2의 남은 확인 항목은 모두 설정값이나 데이터 파일에 관한 것이고, 결과가 어떻게 나와도 코드 구조는 바뀌지 않는다.

| 확정한 것 | 값 | 장 |
| --- | --- | --- |
| AI 호출 지점 | 5곳(A1\~A5), `common/ai_gateway.py` 한 파일 경유 | 2 |
| 저장소 | 객체 저장소, 표 파일, 벡터 색인 3종 | 3 |
| 수집·큐레이션 | 8단계와 manifest | 4 |
| 검색 | 9단계, 규칙 파서 우선, trace | 5 |
| 추천 | 5단계, 규칙 랭킹, 가중치 4종, 인기도 미사용 | 6 |
| 코디 | 템플릿 2개, 예산 예약, 세트 점수 네 요소 | 7 |
| 페르소나 | 6종(트렌드형, 실용형, 가성비형, 기본템 선호형, 품질 중시형, 컬러 포인트형) | 8 |
| 구성 | 컨테이너 9개, 장애 시 대체 동작 | 9 |

| 마일스톤 | 지금 시작 가능한가 | 필요한 것이 없을 때의 동작 |
| --- | --- | --- |
| M0 | 가능 | 해당 없음 |
| M1a | 가능 | 받아 둔 이미지가 없으면 S2가 내려받는다. `--limit 50`으로 먼저 확인 |
| M1b | 가능 | 벡터 내보내기 파일이 없거나 일부만 있으면 없는 상품은 `has_embedding=false`로 발행 |
| M2 | 가능 | 벡터가 없는 상품은 키워드 검색과 조건 필터로만 찾는다 |
| M3 | 가능 | 벡터가 없으면 벡터 기반 후보 신호만 건너뛴다 |
| M4 | 가능 | AI 키가 없으면 `AI_DISABLED=1`로 규칙 경로만 쓴다 |
| M5 | 가능 | 교차 유사도가 없으면 7.5의 대체 계산을 쓴다 |
| M6\~M9 | 가능 | 해당 없음 |

- 속성 100건 검증 결과는 `.env`의 `ATTR_MODE_*` 값만 바꾼다. 검증 전에는 9.2의 기본값으로 진행한다.
- 남은 임베딩이 끝나면 내보내기 파일을 바꾸고 M1b의 색인 단계만 다시 실행한다.
- 사람이 정한 값(페르소나 규칙, 가중치 표, 지표 목표)은 M3과 M6의 결과를 보고 조정한다. 조정은 상수 변경이고 구조 변경이 아니다.

## 15. 실행과 배포

발표 시연은 노트북에서 전체를 띄우는 것을 기본으로 하고, 외부에서 접속할 주소가 필요하면 서버 1대에 같은 구성을 올린다. 두 경우 모두 `docker compose` 하나로 실행된다.

**15.1 실행 형태**

| 형태 | 어디서 | 어떻게 | 용도 |
| --- | --- | --- | --- |
| 개발 | 내 컴퓨터 | 백엔드는 compose, 화면은 `npm run dev` | 코드 작성 중 |
| 데모 | 발표용 노트북 | `docker compose up -d`로 전부 | 데모 발표, 최종 발표의 기본 |
| 배포 | 서버 1대 | 같은 compose에 운영용 설정을 덧씌움 | 외부 접속 주소가 필요할 때 |

데모를 노트북 기본으로 하는 이유: 발표장 네트워크가 불안정해도 검색·추천·코디가 전부 동작한다(AI 끊김은 9.4의 대체 동작으로 처리).

**15.2 처음 실행하는 순서**

```bash
cp .env.example .env                 # 비밀값 채우기. AI 키가 없으면 AI_DISABLED=1
docker compose up -d minio redis     # 저장소 먼저
docker compose run --rm data-pipeline python -m data_pipeline.run_all   # 수집·큐레이션·색인 (처음 한 번)
docker compose up -d                 # 나머지 전부
./tools/smoke_test.sh                # 전 과정 확인
./tools/smoke_test.sh --no-ai        # AI 없이 확인
```

두 번째 실행부터는 `docker compose up -d`만 하면 된다. 파이프라인 산출물과 이미지는 볼륨에 남아 있다.

**15.3 compose가 갖춰야 할 것**

| 항목 | 내용 |
| --- | --- |
| 상태 확인 | 역할별 healthcheck: catalog API는 /health, Streamlit은 _stcore/health, Redis ping, MinIO readiness, CT/simulator heartbeat, frontend HTTP |
| 시작 순서 | `depends_on`에 `condition: service_healthy`. redis·minio → search-engine·rec-models → api-gateway → frontend·dashboard |
| 재시작 | `restart: unless-stopped` |
| 볼륨 | `minio_data`(이미지), `redis_data`(상태), `./data`(파이프라인 산출물, 읽기 전용으로 마운트), `./evaluation/reports` |
| 시작 시 검사 | 카탈로그를 읽는 gateway/search/rec만 current·manifest·산출물 정합성을 검사한다. Redis/MinIO/화면/worker는 각 역할 준비 상태를 검사하며 순환 의존성을 만들지 않는다 |
| 로그 | 표준 출력에 한 줄 JSON. `request_id`를 포함해 서비스 간 추적이 되게 한다 |

마운트 권한: gateway/CT의 processed/index는 ro, gateway reports는 ro, CT reports만 rw. dashboard는 파일/Redis/MinIO 직접 접근 없이 gateway API만 사용한다. 사람 검증 artifact는 실제 제공 시 gateway에 개별 ro 마운트한다. 상시9서비스와 수동 data-pipeline 구성을 유지한다.

포트 공개 범위:

| 서비스 | 데모(노트북) | 배포(서버) |
| --- | --- | --- |
| frontend | 3000 | 80·443으로 공개 |
| api-gateway | 8000 | 외부에 직접 열지 않음. frontend의 프록시를 통해서만 |
| dashboard | 8501 | 비밀번호를 걸어 공개하거나 비공개 |
| search-engine, rec-models, redis | 내부 | 비공개 |
| minio (9000, 9001) | 내부. 콘솔은 시연용으로만 | 비공개 |

**15.4 화면 빌드와 주소**

- 데모·배포: frontend 컨테이너는 빌드된 정적 파일을 nginx로 제공하고, `/api/`로 시작하는 요청을 api-gateway로 넘긴다. 화면과 API가 같은 주소가 되므로 다른 출처 허용 설정이 필요 없다.
- 개발: 화면은 `VITE_API_BASE_URL=http://localhost:8000`으로 gateway를 직접 부른다. gateway는 `CORS_ORIGINS`(기본 `http://localhost:5173`)에 적힌 출처만 허용한다.
- 이미지 주소는 항상 `/api/images/{id}` 같은 상대 경로로 내려준다. 서버 주소가 바뀌어도 그대로 동작한다.

**15.5 서버 배포**

| 항목 | 내용 |
| --- | --- |
| 서버 | 리눅스 1대, Docker 설치. 메모리 4GB 이상, 디스크 20GB 이상을 권장(이미지 1만 장 약 2\~3GB, 벡터 색인 약 30MB. 추정치이며 M1a 후 실제 크기를 확인한다) |
| 구성 파일 | `docker-compose.yml`(공통) + `docker-compose.prod.yml`(포트 공개 범위, 재시작, 프록시) |
| 데이터 옮기기 | 서버에서 다시 수집하지 않는다. `tools/export_bundle.sh`가 `data/processed, data/index`와 MinIO의 pickwear 버킷을 파일 하나로 묶고, 서버에서 `tools/import_bundle.sh`로 풀어 넣는다 |
| 실행 | `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d` |
| 확인 | `BASE_URL=http://서버주소 ./tools/smoke_test.sh` |
| HTTPS | 도메인이 없으면 승인된 고정 공인IP에 Let's Encrypt shortlived 인증서를 우선 사용한다. Certbot 5.4 이상 webroot·자동 갱신·nginx 재적용을 검증한다. 사이트/API/이미지는 인증으로 보호하고 ACME challenge만 예외로 둔다. 발급이 막히면 SSH 터널로 검수하며 평문 HTTP에 암호를 입력하지 않는다. |

**15.6 공개 범위와 비밀값**

- `.env`는 저장소에 올리지 않는다. `.env.example`에는 키 이름만 둔다.
- 관리용 API(`/api/admin/*`)는 `X-Admin-Token` 헤더가 `ADMIN_TOKEN`과 같을 때만 응답한다. 대시보드가 이 토큰을 가진다.
- AI 키는 gateway와 search-engine에만 주입한다. `ai_gateway`에 하루 호출 상한(`AI_DAILY_LIMIT`, 기본 2,000)을 두고, 넘으면 규칙 경로로 동작한다.
- 사진 업로드는 5MB 이하의 jpg·png만 받고(5.1), uploads/ 아래 파일은 7일 뒤 지운다(3.2).
- 서버에 올릴 때는 사이트 전체에 비밀번호를 건다(frontend nginx의 기본 인증, `SITE_PASSWORD`). 상품 사진과 상품 정보는 무신사에서 가져온 것이므로 누구나 접근할 수 있는 주소에 그대로 공개하지 않고, 발표와 평가에 필요한 사람만 보게 한다. 공개 서비스로 둘 계획이면 이미지 사용 조건을 담당 교수님과 먼저 확인한다.

**15.7 발표 전 점검표**

| 시점 | 확인 |
| --- | --- |
| 전날 | 노트북을 껐다 켜고 `docker compose up -d`만으로 전부 뜨는지 확인 |
| 전날 | `smoke_test.sh`와 `smoke_test.sh --no-ai` 통과 |
| 전날 | 시연에 쓸 검색어 5개와 고를 옷을 정해 한 번씩 실행(검색어 벡터가 캐시에 남아 당일 AI가 끊겨도 같은 결과가 나온다) |
| 전날 | 전 과정을 화면 녹화해 둔다(장비 문제 대비) |
| 당일 | 네트워크 없이도 동작하는지 확인. 안 되면 `AI_DISABLED=1`로 다시 띄운다 |
| 당일 | 브라우저 탭: 서비스, 대시보드, MinIO 콘솔 |

**15.8 11/18 축소판의 실행**

이 절의 3개 컨테이너 축소안은 현재 승인된 구현 범위가 아니다. 현재 작업은 9.1의 상시 9개 + 별도 data-pipeline 구성을 유지하며 M4까지 구현한다.

11/18 범위에서는 컨테이너가 세 개다: backend(서버 하나), minio, frontend. 실행 순서는 15.2와 같다. 사용자 상태를 서버 메모리에 두므로 backend를 다시 띄우면 취향과 클릭 기록이 사라진다. 시연 중에는 다시 띄우지 않는다.

**15.9 프롬프트와 수용 기준**

```text
[M10] SPEC.md 15장대로 실행과 배포를 마무리해 줘.
- 모든 서비스에 healthcheck, depends_on 조건, restart 정책, 볼륨을 넣어.
- frontend는 빌드 결과를 nginx로 제공하고 /api/ 를 api-gateway로 넘기게 해.
- docker-compose.prod.yml(포트 공개 범위, 사이트 비밀번호), tools/export_bundle.sh, tools/import_bundle.sh를 만들어.
- 관리용 API에 X-Admin-Token 검사를 넣고, 각 서비스가 시작할 때 manifest.json을 확인하게 해.
- README.md에 15.2의 처음 실행 순서, 배포 순서, 15.7의 점검표를 적어.
끝나면 컨테이너를 전부 내렸다가 docker compose up -d 한 번으로 다시 띄우고 smoke_test.sh 결과를 보여 줘.
```

| 수용 기준 |
| --- |
| 코드와 데이터 묶음만 있는 새 컴퓨터에서 README대로 따라 해 서비스가 뜸 |
| 전부 내렸다가 `docker compose up -d` 한 번으로 다시 뜨고 이미지와 색인이 남아 있음 |
| `smoke_test.sh`와 `smoke_test.sh --no-ai`가 통과 |
| 외부에서 접속했을 때 화면과 `/api/`만 열려 있고, Redis·MinIO·내부 서비스 포트는 닫혀 있음 |
| `.env` 없이는 시작하지 않고, 저장소에 비밀값이 없음 |

## 16. 2026-11-30 스타일 연결 격리 검수 범위

사용자의 11/30 추가 요청에 따라 기본 화면을 `개별 ID → 쇼핑 대상 → 스타일 → 상품 찾기`로 검토한다. 이 절은 **격리 개발 계약**이다. 현재 고객 정책의 변경·배포 확정이 아니다. 기존 6유형·가격·AI 검색 정책은 운영에서 유지한다.

- 서버 `STYLE_V2_ENABLED=1`과 고객 빌드 `VITE_STYLE_V2=1`에서만 새 모드를 사용한다. 기본값은 비활성이다.
- `persona/style_registry.json`을 설명·직접 근거·중복 계열·반례·등급의 공통 정의로 사용한다. 현재 7개 검토안은 지정 안 함 또는 최대 2개 OR이며, 등급은 확률이 아니다.
- 새 프로필은 legacy 비율·관심·수동 가중치와 별도 키/버전으로 저장한다. 명시 대상·상품 가격 상한·품목·색·핏은 스타일 때문에 무단 완화하지 않는다. 코디 전체 예산과 상품 가격 상한은 구분한다.
- 정책·라벨 내용 해시·카탈로그·사용자 확정 버전으로 오래된 응답과 교체를 거절한다. 고정 코디의 교체는 해당 코디 요청 ID와 서버 스냅샷이 있어야 한다.
- 이미지 특징 관찰 실험은 별도 게이트웨이·원장으로 생성 12회 이내/임베딩 0회/세전 $0.50 이내. 독립 평가 예약 36개는 보정에 쓰지 않는다. 고객 검색 공급자 호출과 구분한다.
- 자동 계약 검사와 사람 검수를 분리한다. 대표·경계 최대 12카드만 요청하며, 미선택·보류를 승인하지 않는다. 확정된 자동 발행 정책이 없으면 실제 AI 라벨을 서비스에 발행하지 않는다.
- 고정 시험 라벨의 HTTP 연결·회귀·금액 검수와 AI 시각 분류 품질을 구분한다. 사람 정확도·착용 의향은 사람 평가가 있을 때만 기록한다.

재현·수정·수용 기준 결과, 반영 대상 및 복귀 절차는 격리 연결 결과（별도 보관: `docs/V1_STYLE_INTEGRATION_20261130.md`）에 기록한다. 승인 전 로컬 3000·Railway·운영 카탈로그를 전환하지 않는다.

### 16.1 후속 라벨 발행 준비의 격리 계약

- 운영은 승인된 artifact만 적재한다. 시험 라벨은 `STYLE_RUNTIME=isolated`와 시험 허용이 함께 있어야 한다. 실제 AI 검토 후보도 `STYLE_ALLOW_REVIEW=1`인 격리 환경에서만 허용하고 발행 여부는 false로 표시한다.
- 운영 라벨은 배포 설정에 고정한 파일 SHA-256·label 버전, 정책 내용 해시, 카탈로그 manifest 내용 해시, 원응답·입력 출처와 재계산 결과가 일치해야 한다. 시험·보류·미승인·사람 검수 허위 표시는 거절한다.
- 이 후속 요청의 라벨링 한도는 기존 원장과 별도인 생성 최대12/임베딩0/세전$0.50이다. 실제 6회 사용. 기존 36개 독립 평가 예약은 보정에 쓰지 않는다. 고객 검색의 신규 공급자 호출은0이다.
- 결합 검색에서 입력 하나의 A3가 실패해도 성공한 다른 벡터는 유지한다. Q4는 입력별 성공·실패 및 실제 사용한 입력을 기록한다. 확실한 문장 조건은 기존 필터/점수 계약을 따르며 미해석 표현을 적용했다고 표시하지 않는다.
- 정책 r2는 사진으로 알 수 없는 heritage 맥락을 가산에서 제외한다. 단순 무지 면이나 일반 바지 플라이를 미니멀 근거로 만들지 않는다. 니트 관찰은 스웨트 오인 차단에 쓰며 새 스타일 보너스를 부여하지 않는다. 기본 보너스0.02는 격리 비교값을 유지한다.
- 19701의 실제 라벨 후보9개 연결은 운영 발행이나 전체 상품 분류 완료가 아니다. 19700의 대표 검수와 정확한 버전 배포 확정 후에만 승인 정책을 발행한다.

### 16.2 최종 후보의 색 제외·부분 지원 계약

11/30 후속 요청으로 5.7의 미지원 진단을 격리 후보에서 확장한다. `빼고/제외/말고/아닌`의 명확한 색 범위를 포함 조건에서 분리하고 `excluded_colors`로 실제 Q6 필터에 적용한다. `검정 말고 네이비`는 검정 제외·네이비 포함, `아니어도 괜찮아요`는 해당 색 필수/제외 없이 안내한다. 불확실한 부정은 적용하지 않고 알린다. 포함·제외 충돌은 빈 결과와 이유로 응답한다. 제외가 있는 요청의 명시 대상·품목·포함 색·핏·가격은 후보 부족으로 완화하지 않는다.

색 판정은 검수된 카탈로그 주 색상 기준이다. 제외 요청에서 색 정보가 없거나 color_mismatch이면 제외하며, 사진의 모든 배색까지 판정했다고 표시하지 않는다. A4가 규칙의 색 부정/허용 범위를 다시 긍정으로 만들 수 없게 하고, 규칙 캐시 해시에 새 파서를 포함한다. 신규 필드는 추가 계약으로 구형 클라이언트와 호환한다.

부분 라벨은 미분류·중립·스타일 근거 있음·보류/판정 불가를 구분한다. 직접 근거0인 스타일은 현재 artifact에서 선택 제한 또는 지원 준비 상태로 표시한다. 검색 결과의 선택 스타일 직접 근거 수와 재정렬 가능 범위를 서버가 응답하며 미분류를 스타일 부재로 단정하지 않는다. 스타일 계산 정책 r2·보너스0.02·관찰 원본은 유지한다.

이번 추가 고객 검색은 기존 승인된 원장·잔량 내 텍스트 임베딩 최대1·A4 생성 최대1(실패 포함, 자동 재시도 없음)만 별도 집계한다. 운영 한도는 올리지 않는다. 라벨링 기존 원장6/12는 보존하며 새 승인처럼 초기화하지 않는다. 발행·로컬 v25 전환·Railway 반영은 변경된 정확한 승인 묶음 확정 후에만 수행한다.

### 16.3 2026-12-01 승인 묶음의 실제 발행·반영

대표6개 실제 저장 판단과 기존 배포 승인을 확인한 뒤 소스43f966d·정책r2·부분 라벨9개·보너스0.02를 발행하고 로컬3000 및 기존 Railway production에 반영했다. 로컬은 승인된 기존 v25 스냅샷으로 전환했다. 16~16.2의 격리·미발행 설명은 해당 시점의 기록이며 현재 적용 범위·정확한 release artifact SHA·서비스 이미지·수용 결과·복귀 기준은 실제 발행 결과（별도 보관: `docs/RAILWAY_STYLE_RELEASE_20261201.md`）를 따른다. 미니멀 신규 선택 제한·미분류 구분·엄격 조건·구형 탭/교체 보호는 유지한다. 전체 카탈로그 분류, 사진 캐시 갱신, 추가 AI 호출 또는 스타일 품질 전체를 승인·검증한 것이 아니다.

## 17. 2026-12-01 회원·내 코디 후보 계약 (운영 미반영)

사용자가 승인한 개발·사전 검수 범위다. 기존 5개 AI 부품, 검색·스타일·complete-first-v1 계산은 유지한다. 실제 미리보기와 변경 범위를 확인한 뒤 gateway/frontend만 반영하며, 세부 계약과 수용 근거는 docs/V1_MEMBER_CLOSET_CANDIDATE_20261201.md에 기록한다.

- 공용 viewer Basic 인증과 회원 세션은 별개다. 회원 아이디는 서버 생성 소유자 ID에 연결하고 비밀번호는 scrypt 해시만 저장한다. Secure/HttpOnly/SameSite 쿠키, CSRF 토큰·정확한 HTTPS Origin 검사, 절대·유휴 만료 및 로그아웃 폐기를 사용한다. Authorization을 덮어쓰지 않는다.
- ACCOUNT_AUTH_ENABLED와 VITE_ACCOUNT_AUTH는 기본 비활성이다. 새 회원 설정·저장 코디는 gateway 기존 영속 볼륨의 별도 SQLite 파일에 저장한다. 기존 UUID Redis 설정은 자동 이전하지 않는다. 서버가 검증한 계정으로 소유권을 확인하고 회원 ID만으로 조회·수정할 수 없게 한다.
- 저장 대상은 현재 적용 상품 ID이며 서버가 카탈로그·자격·고정·상의 조건·가격·예산을 재검증한다. 저장 당시 조건·정책·가격을 스냅샷으로 보존하고 idempotency key로 중복 저장을 방지한다. 조회에는 AI·새 코디 생성을 사용하지 않는다.
- 편집은 현재 유효성을 다시 확인해 새 교체 문맥만 만들고 기존 저장 구성은 바꾸지 않는다. 현재 가격/등록 여부는 저장 당시 정보와 구분한다. 판매처 재고·옵션을 추정하지 않는다.
- 신규 회원과 저장 코디의 수용 기준: 두 계정 격리·직접 ID 접근 차단·CSRF·만료·다른 브라우저 로그인·별도 프로세스 재시작 후 복원·연속 교체 구성 저장·저장 실패/재시도·삭제/재생성 차단·새 편집 문맥·계정 전환 지연 응답 차단·390/1440 및 360px 확인. ASGI/시험 SQLite 검수와 승인 후 Railway 실제 Redis/볼륨 검수를 구분한다.
- 기존 사용자 자료·볼륨·가격·AI 원장은 보존한다. 계정 삭제/비밀번호 재설정·다중 gateway replica는 이번 최소 회원 계약에 포함하지 않는다. 소유권을 증명할 수 없는 legacy UUID의 자동 이전은 제공하지 않는다.

### 17.1 2026-12-02 회원 후보 보완 (화면 확인·반영 승인 전)

사용자가 요청한 인증 제한·저장 상세·편집 경계와 전달용 미리보기의 보완이다. 기존 구현·사람 판단을 보존한다. Railway 업로드·원격 빌드·운영 활성화는 최종 화면과 정확한 변경 묶음 확인 후에만 수행한다.

- nginx 연결 peer 하나를 고객 전체 제한 키로 사용하지 않는다. 자체 frontend가 public HTTP edge의 단일 주소를 전달하고 gateway는 공유 비밀로 그 private hop을 확인한다. 클라이언트의 임의 X-Forwarded-For는 사용하지 않는다. 공개 TCP 우회 경로가 없고 같은 private 환경이 신뢰 경계라는 배포 조건을 확인한다. 이 경계는 운영 반영 후 실제 HTTPS에서도 재검수한다.
- 서버가 서명한 익명 브라우저 쿠키와 계정별 제한을 분리한다. 15분당 브라우저 가입8/로그인40, 계정8, 네트워크 보조 제한 가입120/로그인240이다. 같은 학교의 모든 브라우저를 기존8/40 제한 하나로 묶지 않는다. 쿠키 재발급 회피에도 네트워크 보조 제한을 유지하며 무제한 접속을 보장하지 않는다. scrypt는 동시2개, 추가 요청은 대기하지 않고503이다.
- 저장 상세의 대상·계절·스타일은 한국어로 표시한다. 0개는 지정 안 함, 1개는 이름, 2개만 실제 OR 의미를 표시한다. 스타일 이름은 서버 제공 registry를 따른다. 이미지 실패 때도 상품명·저장 가격·판매 링크를 유지한다.
- 다시 편집 시 저장 구성·고정 상품·예산·계절·상의 조건·아우터 설정을 복원하고, 현재 회원 대상·스타일·정책과 현재 카탈로그 가격·자격을 재검증한다. 편집 불가 사유를 구분하고 저장 스냅샷을 변경하지 않는다. 현재 편집 화면의 초안 조건을 저장 조건 위에 임의 적용하지 않는다.
- 전달용 실제 빌드 미리보기는 단일 예제 계정으로 응답을 재생하며 실제 회원 가입·저장·계정 격리를 증명하지 않는다. 실제 서버 시험 SQLite/ASGI 검수와 운영 Redis·볼륨·HTTPS 검수를 구분한다. 사람이 화면을 승인하기 전에는 자동 검사 결과를 사람 승인으로 기록하지 않는다.

### 17.2 2026-12-02 모바일 배치·실행 검수 후보

- 회원 고객 화면은 같은 React/API/상태를 사용한다. 모바일에서는 실제 구성 사진을 모아 보여주고 상품명·가격·고정·교체를 행으로 배치한다. 세트 선택은 구성 가까이에, 등록 계절 충돌 요약과 해결 행동은 저장 전에 둔다. 자세한 근거를 접어도 경고의 존재를 숨기지 않는다.
- 사용자 설정→상품 찾기→완료 순서는 유지한다. 신규 회원의 가입 후 로그아웃·만료·다른 탭 인증 변경은 로그인 화면으로 복귀한다. 저장한 아우터 조건의 실제 API 값 yes/no는 포함/제외로 표시한다.
- 기존 로컬 서비스와 저장소는 변경하지 않고 임시 포트·시험 SQLite·시험 비밀값으로 실제 nginx/HTTP gateway/search/rec를 실행한다. Redis 메모리 어댑터와 보관 상품 이미지 사용을 명시한다. 임시 HTTPS 인증서의 한 키만 시험 브라우저에 고정하며 Origin·CSRF·쿠키·소유권 검사는 해제하지 않는다.
- PC/모바일 파일 미리보기는 같은 빌드의 응답 재생이고 실제 서버 검수와 별개다. 사용자의 화면·범위 확인 전 Railway 업로드·원격 빌드·활성화를 하지 않는다. 운영 HTTPS·Redis·동일 /state 볼륨 재기동 검수는 승인 후 별도 수행한다.

### 17.3 2026-12-02 최종 회원·시연 후보 (운영 미반영)

- 신규 스타일 선택은 캐주얼·스트릿·클래식·워크웨어·스포티·로맨틱 6개다. 관찰 정책 r2와 24개 발행 라벨은 변경하지 않는다. 미니멀 식별자·이력·저장값은 보존하고 신규 카드만 숨긴다. `customer-style-scope-20261202-six`로 선택 범위를 구분하며 서버는 원래 `style_ids`, 실제 `effective_style_ids`, 비활성 `inactive_style_ids`를 함께 응답한다. 미니멀을 다른 취향으로 치환하지 않고 현재 점수에서 제외한다. 기존 rec에는 실제 적용 ID만 전달해 호환한다.
- 회원 코디 화면은 구성 사진→실제 조합 썸네일→한 상품 교체→저장을 따른다. 썸네일 선택 즉시 해당 응답 세트를 적용하고 저장은 별도 행동이다. 합계·잔액은 간결하게 표시하며 상세 내역은 접는다. 계절·예산 경고와 저장 실패는 숨기지 않는다. 상품 사진 모음을 가상 착용으로 표현하지 않는다.
- 실제 실행은 격리 nginx/HTTP/SQLite로 검수한다. 유효 기간·모델·입력이 일치하는 기존 성공 캐시의 읽기 사본을 사용한 실행은 신규 공급자 성공과 구분한다. 메모리 Redis·스냅샷 이미지·시험 TLS의 범위를 명시한다. 대표 시연의 새 조합은 에이전트가 준비한 기능 사례이며 사람 착용 판단으로 기록하지 않는다.
- 기본 반영 대상은 gateway→frontend이며 현재 운영은 유지한다. 실제 화면·변경 범위 확인 후에만 원격 빌드와 배포를 진행한다. complete-first-v1·보너스0.02·가격·발행 라벨·AI 한도는 유지한다.

### 17.4 2026-12-03 승인된 회원·시연 화면 운영 반영

사용자가 최종 화면과 변경 범위를 승인한 `f545c7f7482579f99eacdf4e6afa2ee790aa6a43`를 gateway→frontend 순서로 반영했다. 이전 17.0~17.3의 미반영 표기는 각 후보 작성 당시 기록이다. 현재 실행 버전·정확한 이미지·검수·복귀 기준은 `docs/RAILWAY_MEMBER_RELEASE_20261203.md`와 별도 release manifest를 따른다.

- 외부 HTTPS·실제 Redis·기존 /state의 SQLite WAL에서 회원 A/B 격리, 설정 복원, 유효 사진·문장 캐시 검색, 고정·연속 두 번 교체·현재 구성 저장·별도 브라우저 조회를 확인했다. 같은 볼륨에서 gateway 재기동 후 로그인 세션·설정·저장본 보존도 확인했다.
- 기존 공용/관리자 인증, complete-first-v1, 스타일 r2·24라벨·0.02, v20261125-0215, rec/search·관리자·CT, 기존 로컬 실행 환경과 AI 한도를 보존했다. 이번 배포 검수 신규 공급자 호출은0회다.
- 구형 코디 문맥409는 고정·합계를 유지하고 같은 고정 상품 재요청으로 복구한다. 이전 UUID 설정을 새 회원으로 자동 이전하지 않는다. 비밀번호 재설정·계정 삭제·다중 replica와 실제 휴대폰·착용 품질은 미검증/미구현 범위를 유지한다.

### 18. 2026-12-03 전체 상품 적격성 정제 후보 (운영 미반영)

사용자의 전수 정제 요청에 따라 판매 품목·구매 단위·기존 큐레이션 상태를 전체 행에 적용한다. 상세 기준과 실측은 `docs/CATALOG_ELIGIBILITY_CANDIDATE_20261203.md`를 따른다. 브라·속옷·수영 전용·현 단품 슬롯과 맞지 않는 구성·단품 가격을 구분할 수 없는 다팩/세트는 제외하며, 불확실한 판매 구성은 검토 대기로 격리한다. 운동·러닝·이너·슬림 또는 브라운 문자열만으로 제외하지 않는다.

- 새 후보는 기존 가격·벡터에서 적격 행만 파생한다. 상품/벡터/이웃/추천 중심 색인과 검색 후보 공간을 함께 줄이고 서버에서 구형 고정·교체·캐시의 제외 ID를 차단한다. 스타일 보류는 별도 상태다.
- 원천 DB는 읽기 전용이며 제외·검토 원행과 이미지 식별 기록을 보존한다. 객체 저장소의 보관 객체는 명시한 archive inventory로 대조하고 임의의 미기록 객체까지 허용하지 않는다. 저장 코디의 구성·가격·링크를 바꾸지 않고 재편집에서 제거 사유를 안내한다.
- 미발행 후보는 명시적인 격리 실행에서만 적재한다. 운영 발행에는 실제 객체 검증과 최종 적용 범위 승인이 필요하다. 전체 라벨링 비용·실행은 사용자 요청으로 보류하며 기존 24개 라벨과 10개 보류를 임의 수정하지 않는다.

### 19. 2026-12-03 두 사용자 실제 시연·상품 찜 후보 (운영 미반영)

- 상품 찜은 회원 SQLite의 별도 wishlist 테이블에 회원 ID·상품 ID를 복합 키로 저장한다. 기존 계정·코디·세션을 보존하는 추가 테이블 방식이며, 찜 당시 상품 이름·가격·링크와 현재 자격·가격을 구분한다. 세션에서 소유자를 결정하고 변경 요청은 기존 Origin·CSRF 검사를 유지한다.
- 상품 카드와 내 찜 상품에서 추가·해제를 동기화한다. 찜 목록의 현재 적격 상품만 비교·고정 코디를 시작할 수 있다. 제외 상품은 과거 기록을 유지하되 재진입을 막는다. 코디 저장 및 선택 완료와 다른 동작이다. 기존 사용자 설정→상품 찾기→완료 순서는 유지한다.
- 상품 사진 오른쪽 상단의 하트로 찜을 추가·해제한다. 채워진 하트와 aria-pressed는 서버 확정 상태를 표시하고, 44px 터치 영역·키보드 포커스·해당 상품의 실패 안내를 유지한다. 하트 클릭이 코디 선택으로 전파되지 않는다.
- 코디 합계 근처의 저장 행동은 빈 북마크와 ‘코디 저장’으로 표시한다. 서버 저장 성공 후 채워진 북마크와 ‘저장됨’을 표시하고 중복 저장을 막는다. 실패·재시도 및 구성 변경 시 미저장 표시를 유지하며 삭제 토글로 사용하지 않는다. 상품 하트와 기존 회원 코디 저장 API·스냅샷 계약은 유지한다.
- 실제 재현된 ‘6만 원 이하’의 공백 단위 누락을 Q2 가격 규칙에서 수정한다. 문장을 바꾸거나 프런트에서 결과를 임의 삭제하지 않는다. 파서 소스 해시가 기존 규칙 캐시 키를 구분한다.
- 사용자가 명시한 레깅스 제외를 적격성 r2에 추가한다. 이전 r1 결과는 보존하고 새 격리 파생본 v20261203-1800을 생성한다. 기존 판매가·벡터·24개 관찰 근거를 재사용하며 가격 갱신·새 라벨링은 하지 않는다. 운영 v25와 후보 파생본의 차이를 기록한다.
- 후보 시연은 실제 nginx·gateway/search/rec·시험 SQLite를 실행한다. 임시 인증서는 Node HTTPS 전송 계층의 전용 CA와 호스트 검증으로 확인하고 인증서 검증 해제 옵션을 사용하지 않는다. 브라우저 전송 중계, 메모리 Redis, 성공 AI 캐시 사본 사용을 운영 검수와 구분한다. 사용자 화면·최종 범위 승인 전 Railway 업로드·빌드·활성화를 하지 않는다.

### 19.1 2026-12-03 전수 적격성 재검수 후보 (운영 미반영)

- 사용자 요청에 따라 r3는 레깅스와 하체 타이즈/타이츠를 판매 품목·하의 슬롯으로 판정한다. 다른 옷과의 코디 언급, 상의 판매명, `TIGHT FIT JOGGER`를 단어 일부만으로 제외하지 않는다. r2 artifact는 선언한 r2 규칙으로 읽어 복귀 경계를 유지한다.
- 전체 원본 10,410개의 적격/제외/검토 분할과 원본 보관을 유지한다. v20261203-1935는 격리 파생본이며, 기존 가격·확인일·유효 벡터·발행 관찰은 변경하지 않는다. 검색·추천·코디·교체·찜·저장본 재편집에는 기존 서버 적격성 검사를 적용한다. 과거 저장 스냅샷은 삭제하거나 대체하지 않는다.
- 전수 라벨링은 사전 상품 이미지 관찰 계약 visible-features-v5 및 스타일 정책 r2를 사용한다. 직접 근거·중립·판정 불가·보류를 구분하고, 미분류 적격 상품을 강제로 스타일에 배정하지 않는다. 운영 발행24·보류10의 원관찰과 이미지 변환 지문을 확인해 불필요한 재호출을 막는다.
- 기존 유료 보류를 유지한다. 새 대상/모델/요청/비용 상한과 지문에 연결된 별도 승인 없이는 생성·임베딩을 호출하지 않는다. 실행 준비는 별도 원장의 원응답 선저장, 원자적 비용 예약, 한정 병렬, 중복 호출 방지, 실패 시 중단과 체크포인트를 포함한다. 기존 원장·운영 한도를 초기화하거나 변경하지 않는다. 라벨링 실행 승인과 운영 전환 승인은 별개다.

### 19.2 2026-12-03 승인된 전수 이미지 관찰 실행 (운영 미반영)

- 사용자가 6a43cda의 확정 신규 9,646개에 gemini-3.1-flash-lite 생성 최대9,646회(실패 포함), 재시도0, 임베딩0, 최대4병렬, 세전$25 상한을 승인했다. 기존 발행24·보류10을 재호출하지 않으며 큐·프롬프트·규칙·모델 지문을 별도 실행 manifest에 고정한다.
- 첫50개는 전체 한도에 포함하고 실제 관찰·판매 대상·비용·속도를 확인한 뒤 정상일 때만 같은 승인으로 미시도 항목을 계속한다. 반복 계약/관찰 오류는 확산을 중단한다. 429 실패 상품은 재호출하지 않고 Retry-After/백오프 후 미시도 요청을 감속한다. 반복 제한/일일 제한은 중단하고 원장을 초기화하지 않는다.
- 원응답·usage를 검증 전에 보존하고 실사용 비용과 진행 중/미확정 비용 예약을 합산한다. 중단·재개 시 이미 시도한 상품을 중복 호출하지 않는다. HTTP/JSON/내용 검사·실제 발행을 구분한다. 운영 검색 한도·회원·찜·저장 코디·가격·정책·카탈로그와 운영 라벨 발행은 변경하지 않는다.

### 19.3 2026-12-03 기존 원장 후속 실행 승인 (운영 미반영)

- 첫 50회와 원응답·내용 보류 3개를 보존한다. 사용자는 남은 미시도 상품에 판매 대상 식별·관찰 가능 영역 계약을 보완한 뒤 같은 원장으로 계속하는 것을 승인했다. 기존 승인 목록·상품별 원장 키·누적 생성 9,646회·재시도0·임베딩0·세전$25는 유지한다. 계약 v6와 새 입력 바인딩은 별도 추가 manifest에 고정하고 이미 시도한 상품에는 적용하거나 재호출하지 않는다.
- 등록 세부 품목·색은 대상 식별의 힌트일 뿐 이미지 특징으로 가산하지 않는다. 대상 식별 불가·접사·가림·정보 충돌은 별도 보류한다. 원응답은 수정하지 않으며 일반적인 보류와 반복되는 대상 혼입·관찰 범위 위반을 구분한다. 스타일 정책 r2와 운영 점수식은 그대로다.
- 다음 50개도 기존 호출 한도에 포함한다. 정상 완료와 제한 응답을 보며 병렬4→6→최대8로 늘릴 수 있다. 계정 쿼터와 운영 검색 공유를 고려해 RPM/TPM 상한·429 대기·반복 제한 중단을 유지한다. 개별 불명확 상품은 보류하고 계속하되 공통 오류가 반복되면 확산을 중단한다. 자동 검사는 사람 정확도 검증이 아니며 대표·경계 사진 대조를 별도로 기록한다.

### 19.4 2026-12-03 여밈 오류 격리 후 전수 처리·운영 반영 승인

- 사용자는 누적 4,004회와 남은 5,642개를 같은 원장으로 이어 처리하고, 검수 통과 라벨 발행·정제 카탈로그/관련 artifact 전환·현재 Railway 반영·실제 운영 검수·두 사용자 시연 자료 갱신까지 승인했다. 과거의 발행/배포 미승인 표시는 당시 범위이며 이번 승인으로 대체된다. 생성 누적9,646·재시도0·임베딩0·최대8병렬·세전$25와 진행 중/미확정 예약 비용 보호는 유지한다.
- 일반 바지 지퍼 덮개를 숨김 여밈의 스타일 근거로 쓴 공통 오류는 해당 상품의 라벨 전체를 보류해 격리한다. 특징만 삭제하거나 다른 상태로 바꾸어 통과시키지 않는다. 기존 원응답·검증·원장과 이미 발행한 근거는 보존한다. 그 밖의 공통 오류와 필수 검수 실패는 중단 사유다.
- 분류 처리·구조 통과·내용 검수·발행·실제 운영 반영은 구분한다. 보류/실패는 라벨 발행에서 제외하며 전체 분류 성공으로 표현하지 않는다. 운영 전환은 소스·카탈로그·라벨·정책·색인을 함께 검증하고 직전 이미지/설정을 복귀 기준으로 보존한다. 회원·찜·저장 코디·원본·가격은 유지한다.
- 새 화면이나 동선 개편은 포함하지 않는다. 별도 운영 환경을 만들지 않고 변경 역할만 원격 빌드·배포한다. HTTPS·실제 Redis·영속 DB에서 고정·연속 교체·합계·저장·독립 브라우저 복원을 확인한 뒤 완료로 보고한다.

### 20. 2026-12-04 승인된 Railway 고객 공용 접속창 제거

- 사용자는 고객 URL의 공용 viewer 접속창만 제거하고 회원 로그인은 유지하도록 확정했다. 이 Railway 고객 대상에는 기존 사이트 전체 Basic 인증 규칙 대신 `SITE_AUTH_ENABLED=0`을 적용한다. 기본값은 `1`이며 다른 배포·관리자 인증에는 적용하지 않는다.
- 링크로 회원 로그인 화면과 정적 파일을 열 수 있다. 회원 계정·설정·상품 저장·코디 저장은 기존 세션, 소유권, Origin·CSRF 검사를 유지한다. 비회원 상품 검색·코디 사용 기능을 추가하지 않는다.
- frontend nginx와 회원 안내 문구만 변경한다. 관리자 경로 차단·private-hop 검증·기존 SITE_PASSWORD 보존, backend·가격·정책·카탈로그·라벨·회원 DB·볼륨·AI 한도 유지. 필요 시 직전 frontend 이미지와 설정으로 복귀한다.

### 21. 2026-12-08 단계별 상품 자격·가격·추가 관찰 후보

- 사용자 후속 요청의 r4 후보는 r3를 보존하고 별도 카탈로그에서만 적용한다. 컴프레션/요가 전용 판매 품목·바이커 하체 밀착복을 판정하며 운동·러닝·이너·브라운·브랜드·스포티 라벨만으로 제외하지 않는다. 불명확한 레이어드/전용 품목은 검토 보류한다.
- 일반 의류 다팩의 수량·판매 구성이 확인되고 다른 제외 사유가 없으면 검색·상품 저장에만 팩 전체 가격으로 제공한다. 기본 추천·낱벌 코디·교체·고정·추가 라벨링은 차단한다. 원본/이전 카탈로그의 전역 제외 정책을 바꾸거나 ID를 전역 허용하지 않는다. 서버 자격·색인·캐시·저장본 재편집에서 같은 단계 계약을 적용한다.
- 판매처 품절/판매 종료 확인은 영구 정제 제외와 별도 기록이다. 바인딩된 확인 근거가 있는 상품만 새 구매 후보에서 제외하고 원본·스타일 관찰·과거 저장 가격/구성은 보존한다. 재편집은 현재 자격으로 다시 검사한다.
- 이번 기존 상품의 일회성 공개 가격·판매 상태 확인에는 사용자 지시의 내부 규칙 예외를 적용할 수 있으나, 외부 제한/로그인/CAPTCHA를 우회하지 않는다. 허용된 전수 원천이 없으면 미확인 가격·확인일을 유지하고 수량과 장애를 기록한다.
- 추가 관찰은 사용자 승인한 목록 413개·gemini-3.1-flash-lite·실패 포함 생성 최대413·재시도0·임베딩0·동시4·세전$6를 별도 원장에서 실행한다. 기존9,646회 승인과 원장을 재사용/초기화하지 않는다. 첫50개도 총량에 포함한다. 관찰 질문만 보완하며 r2 규칙·여밈43개 격리·가림/모순 보류를 유지한다. 원응답/usage를 먼저 보존하고 진행 중/미확정 비용을 예약한다.
- 실제 한도·모델·이미지/소스 해시를 확인하며 공통 오류가 반복되면 중단한다. 960개 불충분 입력은 같은 사진으로 무의미하게 재호출하지 않는다. 자동 통과는 사람 정확도 평가나 운영 발행이 아니다.
- 최종 가격·정제·라벨·복귀 묶음 확인 뒤 필요한 backend만 Railway에 반영한다. 이번 단계에서 프런트 코드/빌드/배포·기존 로컬 서비스·회원/저장 자료·AI 한도·정책 r2/0.02/complete-first-v1은 변경하지 않는다.

### 22. 2026-12-09 전수 유지보수 확대 승인

- 최신 사용자 지시에 따라 운동용으로 판매되는 헬스·요가·러닝 기능복 등을 기존 발행 여부와 무관하게 제외하는 r5 판매목적 정책을 적용한다. 일반 패션 스포티와 구분하며 브랜드·밴딩·리브·색만으로 제외하지 않는다. 용도가 불명확하면 검토로 격리한다. 다팩 검색·상품 저장은 팩 전체 가격, 낱벌 추천·코디·교체·고정·추가 라벨은 제외한다. 과거 카탈로그와 저장 스냅샷은 보존한다.
- 기존 282회 추가 관찰 원장을 이어 추가 최대1,167회·누적 최대1,449회·기존 비용 포함 총$6, gemini-3.1-flash-lite·재시도0·임베딩0으로 확대한다. 제외·중복 제거 후 실제 목록만 실행하며 이미 유효한 206개 후보는 재호출하지 않는다. 기존 내용 보류76개는 입력 또는 질문을 유효하게 보완한 경우 상품당 한 번 추가 관찰할 수 있다. 과거9,646회 원장은 그대로 보존한다.
- 부분/접사에서도 직접 보이는 포켓·조직·장식을 항목별로 관찰할 수 있다. 전체 윤곽·무지·중립을 추정하지 않는다. v11은 부분 입력의 질문 범위를 호출 전에 고정하고, 원응답을 지우거나 고쳐 통과시키지 않는다. 직접 근거·중립·지원 밖·내용 보류·계약/공급자 실패·미시도를 구분한다. 공통 오류는 해당 품목군을 격리하고 전반적인 식별·계약 오류는 확산을 중단한다.
- 실행은 동일 원장의 사용액과 진행 중·미확정 예약을 합산한다. 동시4에서 실제 한도·응답에 따라6/8까지 허용하되 공유 RPM/TPM을 별도 제한한다. SDK와 작업 재시도는 끄고 실패 상품을 다시 보내지 않는다. 원응답·사용량을 검증 전에 저장한다.
- 가격은 제외 후 서비스 대상 전체의 실제 판매가·판매 상태가 범위다. 과거 수집/가격 갱신과 카탈로그 재계산을 구분한다. 21장의 내부 예외와 외부 접근 조건은 별개이며 이전 자동 승인 거부를 도구/계정 변경으로 우회하지 않는다. 확인 실패는 기존 값과 확인일을 유지한다.
- 최신 지시는 전수 가격·판매 상태 처리와 발행 적격성·호환성 검수가 충족된 뒤 데이터 발행 및 rec→search→gateway 배포까지 승인한다. 동일 범위의 재승인을 요구하지 않는다. 조건 미충족 상태의 부분 가격 후보는 발행하지 않는다. 프런트 코드·빌드·배포, 기존 로컬 실행 환경, 미니멀·코디V2 활성화는 제외한다. 고객 검색 원장과 추가 라벨 원장은 별도로 집계한다.

### 23. 2026-12-09 보류 재검증·가격 보존 라벨 배포 승인

- 최신 지시는 남은 단품961개를 기존 원응답으로 먼저 재검증하고, 필요한 상품만 추가 생성 최대961회·기존1249회 포함 누적2210회·기존 비용/미확정 예약 포함 총$6에서 처리하도록 승인한다. 모델 gemini-3.1-flash-lite·임베딩0·구간 내 상품당 추가1회·SDK/작업 자동재시도0·최대8병렬을 유지한다. 원본 없는2183513은 호출하지 않는다.
- 이전 부분 판정을 새 관찰에 강제하지 않는다. 판매 의류의 전체 가시성과 사람의 전신 가시성은 다르다. 유효한 국소 근거는 보존하지만 가린 부위의 무지/윤곽/중립을 추정하지 않는다. AI의 중복 특징/근거 참조는 한 특징의 근거 필드로 줄일 수 있으며 근거 없음을 관찰 불가로 매핑한다. 원응답의 오류를 삭제·보정해 통과시키지 않는다. 품목군 오류는 격리하고 전반적 계약 오류는 중단한다.
- 라벨·자격 운영 발행은 전수 가격 갱신 완료와 분리한다. 운영과 공통인 상품의 가격·확인일·정가·할인율은 그대로 승계하며 복구 다팩은 원기록을 보존한다. 이전7개 가격 후보는 별도 보존하고 품절5110280의 새 구매 차단은 포함한다. 이번 작업을 최신 가격 전수 완료라고 표시하지 않는다.
- 검수 통과 라벨·자격·색인·출처를 함께 발행하고 기존 Railway rec→search→gateway에 반영할 수 있다. 같은 범위 승인을 반복하지 않는다. 프런트 소스/빌드/배포는 제외하며 기존6스타일·r2·0.02·complete-first-v1과 미니멀/코디V2 비활성을 유지한다. 회원·저장 스냅샷·AI 원장·볼륨을 보존한다. 실제 HTTPS/Redis/회원SQLite/독립 브라우저 흐름을 검수하고 실패하면 gateway→search→rec의 직전 성공 이미지·설정으로 복귀한다.


### 23. 2026-12-09 서비스 소개·회원 로그인 시작 화면 후보

- 사용자 요청에 따라 로그인 전 서비스 소개와 기존 회원 로그인 폼을 함께 노출한다. PC는 좌우 배치, 모바일은 짧은 소개 다음 로그인 폼이며 가입 전환·오류·만료 안내를 유지한다.
- 로그인 후 첫 화면은 탐색 시작(기존 사용자 설정 단계), 저장한 상품(기존 wishlist), 내 코디(기존 closet)로 연결한다. 검색·설정 새로고침 복원과 계정별 상태 분리, 인증·CSRF·소유권 API는 변경하지 않는다.
- 실제 React 운영 옵션 빌드의 PC/모바일 미리보기를 먼저 제공한다. 예제 응답 재생과 실제 서버 인증·영속성 검수를 구분한다. 화면 확인 전 Railway 업로드·배포·활성화를 하지 않는다. 가격·카탈로그·스타일·코디 정책과 기존 실행 서비스는 보존한다.


### 24. 2026-12-10 최종 발표 준비 후보 — 운영 미반영

- 최신 사용자 지시 범위는 사진 신규 분석의 회원/서비스 일일 제한, 한도 원인 안내, 원문 기반 조건 안내, 교체 전용 스타일 근거 우선 순서다. 운영 업로드·원격 빌드·환경변수 변경·신규 유료 호출은 최종 화면/범위 승인 전 실행하지 않는다.
- 사진 일일 후보 기본값은 인증 회원 1,000회·서비스 5,000회다. 캐시는 새 예약 없이 재사용한다. 시연 예외는 서버 인증 회원과 서명된 내부 전달만 신뢰하며 종료 시각 이후 해제한다. 요청당3·공유 일일·기존 실행 묶음 누적 제한은 함께 검사한다. 실행 ID나 원장을 초기화하지 않는다.
- 공개 응답에는 제한 범위와 실제 UTC 일일 경계만 추가한다. 자동 초기화가 없는 누적 제한에 다음 날 재개를 약속하지 않는다. 잘못된 설정과 Redis 실패는 신규 공급자 호출을 차단하고 기존 규칙 대체로 진행한다.
- A4 내부 residual/프롬프트·벡터 계약은 유지한다. 고객 설명은 원문의 연속 구절과 명시 미지원 요구를 분리하고 분위기는 별도 필터 보장으로 표현하지 않는다. 실제 사진/문장 미반영·조건 충돌은 숨기지 않는다.
- complete-first-v1은 유지한다. swap-direct-evidence-v1은 교체에만 적용하며 같은 계절 등급 및 등록 계절 충돌을 악화시키지 않는 직접 스타일 근거를 우선한다. 최대2개 OR, 기존 단품 점수·보너스0.02, 엄격 자격/예산/고정/다른 슬롯은 유지한다. 스타일 부족 시 같은 카탈로그에서 교체 슬롯만 최대15개를 제한 보충한다. 이 수는 전체 상품 수가 아니며 미분류를 비일치로 바꾸지 않는다.
- 새 교체 정책 버전을 스냅샷과 화면 문맥에 포함한다. 구형 문맥은409로 재구성을 요청하고 사용자 저장본·현재 고정 상품·합계를 임의 변경하지 않는다. complete-style-v2 활성화와 데이터/라벨 변경은 포함하지 않는다.
- 실제 소스 미리보기, 시험 공급자·격리 원장, 실제 앱 ASGI·시험 SQLite, 운영 Redis·실제 공급자 검수는 서로 구분한다. 이번 결과와 남은 시각 검수는 docs/FINAL_DEMO_READINESS_CANDIDATE_20261210.md와 출력 manifest에 기록한다.

### 25. 2026-12-10 사진 색 계열 보정 후보 — 기본 비활성·운영 미반영

- 사용자 요청에 따라 `PHOTO_COLOR_RERANK=on/off`로 사진 색 가산점 경로를 구분한다. 기본값·잘못된 값은 off다. off에서는 기존 응답·점수 경로를 유지한다. 프로세스 시작 시 설정을 읽으므로 전환에는 search 서비스의 정상 재시작이 필요하다.
- 현재 Q4는 사진 임베딩만 제공하며 품목·색의 의미 해석 응답이 없다. 후보는 흰 배경에서 분리되는 가장 큰 전경의 픽셀로 색 계열만 보수적으로 추정한다. Q4의 `photo_observation.source=local_foreground_pixels`를 기록하고 AI 이미지 해석으로 표현하지 않는다. 복잡한 배경·복수 전경·피부색 의심·혼합 색은 보정하지 않는다. 품목은 `not_observed`이며 사진 품목 필터는 아직 구현하지 않는다.
- 색 묶음·가산점·영상 처리 임계값은 `search_engine/photo_color_families.json`에서 읽는다. 등록 색과 상품명 괄호의 색이 일치하는 단일 계열만 Q6 기존 점수에 가산한다. 미해결 다색 옵션·색 충돌·정제상 색 오류는 가산하지 않는다. 다른 색을 필터로 제거하지 않는다. 문장의 포함/제외 색·조건 충돌이 있으면 사진 색 보정을 적용하지 않고 명시 조건을 우선한다. 기존 품목·가격·대상·자격 검사는 유지한다.
- 관찰·설정 해시·가산점·적용 여부를 API 응답과 trace에 보존한다. 고객은 서버 확정 값으로 ‘사진에서 읽은 조건’과 추정/미적용 안내를 본다. 화면은 점수를 계산하지 않는다. Q8 스타일 정책·코디 정책·라벨·가격을 변경하지 않는다.
- 하단 색상 견본과 흰 여백을 제거한 크롭은 검토 자료로만 제공한다. 신규 임베딩 금지에 따라 벡터 입력은 원본을 유지한다. 기존 벡터를 크롭 벡터처럼 재사용하지 않는다. 추정 색/크롭은 정확도 보장이 아니다.
- 원본 DB·운영 원장·캐시 TTL·기존 서비스와 최종 ZIP을 보존한다. exact 입력/모델/벡터 계약 및 유효 TTL이 일치하는 성공 캐시 사본만 로컬 비교에 사용하고 실제 운영 검색/전수 검증으로 확대하지 않는다. 화면·범위를 사용자가 확인하기 전 배포·운영 업로드·신규 공급자 호출을 하지 않는다.

#### 25.1 사용자 승인 후 r2 격리 검수 (운영 활성화 승인 아님)

- 사용자가 기존 5장에 생성 최대 5회·임베딩 최대 6회·재시도 0·세전 합계 $0.10의 예외를 승인했다. 별도 실험 원장에 입력·모델·프롬프트·스키마를 고정하고 실패/미확정 비용 예약까지 센다. 기존 운영 원장은 초기화하거나 한도를 늘리지 않는다. 원응답과 사용량을 검증 전에 저장한다.
- 기존 픽셀 경로 대신 후보의 A4 사진 관찰 계약은 판매 대상 1벌의 품목·주색·넥라인과 관찰 근거만 반환한다. 추천 ID나 순위·스타일 점수를 AI가 만들지 않는다. 불확실한 항목만 미적용하고 확인된 다른 항목은 사용할 수 있다. 관찰 전체 실패에는 가산과 사진 품목 필터를 적용하지 않으며, 성공한 벡터·명시 문장 조건은 유지한다. 기존 요청당 호출 상한과 검색 마감 시각을 변경하지 않는다.
- 의미 관찰을 사용할 수 있을 때 사진만의 니트/스웨터 검색은 같은 등록 품목으로 제한한다. 등록상 니트여도 판매명에 가디건이 명시되면 이 제한에서 제외한다. 문장에 다른 품목이 있으면 문장 품목이 우선이다. 벡터 후보는 최대600개, 기존 키워드 후보 최대50개를 합친 중복 제거 전 상한은650개다. 전체 카탈로그를 반환/분류한 것으로 표현하지 않는다.
- 사진 보정 후보 r2 점수는 기존 검색 점수 + 명시 색 일치0.08 또는 같은 계열0.035 + 상품명에서 확인한 넥라인 일치0.03이다. 사진과 같은 니트 품목에서 명시적으로 다른 넥라인에는 색 가산을 하지 않고, 상품 넥라인을 확인하지 못하면 색 가산만 절반으로 줄인다. 미확인을 불일치로 확정하거나 상품을 제외하지 않는다. 다른 색을 필터로 제거하지 않는다. 사용자 색 포함/제외가 있으면 사진 색 가산은0이다. 이 값은 기존 사용자 스타일 보너스0.02와 별개다.
- 보정은 `PHOTO_COLOR_RERANK`로 통제하고 기본off를 유지한다. 의미 관찰 캐시는 입력·모델·프롬프트·스키마·kind 지문으로 구분하며, 현재 검색 결과 전체 캐시는 없으므로 기존 결과 캐시를 임의 재주입하지 않는다. 사진·문장 벡터와 관찰을 실패 구간별로 기록한다.
- 두 원본/크롭 벡터를 실제 비교했으나 크롭이 모든 사례에 유리하지 않아 후보 기본 벡터 입력은 원본이다. 실험 응답 재생과 신규 운영 첫 검색을 구분한다. 새 사진 관찰 실측2.2~7.4초는 현행3초 검색 예산 안의 성공 보장이 아니며, 배포 전 제한 시간 정합성이 남아 있다.

#### 25.2 사진 보정 운영 반영 승인 — 2026-12-10

- 사용자가 r2 사진 보정의 운영 반영과 사진 요청만 최대12초·공급자 최대4회로 조정하는 범위를 승인했다. `PHOTO_COLOR_RERANK=on`이고 사진 입력이 있는 `/search`에서만 gateway와 search가 같은12초 예산을 적용한다. 응답 예약0.6초, 상위 요청의 더 짧은 마감, 재시도 시 AI 불허를 유지한다.
- 사진 관찰 A4는 최대10초와 요청 잔여 시간 중 짧은 값을 사용한다. 사진/문장 A3의 개별3초와 문장 A4의 개별5초는 유지한다. 사진+문장 최대4회는 두 임베딩·문장 해석·사진 관찰을 합한 상한이다. 캐시 적중은 새 호출이 아니며 실패도 실제 호출 원장에 센다.
- 사진 없는 검색과 flag off는 기존3초·최대3회다. 누적·일일·회원별 공급자 한도, 원장, SDK 자동 재시도 금지를 변경하지 않는다. 관찰 실패/시간 초과 때 사진 벡터와 확실한 문장 조건을 보존한다. 12초는 성공 보장이 아니라 요청 상한이다.
- 배포 역할은 search→gateway→frontend다. rec·카탈로그·발행 라벨·가격·스타일 r2·보너스0.02·complete-first-v1은 유지한다. 실제 제공 소스/이미지와 검수 결과는 별도 release manifest로 고정한다. 과거 격리 실험의5회/6회 승인을 초기화하지 않는다.
