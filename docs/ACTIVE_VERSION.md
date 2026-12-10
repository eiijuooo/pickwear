# 현재 버전 — 2026-12-10 제출 업데이트

12월 9일의 배포·검수 기록을 기준으로 정리했습니다. 이 Git 업데이트에서는 운영 접속·배포·가격 갱신·AI 호출을 하지 않았습니다.

| 구분 | 마지막 확인된 운영 기준 |
|---|---|
| 고객 주소 | https://frontend-production-4a46f225.up.railway.app/ |
| frontend 소스 | `77da544560109aba1c9cb1cca9236613aef6720d` |
| frontend 배포 ID | `86887c18-afcc-4d36-98ac-4526cc1cea5c` |
| JS / CSS | `index-DvqL9E5J.js` / `index-Dpose-DA.css` |
| frontend 이미지 | `sha256:19c844df84fc4b658ed3ab5061c91d4c63f3eddd8731534f8778db60cdd90c17` |
| backend 전송 소스 묶음 SHA-256 | `01fb867319567661ac7360c5bf2af8daa0d1c34844e8c2316d83b9a6af68d151` |
| gateway 배포 ID | `572a74cd-f7eb-45ae-b372-c7917b2f2bd2` |
| gateway 이미지 | `sha256:83dea811f27cbd01659d0a1d869982d4c38c756b031f331ceee6b3596a440fe5` |
| search 배포 ID | `1926d5d3-337f-48bc-880d-5d87bddba736` |
| search 이미지 | `sha256:b5719a49a0f5329b55e1b40c59821a2f251ec92eb6386473574bdefddf11be55` |
| rec 배포 ID | `40d90867-99cb-4c4f-84d4-6aa67f8f7c72` |
| rec 이미지 | `sha256:6544be12fe862d3369db2c4d946ea06b5d47e3154213dc579cbd079aff952f04` |
| 카탈로그 | `v20261209-0224` |
| 서비스 상품 / 단품 / 팩 | 9,705 / 9,614 / 91 |
| 벡터 / 미보유 | 9,691 / 14 |
| 발행 스타일 결과 | 8,747 — 직접 근거 5,489 · 중립 2,542 · 지원 밖 716 |
| 발행 라벨 SHA-256 | `b5f21b33ddaeef3bfd22d44abb81227a4e1374bf711499fbcc5a528cf9c78d81` |
| 스타일 정책 / 보너스 | `style-v2-20261130-r2` / `0.02` |
| 코디 정책 | `complete-first-v1`; `complete-style-v2` 비활성 |
| 스타일 선택 | 6개 지원 · 최대 2개 OR · 미니멀 신규 선택 제한 |
| 고객 인증 | 공용 Basic 접속창 제거 · 개별 회원 로그인 유지 |

## 제출 소스와 운영 코드의 구분

제출 스냅샷은 개발 HEAD `77da544…`와 당시 미커밋 소스 변경을 함께 수록합니다. 실행 파일별 SHA-256은 루트 `submission-manifest.json`에 있습니다. 개발 이력을 강제로 병합하거나 원래 checkout의 작업을 삭제하지 않았습니다.

`infra/railway/frontend.conf.template`의 IPv4 resolver 보완과 관련 검사는 제출 소스에 포함했지만, 마지막 운영 검수 기록상 아직 배포하지 않았습니다. 이 Git 업데이트를 해당 수정의 운영 반영으로 해석하지 않습니다. 카키 검색의 일시적 실패 원인도 이 수정으로 확정하지 않았습니다.

제출 전용 정리로 과거 검수 도구의 임시 출력 디렉터리를 부모 폴더와 함께 만들도록 보완했습니다. 고객 기능이나 추천 정책을 바꾼 것은 아닙니다.

`VITE_STYLE_V2`는 현재 스타일 설정 UI 빌드 플래그이며, 비활성 코디 선택 정책 `complete-style-v2`와 별개입니다. 상세 SPEC·과거 보고서는 작성 당시 상태를 보존합니다.

근거: [카탈로그 운영 반영](RAILWAY_CATALOG_MAINTENANCE_RELEASE_20261209.md), [로그인·홈](RAILWAY_LOGIN_HOME_V3_20261209.md), [선택 안내 정렬](RAILWAY_LOGIN_SELECTION_ALIGNMENT_20261209.md), [카키 검색 진단](RAILWAY_SEARCH_KHAKI_DIAGNOSTIC_20261209.md), [제출 문서 근거](submission/20261209/submission-evidence.json).
