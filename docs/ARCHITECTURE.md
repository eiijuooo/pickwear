# 구현 구조와 데이터 흐름

## 서비스 연결

```mermaid
flowchart LR
  U[React · TypeScript 고객 화면] --> N[nginx]
  N --> G[FastAPI API gateway]
  G --> S[검색 엔진]
  G --> R[추천 엔진]
  S --> F[FAISS · 상품 벡터]
  S --> C[발행 카탈로그]
  R --> C
  G --> C
  S --> A[공통 AI gateway]
  G --> A
  A --> Gemini[Gemini API]
  G --> Redis[Redis 캐시 · 문맥]
  S --> Redis
  G --> DB[SQLite 계정 · 저장]
  G --> O[객체 저장소 · 상품 사진]
  P[데이터 검증 · 사전 관찰 · 발행] --> C
  P --> F
  P --> O
```

## 사진·문장 검색

1. 요청 형식, 파일 크기, 사용자·카탈로그 문맥을 검사합니다.
2. 문장에서 규칙으로 품목·가격 상한·포함/제외 색 등을 읽습니다. A4 보조 해석은 허용된 조건만 보완하며 이미 확정한 가격·대상을 덮어쓰지 않습니다.
3. 사용 가능한 사진·문장 임베딩으로 후보를 찾습니다. 두 입력이 성공하면 각각 정규화한 벡터를 평균하고 다시 정규화합니다. FAISS `IndexFlatIP`의 정규화 벡터 내적을 사용합니다.
4. 후보 ID에 실제 카탈로그 정보를 결합하고 명시 조건·상품 자격을 검사합니다. 유사도순과 설정 반영순을 구분해 응답합니다.
5. 실패 시 실제 사용한 입력과 대체 범위를 기록합니다. 성공한 사진 벡터는 문장 처리 실패 때문에 함께 버리지 않습니다. 미해석 조건을 적용했다고 표시하지 않습니다.

참고 사진이 카키색이어도 문장에서 검정색을 요구할 수 있습니다. 사진의 색을 지우거나 형태만 분리했다고 가정하지 않고, **후보 탐색과 명시 조건 검사**를 구분합니다.

근거 코드: `search_engine/engine.py`, `query_parser.py`, `retrieval.py`, `filters.py`, `common/ai_gateway.py`, `common/search_terms.py`.

## 사전 관찰과 스타일

상품 이미지에서 관찰한 최소 특징을 저장하고, 서버 정책이 근거 가족·반례·직접 근거 등급을 계산합니다. 매 검색마다 전체 상품을 AI에 다시 보내지 않습니다. 기준에 맞는 직접 근거가 있을 때만 스타일 점수를 우대하며 미분류·중립·보류·지원 밖을 구분합니다. 최대 두 스타일은 OR이며 혼합 코디나 균등 노출 보장이 아닙니다.

근거 코드: `common/style_policy.py`, `style_artifact.py`, `style_observation_admission.py`, `persona/style_registry.json`, `tools/catalog_final/`.

## 고정 코디와 한 슬롯 교체

고정 상품·대상·계절·예산으로 제한된 후보 풀을 만들고 상품 자격과 레이어 완결성을 검사합니다. `complete-first-v1`은 유효 조합에서 첫 안을 선택합니다. 전체 카탈로그의 전역 최적해 또는 실제 착용 만족도를 보장하지 않습니다.

교체에서는 나머지 상품 가격으로 남은 예산을 다시 계산하고, 고정 상품·다른 슬롯·명시한 상의 조건을 유지합니다. 얇은 긴팔 조건은 등록된 긴팔·얇음이 모두 확인된 상품만 사용합니다. 설정·정책·카탈로그·코디 문맥이 바뀌면 오래된 대안을 거부합니다. 합계·차액·잔액은 서버가 계산하며 화면에서 새 점수를 만들지 않습니다.

근거 코드: `api_gateway/outfit_service.py`, `outfit_pool.py`, `outfit_top_service.py`, `outfit_scores.py`, `common/outfit_schema.py`.

## 회원과 보관

SQLite는 계정·설정·개별 상품 저장·코디 스냅샷의 영속 저장소입니다. Redis는 성공 캐시와 요청·교체 문맥을 관리합니다. 비밀번호는 scrypt로 처리하고 Secure·HttpOnly 세션 쿠키, 정확한 Origin·CSRF 검사, 회원 소유권 검사를 사용합니다. 저장본은 저장 당시 정보를 유지하며 다시 편집할 때 현재 상품 자격과 조건을 재검사합니다.

근거 코드: `api_gateway/member_store.py`, `member_auth.py`, `member_client.py`, `closet.py`, `wishlist.py`, `frontend/src/memberSession.ts`.
