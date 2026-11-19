# Pickwear — V1 로컬 실행

현재 개발 기준은 `v1-restored-20261119`에서 이어진 **V1 복원본**이다. 고객 프런트의 Figma 디자인 적용본과 기존 검색·추천·코디 계약을 유지한다. V2 개편은 활성화하지 않는다.

- 고객 화면: http://127.0.0.1:3000
- 관리 대시보드: http://127.0.0.1:8501 (고객 화면과 별도)
- 현재 발행: `v20261119-2200` (신상품 신호 제거). 이전 `v20261116-0441`은 보존. 실제 선택 버전은 `data/index/current`로 확인한다.
- 복원 범위·원본 바이트 동일성 한계: [체크포인트](docs/V1_CHECKPOINT_20261119.md), [현재 버전](docs/ACTIVE_VERSION.md)

## 구현 범위와 미완료 구분

| 단계 | Git에 포함된 구현 | 확인 범위/안내 |
|---|---|---|
| M1 | 이미지 수집·저장·큐레이션·발행 파이프라인 | 기존 발행 데이터 재사용. 일반 기동에서 재수집·재발행하지 않음 |
| M2 | 규칙 해석·벡터/키워드 검색·조건 필터 | [검색 계약](search_engine/README.md) |
| M3 | 후보·규칙 랭킹·다양성·밴딧 추천 | [추천 계약](rec_models/README.md) |
| M4 | gateway·취향·이벤트·이미지·AI 경계 | [공개 API 계약](api_gateway/README.md) |
| M5 | 예산 코디·고정 상품·슬롯 교체 | `api_gateway/outfit_service.py`, `common/outfit_schema.py` |
| M6 | 추천·코디·검색·지연 평가 도구 | [평가 계약](evaluation/README.md). 팀 검토 전 초안은 정식 검색 정확도가 아님 |
| M7 | Streamlit 관리 6탭·CT·시뮬레이터 | [관리 안내](dashboard/README.md). 고객 화면 검증으로 관리 조작을 통과 처리하지 않음 |
| M8 | React 고객 화면·취향 서랍·코디 보드 | [프런트 안내](frontend/README.md), [실제 브라우저 응답 재생 검증](docs/V1_BROWSER_VERIFICATION_20261119.md) |
| M9 | Compose·health·스모크·로컬 통합 도구 | [로컬 실행/스모크](tools/README_M9.md) |
| M10 | 운영 Compose·이전·Ubuntu·TLS 준비 도구 | [배포 준비](tools/README_DEPLOY.md). 실제 외부 서버 배포 완료가 아님 |

파일이 존재한다는 사실과 모든 수용 기준 통과는 구분한다. 관리 화면의 열린 수동 항목, 실물 모바일, 정식 검색 평가, 과거 추천 timeout 원인은 해당 보고서의 한계를 유지한다.

## 기존 데이터가 있는 PC에서 실행

Docker Desktop/Linux 컨테이너와 프로젝트의 비공개 `.env`, 기존 발행 데이터·Redis/MinIO 볼륨이 필요하다. Git 소스만으로 상품 데이터·사용자 상태까지 제공되는 것은 아니다. `.env`를 예제로 덮어쓰지 않는다.

```powershell
docker compose up -d
docker compose ps
# 코드 변경에 따른 고객 프런트만 교체할 때
docker compose build frontend
docker compose up -d --no-deps frontend
```

일반 `up`은 상시9서비스만 실행한다. `data-pipeline`은 별도 `pipeline` profile의 명시적 작업이며 기존 발행본이 있는 환경에서는 실행할 필요가 없다. `down -v`나 볼륨 삭제·Redis 초기화로 문제를 해결하지 않는다.

스모크는 검수 사용자·이벤트를 생성하는 작업이다. 명령과 AI 모드 확인 조건은 [M9 안내](tools/README_M9.md)를 먼저 읽는다. 개발용 프런트는 `npm --prefix frontend ci`, `npm --prefix frontend run dev`를 사용하며 Docker3000은 빌드된 정적 파일을 제공한다.

## 현재 AI 정책과 검증 한계

2026-11-19 확인한 로컬 gateway는 AI ON이다. A3는 `gemini-embedding-2`/768, A4·A5는 사용자 승인 `gemini-3.1-flash-lite`/MINIMAL이다. 실제 모드는 실행 환경에서 재확인한다.

- `AI_RUN_ID=local-use-20261117`: 생성100회·임베딩200회 세션 누적 상한과 UTC 날짜 기준 합산 일일300회를 함께 적용한다.
- 호출 수 제한이며 금액 상한이 아니다. 실패·timeout·화면 호출도 차감하고 캐시 적중은 실제 추가 호출0이다.
- 세션 원장은 재시작·날짜 변경으로 초기화하지 않는다. 기존 `connection-20261117` 생성13/임베딩6 및 캐시는 보존한다. 새 세션 반복 생성으로 한도를 우회하지 않는다.
- 검색 공유3초/대체 여유0.6초, 생성 최대5초, 검색 요청당 최대2회, SDK 자동 재시도 금지 유지.
- A3/A4/A5 개별 실제 출력·캐시 성공과 신규 질의의 A3 성공 후 A4 timeout은 다른 결과다. A4는 남은 시간 내 시도하고 실패 시 규칙 조건을 보존한다. HTTP200 대체 응답이 생성 성공을 의미하지 않는다.
- 일반 추천·코디·교체는 공급자 호출을 추가하지 않는다. A5는 명시적인 이유 요청에서만 실행한다.

비밀값 없이 현재 설정·남은 사용량 확인:

```powershell
Get-Content -Raw tools/ai_status.py | docker compose exec -T api-gateway python -
```

`counter_present=false`는 키 미존재라는 상태이며 조회 실패와 구분한다. 누적값을 초기화하지 않는다. `AI_AUDIT` 시작/완료 로그 두 줄은 같은 시도의 기록이므로 두 번 합산하지 않는다. 로그 회전·컨테이너 교체 전 필요한 근거는 별도로 보존한다.

실제 연결 근거는 로컬 `evaluation/reports/AI_CONNECTION_FINAL_REPORT.txt`, `AI_CONNECTION_APPROVED13_REPORT.txt`, `LOCAL_AI_USE_REPORT_20261117.txt`에 있다. 원시 보고서·데이터·복구 이미지·비밀 설정은 Git 제외 자료라 다른 PC에는 별도 전달이 필요하다.

## 최신 로컬 보완과 과거 기록

[로컬 완성도 후속 보고서](docs/V1_LOCAL_POLISH_20261119.md)에서 실제 이미지·글꼴/시안 비교, 표시 수정, 제한된 지연 진단과 실행본을 구분한다. 응답 재생 UI 검증은 신규 백엔드 종단 검수나 실물 모바일 검수가 아니다.

예전 README의 M1 수집608건 실패·후속8서비스 미구현·M4에서 끝나는 안내는 당시 단계별 기록이었다. V1 체크포인트의 README와 과거 배포v8에도 있던 문구이며 구현 소스 누락의 근거가 아니다. 원문은 Git 태그 `v1-restored-20261119:README.md`에 보존한다. 과거 보고서나 데이터를 수정하지 않는다.

배포 묶음은 현재 프런트 변경을 포함한다고 간주하지 않는다. 배포 전 새 묶음·해시·포함 목록과 실서버 SSH/HTTPS/복원 검증이 별도로 필요하다.

신상품 제거 정책: `v1-no-newness-20261119`. 기존 freshness_weight/newness_pref는 구형 입력 호환만 유지하며 ignored_fields로 표시하고 계산하지 않는다. 새 입력 UI는 핏·색·가격 문항과 네 가중치를 사용한다. 상품 원문의 신상 표현과 수집 날짜 출처는 신상품 판정 기능이 아니다.

로컬 시연 기준: [2026-11-19 시연 순서](docs/V1_LOCAL_DEMO_20261119.md), [새 정책 실제 평가](docs/V1_LOCAL_FINAL_EVALUATION_20261119.md). 정식 검색 평가·새 정책 AI 실출력·실물 모바일은 별도 미확인이다.
