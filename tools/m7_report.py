"""Final M7 report from retained evidence. Never rewrite historical reports."""
import hashlib,json,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone,timedelta
import httpx
from dotenv import dotenv_values
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'evaluation/reports/m7'


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def docker(*args):
    return subprocess.run(['docker',*args],check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()


def main():
    read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
    base=read(DEST/'baseline.json');before=read(DEST/'api_before.json');checked=datetime.now(timezone(timedelta(hours=9))).isoformat()
    token=dotenv_values(ROOT/'.env')['ADMIN_TOKEN']
    with httpx.Client(base_url='http://127.0.0.1:8000',timeout=20,trust_env=False) as client:
        health=client.get('/health').json()
        responses={p:client.get('/api/admin/'+p,headers={'X-Admin-Token':token}).json()
                   for p in ('stats','ct','reports/latency','reports/ab','reports/search')}
    assert health['ai_configuration']['ai_disabled'] and health['catalog_version']=='v20261116-0441'
    changed=[p for p,d in base['preservation'].items() if sha(ROOT/p)!=d]
    assert not changed and sha(ROOT/'.env')==base['env_after_sha256']
    projection={role:set(dotenv_values(ROOT/'data/runtime'/role/'.env'))=={'ADMIN_TOKEN'} and
                dotenv_values(ROOT/'data/runtime'/role/'.env')['ADMIN_TOKEN']==token for role in ('dashboard','ct')}
    assert all(projection.values())
    stats=responses['stats'];old=before['stats']['body']
    ai_diff={k:stats['ai_calls'][k]-old['ai_calls'][k] for k in stats['ai_calls']};assert not any(ai_diff.values())
    sim=[]
    for path in sorted((ROOT/'data/runtime/simulator').glob('*/requests.jsonl')):
        rows=[json.loads(s) for s in path.read_text(encoding='utf-8').splitlines()]
        starts=[r['request_started_at'] for r in rows if 'request_started_at' in r]
        fixed=[r for r in rows if r['path']=='/api/budget-set' and r['input'].get('anchor_item_id')]
        swap=[r for r in rows if r['path']=='/api/outfit/swap']
        sim.append({'run_id':path.parent.name,'requests':len(rows),'fixed_requests':len(fixed),'swap_requests':len(swap),
            'http_statuses':sorted(set(r['status'] for r in rows)),
            'minimum_start_interval':min((b-a for a,b in zip(starts,starts[1:])),default=None),
            'fixed_all_include_anchor':all(all(any(i['item_id']==r['input']['anchor_item_id'] for i in group)
                 for group in r['body'].get('sets',[])) for r in fixed),
            'swaps_budget_and_exclusions':all(all(i['set_total_price']<=r['input']['budget'] and
                 i['item_id'] not in r['input'].get('exclude_item_ids',[]) for i in r['body'].get('alternatives',[])) for r in swap)})
    status=json.loads(docker('exec','pickwear-simulator-1','python','-m','simulator.main','status'))
    assert status['status']=='completed' and status['requests']==20
    previous_storage=read(ROOT/'evaluation/reports/m5/final_audit.json')['storage']
    current_storage=json.loads(docker('inspect','pickwear-redis-1','pickwear-minio-1'))
    storage_preserved=all(any(n['Id']==p['id'] for n in current_storage) for p in previous_storage)
    oversize=[]
    for directory in ('api_gateway','dashboard','ct_pipeline','simulator','evaluation','common','tests','tools'):
        for path in (ROOT/directory).glob('*.py'):
            if len(path.read_text(encoding='utf-8-sig').splitlines())>500:oversize.append(str(path.relative_to(ROOT)))
    assert not oversize and storage_preserved
    final={'checked_kst':checked,'health':health,'responses':responses,'ai_delta':ai_diff,
           'requests_delta':stats['requests']-old['requests'],'events_delta':stats['event_total']-old['event_total'],
           'old_evidence_unchanged':not changed,'env_change':'ADMIN_TOKEN only; post-provision hash unchanged',
           'admin_only_projections':projection,'storage_containers_and_volumes_preserved':storage_preserved,
           'simulator_runs':sim,'simulator_final':status,'oversized_files':oversize,
           'browser':{'status':'unconfirmed','reason':'Computer Use ended: current browser URL could not be safely determined'},
           'running_services':docker('ps','--format','{{.Names}} {{.Status}}')}
    with (DEST/'final.json').open('x',encoding='utf-8') as f:json.dump(final,f,ensure_ascii=False,indent=2)
    lat=responses['reports/latency'];ab=responses['reports/ab'];m6run=lat['run_id']
    lines=[f'M7 구현·검수 보고 — {checked}',
        '구현 및 API/실행 검수 완료. 브라우저 수용 항목은 미확인: 전체 M7 브라우저 수용 통과로 표시하지 않는다.',
        'M8 이후 구현은 시작하지 않았다. M4 A4/A5 출력·캐시 실연결도 여전히 미완료다.',
        '', '1. 변경 파일·실행',
        'api_gateway/admin.py, admin_metrics.py, admin_catalog.py, admin_reports.py: 토큰 인증·운영 지표·발행 집계·완료 평가 선택.',
        'api_gateway/app.py: 기존 응답/Pipeline에 관리 GET 경로와 시작 시 카탈로그 집계 연결.',
        'common/operator_client.py: 서버 전용 관리자 API 클라이언트. dashboard/streamlit_app.py: 9개 탭.',
        'ct_pipeline/rules.py, monitor.py, eval_runner.py: 비교 규칙·내구 이벤트 구간·별도 평가 실행.',
        'simulator/main.py: 유한 명시적 시작/중지/상태 및 전체 HTTP 속도 제한.',
        'evaluation/run_eval.py: namespace 설정과 현재 worker로그 분리만 보완. local_gateway.py, run_ab.py 추가. M6 지표 계산/기존 결과 보존.',
        'Dockerfile 3개, docker-compose.yml, .dockerignore; dashboard/README.md, api_gateway/README.md, evaluation/README.md.',
        'tests/test_admin.py, test_admin_http.py, test_ct.py 및 tools/m7_* 검수·보고 도구.',
        '기존 검색·추천·코디 점수식/가중치/후보 수/모델/시간 제한 변경 없음. 파일500줄초과없음.',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m7_prepare.py',
        'docker compose build api-gateway dashboard ct-pipeline simulator',
        'docker compose up -d --no-deps api-gateway dashboard ct-pipeline simulator',
        r'.\.venv\Scripts\python.exe -X utf8 tools/m7_http.py api_before',
        'docker exec pickwear-ct-pipeline-1 python -m ct_pipeline.eval_runner --kind m6',
        'docker exec pickwear-ct-pipeline-1 python -m ct_pipeline.eval_runner --kind ab',
        'docker exec pickwear-simulator-1 python -m simulator.main start --users 2 --rps 1 --duration 90',
        'docker exec pickwear-simulator-1 python -m simulator.main status',
        'docker exec pickwear-simulator-1 python -m simulator.main stop',
        'docker exec pickwear-simulator-1 python -m simulator.main start --users 1 --rps 1 --duration 20',
        'docker compose stop dashboard ct-pipeline simulator  # 필요할 때 M7 도구만 중지',
        'dashboard http://localhost:8501; gateway8000/search8002/rec8003 유지. M7 현재8서비스, 목표9번째frontend는M8 범위.',
        '', '2. 인증·관리 API·리포트',
        '토큰 없음/오류401, 올바른 토큰200 실제HTTP 확인. 빈 문자열·공백 토큰 모두거부 회귀통과.',
        'ADMIN_TOKEN이 비어 있어 루트.env에 안전한 난수로 추가. 다른키/모델/운영AI OFF 값은보존.',
        'dashboard/CT 전용 data/runtime/*/.env에는 ADMIN_TOKEN만투영. LLM_API_KEY 미전달. 브라우저입력/URL/결과에토큰없음.',
        'stats/events/recent/bandit/top/catalog/ct/4개M6report 성공. 초기AB자료없음404, 실행후AB200. 없는name404안내.',
        '정상/오류 request_id/catalog_version/trace 확인. stats누적기간시작미상null, 지연최근최대1000표본, 분모0null, 조회실패503/null.',
        'AI 실패율은 fail/실제공급자시도이며 cache/skipped/OFF 제외. 현재공급자시도0으로실패율은미확인null.',
        'catalog 전체10410/서비스10246, 다중사유·flagged표한도·대표상품동률정의·원천전체규칙건수범위를표시.',
        '사람검증오류율null. 원천DB/raw런타임접근없음.',
        f'최신 완료 M6 4개report는 같은회차 {m6run}을사용. -host/미완료/부분파일은선택하지않음.',
        '초안검색점수와formal_accuracy미확인, vector/hybrid null·누락10건 유지. 리포트버전과현재버전분리.',
        '평가MinIO미연결은평가조건으로유지; 현재운영MinIO health정상과혼동하지않음.',
        '', '3. A/B 비교',
        f'회차 {ab["run_id"]}: diversity_weight=0.0/2.0, 무차원; 기존API허용변수 하나만변경.',
        '같은200개시나리오/카탈로그/입력피처/빈밴딧스냅샷, record_impressions=false. 원시HTTP·순위·시나리오출처저장.']
    for key,row in ab['report']['conditions'].items():
        lines.append(f'  {key}: Coverage전체={row["coverage"]["value"]:.6f}, 다양성@10={row["diversity"]["value"]:.4f}')
    lines+=['운영기본값변경없음. 이결과는취향정확도/최적설정의증명이아님. 공급자차분0.',
        '', '4. 대시보드·브라우저',
        'Streamlit AppTest 실제실행:9탭, 추천20개, 코디3세트, 고정상품모든세트포함, 교체6개, 규칙온보딩 통과.',
        'API401/관측503/gateway503 주입시9탭유지·오류표시·예외0. 관리API Redis오류503/null은ASGI HTTP통합테스트로확인.',
        '검수중form키outfit과결과상태키충돌을확인해form-*로분리. 동일조작재실행통과. 점수/결과는API값만표시.',
        '미확인: Windows Computer Use가현재URL을안전하게판정할수없어제어를중단. 실제브라우저9탭렌더링/주요조작/라이브숫자변화확인은미완료.',
        '서버기동이나AppTest를브라우저통과로대신하지않음. 수동브라우저검수는M8착수전남은항목.',
        '', '5. CT',
        '기본60초; p95>300ms/캐시<20%/AI실패>30%/이미지오류>50의엄격비교. 동일경계값경보없음·관측없음별도검증.',
        '10000이벤트단위 Lua 원자갱신. 독립실제Redis테스트에서9999→0구간,10000→1구간,재시작→0구간 확인.',
        'CT_RUN_EVAL=0 미실행명시. 운영기본0유지. CT_RUN_EVAL=1은합성경계입력의별도namespace에서실제M6완료까지검증.',
        '실제생성이벤트10000건을운영에넣은것이아님. last_eval은완료metadata확인후만갱신.',
        '전역소유자잠금 중복실행거부검증. 별도UUID평가namespace이므로운영이벤트구간을연쇄유발하지않음.',
        'Docker소켓·추가네트워크없이CT내localhost워커3개실행. 원천/키없는AI OFF 런타임. 완료후자식프로세스정리.',
        '최초재실행의보존실패4건은자기실행중worker로그만이었다. 과거증거는보존하고현재worker로그만제외한새회차에서보존검사통과.',
        '관측저장과평가가공유Redis실행기에서경합해redis_unavailable_not_saved가관측됨. 작업별실행기로분리후실제동시저장회귀통과.',
        'API연결불가·Redis연결불가를실제독립주소로검수:미확인/저장실패표시. 운영Redis/API중단은하지않음.',
        '', '6. 시뮬레이터·실제지표변화']
    for s in sim:lines.append(json.dumps(s,ensure_ascii=False))
    lines += [f'운영누적이벤트 {old["event_total"]}→{stats["event_total"]}, 유형별 {stats["events"]}. sim/dash전용사용자의합성검수이며사용자성과가아님.',
        '첫회차57요청에서명시중지, 이후증가없음. 두번째20초20요청자연종료, 컨테이너재시작후에도20/완료유지.',
        '최초원장은응답완료시각만있어역산시작간격은근삿값; 두번째는명시요청시작시각으로전체HTTP요청률검증.',
        '클릭확률은응답persona_fit/노출순위에비례한시드가중샘플링. 합성클릭을정답/학습자료로사용하지않음.',
        '', '7. 최신재평가의실패도보존']
    for key,row in lat['report']['conditions'].items():
        lines.append(f'{key}: p95={row["p95_ms"]:.2f}ms / 목표{row["target"]}ms / {row["status"]} / n={row["denominator"]}')
    lines += ['이회차 검색·개인화·교체는목표미달. 앞선M6통과기록은그대로보존하며빠른회차만골라최신실패를숨기지않음.',
        'M7CT/브라우저실행테스트등과같은호스트자원을공유했고원인별프로파일링미실시. 계산식/가중치/후보수를바꾸지않았으며원인을AI로단정하지않음.',
        '', '8. AI·회귀·보존',
        f'운영같은구간공급자차분={ai_diff}, 요청카운터차분={final["requests_delta"]}. 새M6두회차와AB도각각공급자차분0. 누적카운터초기화없음.',
        '전체회귀210개:호스트207통과+Redis전용3개별도통과. 최종변경관련56개추가회귀통과(중복포함, 전체통과수를합산하지않음).',
        '초기빌드의.dockerignore누락, Windows임시폴더권한실패, 읽기전용docker cp실패기록은보존. 원인해결후별도파일로재검수.',
        '원천20+발행/current12 SHA-256보존. v20261116-0441, 기존보고/검수파일보존. Redis/MinIO기존컨테이너ID·볼륨보존.',
        '루트.env는ADMIN_TOKEN추가라는승인된변경이있었으며전체무변경이라표시하지않음. 기존사용자키/모델/시간예산보존, 이후.env해시일치.',
        '운영AI_DISABLED=1, gemini-3.6-flash/MINIMAL, gemini-embedding-2/768유지. M4 A4/A5출력·캐시타임아웃미완료.',
        'DB접속·재수집·벡터재생성·재학습·카탈로그재발행없음.',
        '', '9. M7 수용 판정·M8 인계',
        '통과:관리API인증/관측/리포트,9탭구현·Streamlit실행,시뮬레이터API지표증가·중지,CT경계·재시작·실제평가연결·잠금,AI0회,데이터보존.',
        '미확인:SPEC13.2의실제브라우저9탭표시와라이브숫자변화/주요조작. 따라서M7전체수용완료판정은보류.',
        '실패:최신재평가의검색/개인화/교체지연목표. 미확인:M6팀검토검색30~50개/질의벡터/정식정확도,사람검증오류율,M4생성출력·캐시.',
        'M8전브라우저검수와관측된성능변동을확인할것. 프론트는동일상품/trace/고정·교체계약을사용하고미확인/실패상태를보존할것.',
        '이번작업은M7에서중단. M8이후구현하지않음.']
    with (ROOT/'evaluation/reports/M7_REPORT.txt').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps({'report':'M7_REPORT.txt','ai_delta':ai_diff,'events':stats['event_total'],'preserved':True,
                      'browser':'unconfirmed','latest_latency':{k:v['status'] for k,v in lat['report']['conditions'].items()}}))
if __name__=='__main__':main()
