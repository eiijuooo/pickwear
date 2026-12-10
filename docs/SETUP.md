# 설치·실행·검사

## 준비와 안전한 검사

Python 3.12와 Node.js 24를 기준으로 합니다. `requirements-m4.txt`는 m3→m2 의존성을 포함합니다. 데이터 처리 도구는 `requirements-m1b.txt`도 사용합니다. Redis·객체 저장소·운영 계정은 단위 검사에 연결하지 않습니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-m4.txt -r requirements-m1b.txt
.\.venv\Scripts\python.exe -m unittest tests.test_search_core tests.test_search_parser tests.test_outfit tests.test_request_boundary
cd frontend
npm ci
npm test
$env:VITE_STYLE_V2 = '1'
$env:VITE_ACCOUNT_AUTH = '1'
npm run build
```

프런트 검사는 jsdom 기반이며 실물 휴대폰이나 운영 HTTP 검사가 아닙니다. 일부 Python 통합 검사는 별도 발행 카탈로그·관찰 artifact·실제 Redis·nginx가 필요합니다. `tests/` 전체를 외부 데이터 없이 통과한다고 보장하지 않습니다. 새 공급자 호출이나 운영 변경을 일으킬 수 있는 `tools/`의 실행·배포 도구를 일괄 실행하지 마세요.

## 데이터가 준비된 개발 실행

1. `.env.example`을 개인 `.env`로 복사하고 본인의 설정만 채웁니다. `.env`, 개인 키, 회원 DB는 Git 추적 대상이 아닙니다.
2. 읽기 전용 발행 데이터에서 `DATA_DIR/index/current` 및 해당 버전 폴더를 준비합니다. 필수 파일은 `manifest.json`, `items.parquet`, `item_ids.json`, `item_embeddings.npy`, `faiss.index`입니다. 카탈로그 자격 자료·발행 스타일·색 보정·구매 단위 artifact도 운영과 동일한 해시/버전 계약을 충족해야 합니다.
3. 본인의 Redis·이미지 저장소 및 `SEARCH_ENGINE_URL`, `REC_MODELS_URL`을 설정합니다. 다른 사람의 운영 주소·비밀값·회원 상태를 복사하지 않습니다.
4. 명시적으로 AI 사용을 준비하기 전에는 `AI_DISABLED=1`, 생성·임베딩 한도 `0`을 사용합니다. 사진 임베딩이 없으면 사진 검색은 제한되며 키워드 대체를 사진 검색 성공으로 볼 수 없습니다.

발행 데이터가 있는 경우, 각 터미널에서 같은 데이터·정책과 역할별 설정으로 실행합니다.

```powershell
.\.venv\Scripts\python.exe -m uvicorn search_engine.app:app --host 127.0.0.1 --port 8002
.\.venv\Scripts\python.exe -m uvicorn rec_models.app:app --host 127.0.0.1 --port 8003
.\.venv\Scripts\python.exe -m uvicorn api_gateway.app:app --host 127.0.0.1 --port 8000
```

프런트 개발은 `frontend`에서 `npm run dev`이며 `/api`, `/health`는 8000으로 프록시합니다. 타입 검사·빌드는 `npm run build`입니다. `VITE_STYLE_V2`와 `VITE_ACCOUNT_AUTH`는 **빌드 시점** 설정입니다.

회원 흐름은 HTTPS와 `ACCOUNT_ORIGIN`의 정확한 일치, `ACCOUNT_PROXY_SECRET`을 공유한 nginx→gateway 내부 연결, 쓰기 가능한 `ACCOUNT_DB_PATH`가 필요합니다. 일반 HTTP Vite 주소에서 `__Host-` 쿠키 운영 경계가 동일하게 검증되는 것은 아닙니다. `tests/member_support.py`의 시험 Origin·시험 비밀값은 시험 코드 전용입니다.

## 운영 구성

- Railway 구성: `infra/railway/`의 Dockerfile, 시작 스크립트, nginx 템플릿.
- 기존 Compose 구성: `docker-compose.yml`, `docker-compose.prod.yml`. 초기 로컬 역할 구성 기록이며 최신 회원 운영과 동일한 설정을 자동 제공하지 않습니다.
- `backend-quality.Dockerfile`의 `release-data`는 승인된 발행 묶음을 별도로 준비해야 합니다. Git에는 실제 회원 DB나 운영 발행 전체 데이터를 넣지 않았습니다.
- 회원 gateway는 단일 replica·영속 `/state` 기준입니다. DB 백업은 SQLite backup API를 사용하고 DB/WAL/SHM을 임의로 삭제하지 않습니다.
- 고객 공용 접속창 선택은 `SITE_AUTH_ENABLED`, 회원 인증은 `ACCOUNT_AUTH_ENABLED`로 구분합니다. 관리자 인증과 개인 자료 소유권 검사는 별도입니다.

이 문서는 새로운 서버·유료 환경을 자동 생성하지 않습니다. 현재 운영에 대한 변경은 별도 배포 절차와 검증을 거쳐야 합니다.

## macOS/Linux

Windows 절의 동일한 검사에 대응하는 명령입니다. 공개 패키지 설치는 개발자가 직접 준비하며 이 제출 작업에서는 새 패키지를 설치하지 않았습니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-m4.txt -r requirements-m1b.txt
AI_DISABLED=1 .venv/bin/python -m unittest tests.test_search_core tests.test_search_parser tests.test_outfit tests.test_request_boundary
cd frontend
npm ci
npm test
VITE_STYLE_V2=1 VITE_ACCOUNT_AUTH=1 npm run build
```

별도 lint 스크립트는 현재 정의되어 있지 않습니다. `build`는 TypeScript 타입 검사와 Vite 빌드를 수행합니다. 최신 카탈로그 유지보수 도구는 `tools/catalog_followup/`에 있으며 실제 상품·비용 원장·발행 artifact 없이 무작정 실행하면 안 됩니다. 코드 제공은 새 유료 호출이나 운영 배포 승인이 아닙니다.

## 최신 사진 검색 설정

사진 보정은 `PHOTO_COLOR_RERANK=off/on`으로 제어하며 기본값은 off입니다. 사진의 관찰 결과와 후보 색·품목·넥라인을 비교하고, 명시 문장 조건을 먼저 지킵니다. 운영 기록은 on이지만 제출용 템플릿은 기본 off·사진 일일 한도 0으로 두었습니다. 유효한 카탈로그·벡터·이미지·승인된 AI 사용 범위를 준비한 뒤 동일 역할에 일치하는 설정을 제공해야 합니다.

`AI_PHOTO_MEMBER_DAILY_LIMIT`·`AI_PHOTO_SERVICE_DAILY_LIMIT`은 신규 사진 벡터 호출을 제한하며, 공유 일일·실행 누적 한도도 함께 적용합니다. 성공 캐시 재사용과 새로운 공급자 요청은 구분합니다. 운영 한도나 시연 예외를 개인 개발 설정에 자동 복사하지 않습니다.
