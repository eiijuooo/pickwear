# 로컬 전체 실행과 스모크

기존 루트 `.env`와 data/index/current, 해당 manifest·processed 산출물, MinIO/Redis 볼륨을 사용한다.
기존 `.env`를 예제로 덮어쓰지 않는다. 필수 OBJECT_STORE_ACCESS_KEY/OBJECT_STORE_SECRET_KEY,
ADMIN_TOKEN과 기존 OBJECT_STORE_BUCKET/모델 설정을 보존한다. 이번 검수는 AI_DISABLED=1만 허용한다.
발행 데이터가 없는 새 환경은 기존 발행 묶음을 준비해야 한다. 일반 시작으로 수집/발행하지 않는다.

```powershell
docker compose config --quiet
docker compose up -d
docker compose ps
& 'C:/Program Files/Git/bin/bash.exe' tools/smoke_test.sh
& 'C:/Program Files/Git/bin/bash.exe' tools/smoke_test.sh --no-ai
docker compose stop
```

기존 프로젝트명 `pickwear`와 named volumes를 유지한다. `down -v`/volume prune은 사용하지 않는다.
상시 9개: minio, redis, search-engine, rec-models, api-gateway, frontend, dashboard, ct-pipeline, simulator.
data-pipeline은 `pipeline` profile의 명시적 일회성 작업이며 M9에서는 실행하지 않는다.
시뮬레이터 serve는 대기 상태이며 재시작으로 완료된 작업을 재실행하지 않는다.
CT_RUN_EVAL 기본0: 감시만 수행, 평가/학습/발행하지 않는다.

## 역할별 준비 상태

Redis ping·MinIO live는 저장소 자체 상태다. 검색/추천/gateway는 로더가 준비된 /health를 사용한다.
frontend는 정적 nginx, dashboard는 Streamlit health를 검사한다.
CT와 simulator는 HTTP 서버가 아닌 작업 프로세스라 각 루프 heartbeat 신선도를 검사한다.
CT의 healthy는 감시 루프 생존이며 관측 대상 장애가 없다는 뜻이 아니다. 관리자 /api/admin/ct의
observation_status와 alerts를 함께 읽는다. 카탈로그 의존성을 Redis/MinIO에 만들지 않는다.
시작 순서는 저장소→검색/추천→gateway→고객/관리/CT/simulator. 데이터는 앱에 읽기 전용이다.

관리용 토큰은 루트 .env에서 Compose ADMIN_TOKEN으로 해당 두 역할에만 전달한다.
operator_start가 /tmp/operator.env(권한0600, tmpfs)에 쓰고 자식 프로세스 환경에서 토큰을 제거한다.
OperatorClient는 이 .env 파일에서만 토큰을 읽는다. 일반 up만으로 준비하며 수동 투영 파일이 필요 없다.
수동 data/runtime/{dashboard,ct}/.env 생성은 필요 없다. AI 키는 이 투영에 포함되지 않는다.
환경변수는 Compose 보간 시 루트 .env보다 우선한다. 비밀을 포함하는 `docker compose config` 전체 출력은
저장하지 말고 `--quiet`를 사용한다.
현재 Compose 5.5.1은 readonly 서비스에 configs.content를 만들지 못하므로 그 방식을 사용하지 않는다.
실패 회차를 보존했다. readonly 루트·토큰 인증을 해제하지 않고 tmpfs를 사용한다.
설정 변경 시 restart만으로 재보간되지 않는다. 필요한 역할을 `docker compose up -d`로 재생성한다.

## 스모크 계약

Git for Windows Bash(위 경로)를 실제 실행한다. WindowsApps/bash.exe(WSL 별칭)와 구분한다.
Bash 내부는 기존 .venv/Scripts/python.exe, Linux는 .venv/bin/python 또는 PYTHON 지정값을 사용한다.
필수 의존성은 기존 httpx/python-dotenv다. BASE_URL 기본 http://127.0.0.1:3000,
SEARCH_BASE_URL 기본 http://127.0.0.1:8002. --base-url/--search-url로도 지정할 수 있다.
원격/서버 실행은 실행 위치에서 search health에 접근할 주소와 루트 .env의 ADMIN_TOKEN이 필요하다.
이것은 로컬 M9 도구다. M10에서는 내부 실행 위치/비공개 포트에 맞춰 주소를 설정해야 한다.

--no-ai와 기본 실행 모두 이번 0회 정책으로 gateway/search의 실제 AI OFF를 먼저 검사한다.
--no-ai가 운영 .env를 조용히 수정하지 않는다. ON이면 호출 전에 비정상 종료한다.
관리 stats 카운터를 같은 구간 전후 비교하며 누적 카운터를 초기화하지 않는다.
카운터 조회 실패/누락은 실패다. OFF·캐시·물리적 인터넷 차단을 동일하게 취급하지 않는다.
고유 m9-smoke 사용자와 event_id만 추가한다. 운영 피처/이전 검수를 초기화하지 않는다.

새 `evaluation/reports/m9-smoke-<UTC>-<uuid>/`에 summary.json과 http.jsonl을 배타적으로 생성한다.
각 시도에 경로·단계·요청ID·응답ID·시각·시간·상태·오류를 기록한다. 응답 없는 오류는 status_code=null.
HTTP 성공이어도 trace/degraded는 실제 응답 그대로 보존한다. 헤더/토큰은 저장하지 않는다.
실패는 종료코드1, failed_stage와 오류 종류로 식별한다. 이전 실패 회차도 보존한다.

고객 http://127.0.0.1:3000 / 관리 http://127.0.0.1:8501 (같은 Windows PC 기준).
HTTP/서버 검사 통과는 브라우저 조작이나 모바일 실기기 검수 통과를 의미하지 않는다.
M7 수동3항목·M8 남은 화면 조작·M4 A4/A5 실생성과 정식 검색 평가는 별도로 열린 상태를 유지한다.
