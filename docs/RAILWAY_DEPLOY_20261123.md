# V1 Railway 배포 — 2026-11-23

이 문서는 이번 Railway 전용 구성을 설명한다. 실제 결과는 [외부 배포 검수 보고서](RAILWAY_RESULT_20261123.md)와 [역할별 릴리스 목록](RAILWAY_RELEASE_20261123.json)을 따른다.
초기 배포 이후의 AI ON 및 별도 관리자 HTTPS 상태는 [후속 검수](RAILWAY_AI_ADMIN_20261123.md)를 따른다.
11/23 23:59 KST 최종 AI·기능·역할별 배포 상태는 [남은 기능 최종 검수](RAILWAY_FINAL_DEMO_20261123.md)와 [실행 목록 JSON](RAILWAY_FINAL_DEMO_20261123.json), 12/4 운영 계획은 [시연 안내](RAILWAY_DEMO_20261204.md)를 우선한다. 이전 회차 수치는 당시 기록으로 보존한다.
로컬 Compose, 기존 복구 태그, v13 묶음은 유지한다. 새 UI·V2·점수식 변경은 없다.

## 대상과 승인

- 브랜치: `codex/v1-railway-20261123`, 시작 코드 `9baa4c0b57b3dd7d7925462ca734fb563114a07c`.
- 새 프로젝트: `pickwear-v1-demo-20261123` / `d8d49332-064e-44eb-b0e0-92b2710a192c`.
- 환경: `production` / `cd8186ce-59e9-483b-a169-979c1b2a0072`.
- 지역: Singapore `asia-southeast1-eqsg3a`. 실제 API에 서울 지역은 없다.
- 기존 `fit-find` 프로젝트는 이 배포의 대상이 아니다.
- 사용자는 12월 4일 최종 데모까지 총사용료 $15 범위를 승인했다. 구독 활성화·결제 확인은 사용자가 직접 한다.
- 최초 API는 이름 HOBBY, 실제 `isTrialing=true`, `isUsageSubscriber=false`, 서비스 5개·볼륨당 500MB로 반환했다.
  상품 이미지 약 2GB / 9개 역할에 부족하다. 실제 한도 확장 전 무리하게 복원하지 않는다.
- 사용자의 Hobby 결제 완료 후 `isTrialing=false`, `isUsageSubscriber=true`와 50서비스/10볼륨/볼륨당5GB 한도를 확인하고 진행했다.
- [공식 단가](https://docs.railway.com/pricing/plans): Hobby 월 최소 $5는 사용료에 포함된다.
  메모리 $10/GB·월, CPU $20/vCPU·월, 볼륨 $0.15/GB·월, 전송 $0.05/GB.
  최종 Railway 관측 메모리 약 2.08GB, CPU 약 0.024vCPU를 11일 유지하면 메모리 약 $7.64, CPU 약 $0.18 추정이다.
  여기에 실제 사용 볼륨·외부 전송·기동 및 시연 부하를 고려해 12/4까지 $10~15 예상 범위를 유지한다. 확정 청구액이나 상한 보장은 아니다.
  기존 크레딧 $4.81688의 최종 결제 적용과 세금은 확정 청구액으로 가정하지 않는다.
  $15는 승인 범위이며 플랫폼 자동 차단은 설정하지 않았다. CLI 사용 한도는 workspace 범위라 기존 fit-find까지 중지할 수 있어 임의 적용하지 않았다.
  시연 전 `railway usage projects --workspace 33ff48e9-6cc4-44ca-ac70-d4059f86371e --json`으로 이 프로젝트 사용액을 확인한다.
  예상 누적이 $15를 넘으면 아래 절차로 이 프로젝트만 중지하거나 추가 승인을 받아야 한다. 자동 종료/장기 모니터링은 설정하지 않았다.

## 서비스 설정

모든 Docker 빌드 컨텍스트는 저장소 루트다. 공유 Python 모듈과 잠금 파일을 포함하되 데이터·비밀값은 제외한다.

| 역할 | Dockerfile (`infra/railway/`) | 포트 | 새 영속 볼륨 | 외부 공개 |
|---|---|---:|---|---|
| Redis | redis.Dockerfile | 6379 | /data | 없음 |
| MinIO | minio.Dockerfile | 9000 | /data | 없음 |
| 검색 | backend.Dockerfile | 8002 | /state | 없음 |
| 추천 | backend.Dockerfile | 8003 | /state | 없음 |
| gateway | backend.Dockerfile | 8000 | /state | 없음 |
| frontend | frontend.Dockerfile | 3000 | 없음 | Railway HTTPS + 기존 Basic 인증 방식 |
| dashboard | dashboard.Dockerfile | 8501 | 없음 | 별도 운영자 Basic 인증이 걸린 Railway HTTPS |
| CT | backend.Dockerfile | 없음 | /state | 없음, CT_RUN_EVAL=0 |
| simulator | backend.Dockerfile | 없음 | /state | 없음, serve 대기 |

`tools/railway_control.py`는 이 프로젝트 ID만 허용한다. 실제 계정 한도를 확인하고 빈 서비스를 만든 뒤
변수와 새 볼륨을 구성한다. 원본 비밀 파일을 읽거나 기존 프로젝트를 변경하지 않는다.
`provision`은 최초 준비 전용이며 배포 이력이 있는 서비스가 발견되면 중단한다. 현재 환경에서 다시 실행하지 않는다.
초기 데이터 수신 모드는 `BOOTSTRAP_ONLY=1` / `/readyz`이며 **앱 준비 완료가 아니다**.
복원이 끝난 검색·추천·gateway만 해당 값을 0으로 바꾸고 원래 `/health`로 기동한다.

고객 nginx는 `/etc/resolv.conf`의 플랫폼 DNS와 5초 갱신을 사용한다.
`/api` URI·query·POST 본문을 그대로 보내고 Basic 인증 헤더와 관리자 토큰은 상류로 전달하지 않는다.
`/api/admin` 및 하위 경로는 404. `/readyz`만 최소 문자열로 인증 없이 응답한다.
일반 `/health`는 사이트 인증 뒤에 있다. 업로드 제한 8MiB와 기존 timeout은 유지한다.
새 환경의 private IPv4를 사용하며 모든 서버가 0.0.0.0에 listen한다. 실제 DNS 연결은 배포 후 확인한다.

## 비밀값과 AI

새 Railway 전용 site/Redis/MinIO/admin 비밀값만 생성한다.
보관은 Git 제외 `data/runtime/railway-20261123/.env`이며 Windows ACL을 현재 사용자와 SYSTEM으로 제한한다.
CLI API 변수는 stdin으로 전달하므로 비밀값을 명령줄·Git·로그에 넣지 않는다.
Python 역할은 시작할 때 필요한 변수를 컨테이너 `/app/.env` 0600으로 투영해 기존 설정 로더를 유지한다.
로컬 `.env`, DPAPI, 기존 사용자 피처·이벤트·AI 원장·업로드는 가져오지 않는다.

초기 배포는 AI_DISABLED=1, 검수 허용량 생성0/임베딩0, 공급자 키 없음이다.
후속 배포에서 gateway와 검색 서비스에 키를 연결해 AI ON으로 전환했다. 최초 사진 임베딩은 권한 오류로 실패했으나 추가 승인 1회로 같은 사진의 실제 검색·상품 표시와 성공 캐시를 확인했다.
사진 재검수 종료 때는 임베딩2/2·생성0/0이었다. 추가 승인된 검수 후 현재는 **임베딩3/3·생성4/4**, 새 호출 잔량0이다. 두 서비스의 공통 run_id는 `railway-demo-20261123`로 유지한다. 원장 초기화나 UTC 일일 잔량을 통한 추가 승인은 하지 않는다.
실제 텍스트 임베딩·자유 입력A4·이유A5는 성공했고 검색A4는 timeout 대체였다. 최신 호출 차분은 [최종 검수](RAILWAY_FINAL_DEMO_20261123.md), 이전 실패·관리자 인증 근거는 [AI 전환 검수](RAILWAY_AI_ADMIN_20261123.md)를 참고한다. 12/4에는 성공 사진 캐시가 만료되므로 [별도 운영 한도](RAILWAY_DEMO_20261204.md)가 필요하다.

## 선별 복원

원본 v13: `data/runtime/m10/bundle-v13-v1-autorecovery-20261120.tar`.
SHA-256 `aca16cc05701e3d35e04acab3b46043bcc7fe6f10e28e0c3fc9fc71a119dba18`.
카탈로그 `v20261119-2200`, 정책 `v1-no-newness-20261119`.

`tools/railway_prepare_data.py`는 원본을 변경하지 않고 다음 두 전송물을 새 폴더에 만든다.

- `catalog-reports.tar`: 발행본·processed·완료 M6/A-B 리포트 24파일, 78,315,520바이트.
  SHA `1d0e0c1b93df6b23e09635a08bf7b3122114ba4ab89a0997e62bb0718e8c6125`.
- `catalog-assets.tar`: 위 24파일 + 원본10246·썸네일10246·runs12=20504객체, 2,140,928,000바이트.
  SHA `277fcab7e380c5d0d4a2e6a4b1bb654c76323b64559cd7f65b835208d2e1b24c`.

전송은 인증된 Railway `service files upload` 또는 `volume files upload`만 사용한다.
공개 버킷/URL/Git에는 데이터를 올리지 않는다. MinIO 복원에는 원본 TAR와 staging을 위한 약 4.3GB 이상의
임시 디스크, 약 2.1GB 이상의 새 볼륨 여유를 실제로 확인한다. 파일 시스템 오버헤드도 남긴다.
기존 `tools/import_bundle.py`를 실행해 membership·크기·각 SHA를 검사한다.
동일 기존 파일/객체는 보존하고, 충돌 시 중단한다. current는 마지막에 쓴다.

```powershell
# repo root; CLI는 공식 버전 5.75.0을 tmp/railway-cli에 설치한 경로
$cli = '.\tmp\railway-cli\node_modules\@railway\cli\bin\railway.exe'
.\.venv\Scripts\python.exe tools/railway_control.py capacity
.\.venv\Scripts\python.exe tools/railway_control.py provision
# 위 provision은 이미 완료했다. 현재 환경에서는 재실행하지 않는다.
& $cli status --json
& $cli service list --json
```

Railway GitHub 앱의 해당 비공개 저장소 접근이 거부되어, 이번에는 공식 CLI의 코드 업로드를 사용했다.
`tools/railway_source.py`가 로컬/원격 SHA 일치를 확인하고 커밋에서 빌드 파일154개만 추출한다.
GitHub 연결 권한 오류를 다른 저장소 업로드나 토큰 노출로 해결하지 않았다. 원격 브랜치 push만으로 자동 배포되지는 않는다.

```powershell
# 새로운 승인된 코드 커밋을 배포할 때만: 기존 내보내기 경로는 덮어쓰지 않는다.
.\.venv\Scripts\python.exe tools/railway_source.py
$source = Get-Content -Raw tmp\railway-20261123\source-selection.json | ConvertFrom-Json
& $cli up $source.directory --path-as-root --service api-gateway `
  --project d8d49332-064e-44eb-b0e0-92b2710a192c `
  --environment cd8186ce-59e9-483b-a169-979c1b2a0072 --detach --json
```

초기 `/readyz`에서 실제 `/health`로 변경한 뒤에는 이전 manifest를 재사용하는 `redeploy` 대신 위 `up`으로 적용했다.
같은 코드 업로드가 watchPatterns 때문에 SKIPPED 되는 초기 기동 문제는 해당3역할의 watchPatterns를 빈 목록으로 설정해 해결했다.
현재는3역할 모두 BOOTSTRAP_ONLY=0, `/health`이다. 기존 앱 시간 제한과 health 응답 내용은 변경하지 않았다.

검색/추천/gateway는 별도 /state 볼륨으로 같은 파일을 복원한다.
`DATA_DIR=/state/data`, `EVAL_REPORTS_DIR=/state/evaluation/reports`를 사용한다.
로컬 bind mount나 운영 Redis/MinIO 볼륨은 연결하지 않는다.
CT에도 같은24파일을 복원했다. CT_RUN_EVAL=0과 simulator serve를 유지하며 새 평가·가상 트래픽은 실행하지 않았다.
CT 자동 평가를 나중에 켜려면 독립 볼륨 간 리포트 발행 경로를 별도로 검수해야 한다. 이번에는 그 연결을 완료로 표시하지 않는다.

## 관리 화면과 시연 계정

고객 주소: https://frontend-production-4a46f225.up.railway.app

계정은 `viewer`. 암호는 접근 제한된 로컬 `data/runtime/railway-20261123/demo-access.env`의 DEMO_PASSWORD를 사용한다.
이 파일·원본.env·개인키는 Git/보고서/공개 URL에 포함하지 않는다. 비밀번호를 URL의 user:password 형태로 넣지 않는다.

관리 주소는 https://dashboard-production-c9bab703.up.railway.app 이다. 별도 계정 `operator`로 로그인한다.
암호는 접근 제한된 로컬 `data/runtime/railway-20261123/dashboard-access.env`의 `DASHBOARD_SITE_PASSWORD`에 있다.
같은 이름의 비밀 변수는 Railway `dashboard` 한 서비스에 설정한다. 공개 도메인은 인증 프록시 `8501`로만 연결한다.
Streamlit `8502`는 컨테이너 루프백에서만 열린다. `/_stcore/health`는 준비 상태만 응답한다.

SSH 접속이 필요하면 등록된 본인 키로 터널을 연다. `http://127.0.0.1:18551`에서도 같은 `operator` 인증을 거친다.
서비스 instance ID는 서비스 ID와 다르다. 변경되면 `railway ssh config --service dashboard --dry-run`으로 다시 확인한다.

```powershell
ssh -N -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes `
  -L 127.0.0.1:18551:127.0.0.1:8501 `
  -i "$env:USERPROFILE\.ssh\id_ed25519" `
  b92329df-ecf9-4350-9603-1aa28c0266e0@ssh.railway.com
```

로컬 기존 관리8501과 원격 터널18551을 구분한다. 이 PC는 기존에 확인한 ssh.railway.com host key를 사용한다.
다른 PC에서는 본인 공식 Railway 로그인·SSH 공개키 등록과 호스트 확인이 필요하며 DPAPI 자료를 복사하지 않는다.

## 검수·복귀·종료

기동 순서: Redis/MinIO → 선별 복원 → 검색/추천 → gateway → frontend/dashboard → CT/simulator 대기.
실제 외부 검수는 새 브라우저 프로필 + HTTPS로 수행하며 응답 재생과 구분한다.
인증/이미지 원본·썸네일/키워드검색·정렬/비율 저장·새로고침/고정코디·교체/관리 버전·리포트를 확인한다.
gateway만 재배포해 frontend 수동 reload 없이 API·이미지·저장값이 유지되는지도 별도로 기록한다.

복귀는 해당 Railway 역할의 이전 성공 Deployment를 선택한다. 코드와 데이터 버전이 같은지 확인한 뒤 적용한다.
인증 프록시가 없는 이전 dashboard 이미지로 복귀할 때는 **먼저 Railway dashboard 공개 도메인을 연결 해제하고 도메인 목록이 비어 있는지 확인한다.**
이전 이미지는 Streamlit을 직접 열므로 외부 도메인을 남겨 두면 로그인 경계가 사라진다. 복귀 뒤 운영자 SSH 터널로 점검한다.
Hobby의 제거된 이미지 보존은 공식 안내상72시간이다. 기간 이후에는 확인된 Git SHA의 선별 소스로 재빌드하며 이미지 바이트 동일성을 주장하지 않는다.
현재 실행 이미지 digest와 빌드 SHA는 릴리스 JSON에 고정했다. v13은 데이터 복원 기준이며 Railway 프록시/설정은 새 브랜치에 있다.
볼륨·사용자 상태를 과거로 덮어쓰지 않는다. 데이터가 다르면 먼저 새 별도 볼륨에서 검증한다.
Railway 배포 실패가 로컬 Compose 복구 작업의 이유가 되지 않는다. 로컬 V1의 소스·데이터·복구 자료는 독립적으로 보존한다. 초기 배포 당시 로컬9서비스 healthy였으나, 11/23 말 추가 검수에서는 Docker daemon에 접근하지 못했다. 이번 작업이 로컬을 재기동하거나 현재 실행 중임을 확인한 것은 아니다.

안전 종료 시 먼저 새 Redis 사용자 상태와 새 업로드를 비공개로 백업하고, 이 프로젝트의 배포만 중지한다.
서비스 중지는 볼륨 삭제가 아니며 볼륨 과금은 남을 수 있다. `down -v`, 전체 프로젝트 삭제,
기존 fit-find 변경, 자동 자원 삭제는 이 도구에 포함하지 않는다. 최종 데모 이후 유지 여부를 별도로 결정한다.

현재 배포만 종료하는 예시(이번 검수에서는 실행하지 않음):

```powershell
$roles = 'frontend','dashboard','simulator','ct-pipeline','api-gateway','search-engine','rec-models','minio','redis'
foreach ($role in $roles) {
  & $cli down --service $role --project d8d49332-064e-44eb-b0e0-92b2710a192c `
    --environment cd8186ce-59e9-483b-a169-979c1b2a0072 --yes
  if ($LASTEXITCODE -ne 0) { throw "Stop failed: $role" }
}
```

`down`은 최근 배포를 제거하므로 먼저 최신 배포가 현재 제공 중인 성공 배포인지 확인한다. 서비스·볼륨·계정은 삭제하지 않는다.
재기동은 같은 볼륨을 유지한 채 Redis/MinIO → 검색/추천 → gateway → frontend/dashboard → CT/simulator 순서로 고정 코드/이미지를 배포한다.
각 단계에서 health 본문과 catalog_version을 확인한다. 기동 중502가 있을 수 있으며 정상화 후 지속실패와 구분한다.
복원 충돌 시 객체나 사용자 상태를 덮어쓰지 말고 기존 manifest/현재 볼륨/새 배포 로그를 먼저 대조한다.
