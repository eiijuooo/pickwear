# 2026-11-18 11:11 요청 답변 후 기준 복귀

실행일: 2026-11-19 KST. 사용자 요청에 따라 미배포 V2 변경을 활성 작업 경로에서 분리했다.

## 시점 확인

채팅 이력에서 사용자 메시지 시각은 2026-11-18 11:11:16 KST,
turn ID는 `01a1ec6c-3202-7ad0-b9dd-9af762c3c62f`다.
요청은 고객 프런트의 content-box/border-box 폭 대조였고, 최종 답변은
해당 border-box 컨테이너를 1440px로 보정한 상태다. 이전 1344px 오수정 시점으로 돌리지 않았다.

## 실행한 변경

- SPEC.md 및 README 8개에서 이후 V2 개정을 되돌렸다.
- `api_gateway/v2`, V2 관련 테스트, 비발행 파생 빌드 코드·정책 및 관련 설계 문서:
  활성 경로에서 `data/recovery/rollback-20261118-1111/displaced/`로 보존 이관했다.
- 변경 전 파일은 `pre-rollback-files.tar`에도 저장하고 파일별 해시를 확인했다.
- 기존 보고서, 비발행 후보 데이터, V1 복구 자료·도구는 보존했다.
  과거 V2 보고서의 상대 소스 링크 대상은 displaced에서 확인할 수 있다.
- `docs/ACTIVE_VERSION.md`에 정확한 기준 시점과 보존 위치를 기록했다.

## 동일성 및 한계

당시 실행본은 계속 사용 중이므로 서비스 복구·재생성·재시작은 하지 않았다.
기존 소스/설정 145개는 V2 시작 전 기록된 해시와 모두 일치한다.
프런트 코드를 다시 수정하거나 빌드하지 않았다.
9개 서비스는 보존된 V1 이미지 ID와 모두 일치하며 running/healthy다.

SPEC은 V2 시작 전 Get-Content 기록의 연속 구간으로 내용을 복원했다.
도구 출력이 잘린 12.6 절 끝은 v8 묶음에서 보완했다. 해당 절의 출력 접두부 및
다음 12.7 절까지의 원래 360줄 경계가 일치함을 확인했다.
원래 SPEC 바이트 해시가 없어 줄바꿈을 포함한 byte-for-byte 복구라고 주장하지 않는다.
문서 8개는 실제 추가 이력의 안내문을 역적용했으며, search/rec/dashboard README
3개는 과거 SHA와도 일치했다. 나머지 문서는 내용 복원과 원본 바이트 동일성을 구분한다.
기존 SPEC 제목의 '설계 명세서 v2'는 원래 문서 제목이며 이번 미배포 flow-v2 구현을 뜻하지 않는다.

## 실제 검증

- 기존 gateway 관련 회귀: 최종 5개 통과, skip 0.
- 첫 sandbox 실행은 완료하지 못해 해당 검사만 중단했다.
- 외부 연결 차단을 localhost까지 적용한 중간 검사는 Windows asyncio socketpair 준비에서
  5개 실패했다. loopback만 허용하고 외부 연결/DNS는 계속 차단한 최종 검사에서 5개 통과했다.
  중간 실패 기록을 삭제하지 않았으며 서비스 결함으로 취급하지 않는다.
- 원천20개·발행/current12개: 당시 보호 파일32개 해시 모두 일치.
- .env 전체 해시·registry 해시 유지, current=v20261116-0441.
- 운영 Redis/사용자 피처/이벤트/밴딧/AI 원장·볼륨 수정 없음.
- 작업에서 시작한 공급자 호출0. 전역 AI 카운터 차분을 측정한 검수는 아니다.

증거: `data/recovery/rollback-20261118-1111/`의 rollback_result.json,
source_verification.json, runtime_after.json, preservation.json,
legacy_tests_final.txt 및 historical_spec_outputs.json.

현재 실행 동작은 요청한 V1 기준이다. 과거 보고서의 실제 화면 미확인·추천 timeout
원인 미확인을 복귀 작업만으로 해결했다고 표시하지 않는다. 외부 배포는 하지 않았다.
