# Railway 외부 배포 검수 — 2026-11-23 KST

> 아래는 초기 배포 당시 기록이다. 현재 AI ON·사진/텍스트·자유 입력·이유·관리자 HTTPS 조작의 판정은 [남은 기능 최종 검수](RAILWAY_FINAL_DEMO_20261123.md), 12/4 준비는 [시연 안내](RAILWAY_DEMO_20261204.md)를 따른다. 초기 실패·미확인 기록은 보존한다.

**고객 HTTPS: https://frontend-production-4a46f225.up.railway.app — 실제 상품 이미지·키워드 검색·정렬·취향 저장/복원·고정 코디/슬롯 교체 통과. 사진 유사 검색은 AI OFF로 미확인.**

시연 계정은 `viewer`. 암호는 Git 제외·사용자/SYSTEM 접근 제한된 로컬 `data/runtime/railway-20261123/demo-access.env`에서 전달한다. 본 문서에는 비밀번호나 키가 없다.

## 최종 판정

| 대상 | 판정 | 실제 확인 범위 |
|---|---|---|
| 외부 HTTPS·인증 | 통과 | 새 Edge 브라우저 context. 비인증 페이지/API401, 인증 후 이용, 고객 `/api/admin`404 |
| 상품 이미지 | 통과 | 전체20,504객체 복원·해시 검증. 외부 원본/썸네일6표본 SHA·디코딩 확인 |
| 검색·정렬 | 통과 | 실제 `바지` 입력, 반환12개. 유사도순/개인화순의 화면 상품ID 순서가 각각 API 목록과 일치 |
| 취향 저장·복원 | 통과 | 실제 저장 API/새 Redis, 남성·regular 설정 후 빠른 비율2회 변경. 최종2%/98% 새로고침 복원, 대상/핏 유지 |
| 고정 코디·교체 | 통과 | 실제 상품1327522 고정, 반환3세트 모두 고정 유지, 2안 선택·비고정 상의 교체·표시 합계 확인 |
| gateway 재배포 | 통과, 일시 중단 있음 | 사설 IP 변경 확인. frontend 재시작 없이 약32초 시점 정상 응답 관측, 기존 페이지POST·이미지·저장값 유지 |
| 관리자 | 표시·자료 연결 통과 | 공개 도메인 없음. 계정 SSH 터널로6탭, 현재 카탈로그와 완료 M6/A-B 출처 확인. 실행 버튼은 이번에 누르지 않음 |
| CT·simulator | 대기 기동 확인 | CT_RUN_EVAL=0, simulator serve. 자동 평가/합성 트래픽 실행하지 않음 |
| 사진 업로드 | 업로드 확인 / 유사 검색 미확인 | 제공된 `테스트 바지.png`1회. 검증·MinIO 저장 완료, 이미지 전용 검색503, 공급자0. A3 성공/유사 상품 반환 없음 |
| AI 실출력 | 이번 배포 미검수 | 원격AI OFF·공급자 키 없음·생성/임베딩 허용0. 로컬AI ON은 변경하지 않음 |
| 로컬 V1 보존 | 확인 범위 통과 | 기존9컨테이너/이미지/시작시각/마운트 유지·healthy. .env/registry/current/Compose5해시 동일 |

핵심 고객 시연은 가능하다. 사진 검색까지 포함한 전체 완료, 무중단 배포, Railway 정식 p95 통과로 해석하지 않는다.

## 실행 기준과 배포

- 새 브랜치 `codex/v1-railway-20261123`, 시작 SHA `9baa4c0b57b3dd7d7925462ca734fb563114a07c`.
- Python 서비스·Redis 실행 소스 SHA `08c268f00bfba3c33719852a98d90bce0fae6fa3`.
- frontend 빌드 SHA `7f0126191a6006379bfe7bcfc31bc563cd94a762`; MinIO 빌드 SHA `ba57203d366e787da77a98a953914a3e0557cb67`.
  이후 해당 역할 실행 파일 변경 없음. 최종 후속 커밋은 검사 도구·문서 보완이며 앱을 다시 배포할 이유가 없다.
- 프로젝트 `pickwear-v1-demo-20261123` / `d8d49332-064e-44eb-b0e0-92b2710a192c`, production `cd8186ce-59e9-483b-a169-979c1b2a0072`.
- 9역할 모두 Singapore `asia-southeast1-eqsg3a`. 실제 선택 가능한 목록에 서울은 없어 가까운 아시아 지역을 사용했다.
- 카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119`, 가중치 personalization/price/diversity/exploration.
- gateway/search/rec 모두 같은 버전을 실제 로딩. 전체10410/서비스10246/벡터10229/서비스 벡터없음17.
- 런타임/발행 registry SHA 모두 `8640cb27d751178bca7cf9d07a11e9d768a00aa7cca5a4dc5da39e680b8d33fd`.
- [서비스별 Deployment ID·이미지 digest·볼륨·지역](RAILWAY_RELEASE_20261123.json). 가변 latest 태그만을 복구 기준으로 삼지 않는다.
- Railway GitHub 앱의 비공개 repo 접근 거부로 원격 SHA를 먼저 확인한 뒤 공식 CLI로 커밋의 빌드 대상154파일만 업로드했다. 저장소 전체/미커밋 작업/비밀/상품 데이터를 코드 업로드에 포함하지 않았다.
- 기존 `fit-find` 프로젝트, 로컬 Compose, 기존 V1 브랜치/복구 태그는 변경하지 않았다.

## 실제 복원과 영속성

원본 v13 `data/runtime/m10/bundle-v13-v1-autorecovery-20261120.tar`의 SHA는
`aca16cc05701e3d35e04acab3b46043bcc7fe6f10e28e0c3fc9fc71a119dba18`이다. 원본은 보존했다.

선별 전송물은 [실행 문서](RAILWAY_DEPLOY_20261123.md)에 파일명/크기/SHA를 기록했다.
발행/processed/완료 평가24파일을 gateway/search/rec/CT 각각의 새 `/state`에 복원했다.
각 역할은 공유 Windows bind mount 대신 같은 버전의 독립 복사본을 읽는다. 임베딩 생성·수집·발행·평가 재실행 없음.

새 private MinIO bucket `pickwear-demo`에 원본10246·썸네일10246·runs12=20504객체를 복원했다.
기존 import 도구가 선별 TAR의 모든 파일/객체 해시, 복원 객체별 재조회 SHA를 확인했다.
전체 키/크기 목록의 정렬 해시도 manifest와 일치: `e6beb8d21ebc09a99d883d5efde5bc641d75f6d9b41a7b514b8b9dc84021db14`.
0바이트0. 사진 시험 후 uploads1개는 별도이며 7일 수명 규칙 대상이다. 상품/runs의 보존 개수는 여전히20504다.

외부 HTTPS `/api/images/{id}?size=original|thumb`은 상의5287968·하의1327522·아우터5991805, 총6응답을 manifest SHA와 대조하고 디코딩했다.
전체 객체를 외부 브라우저로 모두 읽은 것은 아니다. 전체복원 해시 검증과 외부 경로6표본 검증을 구분한다.
동일 MinIO 영속 볼륨의 재배포 후에도 키/크기 목록과6표본이 유지됐다.

새 Redis는 AOF·새 `/data` 볼륨을 사용한다. 기존 로컬 사용자·이벤트·밴딧·AI 원장을 옮기지 않았다.
이번 브라우저 시험은 새 Railway 시험 사용자 상태에만 기록했다. gateway 재배포 뒤 features 내용과 이미지 바이트가 동일했다.
Redis 컨테이너 자체 재시작/새 서버로 사용자 상태 복원까지 이번에 검증한 것은 아니다.

## 외부 브라우저·화면 근거

Windows Edge 실제 Chromium 렌더러, headless, 1600×1000 CSS px, 새 context로 수행했다. API 대역/응답 재생 없음.
실물 모바일이나 다른 물리 기기 검수로 표현하지 않는다. 기존1440/390px 수용 결과는 재사용했고 화면을 개편하지 않았다.

| 근거 | 위치 (`tmp/railway-20261123/`) |
|---|---|
| 고객21개 확인점, 실제 응답·request_id | `browser-1795432959569/verification.json` |
| 찾기 / 취향 / 검색 / 교체 후 | 같은 폴더 `01-find.png` / `02-preferences.png` / `03-search.png` / `04-outfit-swap.png` |
| 관리자6탭 최종 표시·출처 | `dashboard-1795433111549/verification.json`, `1-tab.png`~`6-tab.png` |
| gateway 재배포·실제 IP·9회 관측 | `recovery-1795433195864/verification.json`, `after-gateway-redeploy.png` |
| 사진1회503·실제 화면 | `photo-off-1795433683731/verification.json`, `photo-ai-off.png` |
| 외부6이미지·정적 자산·SPA | `http-check-203246.json` |
| 전체복원 / 목록 / 재기동 후 | `minio-restore-result.json`, `minio-inventory-final.json`, `minio-post-redeploy.json` |
| 실제 로딩·평가·AI·로컬 보존 | `service-versions-final.json`, `reports-and-ct.json`, `ai-final-configured.json`, `local-preservation-normalized.json` |

초기 관리자 캡처 `dashboard-1795432959576`은 일부 위젯이 로딩 중이었다. 렌더 완료를 기다린 후 최종 캡처로 교체했고 원본 증거는 삭제하지 않았다.
초기 사진 프로브는 구체적 AI OFF 문구를 예상했지만 실제로는 일반503 문구여서 assertion이 실패했다. 실패 기록을 보존하며 사진 성공으로 바꾸지 않았다.

실제 코디 예: 선택 하의1327522/59,400원 고정 → 3세트 → 2안 → 상의5287968에서7000586으로 교체.
교체 응답의 합계194,800원·점수0.632848698...가 화면194,800원·0.633과 일치했다. 가격/점수는 서버 값을 표시했다.

공개 index/CSS/JS SHA는 기존 V1 정적 산출물과 일치한다.

| 자산 | SHA-256 |
|---|---|
| index.html | `3214e753dfcd726f3570bc93a3a7c9d04cfcead89d12380ed339f861368ba567` |
| index-DVhntZut.css | `843d887bed62f84a94a066a5d26bbac489a8624235292add2e077be4b2369897` |
| index-DuHTBryx.js | `0fa1d48056ded810da641238e065a32f86c1a0ebb198cee7ffd550e4ce6a2be9` |

번들에 새 배포 비밀값·railway.internal·localhost/PC IP URL 없음. `/api`·이미지·쿼리·POST는 같은 인증된 HTTPS를 경유한다.

## 기동 문제와 해결 범위

1. 체험 상태 서비스5개/볼륨500MB: 사용자 직접 Hobby 활성화 뒤 실제 한도 확인. 승인 없이 구독·요금 범위를 확대하지 않음.
2. Redis 기동 시 root600 임시 설정을 redis 사용자로 읽지 못함: Railway 전용 시작 스크립트에서 파일 소유권 수정. 기존 로컬 Redis 무변경.
3. 초기 데이터 수신 `/readyz`에서 실제 앱으로 전환 시 이전 배포 manifest 재사용: `redeploy`가 과거 경로를 유지해404. 실제 `/health` 설정 후 새 코드 업로드로 전환. watchPatterns로 SKIPPED 된 기록도 보존.
4. MinIO 복원 후 메모리4.58GB 중 파일 캐시4.24GB, 프로세스 RSS 약166MB: 복원 완료 후 같은 이미지/영속 볼륨으로 원격 MinIO만 재배포. 임시 TAR가 없는 새 컨테이너에서82MB 관측, 이미지 보존 재확인.
5. 관리자 SSH 진단 프로세스의 SETTINGS_FILE 미지정401: 실제 Streamlit 장애가 아니었다. `/app/.env` 경로만 지정해 동일 관리자 읽기200 확인. 토큰은 출력하지 않음.

gateway 재배포는 `bcf7bbbc-aabd-44f8-999c-5036a125ebd3` → `14a924ff-2cd1-4701-972b-bc0d8289eb75`.
IPv4 `10.173.246.109` → `10.196.142.177`, IPv6도 변경됐다.
약11.3초 시점502,14.9/23.4초 시점5초 클라이언트 대기 초과,31.6초 시점부터200/ok를 관측했다.
마지막3회 정상 뒤 같은 열린 고객 페이지의 POST 검색·저장값·원본/썸네일을 확인했다. frontend reload/restart 없음.
관측 간격이 있으므로 정확한 전체 장애 시간·무중단 보장·정식 성능 통계는 아니다.

## AI·평가·남은 제한

원격 AI_DISABLED=1, 공급자 키 missing, 생성/임베딩 검수 허용0. A3/A4/A5 공급자 시도 계측0이며 사진 응답도 provider_calls0이다.
새 Redis의 실제 원장 키는 null(아직 생성되지 않음)로 보존했다. null을 측정된 누적0과 동일한 값이라고 주장하지 않는다.
기존 로컬 .env 해시 동일, 로컬 AI ON/모델/한도/원장은 이 작업에서 변경하지 않았다. 로컬 원장의 전후 값 전체 비교는 이번 범위가 아니다.

사진 `테스트 바지.png`는 입력 검증21.6ms·객체 저장34.2ms trace를 남겼다.
request_id `62099a1e-10e3-4c3b-a453-61fc9c0d3528`, 응답503, 화면 “검색을 일시적으로 사용할 수 없습니다”.
기존 search 엔진은 이미지 임베딩이 없으면503 `image_embedding_unavailable`, gateway는 상류 실패를 일반503으로 변환한다.
이번에는 이 기존 계약을 변경하지 않았다. 새 AI 키/승인 호출 예산 없이 실제 A3 성공이나 사진 유사도를 검증하지 않았다.

관리 화면의 M6 `m6-20261119-133611-ea4a8cfa`와 A/B `ab-20261119-134004-7e7b7449`는 보존된 완료 평가다.
리포트 자체 catalog_version도 v20261119-2200, policy도 v1-no-newness-20261119다. 과거 AI OFF 평가를 Railway 새 p95로 표시하지 않았다.
CT는 관측 모드이며 기존 임계값에 따른 코디 지연/캐시 경보가 관측됐다. 새100회 성능 평가나 CT 자동 평가를 실행하지 않았다.
정식 검색 정확도·벡터 의미 호환성·실물 모바일·현재 정책 A5 실출력·AI ON 공유3초의 기존 한계는 남아 있다.

## 비용·검사·보관

Hobby 사용자 활성화 확인. 승인 범위는 12/4까지 총사용료 $15, 새 부가 자원/도메인/외부 AI 비용 승인 없음.
20:28경 API 관측: workspace 사용액 약$0.03028, 이 프로젝트 약$0.02989. 초기 API 예상청구액은 긴 유지비 추정으로 사용하지 않았다.
복원 캐시 해소 뒤9역할 메모리 합계 약2.08GB, CPU 약0.024vCPU 관측.11일 동일 수준이면 메모리 약$7.64·CPU 약$0.18에 저장/전송/시연 부하가 더해진다.
$10~15 예상 범위를 유지하며 트래픽·메모리 변화·세금/크레딧 때문에 실제 청구액은 달라진다. $15 자동 중지 장치는 없다.
[공식 단가](https://docs.railway.com/pricing/plans), [실사용 볼륨 과금·재배포 중단 조건](https://docs.railway.com/volumes/reference).

- 배포 어댑터/선별/재프로비저닝 방지 오프라인5검사 통과. 첫 Windows 샌드박스 임시 폴더 권한 실패는 실행 환경을 구분해 보존했다.
- 격리 Docker 프록시6항목(인증/admin/경로·POST·헤더/이미지query/8MiB 제한/SPA) 통과. 이를 외부 E2E로 대신 세지 않음.
- 실제 frontend Docker 빌드의 `tsc --noEmit && vite build` 통과. React/Vite/운영 의존성 일괄 업그레이드 없음.
- 모든9역할 실제 Railway 빌드·기동 성공. frontend 정적 자산은 V1과 동일하고 백엔드 점수/후보/사용자 흐름/정책 무변경.
- 코드 변경은 `.dockerignore`, `infra/railway/*`, `tools/railway_*`, 관련 검사/문서에 한정.
- 데이터/개인 설정/원본.env/SSH 개인키/인증 캐시/복구 아카이브/브라우저 원시 결과는 Git 제외. 소수 공개 가능한 요약 JSON만 문서와 함께 보관.
- 종료·재기동·복귀·SSH 터널은 [실행 문서](RAILWAY_DEPLOY_20261123.md). v13과 기존 실행 복구 자료는 보존했으며 새 묶음을 만들지 않았다.
- 최종 도구/문서 커밋·원격 전체 SHA 확인은 로컬 `tmp/railway-20261123/completion.json`과 완료 응답에 기록한다. 기존 태그는 이동하지 않는다.

## 시연 동선

1. 외부 HTTPS를 열고 viewer로 인증한다. 초기 추천과 실제 상품 사진을 확인한다.
2. **옷 찾기 → `바지` 검색 → 유사도순/개인화순 비교.** 취향 서랍에서 비율을 조절하고 새로고침 복원을 보여 준다.
3. **고른 옷 고정 → 코디 보드 → 세트 전환 → 비고정 상의 교체.** 검수 상품1327522를 사용할 수 있으나 현재 취향/밴딧에 따라 순위는 달라질 수 있다.
4. 관리 터널에서 현재 카탈로그와 지표의 평가 시각/정책을 짚는다. 과거 완료 평가임을 설명한다.
5. 사진 버튼은 AI OFF 제한이 있으므로 이번 제출의 성공 시연 동선에 넣지 않는다. 실제 성공한 로컬 과거 캡처와 현재 Railway 실행을 혼동하지 않는다.
