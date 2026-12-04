> 이 문서는 초기 구현 단계의 기록입니다. 현재 제출본 안내는 [README](../README.md)와 [현재 버전](../docs/ACTIVE_VERSION.md)을 확인하세요.

# M3 내부 추천 API

`docker compose up -d --build redis rec-models`로 실행한다. 추천은 8003이며 기존
8002 검색 엔진과 MinIO를 재시작하지 않는다. 데이터는 published index와 processed의
읽기 전용 마운트로 제공한다. 레지스트리는 이미지에 포함된 설정 파일이다.
9서비스 아키텍처 중 현재 minio/redis/search-engine/rec-models가 상시 실행되고,
data-pipeline은 일회성 프로필이다. 나머지는 후속 마일스톤에서 구현한다.

## 내부 계약

`POST /recommend` JSON 예:

```json
{"user_id":"u1","top_n":20,"recent_clicks":[],"persona_scores":{},"target_audience":"all"}
```

user_id 필수, top_n 정수 1~100(기본10), recent_clicks는 최신순 문자열 ID 목록이다.
선택 필드는 session_interest, preferred_terms, avoid_terms, persona_hint, persona_scores,
target_audience(all/men/women), preferred_fit(slim/regular/over)다.
명시 가중치는 personalization_weight, price_weight, diversity_weight,
exploration_weight로 전달하며 각각 0~5다. 생략과 0을 구분한다. 페르소나 키는
persona/persona_registry.json에서 읽으며 알 수 없거나 양수가 아닌 비율은 사용하지 않는다.

`POST /rerank-candidates`는 위 필드에 `candidates`를 추가한다. M2 `/search`의
`results` 배열을 그대로 전달할 수 있다. item_id와 score만 신뢰하고 상품 정보는
동일 버전 카탈로그에서 결합한다. 후보 중복은 첫 항목을 유지하고 미지/rejected/클릭한
ID 및 gender filter 부적합 후보를 제외한다. 없는 검색 점수는 max(0.01, 1/입력순위).
후보 밖 상품을 보충하지 않는다. R2는 skipped로 기록하고 R3~R5를 실행한다.
M4 gateway는 검색 응답과 추천 health의 catalog_version 일치를 확인한 뒤 호출해야 한다.

응답에는 request_id, catalog_version, trace와 recommendations, applied_weights,
정규화 persona_scores, session_interest, cold_start, model_type=rule이 들어간다.
상품 ID는 item_id/product_id 모두 문자열이다. image_url은 M4 제공 예정인
`/api/images/{id}?size=thumb` 형식이다.

- candidate_score / candidate_components: R2 신호 누적 또는 입력 검색 점수.
- raw_score / score_components: R3 정렬 원점수 및 실제 정규화·가산 계산값.
- soft_score / rerank_components: R4 상위 3×top_n 풀에서의 미세 조정값.
  이 풀 밖에서 탐색된 후보에는 존재하지 않을 수 있다.
- exploration_score / exploration_components / ucb: R5 탐색 후보로 선택된 근거.
- score: 표시값 raw_score/max(raw_score). 분모0이면0이며 raw_score는 보존한다.
- rank / reason / is_exploration: 최종 위치와 실제 선택 사유.

trace는 입력 검증과 R1~R5의 실제 ms/in/out/source/status를 기록한다.
Redis가 실패하면 R5는 fallback, degraded=[redis]이며 규칙 추천을 반환한다.
impressions_recorded는 서버에서 기록 완료를 확인했는지의 값이다. 네트워크 단절이나
응답 기한 초과 시 완료를 확인할 수 없으며, 쓰기를 임의 재시도하지 않는다.
`GET /health`는 카탈로그 건수와 모델 검증 미완료 상태를 표시한다.
오류(404/405/413/422/503/500)에도 동일 메타데이터가 포함된다.

## Redis와 재현성

Redis는 Compose 내부망에만 노출한다. REDIS_URL 기본 운영 DB0, REDIS_KEY_PREFIX 기본
빈 문자열이며 비밀이 필요하면 .env를 통해 주입한다. 테스트는 별도 Redis 컨테이너의
DB15와 m3audit: 접두사를 사용하며 운영 통계에 합치지 않는다.

밴딧 조회는 MULTI/EXEC 묶음 스냅샷, 노출은 별도 원자적 묶음 쓰기다.
bandit:item:{id}: impressions, clicks, reward. 노출은 reward를 증가시키지 않는다.
record_reward 내부 함수는 view .05/click1/cart2/purchase4를 누적하며 click만 클릭 수를
증가시킨다. M4 공개 이벤트는 gateway가 원자적 Lua로 처리하며 cart/purchase/outfit_pick도
SPEC10.3대로 클릭 수를1 증가시킨다. 사용자 최근 노출 목록은 SPEC 10.3의 TTL30일을
사용하며 추천 점수에는 쓰지 않는다.

연결/읽기 소켓 제한은 .25초다. OS DNS가 이 제한 밖에서 대기할 수 있어 전체 I/O 묶음도
.25초만 기다린다. 실행 중 작업 최대1개, 대기열 재시도 없음, 실패 후5초 재접속 휴지기를
둔다. 이전 DNS 작업이 아직 남아 있으면 추가 작업을 만들지 않는다. 장애 최초 감지 요청은
계산 시간에 최대 .25초가 더해질 수 있으므로 지속 장애의 p95와 최대값을 함께 보고한다.

커버리지는 user_id SHA-256, 탐색은 user_id/최근5클릭/R1관심사/선호·회피 용어를
정렬된 키의 JSON으로 직렬화한 SHA-256을 시드로 쓴다. 후보 tie는 문자열 ID순이다.
같은 입력/카탈로그/밴딧 스냅샷에서 재현된다. 운영 노출·보상 변경에 따른 차이는 정상이다.

## 검증과 M4 인계

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -X utf8 tools/m3_api_smoke.py --condition normal
# 별도 검수 Redis를 중지한 후
.\.venv\Scripts\python.exe -X utf8 tools/m3_api_smoke.py --condition outage
```

smoke는 host8004→검수컨테이너8003을 사용한다. 운영 Redis를 중지하는 명령이 아니다.
실제 결과는 evaluation/reports/M3_REPORT.txt와 m3_http_*.json에 기록한다.
M4에서 외부 추천/피처/온보딩/이벤트 중복 방지, 캐시와 피처 버전 무효화,
검색 Q8 결합·버전 불일치 처리·공유 타임아웃을 gateway에 연결했다.
내부 RecommendRequest/RerankRequest에 record_impressions(bool, 기본true)를 추가했다.
gateway는 false로 보내고 최종 응답에서 노출을 소유한다. 직접 내부 API의 기본 동작은
유지한다. R5 trace의 impression_owner/impressions_recorded로 실제 기록 주체를 구분한다.
이 옵션은 외부 추천 API가 받지 않는다. 자세한 계약은 api_gateway/README.md를 참조한다.
이 서비스는 AI를 호출하지 않으며 벡터 모델 버전 검증 상태를 변경하지 않는다.

## V1 관리 미리보기 스냅샷 (2026-11-19)

`/admin-preview`는 전체 서비스 상품의 밴딧 상태를 읽기 전용 Lua 1회로
원자적으로 조회한다. JSON 전송 후 기존 int/float 값으로 변환하며, 고객 추천의
후보별 pipeline 조회는 유지한다. 점수·시드·후보 수 변경이나 새 캐시는 없다.
기존 비교 세션 최대64개/프로세스 수명/명시 갱신 계약은 그대로다.

`preview_timing.snapshot_detail`의 item_count, client_command_count,
server_read_count, batch_build_ms, io_lock_wait_ms, io_worker_wait_ms,
redis_execute_wall_ms/thread_cpu_ms, json_decode_ms, conversion_ms,
snapshot_wall_ms를 사용한다. Redis 실행 wall에는 연결·전송·서버 실행·RESP 파싱이
함께 포함된다. 순수 서버 지연으로 해석하지 않는다. 0.25초는 실행 대기 제한이고
배치 구성·변환을 포함한 전체 snapshot 시간 제한이 아니다.
receive_to_worker_ms/worker_queue_ms/route_wall_ms는 요청 대기를 구분한다.
중첩 구간은 합산하지 않는다. 스냅샷 재사용 응답에는 새 조회 시간이 없다.
실측·남은 긴 변환 표본은 docs/V1_PREVIEW_LATENCY_20261119.md를 참고한다.

신상품 제거 정책: `v1-no-newness-20261119`. 기존 freshness_weight/newness_pref는 구형 입력 호환만 유지하며 ignored_fields로 표시하고 계산하지 않는다. 새 입력 UI는 핏·색·가격 문항과 네 가중치를 사용한다. 상품 원문의 신상 표현과 수집 날짜 출처는 신상품 판정 기능이 아니다.
