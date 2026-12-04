# 고객 프런트

React + TypeScript + Vite 기반이며 실제 진입점은 `src/main.tsx` → `src/customer/Customer.tsx`입니다. 회원 모드에서는 `MemberGate`를 거칩니다. 서버의 상품·점수·조건·합계·처리 기록을 표시하며 브라우저가 추천 점수를 계산하지 않습니다.

## 실행과 빌드

```powershell
npm ci
npm test
$env:VITE_STYLE_V2 = '1'
$env:VITE_ACCOUNT_AUTH = '1'
npm run build
npm run dev
```

개발 `/api`·`/health`는 gateway 8000으로 연결합니다. 회원 세션의 실제 검수는 HTTPS·정확한 Origin·신뢰하는 nginx 경계가 필요합니다. 단순 Vite 미리보기나 jsdom 검사를 실제 인증·서버 저장 성공으로 보지 않습니다.

## 코드 진입점

- `src/api.ts`: 서버 호출과 응답 계약.
- `src/useApp.ts`, `src/state.ts`: 기존 상태 관리와 요청 처리.
- `src/customer/`: 로그인, 설정, 검색, 코디, 저장 화면.
- `src/memberSession.ts`: 회원 세대·쿠키 요청·다른 탭 상태 처리.
- `src/styleTypes.ts`: 서버 확정 스타일·버전·근거 계약.
- `tests/`: 렌더링·상태·실패·복원 회귀 검사.

`VITE_STYLE_V2`는 스타일 설정 화면의 빌드 옵션입니다. `complete-style-v2` 코디 선택 정책과 다릅니다. 운영 코디 정책은 `complete-first-v1`을 유지합니다.

사진·문장 검색, 상품 저장·비교, 상품 고정, 세트 전환, 슬롯 교체, 코디 저장·다시 편집은 실제 API를 사용합니다. 최대 두 스타일은 OR이며, 미분류를 스타일 불일치로 표시하지 않습니다. 상세 근거는 접기 영역에 남기고 금액·저장 실패·계절 충돌·미적용 조건은 숨기지 않습니다.

[전체 구조·현재 버전](../README.md) · [설치 조건](../docs/SETUP.md)
