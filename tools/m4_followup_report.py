"""Assemble follow-up evidence without modifying historical M4 reports."""
import json,statistics
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evaluation/reports/m4_followup'

def read(name):return json.loads((DEST/name).read_text(encoding='utf-8'))
def stats_text(value):return ' / '.join(f'{value[k]:.2f}' for k in ('p50_ms','p95_ms','max_ms'))

def main():
    before=read('before_http.json');after=read('after_http.json');api=read('api_audit.json');final=read('final_audit.json')
    lines=['M4 후속 구현·검수 보고서',f"확인 UTC: {final['checked_utc']} (KST=UTC+09:00)",
        f"catalog_version/current: {final['catalog_version']}; 전체10410 / 서비스10246 / 벡터10229 / 서비스 벡터미보유17.",
        '기존 9개 역할 설계 유지. M5, 코디 API, 학습, 재수집, 재발행은 실행하지 않았다.',
        '기능·AI OFF 성능 보완 통과. 실 A3/A4/A5는 키가 없어 미확인. 모든 항목 완료로 표시하지 않는다.','',
        '1. 실제 변경',*final['changed_runtime_files'],
        '.env: GENERATION_MODEL=gemini-3.6-flash; GENERATION_THINKING_LEVEL=MINIMAL; 누락됐던 LLM_API_KEY 이름만 추가(빈 값). 다른 설정/비밀 보존.',
        '.env.example: GENERATION_THINKING_LEVEL 이름만 추가. 기존과 같이 모든 값은 빈 값.',
        'SPEC.md 9.2, api_gateway/README.md, tests/test_gateway_transport.py, tests/test_m4_followup.py',
        'tools/m4_followup_{snapshot,bench,http,equivalence,final,report}.py 및 evaluation/reports/m4_followup/ 증거 파일.',
        '기존 소스의 수정 전 사본: m4_followup/baseline_code/. Git 미추적 파일을 기존 작업으로 보존했으며 commit/stage하지 않았다.','',
        '2. SPEC·계약 변경과 생성 설정',
        'SPEC 9.2 변경 전: GENERATION_MODEL=gemini-3.1-flash-lite # A4/A5: 공식 지원 구조화 출력 모델. 기존 설정은 임의 교체하지 않는다.',
        '변경 후: GENERATION_MODEL=gemini-3.6-flash # A4/A5: 사용자 승인 모델. 자동 연결 별칭이나 다른 모델로 대체하지 않는다.',
        '추가: GENERATION_THINKING_LEVEL=MINIMAL # 3.6 Flash 공식 지원 최소 추론; include_thoughts=false. 시간·호출 상한 유지.',
        '이유: 이번 사용자 결정. 3.5 자동 별칭을 사용하지 않음. SDK google-genai 3.3.0의 실제 GenerateContentConfig/ThinkingConfig 구조를 격리 테스트로 확인.',
        '공식 지원 근거: https://ai.google.dev/gemini-api/docs/models/gemini-3.6-flash',
        'MINIMAL 근거: https://ai.google.dev/gemini-api/docs/generate-content/thinking',
        'JSON schema 근거: https://ai.google.dev/gemini-api/docs/structured-output',
        'MINIMAL은 추론 완전 비활성화를 보장하지 않는다. 실제 지연·토큰 사용량은 공급자 성공 후에만 측정 가능하다.',
        f"최종 운영 8000/8002 health 적용값: {json.dumps(final['config'],ensure_ascii=False)}",
        f"설정 파일: {final['env']['path']} / 정확한 파일명 .env / 확장명 없음(.env.txt 아님). 최초 missing, 최종 empty. 예시값·유효키로 판정하지 않았다.",
        '사용자가 실제 키를 입력할 곳: 위 파일의 LLM_API_KEY. 키나 일부 문자열을 출력하지 않았다. 프로세스 LLM_API_KEY도 없음.',
        '비밀은 루트 .env에서만 읽음. 허용된 비밀 아닌 프로세스 설정은 .env보다 우선. 실제 프로세스 model/mode override 없음.',
        'Compose는 .env를 /app/.env:ro로 마운트하고 AI_DISABLED를 환경으로 전달. 시작 시 설정 캐시. 변경 후 gateway/search 재시작 필요.',
        '최종 AI_DISABLED=1. 키 없는 상태에서 ON 실제 공급자 검수를 했다고 주장하지 않는다.','',
        '3. target_audience',
        '공개 검색·개인화·추천·온보딩: all/men/women. all=전체, men/women=해당 성별+unisex. 공개 unisex 입력은422.',
        '검색 기존 내부 계약은 유지: 공개 all을 null로 명시 변환; men/women 전달. 개인화 rerank에도 같은 대상을 전달.',
        'SPEC5.5의 기존 후보 부족 시 계절→성별 완화 및 문장 성별 우선 해석은 변경하지 않고 trace에 남김. all과 상품 unisex를 혼동하지 않음.',
        '고정 men/women/unisex 데이터 테스트와 실제 셔츠 검색/개인화/추천 대상3종 모두 통과. 후보 밖 ID 없음.']
    for target,result in api['audience'].items():
        lines.append(target+': '+json.dumps({name:dict(__import__('collections').Counter(r['gender'] for r in rows)) for name,rows in [('search',result['search']['results']),('personalized',result['personalized']['personalized_results']),('recommend',result['recommend']['recommendations'])]},ensure_ascii=False))
    lines+=['','4. 성능: 측정 조건·병목·전후 (ms: p50 / p95 / 최대)',
        f"{before['platform']}, 논리CPU {before['logical_cpus']}; Windows호스트→Docker8004; AI OFF; 격리Redis DB15/m4:; 동시성1; 조건당 워밍업5+본100회.",
        'before/after 각각 전체300회, 같은 사용자/검색어/카탈로그/top12. 사용자의 feature_version만 증가시켜 추천 결과 캐시 미적중 확인.',
        'Q2 규칙 캐시는 적중 가능. after 추천의 persona_fit 중간 LRU는 적중 가능하며 결과 캐시와 별개로 R1에 기록.',
        '벤치 전후 Docker 전체 CPU/메모리 스냅샷은 각 JSON resources_before/after에 보존. 호스트 OS 부하의 연속 시계열은 미수집: 부하 완전 동일/모든 상황 안정성은 주장하지 않음.',
        'before는 타이밍·공유 request_id 계측을 먼저 적용한 수정 전 계산 코드. after는 반복 계산 최적화 적용 코드. 측정 중 테스트/빌드는 실행하지 않음.',
        '공급자 카운터 before/after A3/A4/A5 각각 0→0; 누적 카운터 초기화 없음. 추천 캐시 hit로 miss 성능을 대체하지 않음.']
    breakdown={}
    for condition in before['conditions']:
        lines.append(f"{condition}: 전 {stats_text(before['conditions'][condition]['summary'])} → 후 {stats_text(after['conditions'][condition]['summary'])}")
        breakdown[condition]={}
        for label,data in [('before',before),('after',after)]:
            stages=defaultdict(list);candidates=defaultdict(set)
            for sample in data['conditions'][condition]['samples']:
                for row in sample['trace']:
                    stages[row['stage']].append(row.get('ms',0))
                    if row['stage'] in ('R2','Q5','Q8'):candidates[row['stage']].add(row.get('out'))
                    if row.get('upstream_request_id'):assert row['upstream_request_id']==sample['request_id']
            breakdown[condition][label]={'median_ms':{k:statistics.median(v) for k,v in stages.items()},'candidate_counts':{k:sorted(v) for k,v in candidates.items()}}
        lines.append('  단계 중앙값 전/후: '+', '.join(f"{stage} {breakdown[condition]['before']['median_ms'].get(stage,0):.2f}/{breakdown[condition]['after']['median_ms'].get(stage,0):.2f}" for stage in ('features','Q5','R1','R2','R5','search','rec','Q8','response') if stage in breakdown[condition]['after']['median_ms']))
    (DEST/'timing_breakdown.json').write_text(json.dumps(breakdown,ensure_ascii=False,indent=2),encoding='utf-8')
    lines+=['핵심 병목: Q5가 상품별 동일 query_tokens를 반복, R1이 매 요청 전체10246건의 페르소나 적합도를 계산. 재정렬도 후보 외 전체를 계산했음.',
        '개선: Q5는 color_mismatch에 따른 두 토큰 집합만 재사용하고 전체 상품을 그대로 점수화. R1은 동일 비율 중간 결과 LRU32, rerank는 입력 후보의 동일 적합도만 계산.',
        '독립 검색/피처 조회 병렬화; 재정렬 HTTP는 계약상 사용되는 item_id/score만 전송. 원래 전체 후보 정보는 gateway에서 보존.',
        '기존 HTTP 연결 풀은 이미 재사용 중이었음. 새로 해결했다고 주장하지 않음. JSON 응답 준비/직렬화는 최적화 대신 별도 Server-Timing 계측.',
        '동일 request_id로 검색·rec·Redis 단계·HTTP왕복·요청직렬화·응답디코딩·JSON렌더·응답조립 기록. HTTP왕복은 서버시간 포함, 차이는 통신/큐/ASGI 등의 합이며 순수 네트워크로 단정하지 않음.',
        '병렬 그룹의 시간을 단순 합산하지 않음. 후보 수·점수식·필터·가중치·개인화·상한을 줄여 목표를 맞추지 않음.',
        '고정 빈 밴딧 스냅샷/실제10246건으로 40개 검색·추천 비교와 12개 재정렬 비교 전후 결과/점수 완전 일치. 고정 보상 있는 단위 fixture도 일치.',
        '실제 성능 측정 중 밴딧 노출은 정상 누적되므로 HTTP 전후 순위 완전 일치의 증거로 사용하지 않음. 독립 동등성 검수가 그 역할을 수행.',
        '과거 보고 보존: 30회 추천p95 91.22/검색141.23/개인화239.57, 별도20회 추천373.19/검색485.43/개인화229.03. 과거 느린 기록을 삭제하거나 모델 변경으로 해결됐다고 판단하지 않음.',
        '이번 별도 기능 검수20회(워밍업 통제 아님)도 모두 보존:']
    for name,row in api['latency'].items():lines.append(f"  {name}: {stats_text(row)}")
    fault=api['redis_followup']
    lines+=['','5. Redis 최초·지속 장애·복구',
        f"최초 {fault['first_ms']:.2f}ms; 지속100회 {stats_text(fault['sustained'])}; 전체최대 {fault['all_max_ms']:.2f}ms; 복구 {fault['recovery']['ms']:.2f}ms.",
        '최초 trace: gateway features 약250ms → rec 약33ms, R5 upstream_redis_unavailable=true. 같은 요청의 두 번째0.25초 연결 확인 생략.',
        '요청 범위 헤더이며 영구 disable 아님. 기존5초 재연결 cooldown 유지. 지속 장애 중 재탐색으로 약292ms 최대 지연이 남음.',
        '저장 실패503/stored=false, 노출 미확인 skipped. 복구 후 degraded.redis 해제 확인. 운영 Redis는 중지하지 않음.',
        'p95 목표200ms는 기록한 조건에서 통과. 최대 모든 요청200ms 통과라는 뜻이 아니며 최초 장애는200ms를 넘음.','',
        '6. 실제 API·회귀',f"격리8004 HTTP {len(api['checks'])}개 체크 통과. 전체116개 테스트 통과(25.117초). 상세 tests_final.txt.",
        '12개: POST onboarding/select/search/personalized-search/explain-results/events, GET personas/recommend/features/{user_id}/items/{item_id}/images/{item_id}/health 모두 실제 검수.',
        '온보딩→확정→추천→클릭3→추천 변화, 모든 이벤트 피처/보상/버전, cache hit/miss 요청메타·노출중복 방지, 공개 대상, 이미지/업로드/오류/AI OFF 이미지단독503 통과.',
        '검색 장애503·추천유지, rec 장애 후보/가격/성별 보존 대체, Redis 기록실패, MinIO 이미지/업로드503 통과.',
        '운영8000은 반영 후 health/3종 대상 검색을 확인. 8002/8003 health 정상·버전일치. 운영 피처/밴딧에 검수 클릭을 주입하지 않음.',
        '운영 확인과 격리8004 성능측정은 별개. 운영에서100회 부하/장애검수를 했다고 주장하지 않음.','',
        '7. AI 연결·캐시·예산',
        '실 공급자 A3 텍스트/이미지/검색, A4 검색해석/온보딩, A5 explain-results: 모두 미확인(최종 LLM_API_KEY empty). 실 응답 모델·사용량·지연 없음.',
        'AI OFF API/성능/운영 스모크 공급자 차분0. fallback HTTP200을 AI 성공으로 표시하지 않음. 생성 모델 변경만으로 호환성 완료로 표시하지 않음.',
        '격리 공급자/실 SDK 타입 테스트: MINIMAL·JSON schema·include_thoughts=false·SDK retry1, 응답 모델/사용량 수집, 잘못된 출력/타임아웃/일일·요청상한/실패 대체 통과.',
        '검색 공유3초·실공급자 최대2회·A3우선·남은시간-.6초 대체여유 유지. 실제 키/권한/할당량/모델/실공급자 타임아웃은 미확인; 오류 분류만 구현.',
        'generation-v2는 모델/프롬프트/스키마/AI모드/thinking을 구분. 기존3.1→3.6 및 프롬프트/스키마 변경 시 각각 별도 호출, 같은 새계약 재요청은0회(격리 공급자 테스트).',
        '온보딩 캐시도 분리하며 AI ON fallback은 캐시하지 않음. Redis 일괄 초기화 없음. A3 캐시 규약/상품벡터·색인 유지.',
        'A3 gemini-embedding-2/768 유지. 원천responseModelVersion=null, model_and_version_verified=false 유지. Sharp/Pillow 차이와 의미적 검색 품질은 별도 미확인.','',
        '8. 보존·수용 기준·M5',
        f"원천17+사본3+발행/current12 =32개 SHA256 일치. 과거 M4 보고/JSON {len(final['historical_evidence'])}개 해시 일치. Redis/MinIO 컨테이너ID와 볼륨 보존.",
        '이미지 전체 바이트 재검증/재수집/카탈로그 발행 없음. runtime raw 미마운트. SDK import는 common/ai_gateway.py 두 줄만. Python500줄 초과 없음.',
        '통과 — SPEC13.2 M4의 코디 제외12개API, 클릭후추천변화, SDK import 경계.',
        '통과 — 공개대상 정합성·고정스냅샷 점수회귀·버전/데이터보존·AI OFF0회·격리 장애/캐시/노출·기록된100회조건 p95<=200ms.',
        '미확인 — 실제A3/A4/A5 연결/캐시/사용량/실제모델/실공급자예산·타임아웃, 임베딩의 과거모델/전처리호환성, 운영 부하 환경 성능 일반화.',
        '관측된 제한 — 최초 Redis 장애293ms 및 지속 중 재확인 최대292ms. p95 기준 실패로 바꾸거나 숨기지 않음.',
        'M5: SPEC의 AI OFF 허용 조건에서 개발 진행 가능. 실AI 연결 완료/서비스 출시 준비 완료는 아님. 이번에는 M5 구현하지 않음.',
        '키 준비 후 AI_DISABLED=0 격리환경에서 최소 A3 텍스트·이미지, A4 해석·온보딩, A5 설명을 요청하고 요청원장·전후차분·모델·usage·캐시0회 검증. 실AI 부하검수 금지.','',
        '9. 실제 실행 명령',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_followup_snapshot.py',
        '격리환경: tools/m4_audit_env.py를 import 후 REPORT를 m4_followup/environment.json으로 지정하고 start(). 기존 보고 덮어쓰기 방지.',
        'docker restart m4-audit-search m4-audit-rec m4-audit-gateway',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_followup_bench.py before --n 100',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_followup_bench.py after --n 100',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_followup_http.py',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_followup_equivalence.py',
        "$env:M4_TEST_REDIS_URL='redis://127.0.0.1:6394/15'",
        r'.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v',
        'docker compose build api-gateway search-engine rec-models',
        'docker compose up -d --no-deps search-engine rec-models api-gateway',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_followup_final.py',
        '측정 before는 당시 수정 전 코드로 이미 실행한 기록이며 현재 코드로 같은 label을 재실행하면 덮어쓰기 방지 오류가 난다.',
        '검수 종료 후 docker stop m4-audit-gateway m4-audit-search m4-audit-rec m4-audit-redis. 컨테이너/Redis AOF/볼륨은 삭제하지 않아 격리 누적 통계도 보존.',
        '증거: baseline.json, before_http.json, after_http.json, api_audit.json, timing_breakdown.json, equivalence.json, final_audit.json, tests_final.txt.']
    (ROOT/'evaluation/reports/M4_FOLLOWUP_REPORT.txt').write_text('\n'.join(lines).replace('\\\\','\\')+'\n',encoding='utf-8')
    print('M4_FOLLOWUP_REPORT.txt written')

if __name__=='__main__':main()
