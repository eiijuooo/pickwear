> 이 문서는 초기 구현 단계의 기록입니다. 현재 제출본 안내는 [README](../README.md)와 [현재 버전](../docs/ACTIVE_VERSION.md)을 확인하세요.

# M2 내부 검색 API

`docker compose up -d --build --no-deps search-engine`으로 8002에서 실행한다.
MinIO는 재시작하지 않는다. 9개 서비스 아키텍처는 유지하며 현재 Compose는
MinIO, 일회성 data-pipeline, 이번 search-engine을 구현한다. 나머지 서비스는
각 후속 마일스톤에서 추가한다.

서비스는 `DATA_DIR/index/current`를 한 번 읽고 해당 버전의 manifest,
items, ID 배열, 정규화 벡터, FAISS를 검증하여 메모리에 고정한다.
원천 DB나 raw 경로는 읽지 않는다. Compose에는 index/processed만 읽기 전용으로
마운트한다. current 변경의 자동 반영은 없으며 버전 전환 시 재시작한다.

## 요청과 응답

- `POST /search`: JSON `{ "query": "검정 와이드 슬랙스", "top_k": 10 }`.
  선택 필드 `target_audience`는 men/women/unisex, `image_base64`는 JPG/PNG 바이트의
  base64다. query는 최대 200자, top_k는 정수 1~200. 글이나 이미지 중 하나는 필요하다.
  이미지는 디코딩 후 5MB 이하이며 다른 필드는 거부한다. 벡터 입력 API는 없다.
- 결과는 `parsed_query`, `results`, `search_mode`, `degraded`를 포함한다.
  results에는 문자열 item_id, 상품 정보, score, score_components, vector_score,
  keyword_score, `/api/images/{item_id}?size=thumb` 형식의 image_url이 들어간다.
  이 이미지 제공 경로와 uploads 저장·upload_id, 외부 gateway는 M4에서 구현한다.
- `POST /cross-similarity`: JSON `{ "item_ids": ["001", "002"] }`.
  문자열 ID 1~200개, 중복은 제거한다. `similarities`는 유효 ID 간 중첩 코사인 행렬이다.
  `unavailable`에는 embedding_missing 또는 unknown_or_rejected_id를 기록한다.
  미보유 ID에 0의 가짜 유사도를 만들지 않는다.
- `GET /health`: 카탈로그 버전/건수, AI 비활성 상태, 모델 검증 상태를 반환한다.
  카탈로그 로딩에 실패하면 503이다.
- 모든 응답(404/405/413/422/503/500 포함)은 request_id, catalog_version, trace를 포함한다.
  아직 카탈로그를 읽지 못했다면 catalog_version은 null이다.

Q1~Q7 trace에는 실제 경과 ms, in/out, source, status가 들어간다.
Q3를 호출하지 않으면 skipped, Q4 대신 키워드를 쓰면 fallback이다.
Q6는 relaxed, joint_filter_applied, eligible을 추가한다. Q8은 실행하지 않는다.

## 검색 정책과 AI 경계

SPEC 5.4의 키워드 점수를 대체 경로의 기본 점수로 사용하고 Q6의 기존 가산을 더한다.
벡터 경로의 기본 점수는 cosine이며 종류/색상 해석 시 키워드 상위 50건을 병합한다.
키워드 전용 추가 후보의 vector_score는 0이다. 150개 후보를 먼저 만들고 Q6 조건을
적용하므로 조건에 맞는 결과가 top_k보다 적을 수 있다. 가격은 완화하지 않는다.
동점은 등록일 최신순, 같은 날짜는 문자열 ID 오름차순이다.

SPEC 3.5/5.5에 따라 soft는 점수에만, off는 필터와 속성 점수에 쓰지 않는다.
성별 soft에는 SPEC에 별도 가중치가 없으므로 새로운 가산을 만들지 않는다.
color_mismatch는 색상 신호에, l2_unmapped는 중분류 일치에 쓰지 않는다.
category_mismatch의 코디 제한은 후속 마일스톤이며 검색에서 임의로 제외하지 않는다.

종류 사전은 공통 4.3 규칙과 동의어를 재사용한다. 동음 키워드는 대분류 문맥을 먼저
사용하고, 문맥이 없으면 common/search_terms.py의 명시적 우선값을 사용한다.
상황 7종의 초기 선호/회피 사전은 의도 메타데이터만 만들며 새로운 검색 가중치를 넣지 않는다.

M4에서 common/ai_gateway.py에 A3/A4 SDK·캐시·일일/요청 상한·타임아웃을 연결했다.
Compose는 .env의 AI_DISABLED를 읽고 이번 검수는 1이다. 키 없이 텍스트는 키워드로,
이미지만 있으면503으로 응답한다. 실제 AI 호출은 요청별 ai.records/provider_calls와
Redis metrics:ai_calls/ai_result로 구분한다. health의 external_ai_calls는 OFF일 때만0이고
ON일 때는 null이며 누적 운영 카운터를 대체하지 않는다.
실행 trace 순서는 A3를 우선한 Q1/Q2/Q4/Q3/Q5/Q6/Q7이다. 요청당 공급자 시도 최대2회,
두 임베딩 후 Q3는 생략한다. X-Request-ID/X-Deadline-Unix/X-AI-Allow는 내부 게이트웨이
계약으로, 재시도는 같은 ID/마감 시각을 전달하고 AI를 추가 허용하지 않는다.
SDK는 이 서비스 파일에서 직접 import하지 않는다. 원천의 모델 버전 미확인은 유지한다.
현재 질의 실연동은 키가 없어 미확인이며 구체적인 계약은 api_gateway/README.md에 있다.

## 검증

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -X utf8 tools/m2_api_smoke.py
```

Windows 샌드박스에서 TestClient의 이벤트 루프 시작이 막히면 로컬 소켓 사용이
허용된 실행 환경에서 같은 테스트를 실행한다. 테스트 요청 중 외부 socket.connect는
차단하여 AI 호출 없이 동작하는지 확인한다. 실제 HTTP 검수 결과와 지연은
evaluation/reports/m2_api_audit.json에 저장된다.
