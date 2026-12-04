# 외부 API gateway

실제 라우트·요청 검증은 `app.py`와 공통 schema가 기준입니다. 이 문서는 최종 제출 소스의 주요 경로를 안내합니다.

| 경로 | 역할 |
|---|---|
| `/api/account/me`, `/api/account/register`, `/api/account/login`, `/api/account/logout` | 회원 세션·가입·로그인·로그아웃 |
| `/api/styles`, `/api/style-profile` | 스타일 선택지·서버 확정 설정 |
| `/api/search`, `/api/personalized-search`, `/api/recommend` | 검색·개인화·기본 추천 |
| `/api/budget-set`, `/api/outfit/swap` | 일반·고정 코디 및 부분 교체 |
| `/api/images/{item_id}` | 실제 상품 이미지 |
| `/api/explain-results` | 서버에 보관된 근거의 설명 |

저장 코디와 개별 상품 보관 라우트는 `closet.py`, `wishlist.py`에서 확인합니다. 구형 UUID 기반 API도 회원 소유권을 우회해 개인 자료를 볼 수 없도록 검사합니다. 관리자 라우트는 별도 토큰과 프록시 경계를 사용합니다.

응답에는 `request_id`, `catalog_version`, `trace`를 담습니다. 고정·교체·합계·잔액은 서버 계산값입니다. 설정·카탈로그·정책·코디 문맥이 오래되면 409로 안전하게 재요청하도록 하고, 저장 스냅샷을 임의 변경하지 않습니다.

회원 운영에는 단일 gateway replica와 영속 SQLite 파일, HTTPS Origin, 프런트와 공유하는 private-hop 비밀 설정이 필요합니다. 쿠키는 Secure·HttpOnly이고 변경 요청은 Origin·CSRF를 검사합니다. Redis는 캐시·버전·교체 문맥이며 회원 영속 DB와 역할이 다릅니다.

[전체 실행 안내](../docs/SETUP.md) · [현재 버전](../docs/ACTIVE_VERSION.md)

