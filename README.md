# Pickwear — 캡스톤 디자인 최종 제출

사진과 문장으로 원하는 옷을 찾고, 선택한 상품을 유지하면서 예산 안의 코디를 구성·교체·저장하는 웹 서비스입니다.

- [GitHub 저장소](https://github.com/eiijuooo/pickwear)
- [최종보고서 DOCX](docs/submission/20261209/Pickwear_최종보고서_20261209.docx)
- [개발 문서 DOCX](docs/submission/20261209/Pickwear_개발문서_20261209.docx)
- [고객 사이트](https://frontend-production-4a46f225.up.railway.app/)
- [현재 운영·제출 버전](docs/ACTIVE_VERSION.md)
- [구조와 처리 흐름](docs/ARCHITECTURE.md)
- [설치·실행·검사](docs/SETUP.md)
- [구현·검증 범위](docs/VERIFICATION.md)
- [데이터·제출 범위](docs/SUBMISSION.md)
- [설계 명세서](Pickwear_설계_SPEC.md)

2026-12-11 제출 업데이트: 12월 10일 배포된 사진 검색의 품목·색 계열·넥라인 보정, 사진 요청 한도와 안내, 교체 후보의 스타일 근거 반영까지 포함했습니다. 본 저장소는 제출용 소스이며 Git 업데이트 자체가 운영 배포를 실행하지는 않습니다. 12월 9일 DOCX 이후 변경은 아래 최신 버전·검증 문서에서 확인할 수 있습니다.

## 주요 기능

1. **상품 찾기**: 사진, 문장 또는 두 입력을 함께 사용합니다. 사진·문장으로 후보를 찾고 품목·포함/제외 색상·상품 가격 상한을 별도로 검사합니다.
2. **사용자 설정**: 쇼핑 대상과 최대 두 스타일을 저장합니다. 두 스타일은 OR 방식의 점수 우대이며 모든 상품에 스타일이 있거나 두 스타일이 균등하게 섞이는 것을 보장하지 않습니다.
3. **예산 코디**: 상품 한 개를 고정하고 상의·하의·선택적 아우터를 구성합니다. 계절, 레이어 완결성, 상품 자격, 전체 구매 예산을 검사합니다.
4. **부분 교체**: 고정 상품과 나머지 옷을 유지하며 한 슬롯만 교체합니다. 교체 차액·새 합계·잔액은 서버의 실제 가격 계산을 표시합니다. 명시한 얇은 긴팔 조건과 제한된 후보 보충도 지원합니다.
5. **회원별 보관**: 개별 상품 저장(화면의 하트), 두 상품 비교, 코디 저장(북마크), 저장본 조회와 다시 편집을 제공합니다. 상품 저장과 코디 저장은 서로 다른 자료입니다.
6. **근거와 복구**: 적용 조건·추천 근거·처리 기록을 확인할 수 있습니다. 오래된 교체 문맥, 다른 탭의 설정 변경, 저장 실패를 처리하고 이전 구성과 금액을 보호합니다.

사이트의 공용 접속 암호창은 제거되어 링크로 회원 로그인 화면에 접근할 수 있습니다. 개인 설정·저장 자료에는 회원 인증이 필요합니다. 관리자 인증은 별도입니다.

## 기술과 역할

| 영역 | 실제 사용 기술 | 역할 |
|---|---|---|
| 고객 화면 | React · TypeScript · Vite | 검색·선택·교체·저장 상태와 반응형 화면 |
| API | Python · FastAPI | 조건 검사, 회원·저장, 코디 구성과 교체 |
| 검색 | FAISS · NumPy | 정규화한 상품 벡터의 내적 검색, ID와 상품 정보 결합 |
| AI 부품 | Gemini API | 입력 임베딩, 문장 보조 해석, 요청 사진 및 사전 상품 특징 관찰 |
| 캐시·문맥 | Redis | 성공 캐시, 사용자 버전, 코디·교체 문맥 |
| 회원 보관 | SQLite | 계정별 설정·상품·코디 영속 저장 |
| 이미지 | S3 호환 객체 저장소 | 상품 원본·썸네일 관리와 이미지 API |
| 운영 | Railway · nginx | 역할별 실행, 정적 파일 제공, 인증·API 프록시 |

AI의 관찰 결과만으로 코디 전체를 생성하지 않습니다. 후보 검색, 조건 필터, 스타일 규칙, 예산·고정·교체 검사는 프로젝트 코드에서 수행합니다. `AI_DISABLED=1`에서는 규칙·키워드 기반 대체 경로를 사용하며, 사진 벡터를 사용할 수 없는 요청을 사진 검색 성공으로 표시하지 않습니다.

## 소스 구조

```text
frontend/       고객 화면·API 클라이언트·프런트 회귀 검사
api_gateway/    외부 API·회원·저장·코디·부분 교체
search_engine/  문장 해석·벡터 후보·조건 필터
rec_models/     추천 후보·점수·정렬
common/         공유 계약·AI 게이트웨이·카탈로그·스타일 규칙
persona/        기존 유형 및 현재 스타일 정책 정의
data_pipeline/ 수집 데이터 검증·정규화·색인·발행
dashboard/     관리자 화면
evaluation/    평가 도구와 입력 사례
tests/         Python 회귀 검사
tools/         제출에 필요한 데이터·관찰·검증 도구
infra/         nginx·Railway 실행 구성
```

## 빠른 코드 확인

Python 3.12, Node.js 24 기준입니다. 아래 검사는 서버나 Docker를 시작하지 않습니다. macOS/Linux 명령은 [설치 안내](docs/SETUP.md#macoslinux)를 참고하세요.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-m4.txt
.\.venv\Scripts\python.exe -m unittest tests.test_search_core tests.test_search_parser tests.test_outfit tests.test_request_boundary
cd frontend
npm ci
npm test
$env:VITE_STYLE_V2 = '1'
$env:VITE_ACCOUNT_AUTH = '1'
npm run build
```

실제 검색에는 발행 카탈로그·벡터·이미지 저장소가, 회원 운영에는 HTTPS·프록시·영속 DB가 필요합니다. **비밀값·회원 DB·사용자 원자료·원본 상품 백업·대용량 발행 데이터는 Git에 포함하지 않습니다.** 새 clone만으로 운영 상품과 회원 상태가 복원되는 것은 아닙니다. 준비 조건과 검사 구분은 [실행 안내](docs/SETUP.md)를 따릅니다.

이 제출 작업은 소스와 문서를 정리한 것입니다. 운영 배포, 가격 변경, AI 호출 또는 사용자 자료 변경을 수행하지 않았습니다.
