# V1 복원본 체크포인트 — 2026-11-19

목표는 2026-11-18 11:11 요청 답변 직후의 실행본이다. 이 체크포인트는 현재 복원 소스와 확인 범위를 보관하며 **과거 전체 원본과 바이트 단위로 완전히 동일하다는 선언이 아니다**.

## 근거 및 확인 범위

- [최종 추가 판정](../evaluation/reports/v1_final_verify_20261119_191523/supplement_2026-11-19T10-34-26-106Z/V1_VERIFICATION_ADDENDUM.md)
- [최종 검증](../evaluation/reports/v1_final_verify_20261119_191523/V1_FINAL_RECOVERY_VERIFICATION_REPORT_20261119.md)
- [복귀 실행 기록](../evaluation/reports/ROLLBACK_TO_20261118_1111_REPORT.md)
- [격리 API 검증](../evaluation/reports/v1_verify_20261119_184850/V1_ROLLBACK_VERIFICATION_REPORT_20261119.md)
- [MinIO 검증](../evaluation/reports/v1_minio_verify_20261119/V1_MINIO_VERIFICATION_REPORT_20261119.md)

운영9서비스의 보존 실행본, 목표 turn의 HTML/JS/CSS SHA,145개 범위 소스 및 V2 분리, 격리 API27요청·관련8테스트, 보호32파일 및 MinIO목록/6객체표본 검증을 기존 근거로 연결한다. 이번 Git 보관을 위해 다시 실행한 검사가 아니다. 원시 JSON·로그는 로컬 기존 경로에 보존하며 선별 보고서만 Git에 포함한다.

화면 실측은 미확인이다. Git 보관 단계에 새 창 상태를 읽고 Responsive 폭1600 입력까지 관찰했지만 콘솔 선택에서 `coordinate input geometry is unavailable`가 발생했다. 실제 bounding rectangle·390px overflow를 얻지 못했다. CSS 정적 최대1440 border-box와 내부1344+padding96 계산을 화면 실측이라고 표현하지 않는다. 응답 재생은 배치·표시·클라이언트 조작 범위이며 새 종단 검수가 아니다. 과거 UI 미확인은 연결 보고서에 유지한다.

## 역사적 동일성과 현재 복원

145개 기준은 Nov19 V2 시작 전 목록이다. 목표 Nov18 전체소스의 독립스냅샷은 없어 모든 파일의 시점동일성은 미확인이다. SPEC은 원본 바이트해시가 없고 관측기록/v8로12.6절을 보완했다. 이는 현재 실행본의 새 불일치가 발견됐다는 의미가 아니다.

## Git 밖 실행 복구 자료

실제 프로젝트의 `data/recovery/v1-figma-runtime-20261119/`에 다음이 이미 존재한다.

- `v1-images.tar`: 실행8이미지 및 MinIO rootfs 파생 복구이미지. 원래 MinIO 이미지ID와 파생ID는 다르며 파생 cold-start는 미검증.
- `frontend-running/`: 실행 프런트 번들.
- 역할별 `*-runtime-source.tar`, 설치패키지목록, `recovery_manifest.json`, `support_manifest.json`.
- `catalog/`, `operating-registry.json`, Compose 사본.
- `.env.dpapi`, `containers.inspect.dpapi`, Compose/이미지설정 DPAPI 자료. 현재 Windows사용자/컴퓨터 의존이며 다른PC복구 보장은 아님.

이번에는 존재/파일목록을 확인해 재사용했고 대형아카이브 재해시·전체복원은 하지 않았다. 운영 MinIO/Redis볼륨과 사용자·이벤트·밴딧·AI원장은 최신상태를 유지한다. 과거상태로 덮어쓰지 않는다. 복구전혼합 `workspace-mixed-evidence.tar` 또는 `pre-rollback-files.tar`를 V1원본으로 배포하지 않는다.

host와 이미지의 기존차이: gateway README; CT의 gateway README/app/service 및 rec app; simulator operator_client; search의 operator_client 및 rec app/recommend_service. 역할별 실행자료를 기준으로 해야 하며 **이 Git소스만 재빌드하면 동일 이미지가 된다고 검증하지 않았다**.

[V1_RECOVERY.md](V1_RECOVERY.md)는 복구자료 작성 당시의 계획·V2전환 가정까지 포함하는 역사적 문서다. 그 안의 ‘현재 폴더는 혼합’·‘Git커밋없음’은 당시 설명이며, 현재상태는 이 문서와 ACTIVE_VERSION을 따른다. 이번 단계에서 복구명령을 실행하지 않는다.

## 업로드 범위와 비밀 보호

V1소스·tests·필요도구·잠금파일·Docker/Compose·빈값의.env.example·문서·선별보고서를 명시목록으로 stage한다. `.env`, 비밀키/토큰/인증캐시, data전체, DB/상품사진/벡터, displaced, 이미지/백업tar/zip, node_modules/.venv, tmp/output/로그는 제외한다. 비공개 저장소라도 비밀자료를 올리지 않는다.

원시증거와 운영이미지는 Git외부 자료다. Git checkout만으로 사용자상태·카탈로그·이미지까지 복원되는 것으로 안내하지 않는다. 기존 배포묶음은 최신프런트 전체를 포함한다고 검증하지 않았다.

허용표현: ‘확인 범위와 한계를 포함한 V1 복원본 체크포인트’. 금지표현: ‘과거 전체원본 완전동일’, ‘화면 전체수용완료’, ‘외부배포완료’. 다음 개발은 이 체크포인트의 V1프런트 수정이며 V2재개가 아니다.
