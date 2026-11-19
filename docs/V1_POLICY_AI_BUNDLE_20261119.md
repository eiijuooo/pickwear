# V1 새 정책 AI 검수·로컬 묶음 — 2026-11-19

시작/평가 체크포인트: `24f3e9a07a487b48ae8fae6fd91bbc69d5f92646`.
브랜치 `codex/v1-remove-newness`, 시작 clean. 원격 브랜치와 `v1-local-demo-20261119^{}`가 이 SHA와 같았다.
기존 태그는 이동하지 않는다. 최종 보관 SHA는 이번 회차 `git_result.json`에 기록한다.

## 판정

| 항목 | 판정 | 이번 실제 범위 |
|---|---|---|
| 기존 AI OFF 평가 | 기존 통과 근거 재사용 | M6/A-B/100회 HTTP/관리6탭을 반복하지 않음 |
| 새 정책 A3 텍스트 | 성공 | 공급자1회, 유한768차원·정규화·hybrid 검색 연결 |
| 신규 검색 A4 | 실패(timeout) | A3 후 잔여1.17초 내 생성 응답 없음; 규칙 조건 보존 |
| 신규 A3+A4 공유3초 동시 성공 | 실패 | HTTP200은 hybrid+규칙 대체이며 전체 AI 성공 아님 |
| 새 정책 A4 온보딩 | 성공·캐시·저장 확인 | 실제 생성, 합100, 동적6키, women/over 유지, 격리 추천 반영 |
| 새 정책 A5 | 실패(timeout) | 5초 마감, 사실 근거 템플릿 반환; 실제 생성 문장 품질 미확인 |
| 최신 묶음/복구 자료 | 아래 산출물 근거 참조 | 로컬 생성·무결성·파일 복원; 외부 배포/전체 객체 복원 아님 |

## 환경·예산·원장

운영9서비스 무재시작. 별도 `pw-v1-policy-ai-20261119` 컨테이너 안에서 기존 gateway/search/rec 앱과 실제 HTTP를 실행했다.
사용자/캐시/밴딧 상태 prefix `v1-policy-ai-20261119:`; AI 공급자 경계만 운영과 같은 prefix의 기존 원장/성공 캐시 사용.
읽기 전용 `.env`를 전용 컨테이너에 마운트했고 일반 평가 환경에는 전달하지 않았다. raw는 마운트하지 않았다.
이미지 저장소는 이 검수에서 사용하지 않았다. 이미지 임베딩은 반복하지 않았다.
검수 후 프로세스와 컨테이너 종료, 전용 namespace 증거는 삭제하지 않았다.

이번 사용: **생성3/4, 임베딩1/2, 합4/6**. 실패도 집계. 자동/수동 재시도 없음.
기존 `local-use-20261117` 원장: 생성9→12/100, 임베딩0(키 없음)→1/200.
UTC20261119 일일7→11/300. 남은88/199, 일일289는 이번 검수 종료 시점 관측값이며 실사용으로 변할 수 있다.
추가 영속 실행 표식은 검수의 재실행을 차단하는 보수적 상한이며 기존 원장을 대체/초기화하지 않는다.
SDK attempts=1. 생성5초, 검색공유3초/예약0.6초/요청당2회, 모델/MINIMAL/768 유지.

## 실제 응답

신규 질의: `검정 셔츠 고요하면서 정돈된 분위기로 입고 싶어요`.
오프라인 가짜 키·DNS 차단으로 실제 입력의 캐시 키 산출 후 읽기 조회: A3/A4 모두 부재. 삭제하지 않았다.
전체 HTTP2509.40ms. A3 provider988.71ms, wait984.86ms, client_ready1.21ms, 검증1.11ms.
벡터 norm1.0000000097,768개 finite. 응답 모델버전 null, usage prompt28(나머지 미수신null).
A4 남은1.171초, wait1172.95ms, client_ready0.128ms, dispatch60.13ms 뒤 응답헤더 미수신.
검정/셔츠/상의 규칙 조건 보존. `degraded=[ai_interpretation]`. A4 성공 캐시 없음.
실제 공급자 시도 A3+1/A4+1을 공통 request ledger와 단계 records로 연결했다.
검수 도구의 최초 사용자/AI namespace 분리에서 gateway 합계 조회가 사용자 namespace를 보아 **응답 합계0 오류**가 있었다.
`validation.json`의 같은 request_id 공통 원장은2이고 원본 HTTP 응답은 그대로 보존한다.
검수 도구만 ai:request 읽기를 공통 원장으로 연결하도록 수정하고 오프라인 회귀로 확인했다.
운영 gateway/search는 원래 동일 namespace여서 이 오류의 운영 발생 근거는 없다. 수정 후 같은 실패 질의를 다시 호출하지 않았다.

온보딩: `고요하면서 정돈된 인상을 전하고 싶어요`, 규칙 키워드 hit0.
전체3285.36ms, provider3211.22ms, response_model gemini-3.1-flash-lite, input1152/output57/total1209토큰.
스키마 검증 통과, 합100, 최종 혼합 비율 practical15/basic15/value2/trendsetter53/quality10/color_point5.
응답 source=rule+ai. 같은 입력 캐시21.34ms, 공급자추가0. select 저장과 실제 추천에 같은 비율 적용.
전용 사용자 features에서 women/over 보존. 운영의 동일 시험 사용자 features는 부재 확인.

A5: 위 실제 추천 첫 상품과 result_request_id에 연결된 검증 근거를 전달했다.
전체5018.78ms, 실제 공급자 wait4969.18ms, client_ready0.195ms. 응답헤더/모델/usage 미수신.
`reason_source=template`, `degraded=[ai_explanation]`:
“관심 상품 종류와의 일치 신호가 추천 계산에 반영됐습니다.”
신상품 주장 없는 템플릿임은 확인했지만 새 정책 실제 생성 문장은 받지 못했으므로 품질 성공으로 기록하지 않는다.

## 원인 범위·수정 여부

클라이언트/SDK 준비 지연은 이번에 재현되지 않았다. A4/A5 모두 남은 시간 안에 공급자 응답헤더가 오지 않은 것까지 확인했다.
HTTP400, 공급자503, 출력 스키마 거부로 추정하지 않는다. 클라이언트 취소 이후 공급자 내부 처리 완료 여부는 알 수 없다.
현재 SPEC2장/5.1은 A3 우선→남은 시간의 A4를 명시한다. 입력상 독립 가능성만으로 병렬화해 이 정책을 바꾸지 않았다.
클라이언트 객체/풀 재사용은 확인했지만 TCP/TLS별 시간은 별도 계측하지 않았다. 공급자 대기 수치에 포함되는 네트워크/서버 내부 시간은 분해·확정하지 않는다.
확인된 서비스 코드 결함은 없으므로 시간/모델/점수/후보/프롬프트 수정 없음. 예비 생성1/임베딩1은 소비하지 않았다.
이번 결과는 단일 표본이며 p95나 안정성 보장이 아니다. 이전 고객 추천timeout 원인도 해결 선언하지 않는다.

## 도구 보완·검사

- `tools/verify_policy_ai.py`: 기존 gateway 경로, 격리 사용자/공통원장, 캐시 성공 때만 재요청, 영속 추가상한.
- `tools/export_bundle.py`: 기존 allowlist에 docs 포함. 실행/복원/최종 평가 문서가 빠지던 이전 내보내기 범위를 보완.
- `tools/capture_v1_recovery.py`: 구 카탈로그 하드코딩을 기본으로 유지하되 명시 expected-catalog로 새 버전 검증. 불일치 시 파일 생성 전 거부.
- `tools/finish_v1_recovery.py`: 기존 MinIO 복구 체크포인트의 동일 컨테이너·원본 이미지·시작시각을 확인한 경우에만 이미 보존된 복구 이미지 재사용. 임의 태그 덮어쓰기/새 rootfs 수집 없음.
- 서비스/프런트 코드 변경 없음. 운영 재빌드·재시작 없음.
- 검사 원문과 명령: `evaluation/reports/v1_policy_ai_20261119/` 및 `tests.txt`.
  pytest는 미설치라 실행되지 않았으며 프로젝트의 unittest로 검사했다. 최초 unittest38개 중5개는 sandbox 임시 디렉터리 접근 오류였고, 작업 폴더 tmp로 바꾼 같은38개는 통과했다. 마지막 MinIO 재사용 회귀를 추가한 최종 **39개 통과·skip0**(10.926초)는 tests_final.txt에 기록했다. 이전19개와38개를 합산하지 않는다. 프런트 변경이 없어 타입/빌드/전체 화면을 반복하지 않았다.

## 로컬 배포·복구 묶음

공유 가능한 최종 코드/데이터 묶음: `data/runtime/m10/bundle-v10-v1-no-newness-20261119.tar`.
v9는 첫 논리 내보내기, v10은 같은 검증된 객체 바이트를 재사용해 최종 도구/문서를 갱신한 고유 버전이다. 두 파일 모두 보존한다.
SHA·크기·목록은 같은 경로 `.json`/`.sha256` 및 archive의 `bundle-manifest.json`.
현재 카탈로그/registry/점수/centroid/FAISS/벡터, 실제 MinIO images와 runs, 최신 완료 M6/A-B 및 실행 문서 포함.
원천DB·uploads·Redis 사용자 상태·.env·키/토큰·개인 복구 자료는 제외.
현재 객체를 논리적으로 읽어 새로 묶되 이미지 바이트는 재가공하지 않는다. 기존 자산과 새 runs의 차이는 별도 비교 JSON에 기록한다.
이미지 재수집·벡터 재생성·재발행·기존 객체 복원은 하지 않는다.

실제9서비스 이미지/실행프런트/현재발행파일/설정 복구 자료: `data/recovery/v1-no-newness-ai-20261119/`.
최초 capture는 기존 MinIO 원본 이미지 ID가 Docker 이미지 저장소에 없어 중단됐다. 원본 서비스는 계속 정상 실행 중이었다.
같은 컨테이너·원본 이미지 ID·시작시각의 `v1-figma-runtime-20261119`에서 보존한 복구 이미지
`sha256:a8b02251e20a982f712f44c3289ca553d5a2c749b89e25cf1d2db1531fe2e6ce`를 재사용한다.
이는 원본 이미지 ID와 다른 기존 rootfs 파생 이미지이며 이번에 실행 복구 검증을 다시 한 것은 아니다.
`.env`, inspect, Compose는 DPAPI CurrentUser 암호화. `v1-images.tar`와 복구 자료는 Git/공개 묶음 제외.
소스와 실행 이미지의 파일 차이를 manifest에 그대로 기록하며 Git 소스만으로 모든 이미지 재현 완료라고 하지 않는다.
복구 폴더 workspace archive는 이번 최종 포장 도구/문서 보완 전 스냅샷이다. 최종 호스트 코드 배포 기준은 v10의 파일 목록/해시이며, 실제 실행 앱은 변경되지 않았다.
DPAPI 복구는 원래 Windows 로그인 필요. 다른 서버에는 비밀설정을 별도로 안전하게 주입해야 한다.

명령(실제 실행 결과 JSON/로그와 함께 확인):
```powershell
.venv\Scripts\python.exe -X utf8 tools/export_bundle.py data/runtime/m10/bundle-v9-v1-no-newness-20261119.tar
.venv\Scripts\python.exe -X utf8 tools/refresh_bundle.py data/runtime/m10/bundle-v9-v1-no-newness-20261119.tar data/runtime/m10/bundle-v10-v1-no-newness-20261119.tar
.venv\Scripts\python.exe -X utf8 tools/import_bundle.py data/runtime/m10/bundle-v10-v1-no-newness-20261119.tar --target data/runtime/m10/v10-files-check --files-only
.venv\Scripts\python.exe -X utf8 tools/capture_v1_recovery.py data/recovery/v1-no-newness-ai-20261119 --expected-catalog v20261119-2200
.venv\Scripts\python.exe -X utf8 tools/finish_v1_recovery.py data/recovery/v1-no-newness-ai-20261119 --reuse-minio-checkpoint data/recovery/v1-figma-runtime-20261119
.venv\Scripts\python.exe -X utf8 tools/verify_v1_recovery.py data/recovery/v1-no-newness-ai-20261119
```
실제 복귀는 현재 사용자/AI 원장을 유지한 채 별도 승인 시 진행한다.
`prepare_v1_restore.py SNAPSHOT NEW_PRIVATE_DIRECTORY`는 준비만 하며 자동 up/데이터 초기화를 하지 않는다.
기존 Redis/MinIO volume을 명시한 frozen Compose와 pinned 이미지로 복귀하므로 볼륨 삭제나 과거 사용자 상태 덮어쓰기는 금지한다.
이번에는 파일 추출·무결성·암호화/Compose/이미지 연결만 검증하며 9서비스 복원 리허설/외부 배포를 반복하지 않는다.

최종 산출물/보존 요약: `evaluation/reports/v1_policy_ai_20261119/completion.json`.
실검수 원문은 search/onboarding/onboarding-cache/select/recommend/explain.json, analysis.json, validation.json,
gateway/search/rec.log에 연결했다. 원문을 수정해 실패를 성공으로 바꾸지 않았다.

## 남은 한계

현재 로컬은 AI ON이며 성공한 온보딩/임베딩 캐시는 재사용 가능하다. 신규 검색 A4·A5는 실패 시 기존 대체 경로로 동작한다.
신상품 제거 전 A3/A4/A5 성공·캐시 근거는 보존하되 새 정책 성공으로 승격하지 않는다.
정식 검색 정답 사람 검토·질의 벡터, 원천 상품 벡터 의미 호환성, 실물 모바일은 미확인.
이번 자동 검수는 실제 격리 gateway/API 확인이고 새 고객/관리 브라우저 검수가 아니다.
AWS·유료자원·외부배포 없음. 기존 보고서/태그/복구본은 보존한다.
