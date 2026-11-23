# V1 Railway 배포 — 2026-11-23

이 문서는 이번 Railway 전용 구성을 설명한다. 외부 검수 결과는 별도 완료 보고서로 판정한다.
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
- [공식 단가](https://docs.railway.com/pricing/plans): Hobby 월 최소 $5는 사용료에 포함된다.
  메모리 $10/GB·월, CPU $20/vCPU·월, 볼륨 $0.15/GB·월, 전송 $0.05/GB.
  로컬 관측 메모리 약 2.1GiB 기준 11일 총 $10~15 예상이며 실측 Railway 청구액은 별도다.
  기존 크레딧 $4.81688의 최종 결제 적용과 세금은 확정 청구액으로 가정하지 않는다.
  $15는 승인 범위이며 이 문서 자체가 플랫폼의 자동 비용 차단 장치는 아니다.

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
| dashboard | dashboard.Dockerfile | 8501 | 없음 | 비공개, 운영자 터널 |
| CT | backend.Dockerfile | 없음 | /state | 없음, CT_RUN_EVAL=0 |
| simulator | backend.Dockerfile | 없음 | /state | 없음, serve 대기 |

`tools/railway_control.py`는 이 프로젝트 ID만 허용한다. 실제 계정 한도를 확인하고 빈 서비스를 만든 뒤
변수와 새 볼륨을 구성한다. 원본 비밀 파일을 읽거나 기존 프로젝트를 변경하지 않는다.
초기 데이터 수신 모드는 `BOOTSTRAP_ONLY=1` / `/bootstrap-ready`이며 **앱 준비 완료가 아니다**.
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
로컬 AI ON과 기존 모델·시간 제한·원장은 변경하지 않는다. 사진 단독 검색은 AI OFF 성공으로 간주하지 않는다.
배포용 키와 별도 승인된 실제 시도 예산이 준비될 때만 사진 한 장 검수로 확장할 수 있다.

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
# 확인된 배포 브랜치 SHA를 push한 뒤 역할별 connect. 전체 명령은 자동 평가를 시작하지 않는다.
.\.venv\Scripts\python.exe tools/railway_control.py connect --role redis
.\.venv\Scripts\python.exe tools/railway_control.py connect --role minio
& $cli status --json
& $cli service status --all --json
```

검색/추천/gateway는 별도 /state 볼륨으로 같은 파일을 복원한다.
`DATA_DIR=/state/data`, `EVAL_REPORTS_DIR=/state/evaluation/reports`를 사용한다.
로컬 bind mount나 운영 Redis/MinIO 볼륨은 연결하지 않는다.

## 검수·복귀·종료

기동 순서: Redis/MinIO → 선별 복원 → 검색/추천 → gateway → frontend/dashboard → CT/simulator 대기.
실제 외부 검수는 새 브라우저 프로필 + HTTPS로 수행하며 응답 재생과 구분한다.
인증/이미지 원본·썸네일/키워드검색·정렬/비율 저장·새로고침/고정코디·교체/관리 버전·리포트를 확인한다.
gateway만 재배포해 frontend 수동 reload 없이 API·이미지·저장값이 유지되는지도 별도로 기록한다.

복귀는 해당 Railway 역할의 이전 성공 Deployment를 선택한다. 코드와 데이터 버전이 같은지 확인한 뒤 적용한다.
볼륨·사용자 상태를 과거로 덮어쓰지 않는다. 데이터가 다르면 먼저 새 별도 볼륨에서 검증한다.
Railway 배포 실패가 로컬 Compose 복구 작업의 이유가 되지 않는다. 로컬 V1은 독립적으로 계속 실행된다.

안전 종료 시 먼저 새 Redis 사용자 상태와 새 업로드를 비공개로 백업하고, 이 프로젝트의 배포만 중지한다.
서비스 중지는 볼륨 삭제가 아니며 볼륨 과금은 남을 수 있다. `down -v`, 전체 프로젝트 삭제,
기존 fit-find 변경, 자동 자원 삭제는 이 도구에 포함하지 않는다. 최종 데모 이후 유지 여부를 별도로 결정한다.

관리 터널·외부 주소·실제 Deployment ID·청구 관측·미확인 항목은 완료 보고서에 연결한다.
이 문서는 외부 공개 검수를 완료했다는 증거가 아니다.
