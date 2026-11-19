from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
path=ROOT/'SPEC.md';text=path.read_text(encoding='utf-8');changes=[]
pairs=[
('`manifest.json`에서 각 단계의 in = 앞 단계의 out','`manifest.json`에서 동일 집합을 전달하는 단계 사이의 in/out 정합성을 확인하고 상품·이미지·벡터별 입력 집합·출처·제외 건수를 구분'),
('| 지연 p95 | 추천·검색·코디 엔드포인트의 95번째 백분위 응답 시간(캐시 미적중, AI 제외) | 200ms 이하 |','| 지연 p95 | 추천·검색 엔드포인트의 95번째 백분위 응답 시간(캐시 미적중, AI 제외) | 200ms 이하 |\n| 코디 지연 p95 | 코디 생성(검색어 없음)의 95번째 백분위 응답 시간 | NFR-03과 같은 500ms 이하 |'),
('실패 목록은 manifest에 남기고 추천에서 뒤로 민다','최종 수집 실패(not_found·invalid)는 4.4에 따라 서비스에서 제외하고 실패 목록은 manifest에 보존한다'),
('--no-ai 옵션이면 AI_DISABLED=1로 띄운 뒤 끝에 metrics:ai_calls 합이 0인지 검사한다.','--no-ai 옵션이면 AI_DISABLED=1로 띄우고 기존 누적 지표를 초기화하지 않는다. 검수 구간의 metrics:ai_calls 전후 차분이 0인지 또는 격리 실행의 공급자 호출이 0인지 요청 원장과 함께 검사한다.'),
('`smoke_test.sh --no-ai`가 통과하고 AI 호출 수가 0','`smoke_test.sh --no-ai`가 통과하고 누적 지표 초기화 없이 검수 구간 공급자 호출 차분 0 또는 격리 실행 0')]
for before,after in pairs:
    assert before in text,before
    text=text.replace(before,after);changes.append({'before':before,'after':after})
path.write_text(text,encoding='utf-8')
(ROOT/'evaluation/reports/m5/spec_changes.json').write_text(json.dumps(changes,ensure_ascii=False,indent=2),encoding='utf-8')
