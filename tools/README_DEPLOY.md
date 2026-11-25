> **현재 안내 (2026-11-20):** [V1 배포 후보 릴리스 목록·8분 시연·배포 사전 상태](../docs/V1_RELEASE_CANDIDATE_20261120.md). 최종 묶음은 v13이며 아래 v8/v10/v12 명령은 과거 기록이다. 실제 실행 시 v13 파일명과 동명 SHA를 함께 사용한다. 이번 문서 보완은 v13에 미포함이며 별도 동봉한다.

> **Railway 별도 배포 (2026-11-23):** [실행·복구·중지 안내](../docs/RAILWAY_DEPLOY_20261123.md), [실제 HTTPS 검수 결과](../docs/RAILWAY_RESULT_20261123.md). 로컬 V1과 v13을 보존하고 별도 프로젝트에 배포했다. 아래 AWS/단일 서버 Compose 명령을 Railway에 그대로 적용하지 않는다.

> **실가격 배포 후 검수 (2026-11-25):** [현재 가격의 전환·복귀·품질·지연 근거](../docs/V1_PRICE_STABILITY_20261125.md). 현재 가격은 v20261125-0215. `railway_price_publish.py probe`는 이제 포인터/메모리/manifest/고객 경로가 불일치하면 실패로 종료한다. 복귀 확인 시 이전 버전과 해당 manifest SHA를 명시한다. 다음 가격 발행 및 21시 운영 예약 활성화는 별도 절차·승인 대상이다.

# 새 서버 준비 및 논리적 복원

사용자가 서울 Ubuntu24.04 x86_64 8GB/2vCPU/160GB IPv4 서버 1대와 부착 고정IP를 승인했다.
추가 유료 자원은 승인 범위 밖이다. 현재 실제 생성/설치 여부는 M10_DEPLOY_REPORT.txt에서 확인한다.
기존 로컬 프로젝트는 실행한 채 보존한다. 현재 로컬은 승인된 AI ON, CT_RUN_EVAL=0이다.
아래 서버 준비 절차의 AI OFF는 별도 서버 초기 검증 설정이며 로컬 모드를 바꾸는 명령이 아니다.
Ubuntu24.04 LTS amd64, Docker Compose >=2.24.4를 사용한다. 내부 포트를 공개해 스모크를 해결하지 않는다.

## 계정/서버 준비 순서

1. 비용 승인 후 공급자 공식 사이트에서 사용자 본인이 계정/결제/MFA를 준비한다. 비밀번호·카드·개인키를 채팅에 보내지 않는다.
2. 서버 생성 전에 PC의 OpenSSH 접속 방식을 정하고 사용할 기존 SSH 키를 선택하거나 새 키를 준비한다. 개인키는 PC에만 보관하고 권한을 제한하며 공개키만 서울 리전에 등록한다. 실제 키 이름/경로는 실행 기록에 남기되 키 내용을 출력하지 않는다.
3. 키 준비 후 승인된 서울 Ubuntu24.04 x86_64 8GB 서버1대를 생성할 때 등록한 키를 지정한다. SSH22는 사용자 공인IP/32만 허용한다. 콘솔에서 호스트 지문을 대조한 뒤 PC SSH 접속에 성공해야 아래 설치를 시작한다. 순서는 키 준비 → 서버 생성 → 지문 확인 → SSH 접속 → 설치다.
4. 코드/데이터 묶음·SHA256 sidecar를 scp/rsync로 서버의 새 디렉터리에 복사한다. 비밀은 별도 `.env`에 직접 준비하고 chmod600 한다.
5. 아래 '빈 Ubuntu의 최초 도구 준비' 순서대로 bundle-v8.tar.sha256 검증 후 도구를 꺼낸다.
6. `sudo bash tools/bootstrap_ubuntu.sh --install`로 공식 Docker apt 저장소와 Compose를 설치한다.
   이 명령은 준비만 했으며 실제 Ubuntu 서버에서 아직 실행하지 않았다. 기존 호스트에서 실행하지 않는다.
7. `python3 -m venv .venv; .venv/bin/pip install boto3==1.44.3 python-dotenv==1.2.4 httpx==0.28.1`
   내보내기에는 기존 프로젝트 Python 전체 의존성이 필요하며 가져오기는 위 전송 의존성만 사용한다.

## 묶음

현재 로컬 후속 묶음: `data/runtime/m10/bundle-v10-v1-no-newness-20261119.tar` 및 같은 이름의 `.sha256`/`.json`.
카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119`와 최신 완료 M6/A-B를 포함한다.
아래 v8 예시는 과거 준비 기록이다. v9는 최초 논리 내보내기 중간본이며 최종 소스/복구 도구 보완은 v10에 포함한다. 새 복원에는 반드시 v10의 파일명과 sidecar를 함께 사용한다.
실제 실행 이미지·DPAPI 비밀설정은 별도 `data/recovery/v1-no-newness-ai-20261119/`에 보존한다.
Windows DPAPI 복구 자료는 원래 사용자/PC 전용이며 Git/공개 배포 묶음에 넣지 않는다.
실제 검증 범위와 실행 명령은 `docs/V1_POLICY_AI_BUNDLE_20261119.md`를 따른다.

원본 PC: `bash tools/export_bundle.sh data/runtime/m10/bundle-v8.tar`
파일/객체 SHA-256·크기·catalog_version을 bundle-manifest.json과 sidecar에 기록한다.
Git추적 여부와 무관하게 코드 allowlist를 사용한다. Dockerfile/lock/실행스크립트/.env.example 포함.
실제.env·키·토큰·node_modules·dist·raw·Redis사용자상태·uploads는 포함하지 않는다.
data/index는 current가 가리키는 발행 버전만, processed는 parquet만 포함한다.
완료된 최신 동일 M6 회차의 metadata+추천/코디/검색/지연/AI지표와 최신 완료A/B 리포트를 포함한다.
과거 전체 보고/원시 시뮬레이션은 원본에 보존하며 서버의 관리 리포트에 필요한 세트만 이전한다.
MinIO list_objects_v2 모든 페이지에서 images/와 runs/를 논리적으로 내보내며 메타데이터/Content-Type도 보존한다.
내보내기 전후 객체ETag/크기 목록과 파일해시 변화를 검사한다. 재가공·재수집 없음.
버전관리 활성 bucket의 과거 버전 이전은 지원하지 않아 거부한다. Redis는 새 상태로 시작한다.
사용자 취향·이벤트·밴딧·추천캐시는 이전하지 않았음을 명시한다. 원본 Redis를 초기화하지 않는다.

## 새 디렉터리에서 복원

먼저 files-only로 코드/발행파일을 검증·배치한다. 이 단계는 이미지 복원 완료가 아니며 앱을 시작하지 않는다.
`bash tools/import_bundle.sh /path/bundle-v8.tar --target /srv/pickwear --files-only`
배치 후 새 폴더에서 .env.example을 참고해 별도.env를 만들되 기존 파일을 덮어쓰지 않는다.
필수: APP_NAME, OBJECT_STORE_*4개, ADMIN_TOKEN, SITE_PASSWORD, AI_DISABLED=1 및 기존 모델설정.
COMPOSE_PROJECT_NAME은 새 서버에서는 pickwear, 리허설에서는 pickwear-m10-rehearsal처럼 분리한다.
SITE_PASSWORD는 브라우저 Basic 인증 계정 viewer의 암호다. 프런트 빌드에는 전달하지 않는다.

```bash
export COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
docker compose config --quiet
docker compose up -d minio redis
```

MinIO는 외부 포트가 없다. 가져오기는 서버 내부 Compose network에서 실행한다.
서버에서 gateway 이미지를 빌드한 뒤 전송용 임시 컨테이너에 복원 폴더와 bundle을 명시적으로 마운트한다.
예시(경로/프로젝트명은 실제 값으로 바꾼다. tmpfs·RO 원본 유지):

```bash
docker compose build api-gateway
docker run --rm --network pickwear_default \
  -v /srv/pickwear:/restore -v /srv/bundles:/bundles:ro \
  -e PYTHONDONTWRITEBYTECODE=1 -w /restore pickwear-api-gateway \
  python tools/import_bundle.py /bundles/bundle-v8.tar --target /restore --env-file /restore/.env
bash tools/deploy_up.sh
```

전체 파일/객체 불일치 사전검사 후에만 새 항목을 쓴다. 기존 항목은 같은 해시/메타면 건너뛰고,
다르면 덮어쓰지 않고 실패한다. 객체 Put은 If-None-Match 조건부 생성. 진행 중 중단 시 신규 항목만 남으며
재실행으로 동일 항목을 검증/건너뛴다. 실패 시 기존 데이터를 삭제하지 않는다.
bucket은 비공개로 새로 만들고 uploads/에만7일 수명 정책을 적용한다. images/runs 삭제 정책은 거부한다.

## 사이트 보호/HTTPS

prod override는 !reset/!override로 기존 포트를 제거한다. 80→frontend3000,443→3443만 공개한다.
dashboard/search/rec/gateway/Redis/MinIO는 비공개. 관리 API는 사이트 인증과 X-Admin-Token 모두 필요하다.
관리 컨테이너8501은 서버호스트127.0.0.1:18501에만 게시한다. 아래 SSH터널로 접근한다.
SITE_PASSWORD는 시작 시 tmpfs의640 root:nginx 인증 파일로 바꾸고 nginx 자식 환경에서 제거한다.
화면/API/이미지/health 모두 사이트 인증 대상. 내부 loopback3001 health만 외부에서 도달할 수 없다.
토큰 투영은 operator_start/tmpfs를 사용하며 configs.content readonly 문제를 재도입하지 않는다.

도메인 없이 고정IP용 Certbot webroot를 우선한다. 아래 IP HTTPS 절차 참조.
실제 발급/갱신/외부443 검증 전에는 성공으로 표시하지 않는다. 도메인을 자동 구매하지 않는다.
Docker 공개 포트는 UFW를 우회할 수 있으므로 cloud 방화벽과 최종 merged ports 검사를 함께 사용한다.

## 스모크/재시작/중지

서버의 복원 디렉터리에서(클라이언트PC localhost와 다름):
`BASE_URL=https://SERVER_IP bash tools/smoke_test.sh --internal-compose`
`BASE_URL=https://SERVER_IP bash tools/smoke_test.sh --no-ai --internal-compose`
위 HTTPS 명령은 인증서 발급 후 실제 서버에서 실행한다. HTTP loopback은 SITE_TLS=0인 격리 로컬 리허설에만 사용한다. 사이트 비밀은 해당 루트.env에서 읽는다. search 상태는 Docker 내부에서 확인하고8002를 공개하지 않는다.
--no-ai와 기본 모두 이번AI OFF 정책, 실제 전후 공급자차분0. 실AI ON/인터넷차단 검수가 아니다.
`docker compose stop`/`docker compose up -d`로 볼륨을 유지한다. `down -v`, volume prune 금지.
복구는 기존.bundle/검증sidecar로 새 디렉터리·새 볼륨에 검증하고 준비된 뒤 전환한다.
로그는 역할별10MB×3개로 제한. simulator는 명시적 시작 전 대기한다.
실제 측정·요금·준비/미실행 항목은 M10_PREP_REPORT.txt를 참조한다.

## 빈 Ubuntu의 최초 도구 준비

PC에서 data/runtime/m10/bundle-v8.tar 및 bundle-v8.tar.sha256을 같은 서버 폴더
`/srv/bundles/`에 전송한다. PC의 sidecar 해시와 서버 출력도 비교한다.
전송 전에 SSH로 `sudo install -d -o "$USER" -g "$(id -gn)" -m 0750 /srv/bundles`를 실행한다.
기존 v4는 삭제/덮어쓰지 않는다. 서버에 아직 도구가 없으므로 다음 순서를 사용한다.

```bash
cd /srv/bundles
sha256sum -c bundle-v8.tar.sha256
mkdir -p "$HOME/pickwear-bootstrap"
tar -xf bundle-v8.tar -C "$HOME/pickwear-bootstrap" -- \
  tools/bootstrap_ubuntu.sh tools/import_bundle.py tools/import_bundle.sh \
  tools/bundle_common.py common/object_store.py
cd "$HOME/pickwear-bootstrap"
sudo bash tools/bootstrap_ubuntu.sh --install
python3 -m venv .venv
.venv/bin/pip install boto3==1.44.3 python-dotenv==1.2.4 httpx==0.28.1
sudo install -d -o "$USER" -g "$(id -gn)" -m 0750 /srv/pickwear
bash tools/import_bundle.sh /srv/bundles/bundle-v8.tar --target /srv/pickwear --files-only
cd /srv/pickwear
python3 -m venv .venv
.venv/bin/pip install boto3==1.44.3 python-dotenv==1.2.4 httpx==0.28.1
```

그 다음 별도 `.env`를 chmod600으로 준비한다. SITE_TLS=acme(발급 전 redirect/challenge 전용),
AI_DISABLED=1, CT_RUN_EVAL=0, COMPOSE_PROJECT_NAME=pickwear, 공개80/443을 설정한다.
원본PC의 .env를 덮어쓰거나 채팅/셸로그에 출력하지 않는다. 새 서버 Redis는 빈 상태다.
Docker 그룹 권한을 아직 부여하지 않았다면 아래 Docker 명령은 sudo로 실행한다.
bootstrap이 python3-venv를 설치하므로 venv 생성을 그보다 먼저 실행하지 않는다.

```bash
export COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml config --quiet
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml build minio api-gateway
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d minio redis
sudo docker run --rm --network pickwear_default \
  -v /srv/pickwear:/restore -v /srv/bundles:/bundles:ro \
  -e PYTHONDONTWRITEBYTECODE=1 -w /restore pickwear-api-gateway \
  python tools/import_bundle.py /bundles/bundle-v8.tar --target /restore --env-file /restore/.env
sudo bash tools/deploy_up.sh
```

## SSH 검증과 관리 터널

Lightsail 콘솔의 브라우저 SSH에서 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`로
지문을 확인하고 PC 최초SSH 표시와 일치하는 경우만 신뢰한다. StrictHostKeyChecking=no 금지.
서버 생성은 먼저 실제 account/서울get-instances/get-static-ips/get-bundles/get-blueprints를 조회한다.
로그인 관리 리전과 배포 리전은 별개다. 새 간편 가입 프로젝트는 한국 주소도 시드니로
배정될 수 있으며 CLI의 --region 변경만으로 프로젝트 정책이 바뀌지 않는다.
고급 기능 활성화는 되돌릴 수 없고 지출 한도를 제거하며, 활성화 뒤에도 SCP RegionFloor에서
서울 허용 여부를 확인해야 한다. 현재 서울 서버 승인만으로 이 계정/조직 전환을 실행하지 않는다.
시드니 대체 배포도 하지 않는다. 공식 정책 근거:
https://docs.aws.amazon.com/accounts/latest/reference/project-regions.html
https://docs.aws.amazon.com/accounts/latest/reference/activate-advanced-features.html
하나의 고유 배포 이름을 기록한 뒤 타임아웃 후에는 그 이름의 실재 여부부터 확인한다.
API bundle/blueprint 식별자를 요금 이름에서 추측하지 않는다.
방화벽은 SSH22를 운영자IPv4/32로 제한, HTTP80/HTTPS443만 공개, IPv6 미사용이면 규칙도 비워 둔다.
다음 PC 명령의 SERVER_IP와 개인키 경로는 실제 값이며 키 내용은 출력하지 않는다.

```powershell
ssh -N -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=yes -i <개인키경로> -L 127.0.0.1:18501:127.0.0.1:18501 ubuntu@SERVER_IP
```

이 PC의 http://127.0.0.1:18501은 터널을 통해 서버의18501에 도달한다.
기존 PC 관리8501과 구분한다. 서버에서 `ss -lnt`와 compose bindings를 확인하고
외부에서18501이 닫혀 있는지도 검수한다. 명령 준비와 실제 연결 성공은 구분해 기록한다.

## 고정IP HTTPS와 갱신

공식 근거: https://letsencrypt.org/2026/03/11/shorter-certs-certbot
Certbot5.4 이상, webroot, shortlived(약160시간; 7일 보장 아님). DNS/유료도메인 불필요.
`SITE_TLS=acme`는 challenge 경로만 응답하고 일반HTTP는 HTTPS로 redirect한다.
이 상태에서는 아직 HTTPS 서비스가 없으므로 암호를 입력하지 않는다.
`acme/.well-known/acme-challenge/`의 임시 확인 파일이 외부HTTP로 읽히는지 먼저 확인한다.

```bash
cd /srv/pickwear
sudo bash tools/certbot_ip.sh install
sudo bash tools/certbot_ip.sh staging SERVER_IP
sudo bash tools/certbot_ip.sh issue SERVER_IP
# 별도.env의 SITE_TLS만 1로 바꾸고 나머지 비밀값은 보존한다.
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --force-recreate frontend
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T frontend nginx -c /etc/nginx/site/nginx.conf -t
sudo bash tools/certbot_ip.sh renew-test SERVER_IP
```

staging은 /etc/letsencrypt-staging에 격리하며 live로 배포하지 않는다.
issue는 공개 신뢰 chain·IP SAN·유효기간·키 일치를 검증해 tls/에600 권한으로 복사한다.
pickwear-certbot.timer는 하루2회+무작위지연으로 갱신을 점검한다. 자동삭제 타이머가 아니다.
renew-test는 ACME dry-run 및 deploy-hook 실행으로 nginx 검사/reload를 확인한다.
갱신 hook은 갱신된 lineage를 읽고 파일을 교체하며 nginx -t 실패 시 이전 두 파일을 복구한다.
성공 후 nginx reload 및 외부 인증서 serial/notAfter를 비교해야 실제 새 인증서 사용을 확인할 수 있다.
서버ROOT의 tls 디렉터리 전체를 bind mount해 단일 파일 inode 교체가 막히지 않게 한다.
외부 TLS 검증은 기본 CA 검증을 유지한다. curl -k/브라우저 경고 무시는 통과 근거가 아니다.

서버 내 스모크는 같은 서버ROOT에서 아래 실제 Bash 진입점으로 실행한다.
```bash
sudo env PYTHON=/srv/pickwear/.venv/bin/python bash tools/smoke_test.sh --base-url https://SERVER_IP --internal-compose
sudo env PYTHON=/srv/pickwear/.venv/bin/python bash tools/smoke_test.sh --base-url https://SERVER_IP --internal-compose --no-ai
```
PC에서 공개URL만 호출하면서 PC의 local compose를 검사하는 방식은 금지한다.
사이트 인증 정보는 서버.env에서 읽고 공개URL/명령줄에 포함하지 않는다.

## 168시간 사용 종료 계획

실제 Lightsail createdAt부터168시간 뒤를 KST로 기록한다. 자동 만료/자동 중지 설정이 아니다.
운영 목표168시간과 IP 인증서 약160시간은 별개다. 최초 발급이 늦으면 만료 시각도 달라지므로
실제 notAfter를 확인한다. 타이머 예약만으로 갱신 성공이 아니다. 예약 → 실제 renew 실행/성공 →
deploy hook 실행 → nginx -t/reload 성공 → 외부 제공 인증서 serial/notAfter 일치를 각각 기록한다.
dry-run 성공도 이후 실제 갱신과 외부 인증서 교체 성공을 대신하지 않는다. 서버 검수 전에는 모두 미확인이다.
종료 시: 필요한 새 사용자 상태/객체를 별도 백업하고 복원 가능성 확인 → 승인받은 인스턴스
이름/리전/고정IP를 재조회 → 인스턴스 삭제 → 분리 고정IP release → 남은 snapshots/disks/IP와
Billing을 확인한다. 검수 중 자동삭제하지 않는다. stop만으로 과금이 종료되지 않는다.

## 2026-11-18 고객 프런트 후속 검수 인계
기존 배포 묶음은 최신 고객 프런트 디자인 및 이번 예산 구간/한국어 라벨, gateway 캐시 출처 구분 수정을 포함하지 않는다. 이번에는 외부 배포·묶음 갱신을 수행하지 않았다. 배포 전에 최신 소스·잠금 파일·이미지를 새 버전 묶음으로 검증해야 한다. 과거 묶음과 SHA는 보존한다.

2026-11-18 07:30 로컬 후속: 최신1344px 고객 화면 CSS와 common/request_boundary.py,
api_gateway/app.py·rec_models/app.py의 요청 ID 연결 계측도 기존 배포 묶음에 미포함이다.
다음 배포 전 새 묶음·SHA·목록으로 갱신해야 한다. 이번에는 AWS/배포/새 묶음 생성을 수행하지 않았다.

2026-11-18 박스 모델 정정: 위1344px 고객CSS 설명은 정정한다. 원본content-box1344+padding96과
같은 전체 폭을 위해 앱border-box 컨테이너는1440px로 보정했다. 최신 보고서 상단 참조.
기존 묶음에는 이번 정정과 최신 요청 로그 변경이 미포함이며 외부 배포는 하지 않았다.


## 2026-11-20 최신 로컬 묶음

현재 V1-no-newness/병렬검색 묶음은 `data/runtime/m10/bundle-v12-v1-parallel-20261120.tar`와 SHA sidecar다. v10/v11은 보존한다.
실행이미지는 `data/recovery/v1-parallel-20261120/recovery-manifest.json`의 이전9이미지+변경3이미지 아카이브를 함께 참조한다.
분리 기동은 `tools/prepare_bundle_rehearsal.py BUNDLE NEW_DIRECTORY` 후 생성한 rehearsal.compose.json과 시험.env만 사용한다. 운영 frozen Compose를 프로젝트명만 바꿔 사용하지 않는다.
시험 포트는localhost19300/19501/19000/19002/19090이며 사용 중이면 기동 전에 명시적으로 다른 포트를 선택한다. 기존 폴더를 덮어쓰지 않는다.
동시restart502 관측이 있어 종료는 `docker compose --env-file TEST/.env -f TEST/rehearsal.compose.json -p pw-v1-parallel-rehearsal-20261120 stop`, 시작은 같은 접두명령의 `up -d --wait`를 사용한다. 볼륨 삭제 옵션은 금지한다.
시험 이미지 복원은2객체와runs12개 범위다. 전체 이미지 복원/외부 서버 설치/HTTPS 검수는 별도다. 자세한 검증과 원장·한계는 docs/V1_PARALLEL_RESTORE_20261120.md 참조.

## 2026-11-20 자동 회복 프록시

최신로컬묶음은 `data/runtime/m10/bundle-v13-v1-autorecovery-20261120.tar`와동명SHA sidecar다. frontend이미지추가는 `data/recovery/v1-autorecovery-20261120/` 참조. 이전묶음/이미지/DPAPI는보존한다.
local 및production프록시는DockerDNS를재조회한다. 시험에서backend정상화와실제IP변경뒤수동reload없이API가회복됐다. 현재버전에서는수동nginxreload를일상재시작의필수단계로두지않는다.
운영안전재시작: `docker compose stop` → `docker compose up -d --wait` → customer `/health`/API 확인. 기동중일시502는가능하다. 지속실패는backendhealth·실제IP/DNS·nginx로그를대조한다.
분리시험은생성된rehearsal.compose.json/시험.env/고유project를끝까지명시한다. `prepare_bundle_rehearsal.py`의rehearsal-info lifecycle안내를참고한다. 운영frozenCompose/볼륨으로대체하지않는다.
상세검증과복귀: docs/V1_AUTORECOVERY_20261120.md. 전체객체복원·다른호스트이미지load·실제HTTPS/외부배포는이번에실행하지않았다.
