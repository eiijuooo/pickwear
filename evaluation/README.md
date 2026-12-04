> 이 문서는 초기 구현 단계의 기록입니다. 현재 제출본 안내는 [README](../README.md)와 [현재 버전](../docs/ACTIVE_VERSION.md)을 확인하세요.

# M6 평가 실행·M7 파일 계약

운영 알고리즘을 변경하지 않는 AI OFF 평가다. 구매/클릭 정답이나 시각적 품질 평가가 아니다.
운영 AI ON 설정은 유지하고 평가 서비스만 AI OFF·키 없음으로 격리한다. 기존 A4/A5 성공 근거와 신상품 제거 후 새 실출력 미검수, cold A3+A4 공유3초 한계는 구분한다.

## 실행

```powershell
.\.venv\Scripts\python.exe -X utf8 tools/m6_environment.py start
.\.venv\Scripts\python.exe -X utf8 tools/m6_execute.py
.\.venv\Scripts\python.exe -X utf8 tools/m6_environment.py stop
```

`m6_environment`는 새 평가 컨테이너 4개와 별도 Redis AOF 볼륨을 만든다. 같은 이름이
존재하면 재생성·삭제하지 않고 중단한다. `stop`도 컨테이너/볼륨/지표를 삭제하지 않는다.
재평가는 새 이름·namespace의 환경을 준비해야 한다. 운영 9개 목표 서비스 구성과 별개인
일시적 검수 환경이며 운영 Compose를 변경하지 않는다.

Docker Desktop의 내부 전용 네트워크는 호스트 포트 접근이 되지 않아 평가 클라이언트도
같은 `--internal` 네트워크에서 실행한다. 인터넷 외부 연결이 차단되며 실제 gateway와
search `/health`의 AI OFF 설정을 확인한 뒤 요청한다. 키 없는 평가 클라이언트에는
index/processed만 마운트한다. 서비스의 루트 `.env`는 읽기 전용이고 바꾸지 않는다.
MinIO는 격리 환경에서 의도적으로 연결하지 않는다. 이미지 바이너리/업로드는 이번 평가
대상이 아니며 health의 MinIO degraded를 정상 의존성으로 위장하지 않는다.

실제 진입점은 다음과 같다. 환경별 EVAL_GATEWAY/EVAL_SEARCH/EVAL_REC/EVAL_REDIS가
명시돼야 한다. `tools/m6_execute.py`가 내부 주소와 읽기 전용 발행 데이터를 연결한다.

```text
python -B -m evaluation.run_eval --no-ai --runtime-only --run-id m6-YYYYMMDD-HHMMSS
```

기본 seed=20261116, 사용자200명, 워밍업5회+조건별 본 측정100회, 동시성1.
기존 회차 폴더/파일은 덮어쓰지 않는다. 모든 HTTP 응답의 catalog_version을 검사하고
달라지면 즉시 중단하며, 실패 메타데이터도 남긴다. 부분 회차는 완료 결과로 합치지 않는다.

## 지표 정의와 통제

- Coverage@50: 합집합/발행 전체 상품 수(현재10,410)가 공식 분모다. 서비스 대상
  10,246 분모의 수치는 참고값으로 별도 표시한다. 후보 수·점수·가중치를 조절하지 않는다.
- 다양성@10: 사용자별 서로 다른 중분류 수의 평균. 결과0개인 사용자는0이다.
- 페르소나 반응도: 같은 user_id/다른 입력과 비어 있는 동일 밴딧 스냅샷에서 페르소나만
  변경한 상위20의 쌍별1-Jaccard 및 평균. 레지스트리/API에서 동적으로 키를 읽는다.
- 품질 수집은 기존 내부 `/recommend`의 `record_impressions=false`로 수행한다.
  gateway 추천은 의도적으로 노출을 기록하므로 지연 평가에만 사용하고 구간을 분리한다.
  품질 전후 밴딧 해시·내용과 동일 입력5건의 ID/원점수 재현성을 기록한다. 고정 seed
  하나로 모든 상태가 재현된다고 주장하지 않는다. 시나리오는 클릭 없는 합성 입력이며
  운영 피처에 쓰거나 정답으로 취급하지 않는다.
- 코디는 일반/고정 요청을 따로 계산한다. 예산, 슬롯 유일성, 최소2개, 고정상품 포함을
  모두 만족해야 유효하다. 반환0개면 유효율은null. 요청 수·요청 세트 수·반환 수·빈 결과·
  예산부족·HTTP 오류를 함께 제공한다. 묶음/분류충돌 및 교체 예산/제외 목록도 별도 검사한다.
- 지연은 전체 HTTP 전송부터 JSON 응답 수신까지다. p95는 NumPy linear percentile.
  추천 응답 캐시는 매번 다른 사용자로 miss를 확인하며 후보50개를 유지한다. 검색/코디
  결과 캐시는 없다. 파서/페르소나 적합도 중간 캐시는 워밍업 후 정상 사용한다. 교체는
  슬롯풀 캐시가 warm이다. 노출 누적 전후 스냅샷을 남기며 성능만 측정하는 이 구간을
  고정 밴딧 품질 비교로 사용하지 않는다. 느린 요청/오류/원시 trace를 삭제하지 않는다.
- 공급자 호출: 같은 namespace의 실제 monotonic `metrics:ai_calls:A3/A4/A5` 전후 차분을
  구간 HTTP 요청 수로 나눈다. 성공한 GET의 미존재 키만 아직 INCR 없음으로 판정한다.
  Redis 조회 실패는null이며 미수신 usage도null이다. 누적 카운터 초기화는 없다.

## 검색 평가셋 작성

`search_eval_set.jsonl` 10줄은 SPEC4.3 라벨과 사용자 예문에 근거해 **응답 순위를 보기 전**
작성한 초안이다. 팀 검토 자료가 없으므로 정식 정확도가 아니다. 팀이30~50개를 검토하고
query/expect를 고정한 뒤 `review_status: reviewed`, `reviewer`, `reviewed_at`, `source`를
추가한다. 결과에 맞춰 기대값을 수정하지 말고 평가셋 버전을 별도로 관리한다.

```json
{"query":"검정 와이드 슬랙스","expect":{"category_l2":"슬랙스","color_main":"black"},"review_status":"draft"}
```

`expect.color_main`은 응답 `color`에 대응한다. 나머지 category_l2/gender/fit 등은 동명
필드 정확 일치, price_min/max는 경계 포함, 목록 속성은 원소 포함이다. 여러 조건은 AND다.
MRR은 반환 top50 안의 첫 조건 만족 위치의 역수 평균(없으면0), HitRate@10은 첫 만족
위치가10 이하인 질의 비율이다. 가격 완화/색상 큐레이션 예외가 실제 결과에 있더라도
평가 기대조건을 자동 완화하지 않는다. 사진을 보지 않으므로 시각적 적합성을 뜻하지 않는다.

AI OFF에서는 실제 API의 keyword 경로만 측정한다. 새 격리 namespace에 대응 질의 벡터가
없으며 발행 벡터는 상품 벡터이므로 대체 사용하지 않는다. vector/hybrid는null과 누락
질의 수를 기록한다. 향후 팀 검토 질의와 동일 입력·모델·차원·전처리 출처가 검증된 질의
벡터/캐시가 필요하다. 공개 API에 벡터 입력을 추가하거나 다른 모드 결과를 복사하지 않는다.

## JSON 계약 (schema_version 1)

M7 후속 계측은 기존 필드와 schema_version 1을 유지하면서 요청 원장을 보완한다.
`attempts.jsonl`은 전송 전 시도당 한 줄을 먼저 flush한다. `http.jsonl`은 종료된 시도당
한 줄이며 성공·HTTP 오류·전송 예외·JSON 해석 오류 모두 남긴다. 전송 실패의
`status_code`와 호환 필드 `status`는 null이다. 측정 식별자 `request_id`는 시작/종료를
연결하고, API가 발급한 ID는 `response_request_id`와 `body.request_id`로 구분한다.
원장에는 경로·시작/전송/종료 UTC 시각·경과 ms·오류 종류만 추가하며 키·토큰·헤더를 쓰지 않는다.
`ledger_start_ms`는 시작 원장 저장 비용이고 HTTP 지연 `ms`에서 제외한다. `http_ms`는
응답 바이트 수신까지, `ms`는 JSON 해석 종료까지다. 해석 실패 시에도 경과 시간을 보존한다.

`request_accounting.request_counts`는 시도/응답/성공/HTTP 오류/전송 예외/timeout/해석 오류/
미완료를 구분한다. 시작만 남은 요청은 미완료이며0건 성공으로 세지 않는다. 시작 원장이 없는
과거 회차의 미완료 수는 null이다. HTTP200의 fallback·의존성 fallback·명시적 timeout은
별도 집계한다. AI OFF keyword fallback을 rec 장애와 혼동하지 않는다. 과거 trace가 예외
종류를 버렸다면 지연이2초였다는 이유만으로 timeout 확정 수를 만들어 내지 않는다.

지연 benchmark는 전송/해석 실패도 종료 원장과 표본에 남기고 다음 예정 요청을 실행한다.
catalog_version 불일치는 기록 후 즉시 중단한다. 조건별 accounting과 표본 수를 확인해야
하며 성공 응답만의 통계를 전체 실패0으로 읽으면 안 된다. 과거 원장은 수정하지 않는다.
`profile_worker.py`는 격리 진단 전용으로, 생산 서비스에서 import하지 않는다. 프로파일이
켜진 회차의 CPU/대기 계측은 최종 p95 판정과 분리한다.

`evaluation/reports/m6-<시각>/`가 한 실행 단위다. M7는 완료 메타데이터와 같은 버전의
파일만 함께 읽어야 하며, 이번 작업에서는 M7 API/대시보드를 구현하지 않는다.

| 파일 | 주요 내용 |
|---|---|
| metadata.json | schema_version, run_id, started/finished_kst, settings, catalog_version, counts, health, completed, preservation, bandit 상태 |
| recommendation.json | coverage_all/service, diversity_at_10, persona_response.pairs, scenario_count, replay, snapshot_unchanged |
| outfit.json | general/fixed 유효율 및 산출량, cases의 실제 ID/가격, swaps 검사 |
| search.json | dataset_status, formal_accuracy, keyword.mrr/hit_rate_at_10, vector/hybrid 누락 사유 |
| latency.json | conditions별 p50_ms/p95_ms/max_ms, warmup_samples, samples(request_id,ms,trace), 캐시 조건 |
| ai_calls.json | value(요청당 호출), provider_attempts, before/after 관측, usage(null 가능) |
| scenarios.json / search_inputs.json | 결과를 보기 전 확정된 입력·seed·평가셋 사본 |
| http.jsonl | 모든 HTTP 요청 입력·결과·status·전체 시간·phase; 한 줄 한 요청 |
| ../m6-<시각>-host/ | 원천20+발행12·과거 보고·.env 보존, 실제 이미지/컨테이너/부하 스냅샷 |

각 계산 지표는 `value, denominator, target, status, reason`을 제공한다. status는
pass/fail/measured/unconfirmed, 미측정 value는null이다. 검색 정확도의 수치 목표는 SPEC에
없어target=null이다. 지연 value는p95_ms이며 단위는ms다. JSON은 NaN/Infinity를 허용하지 않는다.
품질 목표 미달과 M6 평가 도구 구현 완료를 분리해 보고한다.

## M7 연결 보완

기존 M6 회차와 계산식은 보존한다. `--namespace`/`EVAL_NAMESPACE`로 새 평가 상태를 선택할 수 있다.
CT의 `ct_pipeline.eval_runner`가 같은 M6 진입점을 별도 loopback 서비스 프로세스와 UUID namespace로
실행하므로 기존 검수 컨테이너 이름에 의존하지 않는다. 현재 회차의 `worker-<run_id>/` 로그만
보존 해시에서 제외한다(실행 중 변경되는 로그). 과거 회차와 발행 데이터는 계속 검사한다.
관리 API가 완료된 schema_version1 회차를 읽어 대시보드에 전달하며 화면은 파일을 읽지 않는다.
M7 실행/권한/미확인 사항은 `dashboard/README.md`와 `M7_REPORT.txt`를 참고한다.

## 대시보드 개편 A/B 계약
기존 `python -m evaluation.run_ab ab-<고유회차>`를 유지한다. 기본 A는4가중치1, B는exploration_weight0이고 나머지1. `--a`/`--b`에 전체4필드 JSON을 전달해 변경한다. `python -m evaluation.run_eval --ab ab-<고유회차>`도 같은 실행기로 연결한다.
실제 AI OFF gateway/search 및 별도 Redis namespace가 먼저 준비되어야 한다. CT의 기존 eval_runner --kind ab는 고유 worker/namespace를 준비하며 CT_RUN_EVAL을 변경하지 않는다. 운영 원장을 초기화하지 않는다.
완료 M6의 200개 scenarios를 그대로 복사하고 양쪽 조건을 같은 입력·밴딧 상태에서 비교한다. R2 coverage 후보는 유지, R5 슬롯만 weight0으로 비활성화한다. 각 조건의 Coverage@50·다양성@10과 동적 페르소나별 상위20·1-Jaccard 쌍평균을 계산한다. UI 상위10 비교는 별도다.
고유 회차의 scenarios.json/http.jsonl/ab.json, 마지막 완료 metadata.json을 저장한다. 과거 diversity0/2 결과와 파일은 보존한다. 새 A/B를 실제 사용자 온라인실험/취향정확도로 해석하지 않는다. 값·분모·목표·판정·계산시각·버전·설정과 원시순위를 함께 유지한다.

새 회차 metadata에는 policy_version, active_weights와 적용 방식도 기록한다. 과거 메타데이터에 없는 정책은 미확인으로 표시하며 현재 정책을 소급 기입하지 않는다.
