# 현재 버전 — 2026-12-04 최종 제출

이 문서는 기존 배포 완료 기록을 요약합니다. 제출용 Git 업로드를 새로운 운영 배포로 표시하지 않습니다.

| 구분 | 마지막 확인된 운영 기준 |
|---|---|
| 고객 주소 | https://frontend-production-4a46f225.up.railway.app/ |
| frontend 소스 | `bf611e36fec44140b0579e28362224bc9c00335f` |
| gateway / search / rec 소스 | `fa584bd262ed4f855f3a946814b2194415111319` |
| 고객 JS / CSS | `index-BF5WYhF4.js` / `index-m5Ts5Ys0.css` |
| frontend 이미지 | `sha256:ef71c61844b392eee04cf67c82e00ef3c9be1bb23ebed0d41f96c645c7bce237` |
| gateway 이미지 | `sha256:71a89cce73971615f14e96efc16139840561aa7e07dc7857df886ce4a5e41e27` |
| search 이미지 | `sha256:e760defea1ba8ccddc0fe58060476aadd12bae4166840e185f2de930fd1ccf23` |
| rec 이미지 | `sha256:86abe7ea1c66b72ed3698c540e24b4ad95c10261af329dcf6d979cc904a49a26` |
| 카탈로그 | `v20261203-1935` |
| 적격 상품 / 기존 벡터 | 9,680 / 9,663 |
| 발행 스타일 결과 | 8,306 — 직접 근거·중립·지원 밖을 구분 |
| 라벨 버전 | `ai-customer-full-run-20261203-r4` |
| 스타일 정책 / 보너스 | `style-v2-20261130-r2` / `0.02` |
| 코디 선택 정책 | `complete-first-v1` |
| `complete-style-v2` | 비활성 |
| 공용 접속창 / 회원 인증 | 공용 Basic 접속창 제거 / 회원 로그인 유지 |

마지막 공용 접속창 제거 검수 기록: 2026-12-04 18:52 KST경. 1440px·390px 새 브라우저, 회원 로그인·복원·로그아웃, 관리자 경계를 확인했습니다. 원본 검수 자료·비밀 설정은 별도 보관합니다.

`VITE_STYLE_V2`는 현재 스타일 설정 UI의 빌드 플래그입니다. 비활성인 **코디 선택 정책** `complete-style-v2`와 다른 설정입니다. `SPEC.md`와 일부 하위 README의 과거 마일스톤 기록은 당시 상태이며, 위 버전 표가 최종 제출 기준입니다.

제출 원본 checkout은 frontend 소스와 같은 `bf611e36…`를 기반으로 합니다. 제출 전용 커밋에는 실행 안내 정리, 제출 파일 선정, `fit_find` 백업 경로 이름 변경이 포함됩니다. 서비스의 계산·화면·인증 동작은 수정하지 않았습니다.
