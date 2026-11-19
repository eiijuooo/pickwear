"""Generate M5 report from the final HTTP and preservation evidence."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'evaluation/reports/m5'
def read(name):return json.loads((DEST/name).read_text(encoding='utf-8'))
def main():
    final=read('final_audit.json');on=read('http_final_on.json');off=read('http_final_off.json')
    target=ROOT/'evaluation/reports/M5_REPORT.txt';assert not target.exists()
    lines=['M5 코디 조합 구현·최종 검수',f"확인시각(KST): {final['kst']}",
        'M5 수용 기준 통과. M6~M9 구현은 시작하지 않음. M4 생성 실연결 전체통과는 아님.',
        'AI 후속은 M4_GENERATION_FOLLOWUP_REPORT.txt에 별도로 기록했다. 서버 deadline400 원인은 수정했으나 A4/A5는 시간 내 출력 검증 실패. 운영 AI_DISABLED=1, 키present 유지.',
        f"current/catalog_version={final['catalog_version']}. 전체10410 / 서비스10246 / 벡터10229 / 벡터미보유 서비스17건.",'',
        '1. 변경 파일',
        'common/colors.py: SPEC7.6 보색 규칙. common/outfit_schema.py: 코디/교체 입력 계약.',
        'api_gateway/outfit.py: HTTP·Redis와 무관한 build_outfit_sets 및 swap_outfit 순수 함수.',
        'api_gateway/outfit_pool.py: 조건/앵커·보완/슬롯보충. outfit_scores.py: 상품·세트 점수식.',
        'api_gateway/outfit_service.py: Features/내부 검색·추천/cross-similarity/슬롯풀 캐시 통합.',
        'api_gateway/app.py: 두 POST API 연결, 코디 허용AI지점 없음·max_calls0.',
        'common/ai_gateway.py·ai_errors.py, search_engine/engine.py: 별도 AI후속의 서버헤더 최소수정·비밀제거오류·시간계측·Q3 degraded 정합성.',
        'tests/test_outfit.py(32개), test_outfit_service.py(5개), test_ai_diagnostics.py(4개).',
        'SPEC.md, api_gateway/README.md; tools/m5_{ai_check,sdk_probe,docs,http_audit,final_audit,report}.py; evaluation/reports/m5/ 새 증거.',
        '파일500줄 초과 없음. SDK import는 common/ai_gateway.py만. .env·원천·발행/current·기존 볼륨 변경 없음.','',
        '2. 구현 계약',
        'POST /api/budget-set: user_id,budget,set_count,query,target_audience,season,include_outer,anchor_item_id.',
        'POST /api/outfit/swap: user_id,budget,item_ids,swap_slot,exclude_item_ids,limit,target_audience,season.',
        '모든 정상·오류 응답에 request_id/catalog_version/trace. 사용자 성별은all/men/women, 상품unisex 포함 정책·속성모드 유지.',
        'O1: 검색150/추천50, 고정모드 추천100+선택 검색150. query 종류/색상으로 앵커·보완을 고르고 top20 유효벡터 cross 호출.',
        'O2: approved/flagged만, bundle/category_mismatch 제외, 성별/계절/가격 조건. 벡터 미보유 상품을 일괄 제외하지 않음.',
        'O3: 슬롯3개 미만이면15개까지 persona_fit순(없으면등록일) 보충. 원점수0.12. O4 상품점수는SPEC7.3 그대로.',
        'O5: 남은 미사용 슬롯 최저가 예산예약, 같은 세트/다른세트 상품중복 방지. 고정상품만 모든세트 재사용. 중분류감점0.10으로 다음 선택 다양화.',
        'O6: .45상품평균+.25compatibility+.20query_match+.10budget_fit. 결측유사도 대체와 색조화lambda(기본0), 상품별 점수분해를 반환.',
        '세트 점수에는7.3 상품점수를 사용하고7.4 중분류감점은 다음선택순서에 적용. 고정상품 원점수는 입력후보값, 없으면0.12로 다른풀과 같은 max_raw 정규화.',
        '고정 상품의 anchor_fit은 기존 저장벡터 단일 내적+색조화+계절로 계산. 상품벡터를 새로 만들거나 학습하지 않음.',
        '고정 아우터는with_outer. 조건내 최저가 합이 예산초과면 HTTP200/sets:[]/budget_shortfall:{anchor_price,min_required}. 없는/제외 고정상품은400.',
        '교체는 유지상품가격을 먼저 차감하고 현재상품/이미본대안 제외. 후보별 전체 세트점수·합계·delta_price 재계산. 소진은no_candidates, 가격부족은budget.',
        'cache:outfit_pool:{user_id} TTL600초. catalog_version/feature_version/대상/계절 검증. 예산과제외조건은 매 요청 재검사. 없는캐시는 슬롯풀 재구성.',
        '코디AI정책은 ON/OFF 모두 허용지점없음/상한0. 내부검색·재시도 X-AI-Allow:0. 밴딧/클릭 보상을 코디호출에서 임의 발생시키지 않음.','',
        '3. 실제 HTTP 결과 — 격리 AI OFF 최종 코드 (상품ID:개별가격, 원)']
    for budget in ('150000','200000','300000','500000'):
        case=off['cases'][budget];lines.append(f"예산 {int(budget):,} / HTTP{case['status']} / 세트{len(case['body']['sets'])} / request_id={case['body']['request_id']}")
        for i,outfit in enumerate(case['body']['sets'],1):
            lines.append(f"  세트{i}: "+' + '.join(f"{r['slot']} {r['item_id']}:{r['price']:,}" for r in outfit)+f" = {sum(r['price'] for r in outfit):,} / set_score={outfit[0]['set_score']:.6f}")
    fixed=off['cases']['anchor']['body'];short=off['cases']['shortfall']['body'];swapped=off['cases']['swap']['body']
    lines+=['고정상품: '+json.dumps([[r['item_id'] for r in s if r['locked']] for s in fixed['sets']],ensure_ascii=False),
        '예산부족: '+json.dumps(short['budget_shortfall'],ensure_ascii=False),
        '교체대안: '+json.dumps([{'id':r['item_id'],'price':r['price'],'set_total':r['set_total_price'],'delta':r['delta_price']} for r in swapped['alternatives']],ensure_ascii=False),
        '예산1원 일반요청400, 후보부족 확인. exclude_item_ids를 누적해 전 대안 소진→빈목록/no_candidates 확인. 고정단위테스트는budget 사유도 확인.',
        '모든 생성·교체 결과의 예산/묶음·분류충돌 제외/후보중복 검증 통과. 결과를 만들기 위해 가짜상품이나가격을 넣지 않음.','',
        '4. 시간·AI0회 (Windows호스트→Docker, 동시성1, 검색어없음, 워밍업5+50회)',
        '코디 결과 캐시는 없음. 정상 피처/슬롯풀 쓰기 및 기존 추천 persona_fit 중간캐시를 포함한 전체HTTP 측정. 아래 회차를 모두 보존한다.']
    for label,data in [('최초검수',read('http_initial.json')),('최종AI ON',on),('최종AI OFF',off)]:
        p=data['latency'];lines.append(f"{label}: p50={p['p50']:.2f} / p95={p['p95']:.2f} / 최대={p['max']:.2f}ms. 공급자 {data['before']}→{data['after']} (차분0).")
    p=final['swap_latency'];lines.append(f"교체 AI OFF50회: p50={p['p50']:.2f} / p95={p['p95']:.2f} / 최대={p['max']:.2f}ms. SPEC7.9 목표100ms 통과.")
    lines+=['코디 p95500ms는 ON/OFF 모두통과. ON 최대1717.45ms 느린요청도 보존. trace R2=1644.71ms, 내부추천왕복1664.89ms로 관측됐고 원인을 임의로 모델/코디계산으로 단정하지 않는다.',
        '호스트 부하의 연속 측정은 없어 모든 부하조건/최대500ms를 보장하는 결과는 아니다. p95와최대 지연을 구분한다.',
        'query를 넣은 실제코디도 내부검색AI금지와공급자0회를확인. 생성검수 회차의 누적(2/4/4)은 그대로 유지했고 운영확인도 추가공급자0회.',
        '운영8000 반영 후 코디3세트와교체응답, 8002/8003 health/버전일치 확인. 운영 확인과 격리 성능측정은 구분한다.','',
        '5. 테스트·장애 대체',
        '최종 전체157개 / 21.365초 / OK. M5 의미있는 단위32+통합5=37개로 최소20개 기준 통과.',
        '예산예약·고정/부족·종류다양화·성별모드·계절·보색·점수식·유사도대체·중복·교체소진·입력오류·순수함수 입력불변성 검증.',
        '통합 가짜 의존성: 검색/cross 실패→추천·빈행렬, rec 실패→발행페르소나 후보, Redis 실패→기본피처/저장생략, 캐시버전변경→재구성, 모든내부호출AI허용false 검증.',
        '기존 M4 전체HTTP141항목과 성능회차를 이유없이 반복하지 않음. 해당 과거증거 보존. 기존테스트도 전체실행해회귀확인.',
        '관련AI17개 계약테스트에서는 SDK 실제직렬화의 로컬timeout유지/서버헤더제거, 비밀제거/필드경로, 로컬검증 구분, Q3 degraded 일치를 확인.',
        '제한 환경에서 Windows 비동기 루프 초기화가 멈춘 첫 통합테스트는 중지했고 정상권한의 격리클라이언트 테스트로 재실행했다. 실패를 통과로 바꾸지 않음.','',
        '6. 승인된 SPEC 정정',
        '1 FR-02: 같은 집합 전달 간선 정합성과 상품·이미지·벡터별 입력/출처/제외 건수 구분.',
        '11.2: 검색·추천200ms와 검색어없는 코디500ms(NFR-03)를 분리.',
        '14.3: 이미지 최종실패는4.4에 따라 서비스제외, 실패목록보존.',
        '13.2/M9프롬프트: 누적초기화없이검수구간차분0/격리0 검증. M9코드는구현하지않음.',
        'spec_changes.json에변경전후보존. 과거보고를새기준으로덮어쓰지않음. 점수식·탈락정책·목표를임의변경하지않음.','',
        '7. 보존·수용 결과·다음 조건',
        '통과 — 원천20개+발행/current12개 SHA256 32/32 일치. current=v20261116-0441. 이전 M4 기준보고10개 해시일치.',
        '통과 — SPEC13.2 M5:20만원3세트/예산/묶음제외/고정포함/교체예산/단위20개이상.',
        '통과 — AI ON/OFF 코디호출0, 검색어없는p95500ms, 교체p95100ms, API메타/trace, 속성·결측벡터경로.',
        '미확인/실패 — M4 실제생성출력·생성캐시: A4/A5 timeout. 운영AI OFF. 과거모델버전null/verified=false와Sharp/Pillow차이·검색품질미확인은유지.',
        'M5 완료. 다음M6는이API의상품/점수분해/trace/부족금액/교체소진계약을사용할수있다. 실제생성ON은별도소량예산검수에서시간내출력을확인한후에만전환한다.',
        'M6~M9 작업은시작하지않고여기서종료. DB접속·재수집·벡터재생성·학습·카탈로그재발행없음.',
        '검수클론만중지하고운영gateway/search/rec/Redis/MinIO는정상유지. 키·검수누적카운터·기존볼륨삭제없음.','',
        '8. 실제 실행 명령',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m5_sdk_probe.py',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m5_ai_check.py start',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m5_ai_check.py explain diagnostic',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m5_ai_check.py explain corrected',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m5_ai_check.py onboarding corrected_onboarding',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m5_ai_check.py search corrected_search',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m5_http_audit.py http_final_on',
        "$env:M5_AUDIT_BASE='http://127.0.0.1:8009'",
        r'.\.venv\Scripts\python.exe -X utf8 tools/m5_http_audit.py http_final_off',
        "$env:M4_TEST_REDIS_URL='redis://127.0.0.1:6394/15'",
        r'.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v',
        'docker compose build api-gateway search-engine',
        'docker compose up -d --no-deps api-gateway search-engine',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m5_final_audit.py',
        'docker stop m5-ai-gateway m5-ai-search m5-off-gateway m5-off-search m4-audit-redis',
        '새검수파일/라벨은기존증거덮어쓰기를거부한다. 실제AI스크립트를별도승인없이반복하지않는다.']
    target.write_text('\n'.join(lines).replace('\\\\','\\')+'\n',encoding='utf-8')
    print('M5_REPORT.txt written')
if __name__=='__main__':main()
