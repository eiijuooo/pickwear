# Pickwear — 로컬 실행

현재 발행 카탈로그는 `data/index/current`로 확인한다. 기존 발행/이미지/Redis 볼륨이 있는 환경은
`docker compose up -d`로 상시 9개 서비스를 시작한다. 수집이나 재발행은 실행하지 않는다.
M9 명령·환경·스모크 계약은 [tools/README_M9.md](tools/README_M9.md)를 따른다.
고객 화면은 3000, 관리 대시보드는 8501이다. 2026-11-17 로컬 gateway/search는 AI ON으로 전환했다.
A3는 gemini-embedding-2/768, A4/A5는 사용자 승인 gemini-3.1-flash-lite/MINIMAL을 사용한다.
실제 출력·성공 캐시·고객3000 API 연결 근거는 evaluation/reports/AI_CONNECTION_FINAL_REPORT.txt에 기록한다.
현재 사용자 승인 로컬 사용 세션은 AI_RUN_ID=local-use-20261117이며 생성100/임베딩200 누적, 합산 UTC 일일300 시도 상한을 함께 적용한다.
이것은 호출 수 제한이며 금액 상한이 아니다. 실패·timeout·화면 호출도 차감하고 캐시 적중은 실제 시도0이다.
세션 원장에는 만료가 없어 재시작·날짜 변경으로 초기화되지 않는다. UTC 날짜 변경은 일일 한도에만 적용된다.
기존 connection-20261117 생성13/13·임베딩6/6과 과거 성공·실패·캐시는 보존했다. 새 세션을 반복 생성하여 한도를 우회하지 않는다.
연결 풀 재사용 후 새 질의에서 A3는 성공했고 A4는 남은1.366초에서 timeout이었다. HTTP200 대체 검색을 전체 AI 성공으로 표시하지 않는다.
현재 결과는 evaluation/reports/LOCAL_AI_USE_REPORT_20261117.txt를 참고한다. A4는 남은 시간 내 best-effort로 시도하며 timeout 시 규칙 조건을 보존한다.
사용량 확인(PowerShell): `Get-Content -Raw tools/ai_status.py | docker compose exec -T api-gateway python -`.
호출 기록: `docker compose logs api-gateway search-engine`의 AI_AUDIT. 요청ID·원장·지점·시각·상태·시간·제공된usage를 기록하며 원문/키/전체헤더는 기록하지 않는다.
시작/완료 이벤트는 한 시도의 두 기록이다. 합산 호출수는 Redis 원장을 사용한다. Docker 로그는 회전/컨테이너 교체로 사라질 수 있으므로 필요한 검수 증거는 별도로 보존한다.
이는 로컬 설정이며 외부 배포 완료를 뜻하지 않는다.
AI ON에서 관리 라이브 검수용 무AI 시뮬레이터는 `docker compose exec simulator python -m simulator.main start --users 1 --rps 1 --duration 25 --rules-only`로 명시 실행한다.
이 모드는 검색·이유생성·온보딩 자유입력·미허용 필드를 전송 전에 거부한다. 기본 모드는 기존처럼 AI OFF만 허용한다. 상태는 `status`, 중지는 `stop`이며 사용자 확인 없이 시뮬레이터를 자동 실행하지 않는다.
아래 M1 단계 설명의 당시 수집 상태는 현재 상태가 아닌 구현 이력이다.

## M1b: S4~S8 독립 실행

현재 S4~S8 구현도 추가되었다. 아래 명령은 수집기를 호출하지 않고 원자적으로 저장된 `assets.parquet` 체크포인트를 읽는다. 기본 실행은 **개발용**이며 `current`를 변경하지 않는다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-m1b.txt
.\.venv\Scripts\python.exe -X utf8 -m data_pipeline.run_catalog
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

같은 분에 재실행하면 버전 경로 충돌을 거부한다. 다음 분에 실행하거나 사용하지 않은 `--version vYYYYMMDD-HHMM`을 명시한다. 결과는 `data/index/{version}/`에 저장한다. 최초 발행 전에는 `data/processed/items.parquet`, `item_persona_scores.parquet`에도 개발용 사본을 제공하며, `m1b_artifacts.json`에 개발/발행 상태를 표시한다. 이미 발행된 버전이 있으면 개발 실행이 processed 사본을 바꾸지 않는다. `assets.parquet`은 어느 경우에도 M1b가 덮어쓰지 않는다.

최종 발행 명령은 다음과 같다. **이미지 수집 전체 완료 및 모든 정합성 검사 통과가 선행 조건**이다. 현재 수집은 608건 처리 후 실패했고, SPEC 4.3의 문자 포함 규칙과 표 집계 사이에도 불일치가 있어 발행하지 않았다. 수집 장애 복구와 중분류 규칙/기준 확인 후 실행해야 한다.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m data_pipeline.run_catalog --publish
```

`--publish`는 실행 중인 수집기의 잠금을 비차단 방식으로 검사하고, 실행 중이면 수집기에 손대지 않고 거부한다. 실패 시 기존 `current`를 유지한다. 이미지 미처리 상품은 개발용에서만 `flagged: image_pending`으로 포함한다. 최초 발행의 직전 버전 90% 비교는 N/A로 남긴다.

컨테이너 실행은 별도 entrypoint를 지정한다(기본 entrypoint는 계속 S1~S3이다).

```powershell
docker compose --profile pipeline build data-pipeline
docker compose --profile pipeline run --rm --entrypoint python data-pipeline -m data_pipeline.run_catalog
```

S7은 정규화된 벡터의 내적이 코사인 유사도인 [FAISS 공식 방식](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances)을 사용한다. 필터된 동일 ID 순서를 NPY와 FAISS에 적용하고 자기 자신을 제외한 상위 40개 이웃을 기록한다. 동점은 반환된 동점 후보 안에서 ID순으로 정리하며, 동점 경계에서 가능한 이웃 집합 중 하나를 사용한다.

색상·종류 사전의 영문은 알파벳 단어 경계를 사용하며, 겹친 단어는 더 긴 표현을 우선한다. 모호한 종류 단어가 복수 대분류에 속하면 현재 대분류가 가능한 해석 중 하나인 경우 불일치로 표시하지 않는다. SPEC 4.3의 중분류는 이 사전과 별개로 표에 적힌 순서의 문자 포함 규칙을 그대로 적용한다. 규칙을 바꾸거나 집계에 맞추는 보정은 하지 않았다.

페르소나 가격 분위수는 중분류별 선형 보간의 30%·70% 경계를 포함한다. 원천의 ID-벡터 의미 연결 및 생성 모델 버전은 내보내기 자료 이상으로 재검증할 수 없으므로 `model_and_version_verified=false`를 보존한다. 수집 실패나 미확인 벡터가 있어도 실제 검증 결과만 기록한다.

M1b 결과는 `evaluation/reports/M1B_REPORT.txt`와 `m1b_result.json`을 참조한다.

구현 기준은 SPEC 9.1의 **전체 9개 컨테이너** 구성이다. 현재 마일스톤에서는 MinIO와 일회성 data-pipeline 작업만 준비했다. 다른 8개 상시 서비스는 각각의 후속 마일스톤에서 구현한다. 이번 실행기는 S1~S3만 수행하며 카탈로그를 발행하지 않는다.

## 로컬 환경

Windows에서는 Python 3.12의 프로젝트 `.venv`를 사용한다. M0의 번들 Python도 3.12였지만, M1a 의존성은 번들 런타임을 변경하지 않고 별도로 설치했다.

```powershell
# 설치된 Python 3.12로 환경을 만드는 경우
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-m0.txt -r requirements-m1a.txt
docker compose up -d --build minio
```

`.env`에는 `APP_NAME`, `DATA_DIR`, `AI_DISABLED`, `OBJECT_STORE_ENDPOINT`, `OBJECT_STORE_BUCKET`, `OBJECT_STORE_ACCESS_KEY`, `OBJECT_STORE_SECRET_KEY`를 설정한다. 현재 로컬 실행은 `DATA_DIR=./data`, endpoint `http://127.0.0.1:9000`, bucket `pickwear`를 사용한다. 접속 비밀값은 `.env`에만 저장한다. 이 파일은 Git에서 제외하며 기존 값은 보존한다.

MinIO 데이터는 Compose의 `minio_data` 볼륨에 남는다. 공식 이미지 다운로드가 401을 반환해 [공식 릴리스 안내](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z)에 따라 고정 릴리스 소스로 빌드한다. 접속 포트 9000·9001은 로컬 호스트에만 공개한다. S3 클라이언트는 [Boto3 객체 API](https://docs.aws.amazon.com/boto3/latest/reference/services/s3/client/put_object.html)를 사용한다.

## 테스트와 50건 검증

프로젝트 루트에서 실행한다. `--limit`은 문자열 ID 오름차순으로 처음 N개를 선택하므로 재실행 시 같은 범위다.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -X utf8 -u -m data_pipeline.run_images --limit 50
.\.venv\Scripts\python.exe -X utf8 -m tools.verify_image_assets
.\.venv\Scripts\python.exe -X utf8 -u -m data_pipeline.run_images --limit 50
.\.venv\Scripts\python.exe -X utf8 -m tools.verify_image_assets
```

로컬 이미지가 있으면 `--from-dir 'C:\images'`를 추가한다. 파일명은 문자열 상품 ID에 `.jpg`, `.jpeg`, `.png`, `.webp`를 붙인 형태다. 없는 로컬 파일은 `local_image_missing`으로 기록하며 원격 요청으로 전환하지 않는다. 현재 프로젝트에는 입력 상품 사진이 없었다.

컨테이너에서 같은 실행기를 쓰려면:

```powershell
docker compose --profile pipeline run --rm data-pipeline --limit 50
```

## 전체 수집 시작·진행 확인·중지·재개

50건 검증을 통과한 후에 전체 작업을 시작한다. Windows 실행 도우미는 숨김 백그라운드 프로세스와 영구 로그를 만든다. 별도 터미널을 계속 열어 둘 필요는 없지만 컴퓨터와 Docker는 실행 중이어야 한다.

```powershell
.\tools\collect_images.ps1 -Action Start
.\tools\collect_images.ps1 -Action Status
.\tools\collect_images.ps1 -Action Stop
# Status에서 stopped 및 프로세스 종료를 확인한 뒤 재개
.\tools\collect_images.ps1 -Action Start
```

`Stop`은 `data/processed/m1a.stop`을 만들어 현재 작업 후 안전하게 종료하게 한다. 중지 요청은 재시도 대기 중에도 확인한다. `Start`는 실행 중인 수집기가 없는지 잠금을 확인하고 중지 파일을 제거한 뒤 재개한다. 같은 URL에서 4회 시도가 끝난 404는 `skipped_final_failure`로 보존하고 재요청하지 않는다. 정상 상품은 원본·썸네일 메타데이터를 확인해 건너뛴다. 이미 저장된 원본만 있는 중간 상태도 원격 재요청 없이 복구한다.

- 현재 상태: `data/processed/m1a_progress.json` (25건마다 및 종료 시 갱신)
- 상품별 실시간 로그: `data/runs/{run_id}/progress.jsonl`
- 프로세스 실행 정보: `data/processed/m1a_launch.json` (launcher PID; 실제 worker PID는 progress와 started 로그)
- 표준 출력·오류: `data/logs/{timestamp}.stdout.jsonl`, `.stderr.log`
- 실행 결과: `data/runs/{run_id}/manifest.json`, MinIO `runs/{run_id}/manifest.json`
- 최신 자산 표: `data/processed/assets.parquet`
- 상품별 복구 체크포인트: `data/processed/m1a_assets/{item_id}.json`

`state=running`은 시작됨, `completed`는 해당 선택 범위의 순회 완료다. 선택 범위에 pending이 남으면 `incomplete`로 기록한다. 전체 완료는 선택·처리 수 모두 10,410이고 pending이 0이어야 한다. `success_rate`, `failures`, `status_counts`를 함께 확인한다. `stopped`는 안전 중지, `blocked_object_store`는 저장소 장애다. 감독 프로세스가 비정상 worker 종료를 `failed`와 종료 코드로 기록한다. Status도 프로세스가 없고 실제 파일 잠금이 풀렸을 때 오래된 running 상태를 보정한다. 디스크 자체가 기록 불가능한 경우 상태 파일 갱신도 실패할 수 있으므로 stderr와 실제 프로세스를 함께 확인한다.

복구 경계만 검증하려면 수집기가 없을 때 `.\.venv\Scripts\python.exe -X utf8 -u -m data_pipeline.collection_supervisor --start-id 3463335 --limit 12`를 사용한다. `--start-id`는 문자열 ID의 포함 경계이며 그 뒤에 limit을 적용한다. HTTP 요청 수(`image_requests`)와 재시도 수(`http_retries`), 처리 상품 수(`processed_count`)는 별개다.

수집 완료 후 `.\.venv\Scripts\python.exe -X utf8 -m data_pipeline.run_catalog`로 개발용 산출물을 먼저 검사한다. SPEC 13.2 정확 건수와 4.3 ±2% 검사는 각각 기록하며, 정확 건수 불일치가 해결되지 않으면 발행하지 않는다. 모든 기준이 충족된 다음 `--publish`로 최신 체크포인트를 다시 읽어 최종 검증한다. 현재 기준표의 잔여 차이와 복구 증거는 `evaluation/reports/RECOVERY_REPORT.txt`에 기록한다.

## 데이터와 처리 규칙

- 원천은 `data/raw/catalog_candidate.sqlite`의 `products` 전체 10,410건이다. 벡터 미보유 128건도 포함한다. DB 연결은 `mode=ro`이며 raw payload도 함께 읽는다.
- 다운로드 대상은 `image.msscdn.net` 이미지 URL만 허용하고 리다이렉트는 따르지 않는다. 상품 페이지는 요청하지 않는다.
- 모든 HTTP 시도 간격은 0.51초 이상이다. 실패 시 최초 시도 뒤 1·2·4초 대기로 3회 재시도한다. 한 프로젝트 데이터 디렉터리에는 한 수집기만 실행할 수 있다.
- 원본 바이트는 그대로 `images/original/{id}.jpg`에 보존한다. 입력이 PNG여도 SPEC 객체 키를 유지하며 실제 형식은 assets의 `content_type`에 기록한다.
- 디코딩과 짧은 변 200px 조건을 통과하면 비율을 유지하고 긴 변 최대 300px인 WebP 썸네일을 만든다. 자르거나 확대하지 않는다.
- 자산 상태는 `ok`, `not_found`, `invalid`, `pending`이다. 추가 필드 `failure_reason`, `last_action`, `attempts`, `reused_original`로 실패·건너뜀·미처리를 구분한다.
- S2에서 받은 손상·작은 원본은 조사 근거로 남기고 S3에서 invalid로 표시한다. 따라서 원본 객체 수는 ok뿐 아니라 invalid도 포함할 수 있다. 검증 도구는 기록된 원본 전체와 ok 상품의 썸네일을 각각 대조한다. S8 발행 검증은 이번 범위가 아니다.
- manifest의 S1 in/out은 선택 범위이며 `catalog_read`는 전체 추출 수다. S2의 `pending`은 아직 처리하지 않은 선택 상품 수다. 원본 및 썸네일은 고정 키를 재사용해 중복 이름으로 생성하지 않는다.
- 상품마다 JSON 체크포인트를 임시 파일+원자적 교체로 저장한다. Parquet와 manifest도 원자적으로 교체한다. 저장소가 멈추면 로컬 상태를 보존하고 수집을 중지한다.
- M0의 통계 차이는 기존 보고서에 유지했다. SPEC와 원천 DB·handoff·벡터는 변경하지 않는다. `data/index/current`도 생성·변경하지 않는다.


## M2 내부 검색 엔진

발행된 카탈로그를 재사용하는 검색 엔진을 8002에서 실행한다. `docker compose up -d --build --no-deps search-engine`으로 기동하며 기존 MinIO를 재시작하지 않는다. API 계약과 AI 경계는 [search_engine/README.md](search_engine/README.md), 실제 검수 결과는 `evaluation/reports/M2_REPORT.txt`에 기록한다. 아래 기존 M1a 안내의 발행 전 상태 설명은 과거 단계의 설명이며 현재 버전은 `data/index/current`에서 확인한다.


## M3 내부 추천 엔진

`docker compose up -d --build redis rec-models`로 8003 추천 서비스를 실행한다. 기존 검색 엔진과 MinIO는 유지된다. 요청·점수·Redis 계약은 [rec_models/README.md](rec_models/README.md), 실제 수용 기준 검수는 `evaluation/reports/M3_REPORT.txt`를 참조한다. 외부 gateway와 이벤트 API는 M4 범위다.

## M4 외부 게이트웨이

8000의 12개 사용자 API, 온보딩·이벤트·피처 버전 캐시·이미지 제공과 AI 호출 경계를 연결했다.
`docker compose up -d --build --no-deps api-gateway search-engine rec-models`로 적용한다.
Redis·MinIO 볼륨과 발행 카탈로그는 유지한다. 계약·검수 명령·M5 인계는
[api_gateway/README.md](api_gateway/README.md), 실제 결과는 `evaluation/reports/M4_REPORT.txt`에 있다.
