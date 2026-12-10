# 로그인 예시 선택 안내 오른쪽 정렬 — 2026-12-09

- 변경: `frontend/src/customer/entry.css`의 `.example-pick`에 `text-align:right` 1개 추가. 문구·상품·API·핸들러 변화 없음.
- 소스: `77da544560109aba1c9cb1cca9236613aef6720d`
- frontend 배포: `86887c18-afcc-4d36-98ac-4526cc1cea5c` · SUCCESS
- 이미지: `sha256:19c844df84fc4b658ed3ab5061c91d4c63f3eddd8731534f8778db60cdd90c17`
- 고객: https://frontend-production-4a46f225.up.railway.app/
- 타입 검사·빌드·기존 로그인/홈 5개 테스트 통과. 직전 224개 전체 회귀는 재사용. lint 기존 설정 없음.
- 로컬 1440/390/320 및 실제 운영 1440/390에서 오른쪽 끝이 고정 상품과 일치, 가로 넘침 없음. 운영 콘솔 오류 0, 사진 정상.
- backend 배포·설정·볼륨·health 모두 전후 동일. 카탈로그 `v20261209-0224`, AI 신규 호출 0.
- 기존 미커밋 작업과 이전 배포 기록 보존. 운영 회원 로그인·DB 검수는 재실행하지 않음.

PC 변경 전（별도 보관: `../output/login-home-selection-20261209/production-before-1440.jpg`） · PC 변경 후（별도 보관: `../output/login-home-selection-20261209/production-after-1440.jpg`） · 모바일 변경 후（별도 보관: `../output/login-home-selection-20261209/production-after-390.jpg`）

운영 manifest（별도 보관: `../output/login-home-selection-20261209/release-manifest.json`） · 브라우저 검수（별도 보관: `../output/login-home-selection-20261209/production-browser.json`）

복귀: frontend의 직전 배포 `9a3fc19a-40d8-4e71-853a-a7278cc74339`(소스 `58bc86d922cf811ca5fd6585ef81865801c44960`, 이미지 `sha256:2faf26ebcefbb45f5b8b0283757e1a2f1732f12eb2e15fb166187b9bf2ff4079`)를 이전 이미지로 재배포한다. `tmp/mac-recovery-20261208/venv/bin/python tools/login_home_v3/selection_release.py rollback`을 사용할 수 있다. 이번에는 복귀하지 않았다.
