# V1 프런트 후속 검수 — 2026-11-19

기준 `07b449d15fb81146e4021928cd07677a84f98e57`, 보존태그 `v1-restored-20261119`.
작업브랜치 `codex/v1-frontend-followup`. 시작시 working tree는 clean이었다.
V2 개발은 재개하지 않았다. AGENTS.md, 현재 V1 SPEC12장, ACTIVE_VERSION,
V1_CHECKPOINT 및 로컬 V1_GIT_CHECKPOINT_REPORT와 연결된 후속보고서를 확인했다.

## 당시 남은 작업과 이번 처리

| 항목 | 기존/이번 근거 | 판정 |
|---|---|---|
| 빠른비율저장400ms·마지막값·대상핏보존 | 기존 remaining/hooks + 이번 실제Preferences와useApp 연결 테스트 | jsdom/API대역 정상 |
| 저장·결과갱신 중 입력포커스 유지 | 새 preference-focus 테스트:100ms간격60→70,400ms후1회저장,응답완료/결과갱신후 같은DOM·포커스 | jsdom/API대역 정상 |
| Escape·포커스복귀·재열기 | 새 Harness의 실제 opener와Preferences/useApp, 변경없는 재열기에서저장0 | jsdom/API대역 정상 |
| 실제순위차이 약2초 표시 | 기존 rank-duration 테스트 이번 재실행:공통상품2단계상승·1999ms표시/2000ms제거 | 테스트대역 정상,새화면 미확인 |
| 취향새로고침복원·유사도/개인화·세트탭 | 기존 격리API/클라이언트근거 재사용 | 새브라우저 미확인 |
| 예산부족→복원→교체·고정유지 | 기존 격리API,이번 hooks 회귀 | API기존/대역정상 |
| 더보기중복제외·대안소진 | V1복귀 격리API 원시ID검사 재사용 | 새종단검사 미실행 |
|1440px border-box·390px overflow/조작|정적CSS유지,실측도구실패|브라우저실측 미확인 |

새서비스결함은 재현되지 않았다. 상품·점수·API·자동저장·스타일·의존성을 수정하지 않았다.
테스트에만 동적 fixture페르소나와 응답대역이 있고 운영화면에 예시데이터를 추가하지 않았다.

## 변경 및 실행 결과

추가파일: `frontend/tests/preference-focus.test.tsx`, 이 보고서.
실제useApp/Preferences를 연결하되 api모듈전체를vi.mock으로 차단했다.
네트워크·gateway·Redis·공급자 요청이 없는 클라이언트통합검사이며 실제종단/UI검수로 계산하지 않는다.

- 최종명령: `npm --prefix frontend test -- --run tests/preference-focus.test.tsx tests/remaining.test.tsx tests/rank-duration.test.tsx tests/hooks.test.tsx`
- 결과:4파일/21테스트 통과,실패0,skip0. 새테스트2개는 이21개에 포함되며 합산하지 않는다.
- 타입: `frontend/node_modules/.bin/tsc.cmd --noEmit -p frontend/tsconfig.json`, 종료0.
- 최초 샌드박스EPERM rename으로3suite가 실행전실패했고 정상권한 재실행했다.
- 새테스트Harness의output암묵status중복2실패와unknown타입오류1건을 테스트코드에서 고쳤다. 앱결함이 아니며 원시실패로그 보존.
- 실행코드변경없어 프로덕션빌드/운영교체 미실행. 기존통과한 MinIO·데이터·서비스·전체회귀를 반복하지 않았다.

원시로그는 Git제외 로컬경로 `evaluation/reports/v1_frontend_followup_20261119/`의
targeted.txt/targeted_retry.txt/targeted_final.txt/final_tests.txt/types.txt/types_final.txt에 있다.
과거46개프런트/관련Python기록과 이번21개를 합산하지 않는다.

## 브라우저 한계

기존응답재생탭127.0.0.1:13010의 최신상태를 읽었다. Responsive폭1600과 DevTools를 관찰했다.
읽기전용DOM계측식을 콘솔입력란에 설정했으나, 실제포커스는주소표시줄로 남았다.
콘솔선택이 `coordinate input geometry is unavailable`로 실패했다.
잘못된위치에서Enter를 누르지 않았고 계측식을 실행하지 않았다.
실측값·390px·새캡처·새UI흐름 통과를 만들지 않았다. 도구오류는상품서비스결함이 아니다.
재생서버는 새로시작하지 않았고 이미로드된화면만 관찰했다.

## 현재 제공본과 보존

frontend 실행확인: 이미지
`sha256:6329bd18a8810c5ceabfbf31d52c6893578316290031e0e14654da4519dc87f7`,
마운트없음,`nginx -g daemon off;`. host소스 autoreload가 아니므로 테스트추가는운영에반영되지 않는다.
고객3000/관리8501 실행본은 교체하지 않았다. 앱소스·잠금파일·SPEC·registry는기준커밋대비변경없음.
.env·AI모드/모델/한도·원장·원천·발행/current·볼륨에 쓰기작업없음.
실제공급자호출 시작0, 운영카운터재조회는하지않아 새차분실측으로표현하지 않는다.
추천약2초timeout은원인미확인 유지. 이번운영추천요청·부하·재시작·시간제한변경없음.

## 복귀와 다음 작업

운영실행본이이미V1기준이미지이므로 되돌릴운영변경은 없다.
소스를기준으로다시확인하려면 미커밋변경을 먼저보존한뒤
`git switch codex/v1-restored-20261119`로이동할수있다.
태그/브랜치포인터를이동하는reset/forcepush는필요없다.
향후 실제이미지복구가필요하면 docs/V1_RECOVERY.md의역할별복구자료와비밀설정범위를따른다.
Git소스만으로현재이미지재현이검증됐다는뜻이아니다.

이번보고서는‘검증추가,서비스수정없음’이다. 남은실측과실제UI조작은도구가정상일때
격리환경에서이어간다. 과거전체소스/SPEC원본바이트동일성한계도유지한다.
현재작업브랜치의테스트와문서만커밋·푸시하며기준태그/기본브랜치는변경하지않는다.
