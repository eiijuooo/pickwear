# Railway AI 전환과 관리자 HTTPS 검수 — 2026-11-23 KST

> **후속 23:59 KST:** 실제 A4/A5·관리자 HTTPS 실행 조작·현재 한도는 [최종 검수](RAILWAY_FINAL_DEMO_20261123.md)로 이어진다. 아래 과거 실패를 삭제하거나 현재 성공으로 덮어쓰지 않는다.

> **후속 23:09 KST:** 추가 승인된 사진 임베딩 1회로 실제 벡터 검색·12개 상품·로컬 동일 순위·성공 캐시를 확인했다.
> 최신 판정은 [사진 재검수](RAILWAY_PHOTO_RECHECK_20261123.md)를 따른다. 아래는 이전 403 실패 당시의 기록으로 보존한다.

| 항목 | 최종 판정 |
|---|---|
| [고객 HTTPS](https://frontend-production-4a46f225.up.railway.app) | 기존 주소 정상. 인증된 고객 화면 200, `/api/admin/stats` 404 |
| [관리자 HTTPS](https://dashboard-production-c9bab703.up.railway.app) | 별도 로그인 통과. `operator` 암호는 접근 제한된 로컬 `data/runtime/railway-20261123/dashboard-access.env`의 `DASHBOARD_SITE_PASSWORD` |
| Railway AI | gateway와 검색 서비스 모두 ON. Gemini 키 반영 확인. `gemini-3.1-flash-lite` / `MINIMAL`, `gemini-embedding-2` / 768차원 |
| 사진 단독 검색 | **실패**. 업로드 성공 뒤 Gemini A3 권한 거부(403), 고객 응답 503. 벡터 후보와 상품 카드 없음 |
| 실제 공급자 시도 | **임베딩 1회, 생성 0회**. 사진 실패로 동일 입력 재요청을 생략. 성공 캐시 미확인 |
| 로컬 대조 | 동일 사진의 기존 로컬 A3 캐시로 유사도순 12개 재현. Railway 상품 목록이 없어 순위와 품질 비교 불가 |

프로젝트 `pickwear-v1-demo-20261123`, 환경 `production`, Singapore, 카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119`. 이전 키 미등록 상태와 고객·관리 기능 판정은 [전환 준비 기록](RAILWAY_AI_FOLLOWUP_20261123.md)에 남겼다.

## 사진 검색과 원장

두 서비스의 실행 health에서 배포 키가 `present`인 것을 확인했다. 공유 Redis 원장 `railway-demo-20261123`과 UTC 일일 상한 300을 유지하며 세션 생성 0회·임베딩 1회로 설정했다. 기존 이미지로 검색 서비스, gateway 순서로 반영했다. 검색 공유 3초·응답 준비 예약 0.6초, 생성 최대 5초, 모델과 대체 동작을 유지했다.

- 입력 `테스트 바지.png`, 510×680, SHA-256 `3fe20c17667c282b0d3f31ee67a9b1db03e8468a33725584dff2d8525a01a24c`. 새 검수 사용자, 대상 전체, 검색어 없음, 결과 개수 12.
- 실제 고객 브라우저 업로드 검증·저장 완료. 요청 `21908855-7640-4b76-a79b-c74655e1d887`의 검색 로그에서 `A3/embed_image` 시작과 실패를 연결했다. 공급자 시도에 남은 시간은 약 2.33초였고 응답 헤더는 약 93ms에 왔다. 완료 로그 `failure_category=permission`은 코드상 공급자 403에 대응한다. timeout 근거는 없다. 공급자 세부 거부 사유는 현재 로그에서 미확인이다.
- 이 사진 요청의 실제 검색 응답은 HTTP 503이다. 화면은 ‘검색을 일시적으로 사용할 수 없습니다’를 표시했다. 성공한 임베딩·벡터 검색·유사 상품 표시는 없었다.
- A3/A4/A5 누적 차분 `+1 / 0 / 0`, 기존 세션 임베딩 원장 `미생성 → 1`, UTC 일일 원장 `미생성 → 1`. 요청 기준도 `shared_request_ledger` 1회다. 남은 세션 임베딩 0회·생성 0회. AI ON 상태에서 신규 사진을 다시 검수하려면 Gemini 권한 확인과 추가 호출 승인이 필요하다. [Gemini 권한 오류 안내](https://ai.google.dev/gemini-api/docs/troubleshooting)

### 같은 사진의 로컬 결과

로컬 검색 컨테이너에서 같은 PNG의 바이트와 전처리 해시를 검증하고, 기존 Redis에 저장된 768차원 성공 벡터를 읽었다. 동일 발행 카탈로그에서 대상 전체·검색어 없음·상위 12개 조건으로 유사도순을 계산했다. 이 목록은 기본 취향 검수 사용자의 비교 기준이며, 유사도순에는 개인화가 적용되지 않는다. 로컬 공급자 추가 호출은 0회다.

| 순위 | 실제 상품 | 기본 유사도 점수 |
|---:|---|---:|
| 1 | `5339819` 브론슨 Vietnam War OG-107 Utility Fatigue Pants | 0.904143 |
| 2 | `2383020` 유니폼브릿지 cotton fatigue pants regular fit forest | 0.881737 |
| 3 | `3792520` 아웃스탠딩 BACK SATIN FATIGUE PANTS · OLIVE GREEN | 0.865163 |

로컬 상위 12개는 모두 카고/워크 분류였다. Railway는 비교할 후보를 반환하지 않았다. 위 비교 범위는 로컬 캐시 기반 유사도순 재현이다. 원격과의 순위 일치, 개인화 품질, 사진 검색 정확도는 미확인이다.

### 후속 검수와 시연 상한

| 용도 | 필요한 별도 승인 또는 원장 잔량 | 현재 상태 |
|---|---|---|
| 권한 확인 뒤 사진 1장 재검수 | 임베딩 추가 1회와 생성 0회. 성공 캐시 재요청은 추가 0회 예상 | 미실행 |
| 사진만 사용하는 시연 | 처음 보는 사진 N장에 임베딩 N회. 현재 세션 누적이 1이므로 다른 차분이 없으면 임베딩 상한 `1 + N`. 두 서비스의 공통 설정을 맞춤 | 승인된 1회 소진 |
| 텍스트·사진 결합 | 두 입력이 모두 미캐시면 임베딩 2회. 이 경우 요청 상한 2회가 차서 A4는 건너뜀. 캐시로 여유가 있고 문장 조건이 맞으면 검색 A4 생성 최대 1회 | 미확인 |
| 자유 입력 취향 분석 | 규칙 키워드가 없는 검수 문장에 생성 최대 1회. 분석 출처, 저장·복원을 확인 | Railway A4 실출력 미확인 |
| 추천 이유 | 명시적 이유 요청에 생성 최대 1회. 성공한 같은 근거의 재요청은 캐시를 확인 | Railway A5 실출력·대체 화면 미확인 |

온보딩·이유의 검수 한도와 운영 중 사용자들이 쓸 시연 한도는 별도다. 실패나 timeout도 시도 수에 포함한다. 성공 캐시가 확인된 입력만 0회 재사용 후보로 취급한다.

## 관리자 HTTPS

기존 dashboard에 인증 프록시를 반영했다. Railway 공개 도메인은 프록시 `8501`에 연결하고, Streamlit `8502`는 컨테이너의 `127.0.0.1`에만 바인딩했다. 로그인 헤더를 Streamlit에 전달하지 않는다. 건강 확인 `/_stcore/health`는 준비 상태 `ok`만 응답한다. 외부 HTTP는 HTTPS로 301 전환된다. [Railway 도메인 포트 안내](https://docs.railway.com/networking/domains/working-with-domains#target-ports)

1. 분리 Docker에서 상태 응답, 인증 전 401, 웹소켓 401, 별도 계정 200, Streamlit 루프백 바인딩을 확인했다.
2. 실제 Railway 컨테이너에서도 같은 인증과 바인딩을 확인한 뒤 공개 도메인을 만들었다.
3. 새 Edge 프로필에서 익명 페이지 탐색·웹소켓·Streamlit 설정이 차단됐다. 고객 `viewer` 계정으로 관리자 주소를 열면 401이었다. `operator` 로그인 후 TLS WebSocket으로 6개 탭이 실제 렌더링됐다. `10,410 / 10,246 / 10,229` 카탈로그 집계 및 A/B `ab-20261119-134004-7e7b7449`의 발행 버전 확인.
4. 고객 사이트는 200, 고객 경유 `/api/admin/stats`는 404였다. 이번 HTTPS 검수는 관리자 인증과 데이터 표시 범위다. 관리 실행 조작의 이전 증거는 전환 준비 기록에 있다.

## 배포와 보존

| 서비스 | 실제 Deployment ID |
|---|---|
| search-engine | `95d159c3-f25d-44ab-943d-08cdb15e66d2` |
| api-gateway | `0f5a2177-939a-4bc9-88eb-8ad0738f9024` |
| dashboard | `9b89f7eb-0ebf-46d8-b50e-8164326d9df0` |

Dashboard 빌드 SHA `c27a0b9b7aca261064299557ddcbbaed05fbf534`의 선별 소스를 사용했다. 동일 프로젝트 9서비스 `SUCCESS`, 나머지 6서비스 배포 ID 동일, 볼륨 인스턴스 7개 동일. 대표 상품 썸네일과 이전 시험 사용자의 저장된 취향 피처가 이전 자료와 일치했다. 검수 사진은 기존 uploads 수명 정책을 따른다. 로컬 V1 9개 컨테이너의 ID·이미지·시작 시각과 보호 설정 5개 해시가 일치했다.

배포 어댑터 회귀 7개 및 분리 Docker 인증 스모크를 통과했다. 외부 캡처와 원장은 `tmp/railway-20261123/ai-followup/`에 보관한다.

- 사진 응답·화면·공급자 분류 `photo-1795437493737/verification.json`, `01-photo-search.png`, `provider-diagnosis.json`.
- 호출 차분 `photo-ledger-before.json`, `photo-ledger-after.json`. 로컬 유사도순 `photo-local-read-only.json`.
- 관리자 브라우저 `admin-https-1795438095640/verification.json`, `01-catalog.png`, `02-metrics.png`. 도메인과 사전 인증 검사 `dashboard-domain.json`, `dashboard-private-auth-proof.json`.
- 보존 `ai-admin-final-preservation.json`. 관리자 접속과 복귀 방법은 [배포 실행 문서](RAILWAY_DEPLOY_20261123.md)에 있다.
