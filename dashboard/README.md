> 이 문서는 초기 구현 단계의 기록입니다. 현재 제출본 안내는 [README](../README.md)와 [현재 버전](../docs/ACTIVE_VERSION.md)을 확인하세요.

# 관리 대시보드 (8501)

현재 구성은 데이터 파이프라인 → 검색 → 추천·페르소나 → 코디 → 지표 → 운영 6개 탭이다. 고객 화면3000과 별도다. 기존9개 탭의 모든 정보는 새 위치의 구조화 표·상세·응답 다운로드로 유지한다. 이관 기준: evaluation/reports/DASHBOARD_STAGE0_REPORT_20261117.md A절.

`docker compose up -d --build api-gateway rec-models dashboard`로 변경된 서비스를 반영한다. CT 평가 코드를 바꿨다면 ct-pipeline도 빌드한다. `http://127.0.0.1:8501`은 로컬 관리 주소다.

- 서버 OperatorClient만 ADMIN_TOKEN을 사용한다. 이미지도 gateway 바이너리→Streamlit 미디어로 표시하며 내부 주소/토큰을 브라우저에 주지 않는다.
- 추천 미리보기는 사용자 피처/pending/추천 캐시를 접근하지 않고 노출·보상을 기록하지 않는다. preview_id와 밴딧 snapshot을 고정하고 명시 갱신 때만 바꾼다. rec 재시작 후 이전 snapshot_id는 오류이므로 비교 식별자를 새로 정해 다시 시작한다. Redis 스냅샷 실패는 unavailable로 표시한다.
- 기본 가중치와 직접조절을 구분한다. 실제 applied_weights, R3 원점수, R4 점수, 표시값, 탐색 삽입은 서로 다른 개념이다. UI는 점수를 계산하지 않는다.
- 온보딩 비교 기본은 규칙 전용이다. A4 사용 체크 후 명시 버튼을 눌러도 기존 자유입력+규칙hit없음 조건에서만 호출한다. 현재 ON/모델은 health에서 읽고 성공/캐시/대체는 실제 records로 표시한다. 사용자 취향/pending은 저장하지 않는다.
- 코디는 dash- 검수 사용자를 사용한다. 별도 상품 고정은 outfit_pick을 기록한다. 이미 본 대안은 보드/세트/슬롯별이며 새 코디·고정 변경 때 초기화한다. 예산 부족의 빈 결과도 최신 서버 풀과 같은 보드로 교체한다. AI 호출은 없다.
- 완료된 동일 M6 회차를 유지하고 과거 실패/null을 숨기지 않는다. 검색은 조건 일치 평가이며 초안 점수는 정식 정확도가 아니다. A/B 설정과 회차를 확인한다.
- 운영 통계는 기존 누적값과 새 관측 구간을 분리한다. 관리/health/합성 요청도 포함되며 HTTP 조회 자체가 요청 지표를 증가시킨다. 누적 AI 사용 한도는 금액 상한이 아니다.
- CSV 검증 자료 없음은 unverified다. 원천 데이터 직접 접근·평가 자동 실행·숨은 탭 조회는 없다.

검수는 API, Streamlit AppTest, 실제 브라우저, 좁은 화면, 실물 모바일을 구분한다. 최종 수행 근거는 새 개편 보고서 참조. 단순 healthy를 화면 검수로 보지 않는다.

## 디자인 후속 적용 (2026-11-17)

첨부 Figma Make ZIP의 색상·글꼴·카드 위계를 Streamlit에 맞춰 적용했다. React 앱/iframe 전환은 하지 않았다. 밝은 패널과 #29574c 강조색, 접을 수 있는 공통 정보 사이드바, 기존 활성 6탭을 사용한다. 모델·버전·관측 시각은 health 응답/실제 조회 시각이며 화면에 시안의 숫자를 복사하지 않는다.

PretendardVariable.woff2와 SIL OFL 라이선스만 dashboard/static/fonts에 포함한다. 폰트는 동일 8501의 app/static 경로에서 제공하며 외부 CDN을 호출하지 않는다. 상품 이미지는 계속 OperatorClient→gateway→Streamlit 경로다. static 폴더에는 설정·비밀값을 두지 않는다. 데이터/검토/탐색·밴딧은 운영 API, 평가 지표는 완료 보고서 API다. 점수 분해·반응도 행렬의 색과 반올림은 표시용이고 계산은 서버 값 그대로다.

카드 아래 전체 필드와 trace 추가 필드는 펼침 영역으로 유지한다. 파일별 후속 증거와 실제 브라우저 미확인 여부는 DASHBOARD_DESIGN_FOLLOWUP_REPORT_20261117.md를 확인한다. 이전 개편에서 관측된 간헐적 preview 503은 디자인으로 해결된 것으로 간주하지 않는다.

스타일 반영: `docker compose build dashboard` 후 `docker compose up -d --no-deps dashboard`. 이 단계에서 전체 평가/A/B를 다시 실행하지 않는다. 고객3000·서비스 정책·AI 설정은 변경하지 않는다.
