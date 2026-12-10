# Pickwear — 설계 명세서 

## 0. 

무신사 원천 상품 10,410건을 정규화·검증한 카탈로그를 바탕으로 검색, 개인화 추천,코디 조합을 제공한다.

**0.1 서비스 처리 흐름**

```text
                           소프트웨어 처리                                   AI 사용 범위
[수집·저장]  원천 DB 읽기 → 이미지를 객체 저장소에 저장 → 이미지 검사·썸네일
[큐레이션]  속성 정규화 → 규칙 검사로 승인·보류·제외 분류                A1 속성 붙이기(수집 때 완료된 값을 검사)
[색인]      벡터 검증 → 벡터 색인 생성 → 버전 발행                      A2 상품 이미지 → 벡터
[검색]      입력 검증 → 규칙 파서 → 벡터 검색 → 조건 필터 → 결합         A3 검색어·사진 벡터화 / A4 보조 해석
[추천]      후보 생성 → 규칙 랭킹 → 리랭크 → 탐색 슬롯                   (없음)
[코디]      슬롯 분류 → 예산 예약 조합 → 세트 점수                        (없음)
[표시]      응답 조립 + 처리 단계 기록 → 화면에 펼쳐 표시                  A5 추천 이유 문장(선택)
[운영]      이벤트 수집 → 캐시 무효화 → 밴딧 보상 → 지표 → 대시보드        (없음)
```

- 검색 요청 한 건의 AI 호출은 최대 2회이고 캐시에 있으면 0회다. 추천과 코디 요청은 항상 0회다.
- AI 키를 빼도 검색(키워드 방식)·추천·코디가 동작한다.
- 모든 응답은 어떤 단계를 거쳤는지(`trace`)를 담고, 화면이 그것을 보여 준다.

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
| NFR-02 | AI 호출 상한 | 검색 요청당 2회 이하, 추천·코디 0회 | 호출 카운터 전후 비교 테스트 |
| NFR-03 | 응답 시간 | 추천 p95 200ms 이하, 코디(검색어 없음) p95 500ms 이하 | `reports/latency.json` |
| NFR-04 | AI 출력 검증 | 스키마에 안 맞는 AI 출력은 전부 폐기하고 대체 경로 사용 | 잘못된 출력을 넣는 단위 테스트 |
| NFR-05 | 재실행 안전성 | 수집 파이프라인을 두 번 돌려도 결과와 객체 수가 같다 | 2회 실행 후 manifest 비교 |
| NFR-06 | 장애 격리 | Redis·객체 저장소·검색 엔진 중 하나가 죽어도 나머지 기능은 응답 | 컨테이너를 하나씩 내리는 테스트 |
| NFR-07 | 추적 가능성 | 모든 응답에 `request_id`, `catalog_version`, `trace` | 응답 스키마 테스트 |
| NFR-08 | 원천 보호 | 원천 DB는 읽기 전용, 이미지 수집은 초당 2건 이하 | 코드 검토, 수집 로그 |

## 2. AI 활용

AI 활용 범위는 A1~A5다. 수집 시점에 생성된 A1·A2 결과는 검증 후 사용한다. 요청 시점의 외부 호출인 A3~A5는 모두 `common/ai_gateway.py`에서 시간 제한, 출력 검증, 캐시, 호출 기록을 관리한다.

| 번호 | AI 사용 목적 | 시점 | 출력 계약 | 서비스의 검증 | 대체 동작 |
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
- 검색 요청의 실제 공급자 호출 상한은 내부 재시도를 합해 2회다. A3를 우선 실행하며 텍스트·이미지 두 임베딩에 예산을 쓰면 Q3/A4는 생략한다. SDK 자체 재시도는 끈다. 요청별 허용 지점·상한·마감 시각을 분리하며 코디에는 허용 지점 없음/상한 0을 지정할 수 있다.
- 요청별 상한과 `AI_DAILY_LIMIT`을 Redis에서 원자적으로 확인한다. Redis 장애로 공통 한도를 확인하지 못하면 실제 AI 호출을 생략한다. 캐시 키에는 모델·차원·입력 규약·입력 해시·출력 스키마를 포함한다.
- A5는 `/api/explain-results`에서만 호출하고 추천 API에서는 호출하지 않는다. 원천의 `model_and_version_verified=false`는 보존하며, 현재 질의 API 연동 검증과 과거 생성 모델 버전 검증을 구분한다.
- 누적·일일 호출 상한은 사용량 원장에 기록하며, 세션 재시작으로 누적 사용량을 초기화하지 않는다. 검색 A4는 3초의 공유 시간 중 대체 응답용 0.6초를 제외한 범위에서 시도하며, 실패 시 규칙으로 확보한 조건을 유지한다.
- A5의 `result_request_id`는 서버가 반환한 추천 근거 조회용이다. 같은 사용자·카탈로그·상품의 근거가 확인된 경우만 사용하며, 근거가 없으면 상품 요약으로 구분한다. 새 근거 계약/프롬프트는 별도 캐시 키로 구분하고 기존 캐시는 삭제하지 않는다.
- 호출부는 예외를 받으면 표의 "AI가 없을 때" 경로로 간다. 예외를 삼키고 빈 결과를 돌려주지 않는다.
- 질의 임베딩 모델은 `gemini-embedding-2`(768차원)다. 원천 상품 벡터의 과거 생성 모델에 대한 검증 상태는 3.1에 따른다.
- 프롬프트는 `common/prompts/` 아래 파일로 두고, 각 파일 옆에 출력 스키마(JSON Schema)를 둔다. 프롬프트를 바꾸면 스키마 테스트가 함께 돈다.
- A1·A2는 수집 시 준비된 결과를 받아 검증한다.

## 3. 데이터와 저장소

원천은 SQLite 파일 하나이고, 서비스는 이것을 직접 읽지 않는다. 수집 파이프라인이 사진·상품 정보·벡터를 세 저장소로 나눠 담고, 서비스는 그 세 저장소만 읽는다.

**3.1 원천 DB **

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

- 동봉 원천 벡터는 10,282건(768차원 float32), 원천 상품 중 미보유는 128건이다. 요청 모델은 `gemini-embedding-2`이며 과거 생성 모델 버전 검증 미완료 표시는 유지한다. 발행 `v20261116-0441`의 서비스 상품은 10,246건, 서비스 벡터는 10,229건, 서비스 벡터 미보유는 17건이다. 미보유 상품도 기존 키워드·속성 경로에 포함한다.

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

**3.3 저장소**

세 데이터는 크기, 읽는 방식, 바뀌는 시점이 서로 다르다.

|  | 이미지 | 상품 정보 | 벡터 |
| --- | --- | --- | --- |
| 크기 | 장당 약 0.1\~0.3MB, 전체 약 1\~3GB | 전체 수 MB | 원천 10,282 × 768 × 4바이트 = 약 31.6MB; 발행 색인 벡터 10,229건 |
| 읽는 방식 | 브라우저가 한 장을 통째로 받는다 | 조건으로 거르고 ID로 찾는다 | "가장 가까운 150개"를 찾는다 |
| 바뀌는 때 | 거의 안 바뀐다 | 속성을 바로잡거나 검사 규칙을 바꿀 때 | 임베딩 모델을 바꾸거나 상품이 늘 때 |
| 없으면 | 사진만 안 보인다 | 서비스 전체가 멈춘다 | 검색이 키워드 방식으로 내려간다 |

- **벡터와 상품 정보 분리:** 벡터 색인에서 유사한 상품 ID를 찾고, 상품 정보와 결합해 가격·대상 등 조건을 적용한다.
- **이미지와 상품 정보 분리:** 서비스는 상품 속성을 메모리에 올려 처리하고 상품 이미지는 객체 저장소에서 필요한 단위로 제공한다.
- **객체 저장소 사용:** 외부 이미지 주소의 접근성에 대비해 이미지 사본을 제공하고, 사용자 업로드의 보존 기간과 컨테이너의 접근을 저장소 API로 관리한다.
- **독립 갱신:** 임베딩 모델 변경 시 새 색인 버전을 발행하며, 기존 사진과 상품 정보를 재사용한다.
- **정합성 검사:** 저장소를 공통 `item_id`로 연결하고, `assets.status`로 이미지 상태를 기록한다. 발행 전 건수를 대조하고 색인을 버전 단위로 교체한다.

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
| `registered_at` | date | 구 발행본의 추정 필드. 새 runtime items에서 제외; 원본·구 발행본 보존, 후보·점수·정렬·설명 사용 금지 |
| `item_age_days` | int | 구 발행본의 추정 필드. 새 runtime items에서 제외; 원본·구 발행본 보존, 후보·점수·정렬·설명 사용 금지 |
| `is_new_item` | bool | 구 발행본의 추정 필드. 새 runtime items에서 제외; 원본·구 발행본 보존, 후보·점수·정렬·설명 사용 금지 |
| `is_bundle` | bool | 상품명에 세트·셋업·SET·PACK·1+1 (266건) |
| `price_checked_at` | date | 그대로 |
| `search_text` | str | `brand + name + 대분류 한글 + category_l2 + 색상 한글 + fit 한글 + season 한글`을 이은 소문자 문자열 |
| `has_image` | bool | `assets.status = ok` |
| `has_embedding` | bool | 가져온 벡터에 있는지 |
| `curation_status` | str | `approved` · `flagged` · `rejected` (4.4) |
| `curation_reasons` | list\[str\] | 검사 사유 |

`assets.parquet` 컬럼: `item_id, object_key, thumb_key, sha256, width, height, bytes, content_type, status(ok · not_found · invalid · pending), fetched_at, source_url`.

상품명의 27%가 영문뿐이라 상품명만으로는 한국어 검색어와 맞지 않는다. 그래서 `search_text`에 한국어 라벨을 붙인다.

**3.5 속성의 신뢰 수준 (`ATTR_MODE_*`)**

속성이 검증되지 않았으므로 속성마다 어떻게 쓸지를 설정값으로 둔다. 무작위 100건을 사람이 검증한 오류율로 정한다.

| 오류율 | 설정 | 쓰임 |
| --- | --- | --- |
| 5% 이하 | `filter` | 필터와 규칙에 그대로 사용 |
| 5% 초과 15% 이하 | `soft` | 필터로는 쓰지 않고 점수 가산으로만 사용 |
| 15% 초과 | `off` | 사용하지 않음 |

검증 전 기본값은 `CATEGORY=filter`, `GENDER=filter`, `SUB_CATEGORY=filter`, `COLOR_MAIN=soft`, `SEASON=soft`, `FIT=soft`다. 각 모드에서의 동작은 속성을 쓰는 장(5\~7장)에 적는다. 검증 결과는 `data/raw/human_verification.csv`로 두고 대시보드에 표시한다.

## 4. 수집·큐레이션 파이프라인

**파생 데이터 전환 설계**

기존 발행본의 상품·벡터·이미지를 재사용하는 파생 점수 전용 빌드·검증·발행 절차는 8.3에 설명한다.

원천 DB의 10,410건을 여덟 단계로 처리해 세 저장소를 채운다. 각 단계는 함수 하나이고, 다시 실행해도 같은 결과가 나오며(이미 처리한 상품은 건너뛴다), 들어온 건수·나간 건수·탈락 사유를 기록한다.

**4.1 단계**

| 단계 | 이름 | 하는 일 | 탈락·표시 | 산출물 |
| --- | --- | --- | --- | --- |
| S1 | 추출 | 원천 SQLite를 읽기 전용(`mode=ro`)으로 열어 `products`와 raw payload를 읽는다 | — | 메모리의 행 목록 |
| S2 | 이미지 저장 | 이미지를 받아 객체 저장소 `images/original/`에 넣는다 | 404는 `not_found` | `assets.parquet` |
| S3 | 이미지 검사 | 디코딩되는지, 짧은 변이 200px 이상인지 확인하고 300px WebP 썸네일을 만든다 | 깨졌거나 작으면 `invalid` | `images/thumb/`, `assets.parquet` |
| S4 | 속성 정규화 | 3.4의 컬럼을 만든다: 중분류 27종(26개 + 상의 기타), 목록화, 할인율, 묶음 표시, `search_text`, 페르소나 적합도(8.3) | — | `items.parquet`(임시), `item_persona_scores.parquet` |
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

수집 시 부여된 속성을 서비스의 규칙으로 다시 검사한다. 각 검사 결과는 `(status, reason)`으로 기록한다. `rejected`, `flagged`, `approved` 순으로 우선순위를 적용하고 확인된 사유를 모두 보존한다.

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

위 숫자는 형식을 보이기 위한 예시다. 실제 값은 실행 결과로 채워진다. 파일은 객체 저장소에 둔다.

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

내부 실행 순서는 Q1 → Q2 → Q4 → Q3 → Q5 → Q6 → Q7이다. Q3는 규칙의 빈 필드만 채우며 A3 이후 남은 호출·시간 예산에서만 실행한다. 단계 번호는 기존 계약을 유지한다.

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

검색어를 소문자로 바꾸고 아래 순서로 읽는다. 읽은 부분은 검색어에서 지우고, 끝까지 남은 것이 `residual`이다.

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

**보조 해석(Q3)의 계약**: 입력은 `residual`과 허용 값 목록이다. 출력은 `{categories_l2[], colors[], season, fit, preferred_terms[], avoid_terms[]}`이고 값은 허용 목록 안에서만 고를 수 있다. 목록 밖의 값은 버린다. 규칙이 이미 채운 필드는 덮어쓰지 않는다. 결과는 검색어 해시로 7일 캐시한다.

**5.4 벡터 검색과 키워드 검색 (Q5)**

- 벡터 검색: 검색어 벡터(이미지도 있으면 두 벡터의 평균을 정규화)와 상품 이미지 벡터의 내적 상위 150개. 상품 벡터는 이미지에서만 만들어졌으므로 글과 사진을 비교하는 검색이다.
- 키워드 검색(대체 경로): `search_text`에 대해 `점수 = 2 × (종류 일치) + 1.5 × (색상 일치) + 1 × (검색어 토큰이 포함된 수)`. 상위 150개, 동점은 문자열 `item_id` 오름차순.
- 벡터가 없는 상품은 벡터 검색에 나오지 않는다. 파서가 종류나 색상을 읽었으면 키워드 검색 상위 50개를 후보에 합친다(`vector_score = 0`).

**5.5 조건 필터와 정렬 (Q6)**

1. 남기는 조건: `curation_status`가 `rejected`가 아님. `gender`가 요청 대상 또는 unisex(`ATTR_MODE_GENDER=filter`일 때). 가격이 `price_min`\~`price_max` 안. 계절 포함(`ATTR_MODE_SEASON=filter`일 때).
2. **구현 예정**인 개정 정책에서는 명시된 filter 조건을 자동 완화하지 않는다. 결과 부족과 선택 가능한 조건 변경을 반환하고, 사용자가 수정한 조건으로 다시 요청한다. soft/off 의미는 유지한다. 개정 당시 코드는 계절→성별 순으로 조건을 자동 완화한다. 가격·서비스 제외는 완화하지 않는다.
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

## 6. 추천 파이프라인

개인화 추천은 다섯 단계이고 AI를 부르지 않는다. 구매 이력과 인기도가 없으므로 개인화 신호는 온보딩 페르소나, 세션 클릭, 검색어 조건, 밴딧 보상 네 가지다. 표의 ‘담당 모듈’은 각 기능의 코드 위치를 가리킨다.

| 단계 | 이름 | 하는 일 | 담당 모듈 |
| --- | --- | --- | --- |
| R1 | 페르소나 반영 | 페르소나 비율로 관심 카테고리 하한과 가중치 4종을 정한다 | `recommend_service.py` |
| R2 | 후보 생성 | 신호별 점수를 누적해 후보 P개를 만든다 | `candidate_service.py` |
| R3 | 규칙 랭킹 | 후보 점수와 페르소나 적합도를 합쳐 순위를 매긴다 | `ranking_service.py` |
| R4 | 리랭크 | 가격·다양성으로 미세 조정하고 다양성 가드를 적용한다 | `rerank_bridge.py` |
| R5 | 탐색 슬롯 | 낯선 상품을 정해진 자리에 끼워 넣고 노출을 기록한다 | `rerank_bridge.py`, `bandit_store.py` |

**6.1 입력**

`top_n`(1\~100, 기본 10), `recent_clicks`(최신순), `session_interest`{카테고리: 점수}, `preferred_terms`, `avoid_terms`, `persona_hint`, `persona_scores`{페르소나: 점수}, `target_audience`(all·men·women), `preferred_fit`(선택), 가중치 4종(각 0.0\~5.0, 선택).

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
| color_point | 1.4 | 1.0 | 0.8 | 0.8 |

표에 없는 키는 1.0으로 본다. 유효한 페르소나 비율이 없고 가중치도 생략됐다면 가중치 4종은 모두 기본값 1.0이다. 명시적으로 전달한 0도 덮어쓰기 값으로 유지한다.

**6.3 R2 후보 생성**

후보 풀 크기 `P = max(75, int(top_n × 1.5))`, 신호별 조회 한도 `L = 2P`. 인덱스(`category_l2_to_ids`, `category_l1_to_ids`, `color_to_ids`, `brand_to_ids`)는 시작 시 문자열 `item_id` 오름차순으로 만든다. ID는 재현 가능한 동점 기준일 뿐 출시일 대용이 아니다. 신상품 가산은 제거한다.

콜드 스타트는 R1의 관심사 하한 주입 전 원래 입력의 클릭·관심사·검색어 용어가 모두 없는지로 판정한다. 콜드 스타트면 `persona_fit` 상위 P개를 `candidate_score = persona_fit`로 반환하고 이유는 `cold_start_persona`다. 페르소나도 없으면 문자열 `item_id` 오름차순 P개다.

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
| 11 | 클릭한 상품 제거 | 가산 없음 | — |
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

- 이유 코드: 기본 `mab_exploration`, UCB 점수가 0보다 크면 `bandit_reward_exploration`. 두 경우 모두 `is_exploration = True`.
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

 기존 조합 점수식·예산 예약·최소 상품2개 정책은 유지한다. 따라서 bottom+outer도 가능하다. top+bottom 필수안은 사용자 결정 전에는 적용하지 않는다. 고정outer/no 충돌은 묵시 조건 변경 대신 명시 선택으로 해결하도록 계약을 개정한다. 새 문맥별 풀·서버 고정 슬롯 검사·409 만료 응답은 **구현 예정**이다. 현행 7.8의 min_required 계산은 템플릿 모든 슬롯 최저가 합인 반면 조합은 슬롯 생략을 허용하므로 이를 전체 가능한 조합의 정확 최소값이라 확대하지 않는다. 새 정책의 최소 예산은 상호 제약까지 증명 가능할 때만 반환하고 그렇지 않으면 null과 원인을 반환한다.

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

입력: `budget`(원), `set_count`(1\~5, 기본 3), `query`(선택), `target_audience`, `season`(spring·summer·fall·winter, 선택), `include_outer`(auto·yes·no, 기본 auto).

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
2. 풀이 3개 미만인 슬롯은 카탈로그에서 15개가 될 때까지 보충한다. 보충 상품은 7.2의 6번 조건을 만족해야 하고 원점수는 0.12다. 보충 순서는 사용자의 `persona_fit` 내림차순, 페르소나가 없거나 동점이면 문자열 `item_id` 오름차순이다.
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

예산 예약은 가격이 높은 상품을 먼저 선택해 나머지 슬롯의 최소 구성 비용이 남지 않는 상황을 줄인다.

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

## 8. 사용자 조건·프리셋·페르소나 (개정)

**8.1 조절 항목과 적용 범위**

세 단계는 조건 정하기 → 기준 옷 찾기 → 코디 완성하기다. 기본값으로 바로 진행한다. UI 단계를 API 접근 전제조건으로 만들지 않는다.
동적 문항은 핏·색·가격 세 종류이며 쇼핑 대상은 별도 조건이다. 기존 newness 문항과 freshness 가중치는 삭제한다.

| 위치 | 항목·값 | 기본값 / API 적용 |
|---|---|---|
| 1 기본 | 대상 all/men/women | all. 상품 unisex는 men/women에도 포함 |
| 1 기본·3 | 전체 코디 예산 | 200000원. budget; 단품 가격 조건과 다름 |
| 1 기본 | 빠른 추천 기준 | default. 서버 metadata presets |
| 1 고급·공통 서랍 | fit/color/price, 선택 자유 입력, 동적 비율 | any/빈 문장/서버 기본비율. 문항 분석은 명시 행동 |
| 1 고급 | personalization/price/diversity/exploration_weight | 각0..5; PROFILE 혼합, 명시0도 유효 |
| 2 | 문장·사진·혼합 검색 | query/image_base64. 작성 중 입력과 적용 입력 분리 |
| 2 | 검색 개인화 강도 | 0..1 기본0.7; 추천 가중치와 별개 |
| 2 | 결과 수·정렬 | 화면12, 추천 top_n / 검색 top_k. 같은 응답의 두 목록 전환 |
| 3 | 세트 수·계절·아우터 | 3(1..5), null, auto; set_count/season/include_outer |
| 3 | 기준 옷·해제·교체·더 보기 | anchor_item_id / outfit_context_id, 문자열 ID |

코디에 직접 전달되지 않는 수동 추천 가중치를 코디 계산 조절로 표시하지 않는다.

| 프리셋 | 비율(나머지0) | personalization / price / diversity / exploration |
|---|---|---|
| default 기본 추천 | practical35/basic25/value20/trendsetter20 | 1.32 / 1.415 / 0.86 / 0.645 |
| price_first 가격 우선 | value100 | 1.2 / 2.2 / 1 / 0.5 |
| basics_first 기본템 우선 | basic100 | 1.7 / 1 / 0.4 / 0.2 |

이 표는 현재 PROFILE에서 freshness만 제외한 혼합값이다. 프리셋은 비율 교체·가중치 override 초기화만 한다. 대상·핏·예산은 유지한다. 직접 비율 편집은 custom으로 전환하고 명시 가중치는 유지한다. 대상/핏 편집은 비율을 초기화하지 않는다. 분석 적용은 명시적으로만 한다. 이름·색·설명·비율·기본값은 registry와 /api/personas에서 공급한다.

**8.2 유형과 상품 규칙**

기존 내부 키와 비율은 보존하고 의미 변경을 안내한다. 아래 새 레지스트리 규칙은 **구현 예정**이며, 개정 당시 파일은 기존 정책을 사용한다. 개수를 처리 코드에 고정하지 않는다.

| 키 | 이름 | 뜻 | 관심 카테고리 `INTEREST` | 상품 적합도 규칙 (만족할 때마다 +1) |
| --- | --- | --- | --- | --- |
| trendsetter | 오버핏·워크웨어 선호형 | 표시된 오버핏과 지정 품목 선호 | outer 8, 카고/워크 6, 윈드브레이커 6 | `fit = over` · `category_l2`가 카고/워크, 윈드브레이커, 레더 재킷 |
| practical | 실용형 | 어디에나 입기 쉬운 무난한 옷 | top 8, pants 8, 슬랙스 5 | 색상이 black·gray·navy·white·beige·ivory · `season` 3개 이상 · `fit = regular` |
| value | 가격·할인 선호형 | 같은 종류 안에서 싼 옷, 할인 폭이 큰 옷 | top 9, pants 7 | `category_l2` 내 가격 하위 30% · `discount_rate ≥ 0.30` |
| basic | 기본템 선호형 | 티셔츠·데님 같은 기본 아이템 | top 9, pants 9 | `category_l2`가 티셔츠, 데님, 슬랙스, 맨투맨/스웨트셔츠, 후드집업 · 상품명에 베이직, 에센셜, 무지, 기본, 스탠다드, 플레인, 솔리드(영문 표기 포함) 중 하나(574건) |
| quality | 소재·가격 선호형 | 표시 소재와 상대 가격대 선호; 실제 품질 보장 아님 | outer 8, 코트 5, 니트/스웨터 5 | `category_l2` 내 가격 상위 30% · `material`에 wool, cashmere, leather, linen, alpaca 중 하나 |
| color\_point | 컬러 포인트형 | 색이 있는 옷, 배색이 들어간 옷 | top 9, 니트/스웨터 5 | 색상이 red·pink·purple·yellow·mint·orange·green·skyblue·wine(1,031건) · `color_sub`가 있음(1,644건) |

**8.3 상품 적합도와 전환**

유효 규칙마다 +1, 각 유형에0.1 보정 후 전체 합1 정규화를 유지한다. trendsetter의 new_item 규칙을 제거하면 모든 유형의 정규화 값이 달라진다. 새 item_persona_scores 및 centroid·룰 집계가 필요하다. 원본/구 발행본은 보존한다.
기존 발행 items·유효 벡터·이미지·색인은 바이트 보존하고, 새 registry snapshot/hash와 새 정책/카탈로그 폴더를 만든 뒤 정합성 검증·원자 발행해야 한다. 현재 run_catalog는 raw에서 S4~S8을 재실행한다. 발행본 기반 파생 점수 전용 모드는 **구현 예정**이다.
구 사용자 비율의 키는 보존하며 변경된 의미/registry version과 needs_review를 안내한다. newness/freshness는 새 계약에서 거부하고 구 상태는 삭제하지 않는다.

**8.4 명시 분석과 확정 저장**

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

| 페르소나 | 키워드 |
| --- | --- |
| trendsetter | 오버핏, 카고, 윈드브레이커, 레더 |
| practical | 실용, 출근, 편한, 활용, 미니멀, 데일리, 무난 |
| value | 가성비, 할인, 세일, 저렴, 가격 |
| basic | 기본, 베이직, 무지, 심플, 꾸준 |
| quality | 소재, 품질, 고급, 오래, 울, 캐시미어 |
| color\_point | 색, 컬러, 포인트, 화사, 파랑, 빨강, 핑크 |

문항 점수와 키워드당+18, 합100 정규화·오차 최고값 배분, 합0 기본비율은 유지한다. 신상·유행은 출시 추정에 사용하지 않고 지원하지 않는 조건으로 알린다. 출시 미지원 원문 범위는 보존하되 키워드/선호 가산이나 A4 조건으로 다시 적용하지 않는다. 나머지 의미 토큰은 유지한다.
A4는 명시 분석의 자유 입력이 규칙에 매칭되지 않을 때만 시도한다. registry의 유효 키·0..100 정수·합100 검증 후 문항 점수와 평균한다. 실패는 rule이며 성공만 rule+ai다. 기본값 사용을 취향 확정으로 저장하지 않는다.
현재 onboarding 생략은 기본값이며 PATCH가 아니다. 현재 select는 user별 pending을 읽는다. 새 select는 commit_kind=ratios/preferences/preset/analysis로 구분하고 ratios는 pending을 읽지 않는다. preferences_patch 생략=유지, all/any=명시 해제. analysis_id는 user/context/revision/hash/policy/만료를 검증한다.
 preference_version CAS·edit_revision·save_id로 역순 저장과 다른 탭 경합을 거부한다. 400ms 저장과 Next는 동일 최종 저장 promise를 공유한다. 저장 충돌은 409, 잘못된 입력은 422, Redis 장애로 저장에 실패하면 503(`stored: false`)을 반환한다.

## 9. 아키텍처와 장애 대응

상시 실행 서비스 9개와 별도 데이터 파이프라인 작업으로 구성한다. 구성 요소별 장애 대응은 9.4에 정의한다.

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

**9.2 주요 설정**

| 항목 | 설계 기준 |
| --- | --- |
| 검색 속성 모드 | 상품 대분류·중분류·대상은 `filter`, 대표 색상·계절·핏은 `soft`. 조건을 적용하는 방식은 3.5와 5.5에 따른다. |
| AI | Gemini 제공자를 사용한다. 질의 임베딩은 `gemini-embedding-2`, 생성 모델은 `gemini-3.1-flash-lite`의 최소 추론 설정이다. 호출 제한과 대체 경로는 2장에 정의한다. |
| 추천·코디 | 규칙 랭커 사용, 탐색 비율 0.6, UCB 계수 0.35, 색 조화 가중치는 기본 0으로 설정한다. |
| 평가·운영 | 상태 점검 주기는 60초다. 평가 자동 실행 여부와 부하 파라미터는 운영 환경별로 설정한다. |
| 접속·자격 정보 | 서비스 주소·접근 허용 범위와 키는 환경별 설정으로 관리한다. |

**9.3 주요 디렉터리**

| 디렉터리 | 역할 |
| --- | --- |
| `common/` | 공통 스키마, 상품 분류·검색어 사전, AI 호출과 처리 단계 기록 |
| `data_pipeline/` | 상품 데이터를 수집·정제하고 검증한 카탈로그와 검색 색인을 발행 |
| `search_engine/` | 검색 조건 해석, 키워드·벡터 검색과 결과 필터링 |
| `rec_models/` | 추천 후보 생성, 점수 계산, 재정렬과 탐색 상품 선택 |
| `api_gateway/` | 외부 API, 사용자 설정·이벤트 처리, 코디 조합과 교체 |
| `persona/` | 추천 유형과 기본 설정 정의 |
| `frontend/` | 고객용 사용자 설정, 옷 찾기, 코디 화면 |
| `dashboard/` | 관리자용 카탈로그·평가 지표·운영 상태 화면 |
| `ct_pipeline/` | 서비스 상태 점검과 평가 재실행 |
| `simulator/` | 합성 사용자 행동 이벤트 생성 |
| `evaluation/` | 평가 실행, 평가용 데이터와 결과 보고서 관리 |
| `data/` | 상품 원천 자료·정제 데이터·검색 색인 보관. 원천 자료는 수집 파이프라인에서만 읽음 |

**9.4 장애 대응**

| 무엇이 멈추면 | 대체 동작 | 응답에 남는 표시 |
| --- | --- | --- |
| AI 임베딩(A3) | 검색어가 있으면 키워드 검색. 사진 단독 요청은 503과 원인 안내 | 검색어 대체 시 `source = fallback, search_mode = keyword` |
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

아래 표는 기존 API 경로와 개정된 요청·응답을 함께 설명한다. v2에서 추가하는 필드와 동작은 **구현 예정**이다. v2 select는 contract_version, commit_kind, base_preference_version, edit_context_id, edit_revision, save_id가 필요하다. analysis_id 없는 pending 확정은 금지한다. v2 swap은 outfit_context_id/set_id가 필요하다. 관리자·평가 등에도 UI 단계 순서를 강제하지 않는다.

| 메서드와 경로 | 주요 입력 | 하는 일 |
| --- | --- | --- |
| POST `/api/onboarding` | user\_id, target\_audience, fit\_pref, color\_pref, price\_pref, description(선택), 편집 문맥/개정 | 동적 registry 점수 분석(8.4), analysis_id로 10분 보관 |
| POST `/api/onboarding/select` | user\_id, commit_kind, 편집/CAS/멱등 필드, kind별 payload | 해당 입력만 원자 확정, feature/preference version 증가 |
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
| `user:{id}:persona_scores` | hash | 30일 | registry 키별 비율 |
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

개정 정책은 현재6탭과 모든 관리 기능을 유지하며 신상품 조절만 삭제한다. A/B는 네 가중치 계약과 동일 피처/밴딧 snapshot을 사용한다. 새 정책·registry·slot policy·평가셋 버전을 보고서에 기록하고 구 정책 점수를 개선율로 직접 합치지 않는다. Coverage 원천10410/서비스10246 분모는 구분한다. 1−Jaccard는 취향 정확도가 아니다. 검색30개 초안은 팀 승인·대응 질의 벡터가 확인되지 않은 상태이며 정식 정확도로 표시하지 않는다. CT/시뮬레이터는 자동 정책 튜닝이나 학습을 수행하지 않는다.

대시보드는 "서비스가 지금 어떻게 돌고 있는가"와 "파이프라인이 데이터를 어떻게 걸렀는가"를 숫자로 보여 주는 화면이다. Streamlit으로 만들고 gateway의 관리용 API와 `evaluation/reports/`의 JSON을 읽는다. 둘 다 gateway를 통해서만 읽는다.

**11.1 탭 6개 **

| 순서/탭 | 기존 요소의 이동과 표시 | API |
| --- | --- | --- |
| 1 데이터 파이프라인 | 기존 파이프라인 전체: 집합별 상품/벡터, S1~S8 단위, 큐레이션, 사람 검증, flagged 페이지 | admin/catalog, catalog/flagged |
| 2 검색 | 기존 검색 지표: 조건 일치 MRR/HitRate@10, 검토 상태/미측정 사유. 지연은 지표 탭으로 안내 | admin/reports/search |
| 3 추천·페르소나 | 추천 입력/상품/모든 점수/trace + 온보딩 규칙/최종 비교·대표 수·규칙별 수 | admin/recommend-preview, onboarding-compare, catalog, personas |
| 4 코디 | 기존 코디 모든 입력/생성/고정/교체/대안/점수/trace. 세트·슬롯별 제외 목록 | budget-set, outfit/swap, events |
| 5 지표 | 기존 추천·코디 지표 및 검색 지연 + A/B 전체 정보 | admin/reports/recommendation,outfit,latency,ab |
| 6 운영 | 기존 CT 맨 위, 라이브 지표/최근 이벤트 가운데, 밴딧 상위 하단 | admin/ct,stats,events/recent,bandit/top |

대시보드는 요약, 결과, 상세 표·trace 순서로 구성하며 응답 원문을 다운로드할 수 있다. 활성 탭만 조회한다. 페르소나 표현, 상품 이미지, 점수와 처리 기록은 Gateway API를 통해 제공한다. 인증 정보와 내부 서비스 주소는 브라우저에 전달하지 않는다.

벡터 보유율은 원천/서비스 각각 같은 집합 분자·분모로 계산한다. 50% 미만은 표시용 주의 배지이며 ATTR_MODE나 서비스 정책을 바꾸지 않는다. 상품·이미지·벡터·이웃 행을 섞은 전환율은 계산하지 않는다. 사람 검증 자료가 없으면 unverified/null이며 오류율0으로 대체하지 않는다. 대표 상품은 서비스 상품별 최대 적합도이며 동률을 각 페르소나에 집계한다. 규칙 해당 수는 원천 전체 집합이다.

**11.2 평가 지표**

추천은 구매·클릭 정답이 없어 Coverage, 다양성, 반응도 등으로 평가한다. 검색 적합도 측정에는 별도의 사람 검토 평가셋을 사용한다. `evaluation/run_eval.py`는 평가 결과를 JSON으로 남긴다.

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

A/B는 A의 네 가중치를 모두 1로 두고, B는 같은 값에서 `exploration`만 0으로 바꿔 탐색 슬롯의 효과를 비교한다. R2 후보의 커버리지 탐색은 유지한다. 같은 200개 시나리오·카탈로그·시드·밴딧 스냅샷으로 Coverage@50, 다양성@10, 페르소나 반응도를 평가한다. 반응도는 페르소나 쌍별 상위 20개 목록을 비교한 평균이며, 평가 조건과 실행 결과를 함께 보존한다.
지연 목표: 추천/검색/개인화200ms, 검색어 없는 코디500ms, 교체100ms. AI 포함 여부/응답 캐시/중간 캐시/표본/환경을 함께 표시한다. 과거 실패를 다른 회차와 혼합해 숨기지 않는다. 초안 검색은 정식 정확도나 사진 품질 검증이 아니다.

**11.3 CT 파이프라인 (`ct_pipeline/monitor.py`)**

CT는 서비스 상태 점검과 평가 재실행을 담당한다.

- 60초마다 `/health`와 Redis 지표를 읽는다.
- 경보 조건: 지연 p95가 300ms 초과, 캐시 적중률 20% 미만, AI 실패율 30% 초과, `catalog:image_errors`가 50건 초과. 경보는 `ct:alerts`에 쌓고 대시보드가 보여 준다.
- 이벤트가 10,000건 늘 때마다 `ct:model_version`을 올리고, `CT_RUN_EVAL=1`이면 `run_eval.py`를 다시 실행한다.

CT 버전은 catalog_version과 별개 논리 버전이다. 마지막 완료 평가만 완료 시각으로 표시하고 null은0으로 바꾸지 않는다. 경보 목록 수는 보존된 최근 경보 수이며 전체 장애 수가 아니다. 운영 CT_RUN_EVAL=0은 개편으로 변경하지 않는다.

**11.4 시뮬레이터 **

- 가상 사용자 1,000명을 6개 페르소나에 고르게 배정하고 온보딩 → 추천 → 클릭 → 코디 요청을 반복한다.
- 클릭 확률은 상품의 그 페르소나 적합도에 비례한다(상위 노출일수록 가중).
- 가상 사용자 트래픽은 부하 측정과 운영 화면 검증에 사용한다. 실제 사용자 행동 기반 평가의 정답으로는 사용하지 않는다.
- `SIM_RPS`(기본 5)와 `SIM_DURATION_SEC`으로 속도와 길이를 정한다.

화면 흐름(12장)에 맞춰 아래를 함께 반영한다.

- 시뮬레이터: 가상 사용자 흐름에 "추천에서 옷 하나를 골라 고정 코디 요청 → 슬롯 교체 1\~2회"를 넣는다.
- 코디 유효율(11.2): 옷을 고정한 요청과 고정하지 않은 요청을 따로 집계한다. 고정 요청에서는 "고정 상품이 모든 세트에 들어 있다"가 유효 조건에 추가된다.
- 대시보드 코디 플레이그라운드: 고정 상품 ID 입력칸과 슬롯 교체 시험 버튼을 둔다.
- 라이브 운영 탭: 이벤트 수에 `outfit_pick`을, 지연 표에 `/api/outfit/swap`을 포함한다.

## 12. 고객 프런트 — 세 단계 진행 상태 

이 장의 세 단계 진행 흐름이다.

React/Vite/TypeScript와 현재 API 클라이언트·reducer·user_id를 유지한다. 기존 색·서체·카드·오른쪽 취향 서랍을 보존한다. 별도 서버나 세 URL을 요구하지 않는다.

**12.1 조건 정하기**: 대상·전체 코디 예산·프리셋을 먼저, 문항·비율·4가중치·명시 분석을 접힌 고급 설정에 둔다. 기본값으로 진행 가능하다. 조건 변경은 자동 저장만 하며 결과를 함께 생성하지 않는다.

**12.2 기준 옷 찾기**: 적용 조건을 표시하고 입력 없는 추천 또는 유효한 검색 결과를 복원한다. 문장/사진/혼합은 제출 입력으로 구분한다. draftQuery와 appliedQuery를 분리한다. 상품 카드의 주 행동은 “이 옷으로 코디”, 보조는 “상품 보기”. 기준 옷 없는 코디도 유지한다. 검색 제출은 검색만, 이유 버튼은 A5만 실행한다.

**12.3 코디 완성하기**: 기준 옷·전체 예산·추천 기준 → 코디 조건 → 상품별 예산 막대/범례/85%선 → 실제 반환 세트 탭(합계·점수) → 상품/교체 → 분해/trace. 고정 해제·모든 슬롯 anchor·더 보기·부족 후 복구를 유지한다. 세트/문맥/슬롯별 제외 목록을 분리한다. 고정 슬롯은 화면과 서버 모두 교체 금지다.

**12.4 저장·이동**: 400ms debounce와 Next flush/await를 공유한다. 중복 클릭은 같은 전이 token을 쓴다. 성공과 실패 모두 최신 revision에만 반영한다. 다른 탭 CAS 충돌은 최신 불러오기/명시 재적용으로 해결한다. Abort는 서버 쓰기 취소가 아니다. history에는 stage/resultKey만 저장한다. 사진 재선택과 결과 복원/재검색을 구분한다.

**12.5 표시**: 상품·점수·합계·시간·처리 건수는 API 실값이다. 단품 가격과 전체 예산을 혼동하지 않는다. AI/캐시/규칙/템플릿과 cache_origin을 구분한다. A3 성공+A4 timeout을 키워드만 실행한 것으로 표시하지 않는다. 실제 순위 차이를 약2초 표시하며 모든 편집에 순위 변화를 강제하지 않는다. 이미지 오류 이벤트 중복 방지와 outfit_pick 실패 후 코디 계속을 유지한다.

**12.6 접근성/수용**: 390px 넘침·키보드·Escape·포커스 복귀·자유 입력 포커스 유지. 좁은 뷰포트와 실물 모바일은 별도 증거다. 로딩/실행 전/정상 빈 결과/저장 실패/사진 단독503/대체 응답을 구분한다.

**12.7 상태 규범**: 기존 useReducer 확장. draftQuery/appliedQuery, pendingPreferences/confirmedPreferences, preference_version/feature_version, resultKey/dependencies, edit_context_id/edit_revision/save_id, analysis_id, outfit_context_id/activeSet/seenBySlot를 구분한다.

## 13. 구현 단계와 수용 기준

다음 표는 개정 정책의 검증 항목이다. 해당 조건을 적용한 별도 실행 회차에서 확인한다.

| 개정 대상 | 추가 수용 기준(향후 실행) |
|---|---|
| 파생 데이터/M1b | 신상품 관련3필드 제외, 전체 persona 재정규화, registry snapshot/policy 일치, 원본 벡터·ID·이미지 바이트 보존, 실패 시 current 보존 |
| 검색/M2 | 동일점수 ID 동점 기준, 명시 hard 조건 자동완화 없음, 신상 원문·불지원 안내, 충분한 원후보 재사용 및 범위 보존 |
| 추천/M3 | 4weights, 날짜/newness만 다른 통제 데이터에서 후보·점수·순위 불변; 클릭 최근성·UCB 유지 |
| 저장/M4 | ratios pending 비참조, all/any 해제, CAS/역순/다른탭 충돌, 기본값을 확정으로 저장하지 않음 |
| 코디/M5 | 서버 anchor 보호·문맥분리·단일슬롯·중복제외·예산복구. top+bottom 필수성은 선택된 slot policy로 별도 판정 |
| 평가/관리/M6·M7 | 모든6탭·실측분모·null·정책 라벨·인증·격리 A/B/CT/합성 이벤트 유지 |
| 프런트/M8 | 기본값1→2→3, 400ms와Next중복0, stale 성공/실패 무시, 유효복귀호출0, 실제순위2초,390px/포커스 |
| 통합/M9·배포 | 코드·계약·registry·파생본·현재정책 일치, 구필드422와 이관안내, rollback·AI OFF/호출원장 보존 |

p95 목표는 변경하지 않으며 소수 요청 성공으로 성능 통과를 대신하지 않는다.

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

## 14. 검증 범위와 설계 한계

**14.1 남은 검증**

| 항목 | 확인 범위 |
| --- | --- |
| 상품 속성 | 속성별 100건 표본을 사람 검토하고 오류율에 따라 필터·점수 가산·미사용 모드를 결정한다. |
| 벡터 호환성 | 원천 벡터 10,282건, 서비스 벡터 10,229건의 연결 현황을 확인했다. 과거 생성 모델 버전과 현재 질의 벡터의 의미적 호환성은 별도 검증 대상이다. |
| 검색 품질 | 사람 검토 평가셋과 대응 질의 벡터를 준비해 키워드·벡터·결합 검색의 정식 적합도를 평가한다. |

**14.2 설계 한계와 대응**

| 한계 | 영향 | 대응 |
| --- | --- | --- |
| 상품 벡터 일부 미보유 | 일부 상품은 벡터 검색에서 조회되지 않음 | `has_embedding`으로 구분하고 키워드·속성 경로에서 사용한다 |
| 속성 오류율이 높음 | 필터가 맞는 상품을 버리거나 틀린 상품을 통과시킴 | `ATTR_MODE`를 soft나 off로 내린다. 큐레이션에서 색상·종류 불일치 표시 |
| 외부 이미지 링크 만료 | 상품 이미지가 표시되지 않을 수 있음 | 이미지를 객체 저장소에 보관한다. 수집 실패는 4.4의 제외 기준으로 처리하고 사유를 manifest에 남긴다 |
| 규칙 기반 취향 적합도 | 실제 사용자 선호를 직접 측정한 값은 아님 | 적용 규칙과 점수를 표시하고, 사용자 평가를 통해 결과를 검토한다 |
| 이미지 유사도 기반 어울림 점수 | 시각적 조화를 제한적으로 반영 | 슬롯 제약과 색 조화 설정을 적용하고, 실제 착용 의향은 별도로 평가한다 |
| 가격 확인 시점 차이 | 현재 판매가와 차이가 날 수 있음 | 확인 날짜와 판매처 링크를 표시한다 |
| 판매량·리뷰 정보 부족 | 외부 구매 인기 추정의 한계 | 서비스 내 노출과 클릭을 별도 관측 지표로 사용한다 |

## 15. 배포 구조와 접근 제어

**15.1 서비스 기동과 데이터 보존**

| 항목 | 내용 |
| --- | --- |
| 상태 확인 | 역할별 healthcheck: catalog API는 /health, Streamlit은 _stcore/health, Redis ping, MinIO readiness, CT/simulator heartbeat, frontend HTTP |
| 시작 순서 | `depends_on`에 `condition: service_healthy`. redis·minio → search-engine·rec-models → api-gateway → frontend·dashboard |
| 재시작 | `restart: unless-stopped` |
| 볼륨 | `minio_data`(이미지), `redis_data`(상태), `./data`(파이프라인 산출물, 읽기 전용으로 마운트), `./evaluation/reports` |
| 시작 시 검사 | 카탈로그를 읽는 gateway/search/rec만 current·manifest·산출물 정합성을 검사한다. Redis/MinIO/화면/worker는 각 역할 준비 상태를 검사하며 순환 의존성을 만들지 않는다 |
| 로그 | 표준 출력에 한 줄 JSON. `request_id`를 포함해 서비스 간 추적이 되게 한다 |

마운트 권한: gateway/CT의 processed/index는 ro, gateway reports는 ro, CT reports만 rw. dashboard는 파일/Redis/MinIO 직접 접근 없이 gateway API만 사용한다. 사람 검증 artifact는 실제 제공 시 gateway에 개별 ro 마운트한다. 상시9서비스와 수동 data-pipeline 구성을 유지한다.

**15.2 서비스 공개 범위**

- nginx에서 빌드된 고객 화면을 제공하고, 같은 출처의 `/api/` 요청을 API Gateway에 전달한다.
- 상품 이미지는 Gateway의 `/api/images/{id}` 경로를 사용한다.
- 검색·추천 엔진, Redis, MinIO와 Gateway의 내부 포트는 내부 네트워크에서 사용한다.
- 배포 단계에서는 검증한 상품 정보·벡터 색인·이미지 묶음을 이관하고, 버전과 산출물의 정합성을 확인한다.

**15.3 인증과 비밀값 관리**

- `.env`는 저장소에 올리지 않는다. `.env.example`에는 키 이름만 둔다.
- 관리용 API(`/api/admin/*`)는 `X-Admin-Token` 헤더가 `ADMIN_TOKEN`과 같을 때만 응답한다. 대시보드가 이 토큰을 가진다.
- AI API 키는 Gateway와 검색 엔진의 서버 환경에서 사용한다. 운영 환경별 호출 상한과 규칙 기반 대체 응답을 적용한다.
- 사진 업로드는 5MB 이하의 jpg·png만 받고(5.1), uploads/ 아래 파일은 7일 뒤 지운다(3.2).
- 고객 사이트는 HTTPS와 사이트 인증으로 접근을 제한한다. 관리자 기능은 별도 인증을 사용한다. 상품 정보와 이미지는 소스의 사용 조건에 따라 공개 범위를 정한다.

**15.4 배포 수용 기준**

| 수용 기준 |
| --- |
| 새 환경에서 코드와 데이터 묶음으로 서비스를 실행할 수 있음 |
| 서비스 재시작 후에도 이미지와 색인이 보존됨 |
| `smoke_test.sh`와 `smoke_test.sh --no-ai`가 통과 |
| 외부에서 접속했을 때 화면과 `/api/`만 열려 있고, Redis·MinIO·내부 서비스 포트는 닫혀 있음 |
| `.env` 없이는 시작하지 않고, 저장소에 비밀값이 없음 |
