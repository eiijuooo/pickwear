"""Assemble the M4 report from executed audit artifacts, without altering evidence."""
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
REPORTS=ROOT/'evaluation/reports'
def read(name):return json.loads((REPORTS/name).read_text(encoding='utf-8'))


def main():
    audit=read('m4_http_audit.json');final=read('m4_final_audit.json');latency=read('m4_latency.json');changes=read('m4_spec_changes.json')
    tests=(REPORTS/'m4_tests.txt').read_text(encoding='utf-8-sig')
    contract=read('m4_contract_audit.json');assert contract['passed']
    count=re.search(r'Ran (\d+) tests in ([\d.]+)s',tests)
    assert count and tests.rstrip().endswith('OK') and audit['passed'] and final['all_preserved']
    before=audit['responses']['before_clicks'];after=audit['responses']['after_clicks']
    lines=[f"M4 구현·검수 보고 — 최종 확인 {final['checked_utc']} (UTC)",
        '결론: M4 기능 구현과 SPEC13.2의 AI OFF 기능 수용 기준 통과. 실제 공급자 연결은 키 부재로 미확인.',
        '개인화 검색의 전체 HTTP p95는 200ms 목표를 초과하므로 성능 기준은 실패로 남긴다. 이를 기능 통과로 덮지 않는다.',
        '', '1. 실제 실행 상태와 보존',
        f"current/catalog_version={final['catalog_version']}; gateway8000/search8002/rec8003 버전 일치={final['versions_match']}.",
        '전체10410 / approved·flagged10246 / 벡터10229 / 서비스 벡터미보유17. 기존 로더·스키마·Pipeline·점수식·밴딧을 재사용했다.',
        f"원천17+입력사본3={len(final['source20'])}개 및 발행파일/current {len(final['published12'])}개 SHA-256 모두 보존 확인.",
        '상품 이미지 전체 바이트 재검사·재수집·파이프라인 재실행·재발행·원천 SQLite 접근을 하지 않았다.',
        'SPEC9.1의9개 서비스 역할 유지. M4까지 구현된5개 상시서비스를 기동하며, 후속 frontend/dashboard/ct-pipeline/simulator 구현은 하지 않았다.',
        'MinIO/Redis 운영 컨테이너와 볼륨 유지. 검수는 별도 Redis DB15/접두사와 복제 서비스에서 실행했으며 누적 카운터를 초기화하지 않았다.',
        '', '2. 변경 파일',
        '신규: api_gateway/{app,service,accounts,onboarding,features,transport,storage}.py, Dockerfile, README.md',
        '신규: common/ai_policy.py, common/redis_state.py, search_engine/intent_cache.py, requirements-m4.txt',
        '신규: common/prompts/{embedding_text,onboarding,explain}.txt 및 각 .schema.json',
        '변경: common/ai_gateway.py, common/schema.py, common/object_store.py',
        '변경: search_engine/{app,engine,validation}.py, Dockerfile, README.md; rec_models/recommend_service.py, README.md',
        '변경: persona/persona_registry.json(onboarding 규칙/기본값만 추가; 기존 적합도·INTEREST·PROFILE 보존)',
        '변경: SPEC.md, README.md, docker-compose.yml, .dockerignore, .env.example',
        '변경: .env의 미설정 비밀 아닌 모델 설정 추가. 기존 값과 비밀은 보존하고 출력하지 않음.',
        '테스트 신규: tests/test_ai_gateway.py, test_gateway_rules.py, test_gateway_redis.py, test_gateway_transport.py, test_gateway_uploads.py',
        '테스트 보완: tests/test_search_runtime.py, tools/m2_api_smoke.py(Q4 우선 실제 trace 순서)',
        '검수 도구: tools/m4_audit_env.py, m4_http_audit.py, m4_latency.py, m4_final_audit.py, update_m4_spec.py, report_m4.py',
        '기존 파일이 전부 Git untracked인 상태를 보존했다. 임의 커밋·스테이징을 하지 않았다.',
        '', '3. SPEC 최소 명확화']
    for row in changes:
        lines.append(f"- {row['chapter']}: {row['reason']}")
    lines += ['변경 전후 문구 전체: m4_spec_changes.json. 가중치·임계값·중분류·상품 수·수용 기준 숫자는 변경하지 않았다.',
        '추가 계약: 바이너리 X-Trace=UTF-8 JSON의URL-safe Base64, uploads/한정7일 수명, feature_version 캐시 세대, 이벤트/노출 중복 키.',
        '', '4. 12개 API 실제 HTTP 검수 (AI_DISABLED=1)']
    for path,label in [('/api/onboarding','onboarding'),('/api/onboarding/select','select'),('/api/personas','personas'),('/api/search','search'),
                       ('/api/personalized-search','personalized_search'),('/api/recommend','before_clicks'),('/api/explain-results','explain'),
                       ('/api/events','event_click'),('/api/features/{user_id}','features'),('/api/items/{item_id}','item'),
                       ('/api/images/{item_id}','image_thumb'),('/health','health')]:
        row=audit['responses'][label];status=row.get('status',200)
        lines.append(f"통과 {path}: HTTP{status}; 실제 응답·trace는 m4_http_audit.json responses.{label}.")
    lines += [f"실제 HTTP의 명시적 조건검사 {len(audit['checks'])}개 통과. 각 호출에서 status·request_id·catalog_version·trace도 assert했다.",
        '원본/썸네일 이미지200+메타데이터 헤더+Cache-Control, 디코딩 실패/GIF/5MB초과/잘린JPEG422, rejected·없는ID404, 잘못된 메서드405 확인.',
        '유효 업로드+텍스트는 upload_id와 키워드 결과200. 이미지 단독+AI OFF는503 및 저장한 upload_id 반환. CORS preflight도 메타데이터 포함.',
        '개인화 검색은 유사도순·개인화순 목록과 실제 점수 분해/Q8 trace를 반환하며, 입력 후보 밖 ID 없음·가격5만원상한 유지 확인.',
        '', '5. 클릭·이벤트·캐시·노출 근거',
        f"동일 사용자 feature_version {before['feature_version']}→{after['feature_version']}, 클릭3건 후 cache_hit=false. 클릭상품은 새 추천에서 제외.",
        '클릭 전 상위3: '+', '.join(r['item_id']+' '+r['name'] for r in before['recommendations'][:3]),
        '클릭 후 상위3: '+', '.join(r['item_id']+' '+r['name'] for r in after['recommendations'][:3]),
        '캐시 미스/히트 각각 추천12개에 대해 밴딧 노출 증가 합24 확인. 캐시 응답의 request_id는 새 값이며 이전R1~R5 trace 없음.',
        'cart/purchase/outfit_pick은 각각feature_version+1 후 cache_miss. 보상2/4/2와중복event_id 재요청 무변경 검증.',
        'view의별도노출과보상0.05, click보상1, search상품ID없음, image_error 기록 확인. TTL7일/30일 및선택임시10분/분석캐시1시간 구현.',
        '기본 비율 조회만으로persona_scores를저장하지않음 확인. 이벤트body.request_id와현재HTTPrequest_id가다름 확인.',
        '추가HTTP검수(m4_contract_audit.json): 기존default추천캐시적중후취향확정→feature_version+1/cache_miss/stored취향/여성대상유지. 반복키워드점수67/33·온보딩캐시·잘못된JSON422도확인.',
        '내부응답유실을재현한회귀테스트에서R5를두번실행했지만rec노출쓰기0회, gateway최종목록노출1회임을확인.',
        '규칙 해석 캐시는1시간, Q2 trace에hit/miss/bypass를기록. AI캐시는모델/차원/입력규약/스키마를구분한다.',
        '', '6. 장애 대체 동작',
        '검색 엔진 중지: 검색503, 추천200 유지. 추천 엔진 중지: 페르소나 대체 추천200, 여성/unisex·입력후보·가격제약 유지.',
        'Redis pause: 기본취향·캐시우회·노출기록생략, 이벤트/취향확정503(stored=false), 온보딩분석은200(stored=false).',
        'MinIO접속실패 전용검수gateway: 이미지503, 업로드검색503. 운영MinIO는중단하지않음.',
        '카탈로그 버전불일치: 내부응답합치지않음(회귀테스트). malformed내부응답은의존성실패로처리.',
        'AI OFF/실패/출력오류/한도: 규칙·키워드·템플릿. A5는명시적인explain-results에서만, 추천은허용정책없음.',
        '', '7. AI 검수와 모델',
        f"키 존재={final['api_key_present']}; 설정={json.dumps(final['model_configuration'],ensure_ascii=False)}",
        f"격리HTTP 실제공급자카운터 전={audit['ai_before']} / 후={audit['ai_after']}; 전후차분 모두0. 누적지표 초기화 없음.",
        '잘못된차원/NaN/Inf/0벡터·JSON허용값·문장개수/길이·타임아웃·요청2회상한·일일상한·Redisfail-closed·캐시0회는격리공급자테스트통과.',
        '실제Redis Lua에서도요청ID공유재시도2회상한·일일상한·캐시적중을전후차분검증. 이 공급자는주입한테스트함수이며실AI성공으로계상하지않음.',
        'SDKretryattempts=1(최초요청포함) 확인. 검색3초공유예산, 남은시간만AI에전달하고0.6초대체검색예산예약. gateway retry는X-AI-Allow=0.',
        'A3: 공식gemini-embedding-2/768및멀티모달입력계약, 원천target-v1접두사·첫프레임·EXIF·흰색알파·최대768JPEG90확인.',
        'Embedding2에는task_type을보내지않는다. 현재Pillow와원천Sharp구현은동일바이트를보장하지않으므로별도입력규약키사용.',
        'A4/A5: gemini-3.1-flash-lite의공식구조화출력지원과짧은작업의지연/비용특성에근거. 기존GENERATION_MODEL이없어명시적으로추가.',
        '실A3/A4/A5연결·품질·실공급자타임아웃은키부재로미확인. 원천responseModelVersion=null/model_and_version_verified=false그대로보존.',
        '공식근거: https://ai.google.dev/gemini-api/docs/embeddings',
        'https://ai.google.dev/gemini-api/docs/models/gemini-embedding-2',
        'https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite',
        'https://ai.google.dev/gemini-api/docs/structured-output',
        '', '8. 테스트 및 수정한 결함',
        f"전체 {count.group(1)}개 / {count.group(2)}초 / OK (m4_tests.txt). 기존88개와M4추가{int(count.group(1))-88}개. 테스트중AI외부호출없음.",
        '검색이벤트item_id=null: Lua의cjson.null이truthy여서문자열연결실패. 실패테스트확보후type검사로상품ID없는search도원자기록하도록수정.',
        '잘린JPEG: Image.verify만통과하고실제픽셀디코딩실패하는입력재현. verify후재열어load하도록수정, 저장전422회귀통과.',
        '80ms요청에180ms벽시계상한을두던테스트가Windows스케줄링중188ms로실패했다. 임의벽시계허용값을늘리지않고, 실제대기작업취소·예산소진후추가시도없음을검증하도록바꿨다. 결정적시계로재시도예산80ms→20ms를별도검증하며 실제HTTP지연실패는별도보존한다.',
        '실제SDK import는common/ai_gateway.py의두곳뿐. 신규/변경Python파일500줄초과없음.',
        '', '9. 전체 HTTP 지연 (ms)',
        '조건: Windows호스트→Docker검수gateway8004, AI OFF, 격리Redis, 동시성1, 조건별워밍업5회후30회. 실AI부하테스트없음.',
        '검색은결과캐시없음(Q5~Q9실행), 같은검색어의순수Q2규칙캐시는적중할수있음.',
        '조건 | p50 | p95 | 최대']
    for key,value in latency['conditions'].items():lines.append(f"{key} | {value['p50_ms']:.2f} | {value['p95_ms']:.2f} | {value['max_ms']:.2f}")
    lines += [f"Redis최초장애감지HTTP={latency['redis_first_detection']['ms']:.2f}ms; 위redis_outage는지속장애측정이다. gateway와rec의별도연결확인각0.25초가추가될수있다.",
        '별도기능검수중관측한p95(20회)는삭제하지않았다: '+', '.join(k+'='+f"{v['p95_ms']:.2f}" for k,v in audit['latency'].items()),
        '호스트부하/기동후워밍상태에따라차이가크다. 당시자원스냅샷만으로원인을확정할수없다. 빠른이전값만선택해목표통과로표시하지않음.',
        'SPEC일반지연목표200ms: 단독측정추천미스·일반검색은통과, 개인화검색은실패. 점수식/가중치를수정해지연을맞추지않았다.',
        '', '10. 수용 기준과 남은 사항',
        '통과 — SPEC13.2 M4: 코디제외10.1의12개API응답(정상/오류/대체 포함).',
        '통과 — SPEC13.2 M4: 클릭후추천결과변경.',
        '통과 — SPEC13.2 M4: AI SDK import가common/ai_gateway.py에만있음.',
        '통과 — 버전일치·원천/발행보존·캐시무효화·후보/가격/성별제약·업로드한정수명·AI OFF0회·격리예산/장애/출력검증.',
        '실패 — 개인화검색p95<=200ms의일반성능목표(기능기준과별도). 호스트부하차이에따른지연안정화는남아있다.',
        '미확인 — 실제A3/A4/A5공급자연동/모델의미적호환성/실공급자타임아웃(키없음). 과거생성모델버전은계속미확인.',
        'M5 인계: budget-set/outfit-swap만추가하며Catalog/교차유사도/Features/이미지/Work를재사용. 코디요청AI허용지점없음·상한0정책을강제할것.',
        'M5 이전/병행 확인: 개인화검색지연목표, 키준비후소수실AI호출과카운터차분, 원천Sharp/현재Pillow전처리의실모델호환성.',
        '', '11. 실제 실행 명령',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_audit_env.py start',
        "$env:M4_TEST_REDIS_URL='redis://127.0.0.1:6394/15'",
        r'.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_http_audit.py',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_latency.py',
        'docker compose build api-gateway search-engine rec-models',
        'docker compose up -d --no-deps api-gateway search-engine rec-models',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_final_audit.py',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m4_audit_env.py stop',
        '최종반영은변경된api-gateway/search-engine만재기동. rec-models는초기노출계약변경때한번반영했다.',
        '운영확인: Invoke-RestMethod http://127.0.0.1:8000/health',
        '', '증거: m4_http_audit.json / m4_latency.json / m4_final_audit.json / m4_spec_changes.json / m4_tests.txt / api_gateway/README.md']
    (REPORTS/'M4_REPORT.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Wrote M4_REPORT.txt with executed evidence and explicit remaining checks')


if __name__=='__main__':main()
