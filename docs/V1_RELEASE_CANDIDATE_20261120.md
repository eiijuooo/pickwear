# V1 배포 후보 체크포인트 — 2026-11-20

## 최종 판정

| 대상 | 판정 / 확인 범위 |
|---|---|
| 로컬 시연 | 가능: 추천·취향·코디·교체·관리 지표. 기존 실제/격리/응답 재생 근거의 구분 유지 |
| 현재 실행 | 9서비스 healthy, 이전 자동회복 종료 이후 ID·이미지·시작 시각 동일 |
| AI | 운영 ON, A안 유지. A3·온보딩 A4 성공 근거 있음. 검색 A4 timeout, A5 템플릿; 전체 AI 성공 아님 |
| 자동 회복 | 이전 실제 IP변경/동일 컨테이너 시험 통과 재사용. 기동 중502 가능, 무중단 보장 아님 |
| 외부 배포 | 미준비: 현재 실행 환경의 pickwear-m10 프로필 없음. 계정·서울 권한·서버·도메인 미확인 |
| 남은 한계 | 정식 검색 평가, 벡터 의미 호환성, 실물 모바일, 다른 호스트 이미지 로드, 외부 HTTPS 미확인 |

이번은 문서·읽기 확인만 수행했다. 앱 변경·빌드·재시작·전체 평가·객체 복원·공급자 호출 없음.
실행 코드 기준 SHA: `3b3c822e752e33f72901dcbbe58591528378b95d`.
같은 원격 브랜치 SHA를 시작 시 확인했다. 이번 문서 커밋은 이 SHA의 후속이며 실행 이미지 변경을 뜻하지 않는다.
카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119`, personalization/price/diversity/exploration.

## 하나의 릴리스 목록

현재 9개 역할의 실제 Docker Image ID (latest 태그만으로 선택하지 않음):

| 역할 | 실제 이미지 ID | 복구 계층 |
|---|---|---|
| api-gateway | `sha256:5a681b8b53094d18f12ff9ce915f761ba7afa747fa6434e65c74d55038854cb9` | 병렬화 3이미지 |
| search-engine | `sha256:2fd52d469257aef6dd5db52d21681328ae895cd645ae034aba0ddfd5cd8dab3a` | 병렬화 3이미지 |
| rec-models | `sha256:664c3d23fe948fdfff2fbce44bbef5229b54112ad8b67c00cf1af5b63398c13e` | 기본 9이미지 |
| frontend | `sha256:645661493f3d48bfa1f1a777d8d6d6e1ead8ed25da2e5b2cd1db038694cefe8c` | frontend 추가 |
| dashboard | `sha256:f1131d4c4f7a79ed4f038ae439efc25f8021786e724128aec50abe7d01c4d4a3` | 기본 9이미지 |
| ct-pipeline | `sha256:6bdf049f49b1082dce4fc85d0c2efa48c6715c1d4d07883b1165d43757e5e184` | 병렬화 3이미지 |
| simulator | `sha256:75719cce968d3af9cfa7bb5b30e63de5ebf242dbb1227c534394c87228a08c77` | 기본 9이미지 |
| redis | `sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe` | 기본 9이미지 |
| minio | `sha256:b706300e9994b92f0f28e25211150ee4f1f1e81ca68bcaca3d4ffa77775e2924` | 기본 9이미지 |

MinIO 예외: 운영 ID는 위 표의 원본이다. 기본 복구 아카이브에는 rootfs 파생
`sha256:a8b02251e20a982f712f44c3289ca553d5a2c749b89e25cf1d2db1531fe2e6ce`가 들어 있다.
같은 ID라고 주장하지 않는다. 원래 entrypoint/command/settings를 복구 manifest에 맞춰 지정해야 하며 새 컨테이너 기동은 이전 분리 검수에서 확인했다.

공유 코드·데이터 묶음:
- `data/runtime/m10/bundle-v13-v1-autorecovery-20261120.tar`
- SHA-256 `aca16cc05701e3d35e04acab3b46043bcc7fe6f10e28e0c3fc9fc71a119dba18`
- 2,143,252,480 bytes, 파일353·객체20,504. 동명 `.sha256`/`.json`, 내부 `bundle-manifest.json`.
- 이번 TAR에서 추출한 파일 목록/크기/해시: [bundle_files.json](../evaluation/reports/v1_release_candidate_20261120/bundle_files.json).
- registry·current·manifest·점수·centroid 등 파일별 해시는 [inventory.json](../evaluation/reports/v1_release_candidate_20261120/inventory.json)의 data_records에 연결.
- v13 해시/전체 파일 일치는 이전 completion.json 검증을 재사용한다. 이번에는 manifest 읽기와 실제 파일 존재·크기만 확인; 대형 객체/전체 TAR 바이트 재검사 아님.
- 상품 original/thumb 각10,246 + runs12, uploads 제외. 새 정책 runs manifest 포함 근거는 V1_POLICY_AI_BUNDLE 보고서.
- 최신 M6 `m6-20261119-133611-ea4a8cfa`, AB `ab-20261119-134004-7e7b7449`의 완료 metadata/결과 포함.

별도 이미지 복구 자료 적용 순서(아직 외부 전송/다른 호스트 load 미실행):

1. `data/recovery/v1-no-newness-ai-20261119/v1-images.tar`
   SHA `cf29c6809ac34c3c19d00c0a06de2b1ab6a355b8c19ff0dcb12549da7289ff2c` — 기본9이미지.
2. `data/recovery/v1-parallel-20261120/changed-images.tar`
   SHA `90590787ad69b30a83e5acb133464919ff56d3cddf01b2a880f4343ae1df804a` — gateway/search/CT만 최종 역할로 선택.
3. `data/recovery/v1-autorecovery-20261120/frontend-image.tar`
   SHA `a69dde91e76c313da5a383fc132074188a08f5d9b867c77faed0ca8946d48bac` — frontend 최종 역할 선택.
4. 새 서버에서 각 아카이브 SHA 검증 → 순서대로 docker load → 위 역할별 ID를 Compose override의 image에 고정 → 최종 병합 설정의 포트/마운트만 검사.
   원래 frozen Compose는 운영 볼륨을 참조하므로 새 서버/시험 프로젝트에 그대로 적용하지 않는다.

최종 역할은 기본5(rec/dashboard/simulator/redis/MinIO파생)+병렬3+frontend1이다.
각 폴더 recovery manifest와 실행 증거를 함께 전달한다. Git 소스만으로 모든 이미지 재현이 증명된 것은 아니다.
개인 DPAPI·원본 .env·개인 백업은 Git/공유 묶음에서 제외한다. DPAPI는 원래 Windows 로그인 전용이며 Linux 비밀설정 주입 수단이 아니다.

고객 정적 자산: index.html `3214e753dfcd726f3570bc93a3a7c9d04cfcead89d12380ed339f861368ba567`,
JS index-DuHTBryx.js `0fa1d48056ded810da641238e065a32f86c1a0ebb198cee7ffd550e4ce6a2be9`,
CSS index-DVhntZut.css `843d887bed62f84a94a066a5d26bbac489a8624235292add2e077be4b2369897`.
이전 static_assets.json의 실제 실행 바이트 근거를 재사용한다. 같은 frontend Image ID가 유지됨을 이번에 확인했다.
nginx 두 설정의 현재 SHA는 inventory.json, 실행본 일치 근거는 v1_autorecovery_20261120/runtime_artifact.json.

v13의 전체9서비스 재기동을 새로 수행한 것은 아니다. v11의9서비스 기동, v12 앱/데이터 동일성,
v13 새 frontend의 실제 회복·인증·HTTP 검증을 연결한다. 이번 문서만 추가되어 v14를 만들지 않는다.
외부 실행자는 v13 내부의 과거 v8/v10 예시 대신 이 문서와 최신 tools/README_DEPLOY.md를 별도 동봉해 사용한다.

## 5~10분 로컬 시연 (약8분)

1. 0~1분: 고객3000·관리8501 별도 소개. customer /health와 관리 준비 상태 확인. 현재 카탈로그/정책 표시.
2. 1~3분: 검색어·사진·자유 입력 없이 추천. 직접 페르소나 비율 변경→저장 상태→결과·점수·trace 확인. 프런트가 점수를 계산하지 않음을 설명.
3. 3~5분: 실제 상품 고정 코디→세트 탭→고정 표시·예산 구간→비고정 슬롯 교체/더 보기. 실제 응답 합계와 대안 소진 안내.
4. 5~7분: 관리 데이터 파이프라인과 지표. 현재/평가 버전, 계산 시각, 전체10410/서비스10246 분모, Coverage·다양성·반응도 구분.
5. 7~8분: A/B는 동일200명/seed/밴딧, A=4가중치1/B=exploration0의 기존 계산 결과를 보여 준다. 운영·CT는 기존 격리 실행 근거 소개; 운영 CT_RUN_EVAL=0/시뮬레이터 대기 유지.

이번 자동 검수에서는 위 상태변경 시연을 재실행하지 않았다. 사람이 시연하면 취향/이벤트 상태가 바뀔 수 있다.
자유 입력·문장/사진 검색·이유 버튼은 공급자 호출 가능하므로 자동 시연에 넣지 않는다. 과거 성공캐시도 만료 가능.
A3/온보딩 A4 성공은 과거 실제 검수 근거, 검색 A4/A5는 제한 내 대체 경로라고 설명한다.
템플릿을 AI 생성으로 소개하지 않는다. AI OFF HTTP100회 성능과 AI ON 단일 요청2610ms를 섞지 않는다.
고객 응답 재생·격리 실제 저장·관리 격리브라우저·운영 읽기 근거를 각각 구분한다.

## 로컬 운영·복귀 명령 (이번에는 실행하지 않음)

```powershell
docker compose up -d --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:3000/health
Invoke-RestMethod http://127.0.0.1:8501/_stcore/health
# 필요할 때만 안전 종료 / 다시 시작
docker compose stop
docker compose up -d --wait
```

HTML200만으로 준비 완료로 보지 않는다. 기동 중502는 가능하고 healthy 이후 지속실패는 backend health/DNS/nginx 로그부터 확인한다.
IP변경 후 정상화하면 수동 reload가 필수인 상태는 아니다. 원본 데이터 볼륨을 보존하며 down -v/flush/새 프로젝트로 대체 금지.
복귀는 V1_AUTORECOVERY_20261120.md의 frontend 이전 image override + --no-deps 절차를 따른다.
이전 frontend로 돌아가면 고정 DNS 제약도 돌아온다. AI 원장·사용자 상태·current를 과거로 되돌리지 않는다.
신상품 제거 이전 복귀는 V1_NO_NEWNESS_20261119.md의 별도 코드/데이터 절차이며 이번에 실행하지 않았다.

## 외부 배포 사전 준비 — 아직 미완료

2026-11-20 KST 실제 읽기 시도: 기존 tools/lightsail_inventory.py, 기존 로컬 AWS CLI, profile pickwear-m10, 명시적 서울.
결과 `The config profile (pickwear-m10) could not be found`. 현재 실행 사용자 기본 .aws/config 없음, AWS profile/config 경로 override 없음.
[aws_inventory.json](../evaluation/reports/v1_release_candidate_20261120/aws_inventory.json).
인증 계정·서울 권한·기존 인스턴스/고정IP·Ubuntu blueprint/bundle ID·도메인은 모두 미확인이다. 자원이 없다고 단정하지 않는다.
반복 로그인/계정 변경/생성/외부 업로드 없음. 과거 Sydney 지역 제한은 과거 관측이며 현재 정책 조회 성공으로 바꾸지 않는다.
사용자 최소 조치: 사용할 계정의 공식 인증을 이 실행 환경에서 접근 가능한 pickwear-m10 프로필로 준비하고 완료 사실만 알린다.
비밀키/암호/토큰을 채팅에 보내지 않는다. 그 뒤 STS→서울 기존 자원→bundle/Ubuntu 실제 식별자 순서로 읽기 확인한다.
Sydney 로그인 관리 리전을 서울 배포 허가로 해석하지 않는다. 제한이 남으면 계정 관리자에게 서울 권한 확인을 요청하며 임의 업그레이드/조직정책 변경/지역 대체는 하지 않는다.

역사적 승인: 서울 Linux IPv4 8GB/2vCPU/160GB, Ubuntu24.04 x86_64, 서버1대+부착IP, 우선168시간.
2026-11-20 KST [공식 가격](https://aws.amazon.com/lightsail/pricing/) 재확인: 해당 Linux IPv4 사양 월$44, SSD160GB·전송5TB 포함.
시간요금 $0.05913 및7일 약$9.93는 과거 승인 근거이며 이번 계정별 API로 재확인하지 못했다.
VAT10% 가정 $10.93/7일·$48.40/월, 환율/카드수수료·초과 전송 별도. 무료/크레딧 가정 없음.
추가 디스크·스냅샷·도메인/LB는 승인 범위 밖. 중지는 과금 종료가 아니고168시간 자동삭제도 아니다.
생성 직전 실제 사양/가격 차이가 있는지 확인해야 한다. 이번은 생성 승인을 실행하는 작업이 아니다.

배포 실행 전 순서:
1. 인증·서울 권한·중복자원·실제bundle/blueprint 확인, SSH키 선택/공개키 등록→서버 생성→콘솔 호스트 지문 대조→SSH접속.
2. v13 TAR/동명SHA와 위3개 이미지 TAR·manifest를 SSH/SCP로 /srv/bundles에 전달. 지금 외부 전송 미실행.
3. SHA확인→v13에서 tools/bootstrap_ubuntu.sh/import_bundle.py/import_bundle.sh/bundle_common.py/common/object_store.py 추출→bootstrap --install→python3-venv와 지정 의존성 준비→/srv/pickwear files-only 복원.
4. 서버 전용.env chmod600 준비. APP_NAME/MinIO/Redis/ADMIN_TOKEN/SITE_PASSWORD 등 .env.example 이름을 따르고 비밀은 브라우저 번들·명령줄·로그에 넣지 않음. 서버 초기 스모크 AI OFF/키 없음, CT0; 원본PC AI ON은 유지. DPAPI 전송/복호화로 대신하지 않음.
5. 이미지3계층 load/역할 ID 고정, production Compose와새 서버마운트 병합 확인. MinIO/Redis 먼저 준비→논리 객체 import→9서비스 기동. 원본 raw/운영 Redis상태/uploads는 이전하지 않으며 새 사용자 상태로 시작.
6. 외부80/443만, SSH운영자IP 제한. 관리127.0.0.1:18501→container8501, 내부8000/8002/8003/6379/9000/9001 비공개. SSH -L 127.0.0.1:18501:127.0.0.1:18501 터널 사용.
7. 도메인 구매 대신 IP HTTPS 기존 Certbot5.4+ webroot/shortlived 절차. staging/공개발급 구분, 약160시간 인증서와168시간 운영 구분. 갱신 timer→실제renew→deploy hook→nginx -t/reload→외부 serial/notAfter 확인까지 미실행.
8. 같은 원격 서버에서 smoke_test.sh --internal-compose 기본/--no-ai 실행, 사이트/관리인증·이미지·JSON오류·외부포트·재시작 보존 검수. PC localhost 원장과 원격 BASE_URL 혼합 금지.
9. 종료 시 필요한 데이터/설정 백업→명시 승인한 인스턴스 삭제→고정IP 해제/삭제·잔여유료자원과 청구 확인. 이번 자동 삭제 없음.

## 근거와 종료 범위

기존 평가: V1_LOCAL_FINAL_EVALUATION_20261119.md 및 연결 원시 JSON.
기존 기동/AI: V1_PARALLEL_RESTORE_20261120.md, V1_POLICY_AI_BUNDLE_20261119.md.
기존 회복: V1_AUTORECOVERY_20261120.md, completion.json·static_assets.json·runtime_artifact.json.
이번 관찰: evaluation/reports/v1_release_candidate_20261120/inventory.json, bundle_files.json, aws_inventory.json.
추가 공급자0(읽기 전후 원장 동일), 9서비스 재시작 없음. 보호35파일 전체검사는 이전 근거 재사용; 이번에는 .env/registry/current/프록시 설정 해시만 읽었다.
사용자 상태/MinIO 전체 바이트 전후동일성을 새로 측정한 것은 아니다. 이번 작업은 문서외 쓰기 시험/재수집/발행/복원 없음.
관련 앱 변경이 없어 회귀·타입·빌드를 반복하지 않았다. 문서 링크/비밀값/대상 파일 검토 후 같은 브랜치 커밋·푸시한다.
현재 A안은 사용자가 유지하도록 결정했다. B안·모델/시간 변경은 미구현이며 새 제품 결정이 필요할 때만 별도 진행한다.
