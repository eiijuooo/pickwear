"""Report only observed live results, keeping prior M4 evidence intact."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m4_live_20261116'

def read(name):return json.loads((DEST/name).read_text(encoding='utf-8'))
def main():
    target=ROOT/'evaluation/reports/M4_LIVE_AI_REPORT.txt'
    if target.exists():raise RuntimeError('preserve_existing_report')
    requests=read('requests.json');final=read('final.json');diagnostic=read('diagnostic.json');docs=read('document_changes.json')
    lines=['M4 실제 Gemini 연결 검수 및 문서 확인',f"확인 시각(KST): {final['kst']}",
      '결론: 검수 작업 종료. A3 성공, 생성 A4/A5 실패·미확인 항목 존재. 운영 AI_DISABLED=1 유지. M5 구현하지 않음.',
      '과거 116개 테스트/141개 HTTP 체크 및 p95 47.29/51.94/71.45ms는 이전 M4 보완 기록이다. 이번에 성능/전체HTTP 검수를 반복하지 않았다.','',
      '1. 현재 상태·키 적용',f"current={final['catalog_version']}. 운영8000/8002/8003 health 정상·동일버전.",
      '현재 health 집계: 전체10410 / 서비스10246 / 서비스벡터10229 / 서비스벡터미보유17. 기존 17건의 키워드·속성 경로 변경 없음.',
      '루트 .env와 운영 gateway/search 컨테이너에서 key_status=present 확인. 이전 empty 보고를 현재 상태로 사용하지 않음.',
      '사용자가 입력한 .env를 이번 작업에서 한 번도 수정하지 않았다. 키 값·일부 문자열·키 fingerprint를 출력하지 않음.',
      'GENERATION_MODEL=gemini-3.6-flash / GENERATION_THINKING_LEVEL=MINIMAL / QUERY_EMBEDDING_MODEL=gemini-embedding-2 / EMBEDDING_DIM=768 유지.',
      '설정은 /app/.env 읽기전용 마운트에서 로드. 비밀은 이 파일만 사용. 허용된 비밀 아닌 프로세스 환경값은 파일보다 우선하며 시작 설정은 캐시됨.',
      '운영 두 컨테이너의 AI_DISABLED=1 override를 직접 확인했다. 값 변경이 없어 restart로 키 시작캐시만 갱신했고 health와 별도 새프로세스에서 present/OFF를 재확인.',
      '격리 ON은 기존 OFF 컨테이너 restart로 간주하지 않고 m4-live-gateway/search를 새로 생성해 AI_DISABLED=0을 명시했고 health에서 false 확인.',
      '생성 API 핵심 검수가 실패했으므로 운영 ON 재생성/변경은 하지 않았다. 추천·Redis·MinIO 운영 컨테이너는 재시작하지 않음.','',
      '2. 사전 계획·총 공급자 상한',
      '계획: 텍스트검색A3+A4≤2, 기존이미지A3≤1, 온보딩A4≤1, 설명A5≤1, 여유≤1. plan.json에 호출 전 저장.',
      '격리 DB15/새 prefix m4-live-20261116:에 누적원장을 사용. 기존 격리·운영 Redis 지표를 삭제/초기화하지 않음.',
      '격리 검수 일일 cap=min(원래 AI_DAILY_LIMIT,6)으로 더 낮게 설정하여 gateway/search가 동일 원장으로 제한. 운영 일일한도 설정은 변경하지 않음.',
      '검색 요청당2회, 공유3초, 대체여유0.6초, 생성최대5초, SDK 최초시도1회(자동재시도없음), Redis불통 호출생략 정책 유지.',
      '실제 총6회: A3 2회 + A4 2회 + A5 2회. 마지막A5는 원인 분류를 위한 명시적 진단1회이며 SDK 자동재시도가 아님.',
      '6회 이후 ON 추가 요청 없음. 예산을 늘리거나 모델/타임아웃을 바꾸지 않았다. 운영 확인 공급자0회 포함 총6회.','',
      '3. 실제 HTTP 결과 (공급자 성공과 대체 구분)']
    for entry in requests['requests']:
        body=entry['body'];lines.append(f"{entry['label']} | HTTP {entry['http_status']} | 전체 {entry['elapsed_ms']:.2f}ms | 공급자 차분 {entry['delta']} | request_id={body['request_id']}")
        for record in body.get('ai',{}).get('records',[]):
            lines.append('  '+json.dumps(record,ensure_ascii=False))
        lines.append('  결과 '+json.dumps({k:body[k] for k in ('search_mode','source','reason_source','ai_fallback','degraded') if k in body},ensure_ascii=False))
    lines+=['A3 텍스트: 실제 공급자 성공. 검증기를 통과한 유한768차원·정규화 벡터로 hybrid 검색 실행. 요청모델 gemini-embedding-2; 공급자 응답 model_version 미제공(null).',
      'A3 이미지: 실제 공급자 성공. 기존 MinIO 원본1장을 production 이미지 GET으로 읽어 vector 검색. 재수집/상품벡터 재생성 없음.',
      'A3 usage: 텍스트 prompt_token_count20, 이미지258. 다른 token 필드와 response model은 응답이 제공하지 않아 null로 기록.',
      'A4 검색해석: 공유 시간 예산 중 timeout. A3 검색은 성공했고 Q3는 규칙 해석으로 대체. HTTP200을 A4 성공으로 표시하지 않음.',
      'A4 온보딩: request_or_schema 실패, 규칙 점수로 대체. 공급자 JSON 스키마 출력 성공 미확인.',
      'A5 explain-results: 실제 명시적 API 요청에서 request_or_schema 실패, template 대체. 실제 문장 출력·문장 검증 성공 미확인.',
      f"마지막 A5 진단: {json.dumps(diagnostic['diagnostic'],ensure_ascii=False)} / {diagnostic['ms']:.2f}ms / 카운터 {diagnostic['before']}→{diagnostic['after']}.",
      '마지막 진단은 컨테이너 안에서 동일 accounts.explain/common gateway 계약과5초상한을 실행한 함수 진단이다. HTTP 요청 지연으로 제시하지 않는다.',
      '확정된 것은 공급자 HTTP400(요청/설정 거부)이다. 고정된 비밀 없는 진단 태그로 거부 필드를 특정하지 못했다. 어떤 thinking/schema 필드가 원인인지 단정하지 않는다.',
      '인증401·권한403·할당량429·모델404 오류는 이번에 관측되지 않았다. A3 성공을 A4/A5 권한·모델 호환성 성공으로 확대하지 않는다.',
      '공식 문서는 3.6 Flash의 구조화 출력과MINIMAL을 지원한다고 명시하지만 이 계정의 실제 생성요청은 실패했다. 공식 지원과 실연결 검수 결과를 구분한다.',
      '공식 근거: https://ai.google.dev/gemini-api/docs/models/gemini-3.6-flash',
      '공식 thinking: https://ai.google.dev/gemini-api/docs/generate-content/thinking',
      '후속 조치: 새로 승인된 호출 예산 아래 비밀 제거된 공급자400 상세 사유/요청 직렬화/지원 필드를 대조해야 한다. 이번에는 추가 호출·옵션 우회·다른모델 전환을 하지 않았다.','',
      '4. 캐시·AI OFF·미확인',
      '동일 이미지 재요청: A3 status=cache, 추가 공급자0회, HTTP200 vector. 전체118.62ms. 캐시값도 기존768차원 검증기를 통과.',
      'A4/A5는 성공 결과가 없어 캐시 적중 검수를 수행하지 않았다. 실패 요청을 캐시 검수라며 반복하지 않음. 텍스트 A3 단독 캐시 재요청도 별도 미실행.',
      '격리 AI_DISABLED=1 gateway8007에서 검색과explain-results 실제 응답을 확인. 공급자 A3/A4/A5 누적 {2,2,2}→{2,2,2}, 차분0.',
      'AI OFF는 키가 있는 상태에서 정책으로 생략했다. 모델/키오류에 따른 대체와 구분. 상세 off_requests의 records/trace 참조.',
      '현재 API 성공과 과거 벡터 호환성은 별개. 원천 responseModelVersion=null 및 model_and_version_verified=false 보존. Sharp/Pillow 전처리차이·의미적검색품질 미확인.',
      '재시도·호출예산·잘못된출력·AI OFF 등의 관련 격리 공급자 계약 테스트13개 통과(3.107초). 기존 전체116개/HTTP141개를 새 실행결과로 재사용해 표시하지 않음.','',
      '5. 변경 파일·문서',
      '서비스 계산/AI 게이트웨이/점수/필터/성능목표/캐시 코드는 변경하지 않았다. .env와 Compose도 변경하지 않았다.',
      '신규 tools/m4_live_audit.py, m4_live_diagnostic.py, m4_live_finish.py, m4_live_docs.py, m4_live_report.py: 상한 있는 검수·증거·문서 정리 도구.',
      'SPEC.md: 3.1 원천벡터10282/미보유128 및 발행서비스10246/벡터10229/미보유17, 3.4 소재결측1449·중분류27, 4.1 중분류27, 2장A2 완료현황, 14.2 오래된14% 문구 정정.',
      'SPEC3.3 벡터크기 표도 원천10282×768×4=약31.6MB 및발행10229로 정정. 9장 상시9개+별도data-pipeline, 15.8축소안은 현재범위 아님을 명시.',
      '원천10410과4.3의26개+상의기타는 기존에 맞았으므로 규칙/기준표를 다시 수정하지 않았다. API README의 과거키없음 표현을 현재 검수 보고서 참조로 바꿈.',
      '변경 전후는 document_changes.json. 이전 M4/M4_FOLLOWUP 보고와 JSON은 당시 증거 그대로 보존.','',
      '6. 남은 문서 충돌 — 승인 전 정정안만 제시']
    for conflict in docs['conflicts']:
        lines.append(f"{conflict['sections']}: {conflict['current']}\n  정정안: {conflict['proposal']}\n  상태: 미반영. 점수식·탈락정책·목표 임의변경 없음.")
    lines+=['','7. 데이터 보존·종료 상태',
      '원천17+입력사본3=20개, 발행/current12개 SHA256 모두 이전값과 일치(32/32). current=v20261116-0441 유지.',
      '원천 DB접속/수정, 파이프라인재실행, 재수집, 상품벡터재생성, 재발행, 학습 없음. 저장이미지 한장만 읽음.',
      '운영 gateway/search 최종 AI_DISABLED=1, 키present. rec/Redis/MinIO 정상. 새 격리live gateway/search/off 및 검수Redis는 종료 후 중지만 하며 누적데이터·컨테이너·볼륨은 삭제하지 않음.',
      'M4 실연결 수용: A3텍스트/이미지 통과, 이미지캐시0회 통과, AI OFF0회 통과, 총6회상한 통과. A4조건부해석 timeout 실패; A4온보딩/A5공급자요청 실패; 생성출력·생성캐시 미확인.',
      'M5 착수: SPEC의 AI OFF 허용조건에서는 개발 가능. 실AI 연결 전체완료/운영ON 승인 상태는 아님. 이번 작업은 여기서 멈추며 M5 구현은 시작하지 않았다.','',
      '8. 실제 실행',
      r'.\.venv\Scripts\python.exe -X utf8 tools/m4_live_audit.py start',
      r'.\.venv\Scripts\python.exe -X utf8 tools/m4_live_audit.py run',
      'docker exec -i m4-live-gateway python - (m4_live_diagnostic.py를 표준입력으로 전달; 딱1회)',
      'docker restart pickwear-api-gateway-1 pickwear-search-engine-1',
      r'.\.venv\Scripts\python.exe -X utf8 tools/m4_live_finish.py',
      r'.\.venv\Scripts\python.exe -X utf8 -m unittest tests.test_ai_gateway tests.test_m4_followup -v',
      'docker stop m4-live-gateway m4-live-search m4-live-off m4-audit-redis',
      '검수 스크립트/같은 prefix를 재실행하지 말 것: 총예산6회가 소진됐으며 기존 증거 덮어쓰기를 거부한다.',
      '증거: evaluation/reports/m4_live_20261116/{plan,environment,requests,diagnostic,final,document_changes}.json, contract_tests.txt.']
    target.write_text('\n'.join(lines).replace('\\\\','\\')+'\n',encoding='utf-8')
    print('M4_LIVE_AI_REPORT.txt written')

if __name__=='__main__':main()
