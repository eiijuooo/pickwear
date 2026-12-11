<div align="center">

# Pickwear

**사진과 문장으로 찾고, 고른 옷을 중심으로 코디를 완성하세요.**

캡스톤 디자인 · 의류 탐색과 예산 코디 웹 서비스

[서비스 바로가기](https://frontend-production-4a46f225.up.railway.app/) · [최종보고서](docs/submission/20261209/Pickwear_최종보고서_20261209.docx) · [개발 문서](docs/submission/20261209/Pickwear_개발문서_20261209.docx) · [설계 명세](Pickwear_설계_SPEC.md)

</div>

![Pickwear 로그인 화면 — 서비스 소개와 찾기·선택·코디 예시](docs/images/login-desktop.jpg)

## 프로젝트 소개

마음에 드는 옷의 사진은 있지만 검색어를 정하기 어렵거나, 옷 하나를 고른 뒤 함께 입을 조합을 결정하기 어려운 상황에서 시작했습니다.

Pickwear는 **사진·문장 검색 → 상품 선택·고정 → 예산 안의 코디 구성 → 한 벌 교체 → 저장·다시 보기**를 하나의 흐름으로 연결합니다. 이미 고른 옷을 유지하며 다른 옷만 비교하고, 바뀐 금액을 확인한 뒤 상품과 코디를 계정에 보관할 수 있습니다.

사이트는 링크로 접속할 수 있으며, 개인 설정과 저장 자료를 이용할 때 회원 로그인이 필요합니다.

## 주요 기능

| 기능 | 사용자가 할 수 있는 일 |
|---|---|
| 사진·문장 검색 | 사진만, 문장만, 두 입력을 함께 사용해 상품을 찾고 품목·포함/제외 색상·상품 가격 상한을 적용합니다. |
| 대상·스타일 설정 | 쇼핑 대상과 원하는 스타일을 저장합니다. 최대 두 스타일 중 하나에 직접 근거가 있는 상품을 우대합니다. |
| 상품 저장·비교 | 하트로 개별 상품을 보관하고 두 상품의 정보를 비교합니다. |
| 예산 코디 | 상품을 고정하고 계절·아우터·전체 구매 예산에 맞춰 상의·하의·아우터 조합을 확인합니다. |
| 한 벌 교체 | 고정 상품과 나머지 옷을 유지한 채 상의나 아우터만 바꾸고 차액·새 합계·잔액을 확인합니다. |
| 코디 저장·다시 편집 | 북마크로 조합 전체를 저장하고, 같은 계정으로 다른 브라우저에서 열거나 다시 편집합니다. |

## 프런트 화면

PC에서는 검색 결과와 코디 보드를 함께 보고, 모바일에서는 상품 목록과 코디 보드를 전환합니다. 이미지를 누르면 원본 크기로 볼 수 있습니다.

| 홈 | 상품 검색 |
|:---:|:---:|
| [![홈 — 탐색 시작과 저장한 상품·내 코디 연결](docs/images/home-desktop.jpg)](docs/images/home-desktop.jpg) | [![검색 — 사진·문장 입력, 정렬, 적용 조건과 상품 목록](docs/images/search-desktop.jpg)](docs/images/search-desktop.jpg) |
| 탐색을 시작하거나 저장한 선택을 이어서 확인 | 사진·문장으로 찾고 적용 조건과 정렬 확인 |

| 한 벌 교체 | 저장한 코디 |
|:---:|:---:|
| [![교체 — 바지와 아우터를 유지하고 상의만 변경](docs/images/swap-desktop.jpg)](docs/images/swap-desktop.jpg) | [![저장 상세 — 구성 상품과 저장 당시 가격·합계](docs/images/saved-outfit-desktop.jpg)](docs/images/saved-outfit-desktop.jpg) |
| 고정·미교체 상품을 유지하며 다른 디자인 비교 | 결정한 구성과 저장 당시 금액을 다시 확인 |

<details>
<summary><strong>사용자 설정 화면 더 보기</strong></summary>

[![사용자 설정 — 쇼핑 대상과 최대 두 스타일 선택](docs/images/settings-desktop.jpg)](docs/images/settings-desktop.jpg)

</details>

### 모바일

<p align="center">
  <a href="docs/images/outfit-mobile.jpg"><img src="docs/images/outfit-mobile.jpg" width="300" alt="390px 모바일 코디 보드 — 상의·고정 바지·아우터와 조합 전환"></a>
</p>

2026-12-09 검수 캡처입니다. 로그인은 회원 정보가 없는 운영 첫 화면이며, 나머지는 실제 React 화면에 저장된 예제 응답을 재생한 자료입니다. 계정 식별 정보는 가려져 있으며, 상품·가격은 각 캡처 당시의 예시입니다. [화면 출처와 확인 범위](docs/SCREENSHOTS.md)

## 핵심 구현

**사진·문장으로 후보를 찾고, 명시 조건을 별도로 검사합니다.** 사진과 문장을 벡터로 표현해 FAISS에서 후보 ID를 찾은 뒤 상품 정보와 연결합니다. 품목·포함/제외 색상·가격 상한을 검사하므로, 카키색 참고 사진을 넣고 검정 바지를 요구하는 입력도 처리할 수 있습니다. 사진 보정은 관찰한 품목·색 계열·넥라인을 활용하며 문장에서 명시한 조건이 우선합니다.

**스타일은 직접 근거가 있는 상품에 순위 신호로 적용합니다.** 사전 이미지 관찰과 서버 규칙으로 스타일 근거를 관리합니다. 최대 두 스타일은 둘 중 하나에 맞는 상품을 우대하는 OR 방식이며, 미분류 상품과 중립 기본템을 구분합니다.

**코디와 교체는 서버가 조건과 금액을 검사합니다.** 제한된 후보 풀에서 상품 자격·레이어 완결성·계절·전체 예산을 확인합니다. 교체할 때는 유지할 상품의 가격으로 남은 예산을 다시 계산하고, 오래된 설정이나 교체 문맥을 차단합니다. 명시적인 얇은 긴팔 요청에는 등록 소매·두께가 맞는 후보를 보충합니다.

자세한 처리 흐름과 코드 위치는 [시스템 구조](docs/ARCHITECTURE.md), API 계약은 [gateway](api_gateway/README.md) · [검색](search_engine/README.md) · [추천](rec_models/README.md)에 정리했습니다.

## 기술 스택

| 영역 | 기술 | 역할 |
|---|---|---|
| 프런트엔드 | React · TypeScript · Vite | 반응형 화면, 검색·교체·저장 상태 연결 |
| 백엔드 | Python · FastAPI | 공개 API, 조건 검사, 코디·교체, 회원·저장 |
| 검색 | FAISS · NumPy | 상품 벡터 후보 탐색과 유사도 계산 |
| AI | Gemini API | 입력 임베딩, 문장 보조 해석, 사진·상품 특징 관찰 |
| 캐시 | Redis | 성공 캐시, 사용자 버전, 코디·교체 문맥 |
| 영속 저장 | SQLite | 회원별 설정, 저장 상품, 코디 스냅샷 |
| 상품 이미지 | S3 호환 객체 저장소 | 원본·썸네일 보관과 이미지 API |
| 운영 | Railway · nginx | 역할별 서비스 실행, 정적 파일·API 요청 연결 |

## 소스와 문서

```text
frontend/       고객 화면 · API 클라이언트
api_gateway/    회원 · 상품/코디 저장 · 고정/교체 API
search_engine/  입력 해석 · 벡터 검색 · 조건 필터
rec_models/     추천 후보 · 규칙 점수 · 정렬
common/         공유 계약 · AI 게이트웨이 · 카탈로그/스타일 규칙
persona/        추천·스타일 정책 정의
data_pipeline/  상품 검증 · 정규화 · 색인 · 발행
dashboard/      관리자 화면
evaluation/     평가 도구
tests/          백엔드 회귀 검사
infra/          nginx · Railway 실행 구성
```

| 확인할 내용 | 문서 |
|---|---|
| 프로젝트 개요·성과 | [최종보고서 DOCX](docs/submission/20261209/Pickwear_최종보고서_20261209.docx) |
| 기능·데이터 처리·API | [개발 문서 DOCX](docs/submission/20261209/Pickwear_개발문서_20261209.docx) · [설계 명세](Pickwear_설계_SPEC.md) |
| 아키텍처·처리 흐름 | [시스템 구조](docs/ARCHITECTURE.md) |
| 설치·실행·테스트 | [실행 안내](docs/SETUP.md) · [프런트 안내](frontend/README.md) |
| 운영 버전·실제 검수 | [현재 버전](docs/ACTIVE_VERSION.md) · [검증 범위](docs/VERIFICATION.md) |
| 저장소 제공 범위·출처 | [제출 범위](docs/SUBMISSION.md) |

<details>
<summary><strong>개발 환경과 실행 전 준비</strong></summary>

Python 3.12 · Node.js 24 기준입니다. 환경별 명령과 검사 범위는 [설치·실행 안내](docs/SETUP.md)를 따릅니다.

실제 상품 검색에는 발행 카탈로그·벡터·이미지 저장소가, 회원 기능에는 HTTPS·프록시·영속 DB가 필요합니다. 비밀값·회원 DB·사용자 원자료·대용량 상품 데이터는 이 공개 저장소에 포함하지 않습니다.

프런트의 `npm test`는 컴포넌트·상태 검사이고 `npm run build`는 TypeScript 검사와 Vite 빌드입니다. 운영 HTTPS·Redis·SQLite 검수와 구분해 결과를 기록했습니다. `AI_DISABLED=1`의 규칙·키워드 대체 경로도 제공합니다.

</details>

문서 정리 기준: 2026-12-11. 12월 9일 DOCX 이후 변경은 현재 버전·검증 문서를 참고하세요. 상품 이미지와 판매처 정보의 출처·권리는 해당 제공처에 있습니다.
