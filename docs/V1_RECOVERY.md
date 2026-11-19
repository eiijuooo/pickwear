# V1 복구 기준과 V2 전환 전 검증

작성: 2026-11-19. 현재 서비스 복구·재시작은 실행하지 않았다.

## 기준의 의미

V1은 Figma 고객 프런트 교체가 반영된 실행 이미지와 역할별 실행 소스다.
현재 작업 폴더는 V2 설계·격리 API가 섞인 작업 중 폴더이며 V1으로 지정하지 않는다.
Git 커밋이 없어 커밋 번호나 git archive로 복구할 수 없다. 미커밋 파일은
`workspace-mixed-evidence.tar`에 증거로 보존하며 이 파일을 그대로 V1으로 배포하지 않는다.

복구 자료: `data/recovery/v1-figma-runtime-20261119/`.
`recovery_manifest.json`에 이미지 ID, 역할별 소스 해시·호스트 차이, 잠금 파일,
설치 패키지, current/registry/환경 해시, 모든 보존 파일의 SHA-256을 기록했다.
프런트 재빌드 HTML/JS/CSS는 실행본과 일치한다. nginx의 기본 50x.html은 앱 산출물이 아니다.
역할별 코드 차이는 그대로 보존한다. 한 역할의 common 파일로 다른 역할까지 덮어쓰지 않는다.

`v1-images.tar`는 실행 이미지 8개와 MinIO 복구 파생 이미지 1개를 포함한다.
현재 MinIO 컨테이너의 원래 이미지 ID는 Docker 이미지 저장소에 없어 보존할 수 없었다.
실행 중 rootfs를 export/import한 파생 이미지는 원래 이미지와 ID가 다르다.
원래 컨테이너·볼륨은 유지했다. 파생 이미지의 실제 기동은 미검증이다.
기존 태그가 가리키는 다른 MinIO 이미지를 원본으로 간주하지 않는다.

## 비공개 설정과 데이터

`.env`, 전체 inspect, 해석된 Compose는 Windows DPAPI CurrentUser로 암호화했다.
복구 폴더 ACL은 현재 Windows 사용자와 SYSTEM만 허용한다. 같은 사용자/컴퓨터의
복호화 능력이 필요하므로 이것만으로 다른 PC 또는 외부 서버 재해 복구가 보장되지는 않는다.
오프라인 외부 보관이 필요하면 별도의 승인된 암호화·키 보관 절차를 마련한다.
비밀 파일·복호화 결과·전체 Compose를 콘솔/보고서/Git에 출력하지 않는다.

발행 `v20261116-0441`, current, processed, registry 사본을 고정 보존한다.
실행 복구 설정은 사본을 읽기 전용 마운트한다. V2의 current를 과거 값으로 덮어쓰지 않는다.
MinIO 객체와 Redis DB는 이번에 새로 복사하지 않았다. 실행 중 저장소 내부 파일을 복사하지 않는다.
기존 named volume을 유지하는 **애플리케이션 복구**이며 데이터 손실의 전체 재해 복구와 다르다.
reports와 simulator 상태 bind mount는 현재 프로젝트 경로에 의존한다. 삭제/이동하지 않는다.

## 향후 실제 복구 순서와 명령 (이번에는 실행하지 않음)

아래는 현재 Windows 프로젝트에서 사용하는 PowerShell 명령이다. 먼저 V2 전환 전
격리 리허설을 통과하고, 현재 사용자 저장 요청을 마무리한 후 실행한다.
진행 중 자동 평가/시뮬레이터가 있다면 해당 작업만 정상 종료하고 기록을 보존한다.

```powershell
Set-Location 'C:\Users\오하은\Documents\ChatGPT\pickwear'
$v1Snapshot = 'data/recovery/v1-figma-runtime-20261119'
$v1Stage = 'data/recovery/v1-restore-approved-01'
.\.venv\Scripts\python.exe -X utf8 tools/verify_v1_recovery.py $v1Snapshot
if ($LASTEXITCODE -ne 0) { throw '복구 자료 검증 실패' }
docker image load -i "$v1Snapshot/v1-images.tar"
if ($LASTEXITCODE -ne 0) { throw '이미지 로드 실패' }
.\.venv\Scripts\python.exe -X utf8 tools/prepare_v1_restore.py $v1Snapshot $v1Stage
if ($LASTEXITCODE -ne 0) { throw '비공개 복구 설정 준비 실패' }
docker compose -p pickwear --env-file "$v1Stage/.env" -f "$v1Stage/compose.v1.private.json" config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose 검증 실패' }
docker volume inspect pickwear_redis_data pickwear_minio_data --format '{{.Name}}'
docker network inspect pickwear_default --format '{{.Name}}'
```

준비 디렉터리는 반드시 새 경로여야 한다. prepare는 기존 경로 덮어쓰기를 거부한다.
명령 성공 후에도 현재 비밀값 회전/AI 한도 변경 여부를 운영자가 비교한다.
과거에 폐기한 키를 되살리거나 AI 원장 ID를 과거 값으로 바꾸어 예산을 우회하지 않는다.
필요한 새 비밀값은 준비 디렉터리의 비공개 설정에 안전하게 반영하고 변경 사실만 기록한다.
이 경우 역사적 환경과 동일한 복구가 아닌 호환 설정 복구로 구분한다.

기존 Redis/MinIO가 정상인 일반 코드 복구에서는 데이터 서비스를 재생성하지 않는다.
아래 각 그룹 실행 후 health/버전과 오류를 확인하고 실패하면 다음 그룹을 진행하지 않는다.
이미지 빌드/다운로드는 하지 않는다.

```powershell
$v1Compose = @('-p','pickwear','--env-file',"$v1Stage/.env",'-f',"$v1Stage/compose.v1.private.json")
docker compose @v1Compose up -d --no-build --pull never --no-deps search-engine rec-models
# 두 내부 서비스 준비 확인 후
docker compose @v1Compose up -d --no-build --pull never --no-deps api-gateway
# gateway 준비 및 catalog_version 확인 후
docker compose @v1Compose up -d --no-build --pull never --no-deps frontend dashboard ct-pipeline simulator
docker compose @v1Compose ps
```

MinIO/Redis 복구가 별도로 필요하면 이 명령 묶음에 임의 추가하지 않는다.
특히 MinIO 파생 이미지 cold-start 검증과 논리적 데이터 백업 확인이 선행되어야 한다.
`down -v`, volume rm, FLUSHALL/FLUSHDB, 전체 Redis 덮어쓰기, 원본 .env/current 덮어쓰기 금지.

## 사용자 상태 호환성

- 브라우저의 `customer_user_id`를 유지한다. 새 사용자로 바꾸어 복구 성공처럼 보이지 않게 한다.
- 현재 V2 API 저장소는 `test:preference-v2:<namespace>:required-state`에 격리되어 있다.
  V1은 이 구조를 직접 읽지 않는다. V2 새 취향이 V1에 보이지 않는 것은 삭제가 아니다.
  V1 레거시 피처와 V2 데이터 모두 보존하고, 생산 V2 저장 계약이 확정되면 명시적
  하향 호환 변환 또는 V1 기본 취향 경로를 사용자에게 안내한 뒤 검증한다.
- 이벤트·밴딧 노출/클릭/reward·AI 원장은 최신 상태를 유지한다. 이미지 복구와 함께
  과거 DB로 되돌리지 않는다. 따라서 과거와 완전히 같은 추천 순위를 보장하지 않는다.
- 추천/검색/코디 캐시와 슬롯 풀은 계약·카탈로그·피처 버전을 구별해야 한다.
  V2가 V1 키에 비호환 값을 쓰면 전환을 보류한다. 필요 시 해당 캐시만 새 namespace로
  분리하고 운영 사용자 데이터 전체 초기화로 해결하지 않는다.
- 복구 후 오래된 브라우저 저장 요청/응답이 새 화면에 적용되지 않는지 확인한다.
  V2 쓰기 요청을 종료한 뒤 고객 화면을 새로고침한다.

## V2 운영 전환의 필수 게이트

자료 검증 통과는 실제 복구 성공이 아니다. 다음을 완료하기 전 V2 운영 전환을 보류한다.

1. 별도 Compose project, 별도 포트·네트워크·새 볼륨으로 격리 리허설을 준비한다.
   위 운영 복구 Compose를 그대로 실행하지 않는다(기존 볼륨을 가리킨다).
2. 보존 이미지 load → V1 기동 → V2 전환 → V1 복구를 실행한다. 재수집/재발행은 하지 않는다.
   테스트 환경만 공급자 차단/AI OFF를 사용하고 현재 운영 설정은 보존한다.
3. MinIO 파생 이미지의 기동·설정·객체 읽기 및 재시작을 검증한다.
4. 같은 테스트 사용자로 V1 취향, V2 새 취향, 이벤트, 밴딧, AI 원장 보존을 각각 비교한다.
   지표와 원장을 초기화하지 않는다. 두 계약의 캐시 오염 여부를 검사한다.
5. 프런트 실제 빌드/이미지, 서비스 health, 카탈로그·registry 해시, 상품/이미지,
   취향 복원, 검색·일반/고정 코디·교체를 검사한다.
6. 사용한 recovery_manifest SHA, 명령, 서비스 이미지 ID, 전후 상태, 실패/미확인을
   새 리허설 보고서에 남긴다. 현재 이 게이트는 **미실행**이다.

이 문서는 로컬 V1 복구 자료이며 기존 외부 배포 묶음이 최신 프런트를 포함한다는 뜻이 아니다.
