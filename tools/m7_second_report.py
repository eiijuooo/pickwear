"""Immutable final report for the second M7 follow-up; all prior evidence retained."""
import json,sys,hashlib
from pathlib import Path
from datetime import datetime,timezone,timedelta
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from evaluation.request_accounting import request_counts
DEST=ROOT/'evaluation/reports/m7_followup2'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def rows(p):return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
def main():
    final='--final' in sys.argv
    before,after=(read(DEST/(n+'.json')) for n in ('before','final' if final else 'after'))
    mismatches=[p for p,h in before['hashes'].items() if after['hashes'].get(p)!=h]
    result={'at_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'catalog_version':after['current'],
        'manual_confirmation':{'source':'latest user message','access_and_nine_tabs':True,'exact_manual_time':None,'automatic_browser_verified':False},
        'historical_files_checked':len(before['hashes']),'preservation_mismatches':mismatches,
        'env_unchanged':before['env_hash']==after['env_hash'],'ai_operational_delta':{k:after['stats']['ai_calls'][k]-v for k,v in before['stats']['ai_calls'].items()},
        'container_ids_preserved':{n:before['containers'][n]['id']==after['containers'][n]['id'] for n in before['containers'] if n not in ('ct-pipeline','api-gateway')},'runs':{}}
    raw={}
    for name in (('profile','quiet','normal','quiet_final','normal_final') if final else ('profile','quiet','normal')):
        folder=DEST/name;records=rows(folder/'http.jsonl');attempts=rows(folder/'attempts.jsonl');meta=read(folder/'metadata.json')
        raw[name]=records
        out={'all_requests':request_counts(records,attempts),'ai_delta':meta['ai_delta'],'namespace':meta['namespace'],
             'profile_enabled':meta['profile_enabled'],'conditions':{},'warmup':5}
        latency=read(folder/'latency.json')
        for condition,path in [('personalized_search','/api/personalized-search'),('swap','/api/outfit/swap')]:
            completed=[r for r in records if r['phase']=='latency' and r['path']==path]
            started=[r for r in attempts if r['phase']=='latency' and r['path']==path]
            v=latency['conditions'][condition]
            out['conditions'][condition]={k:v[k] for k in ('p50_ms','p95_ms','max_ms','target','status')}
            out['conditions'][condition].update(accounting=request_counts(completed,started),
                planned_samples=meta['samples'],completed_planned_samples=len(completed)==meta['samples'],
                slowest_request_id=max(completed,key=lambda r:r['ms'])['request_id'])
        result['runs'][name]=out
    comparisons=[]
    fields=('results','similarity_results','personalized_results','alternatives','applied_weights','recommendations')
    for path in ('/api/personalized-search','/api/outfit/swap'):
        selected=lambda name:[r for r in raw[name] if r['phase']=='latency' and r['path']==path]
        a,b=selected('quiet_final' if final else 'quiet'),selected('normal_final' if final else 'normal');different=[]
        for i,(x,y) in enumerate(zip(a,b)):
            if {k:x['body'].get(k) for k in fields}!={k:y['body'].get(k) for k in fields}:
                different.append({'sample':i,'quiet_request_id':x['response_request_id'],'normal_request_id':y['response_request_id']})
        comparisons.append({'path':path,'compared':min(len(a),len(b)),'different':different})
    result['semantic_comparisons']=comparisons
    images=read(DEST/('image_sources_final.json' if final else 'image_sources.json'))
    result['image_source_matches']={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in images.items()}
    with (DEST/('summary_final.json' if final else 'summary.json')).open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    lines=[f"M7 두 번째 보완 보고 — {result['at_kst']}",
      '범위: 요청 원장·실패 집계, 문제 경로 진단과 제한된 성능 재검증, 남은 화면 확인. M8 구현 없음.',
      '', '1. 사용자 수동 확인과 자동 도구 확인',
      '사용자가 같은 Windows PC Chrome/Edge에서 http://127.0.0.1:8501 접속과9개탭 표시를 직접 확인했다고 최신 메시지로 전달했다. 해당 항목은 수동 확인 완료. 정확한 수동 확인 시각은 제공되지 않았으며 자동 확인으로 바꾸지 않는다.',
      'PYTHONPATH·이미지 반영·리포트 캐시·활성탭 조회를 그대로 보존했고 첫 화면/접속을 처음부터 반복하지 않았다.',
      '새 Computer Use 시도에서도 현재 Chrome URL을 안전하게 판정하지 못해 중단. 추가 시도/안전 차단 우회 없음. 실제 추천·일반/고정코디·교체 조작과 라이브 숫자 변화는 이번에도 자동 브라우저 미확인.',
      '과거 AppTest 성공은 서버 실행 근거로만 보존. 사용자 수동 첫 화면 확인과 남은 조작 미확인을 구분한다.',
      '', '2. 원장 결함과 수정',
      '원인: 기존 Collector는 HTTP 수신/JSON 해석 이후에만 요청 수 증가와 http.jsonl 기록. ReadTimeout이 그 전에 발생해 원장과 시도 수에서 빠졌다.',
      'attempts.jsonl에 UUID request_id·경로·시작 시각·입력·sequence를 전송 전에 flush. 종료 시 http.jsonl에 성공/HTTP오류/전송예외/해석오류와 status_code·종료시각·ms·오류종류 기록. 응답없음은 status_code=null.',
      '로컬 원장 request_id와 공급 서비스 response_request_id/body.request_id 구분. 응답없는 요청도 시작/종료ID 연결. 키·토큰·전체헤더·예외 메시지 원문을 기록하지 않는다.',
      '요청 시작만 남으면 incomplete_requests로 집계. 응답수/2xx해석성공/HTTP4xx-5xx/transport/timeout/parse/버전오류 별도. HTTP200 fallback, 의존성 fallback, 명시timeout, 실패한 내부재시도도 별도.',
      'AI OFF의 Q4 keyword fallback은 정상 정책상 fallback으로 별도 관측하며 rec 장애로 세지 않는다. 예외 세부원인이 없어진 기존 trace는2초 지연만으로 확정timeout이라 부르지 않는다.',
      'benchmark는 전송·해석 실패도 표본에 보존하고 다음 예정 요청으로 진행. 버전불일치는 기록 후중단. 전체시도 기준 지연과 실패수를 보며 성공표본만의 실패0으로 표시하지 않음.',
      '측정 ms는 전송 직전부터 JSON 해석 완료까지; 시작 원장 저장 ledger_start_ms는 별도여서 HTTP 시간에 섞지 않음. http_ms는 바이트수신 종료까지. 파일에는 UTC, 보고서에는KST.',
      'evaluation/README.md에 schema_version1의 추가 필드·분모·과거자료 한계를 문서화. 기존 report선택/API계약/점수 필드는 변경없음.',
      '', '3. 과거 회차 보충 집계',
      '기존 m7_followup/* 파일과 M7_FOLLOWUP_REPORT.txt는 수정하지 않음. historical_supplement.json에 별도 집계.',
      'normal_before 코디: 완료응답62 + 별도증거 ReadTimeout1 => 시도하한63, 알려진실패하한1. 원래 request_id·시작/종료·실제총경과는 없으므로null. HTTP응답표본62의p95와100회검수완료를 구분. 교체n0은미측정.',
      '시작원장이 없는 과거자료의 추가누락/미완료수는null. 해당62개 HTTP오류0은 전체시도실패0이 아니다. 과거 관측값523.94/173.19ms, normal_after통과, normal_before부분실패 모두유지.',
      '', '4. 원인 진단 — 계산 변경 없음',
      '평가 컨테이너 안의3로컬워커에만 profile_worker를 적용. 서비스/AI SDK/점수식/가중치/후보수/필터/시간제한/CPU·메모리할당은 변경하지 않음. production gateway/search/rec에 profiler 미적용.',
      'profile: 개인화·교체 각각 warmup5+관측5, 추가코디5,health/preparation 포함29시도. 준비health 및AI OFF확인, 동일카탈로그/새namespace, 고정swap풀 준비. final p95수용과 분리.',
      'thread_time(해당스레드 CPU), monotonic wall, Linux스레드 schedstat(runtime/runqueue wait), threadpool 제출→실행 queue, Redis 실행기 포함대기, 내부HTTP await, JSON직렬화, ASGI event-loop lag를 별도JSONL로기록.',
      'gateway probe_id→response_request_id와 자식서비스 request_id를연결. 부모/자식·병렬span은합산하지않고 개별단계를해석. wall-CPU 차이는 순수I/O시간이라는뜻이아님.',
      '관측예: O3 max wall25.86ms / threadCPU25.62ms, rec R2 max24.40/24.08ms, Q5 max133.07/132.45ms. gateway Redis실행기포함max24.76ms; gateway직렬화max23.01ms.',
      '검색 event-loop lag최대약81.15ms 관측. CPU가 큰 Q5와시간적으로겹치는지 request link로조사할수있지만 이것만으로과거3초의원인확정은불가. 프로파일자체의CPU/로그쓰기부하존재.',
      '과거 rec약2004ms 후fallback779ms 및O3약3002ms는이번진단에서재현되지않음. 과거에는CPU/scheduler계측이없어 계산·스케줄링·GIL·파일대기의기여도를복원할수없음. 원인미확인으로유지.',
      '파일I/O대기는별도완전분리하지못했으며프로파일로그쓰기와공유호스트대기는미확인. 원인근거없으므로캐시추가/자원증설/알고리즘수정하지않음.',
      'CT 시작전·마지막프로세스는monitor만확인, 중복/잔존평가워커없음. profile/quiet/normal 순차실행. CT기본60초·CT_RUN_EVAL=0, simulator중지상태유지, AB/AppTest동시실행없음.',
      '', '5. 최종 성능 — 프로파일 OFF, 한 회차씩',
      '측정경로: CT 컨테이너 평가클라이언트→동일컨테이너 loopback gateway/search/rec3워커. 운영8000의Windows전체HTTP측정으로확대하지않음. 최초M6독립컨테이너와도동일환경이아님.',
      'quiet/normal 각각 새빈Redis namespace, 워커health/AI OFF확인 후준비. 개인화 query=검정 와이드 슬랙스/top_k50/매회전용user, 교체 budget150000/3269419·1327522·5662152/bottom/동일user와warm풀.',
      '규칙intent 캐시 및준비캐시warm. 검색결과응답캐시는없으며 교체중간풀캐시사용. 순차노출누적은동일순서로통제. 같은피처·시드·초기밴딧이며고정밴딧으로매요청을리셋하지않음.',
      'quiet: 다른무거운검수없음, CT기본감시유지. normal: 동일조건+활성라이브탭4조회(personas/stats/recent/bandit)를사이클후5초마다재생. 실제브라우저클릭과구분. 사용자의다른PC작업/공유호스트부하는완전히통제못함.',
      '5회워밍업과100회본측정분리. 시작/종료원장, response_request_id, Server-Timing, trace, 실제실패와raw시간을보존. 점수/대상수/응답필드변경없음.']
    for name in (('quiet_final','normal_final') if final else ('quiet','normal')):
        for condition,r in result['runs'][name]['conditions'].items():
            a=r['accounting']
            lines.append(f"{name}/{condition}: p50={r['p50_ms']:.2f}, p95={r['p95_ms']:.2f}, max={r['max_ms']:.2f}ms; 목표={r['target']}; {r['status']}; 시도{a['attempts']}/응답{a['responses_received']}/성공{a['successful_response_samples']}/HTTP오류{a['http_errors']}/전송예외{a['transport_exceptions']}/parse{a['response_parse_errors']}/미완료{a['incomplete_requests']}; HTTP200정책포함fallback={a['successful_http_with_fallback']},의존성fallback={a['successful_http_with_dependency_fallback']},명시timeout={a['successful_http_with_explicit_timeout']},실패내부재시도={a['successful_http_with_failed_internal_attempts']}")
    lines+=['두조건각100회완료. p95통과는모든요청200/100ms이하보장이아님. 과거조건과개선율계산하지않음. 빠른회차를고를때까지재실행하지않음.',
      '프로파일과최종검수이후추가한것은순수집계필드(completed/failed/retry)뿐이며최종원시원장을동일함수로재집계. 서비스실행조건·시간측정·분석대상불변. 최종CT이미지소스해시일치='+str(result['image_source_matches']),
      'quiet/normal 상품·점수·후보순서 비교='+json.dumps(comparisons,ensure_ascii=False)+'. timeout/fallback으로변경된과거요청을완전동등성으로취급하지않음.',
      '', '6. 회귀·보존·AI',
      '최종전체회귀231개 중호스트228통과/Redis3skip, 동일격리Redis3개별도통과. 계측/transport 관련24개통과(전체와중복,합산하지않음). 이전전체218/관련34와이번수치도합산하지않음.',
      '새회귀12개: timeout/connect/HTTP503/JSON해석/nonobject/버전오류/HTTP200내부fallback/재시도/시작후중단/빈미완료/AI OFF구분/benchmark실패후계속. 비밀예외문자열이원장에없음확인.',
      '운영공급자전후차분='+str(result['ai_operational_delta'])+'; profile/quiet/normal 각각A3/A4/A5차분0. 누적초기화없음. 실제AI허용0 준수, 운영AI_DISABLED=1·모델·키·예산보존.',
      'M4 A4/A5 실생성출력·캐시검수는여전히미완료. AI0인지연을생성모델원인으로설명하지않음.',
      f"원천20·발행/current12와기존보고증거총{len(before['hashes'])}파일 보존불일치={mismatches}; .env해시동일={result['env_unchanged']}; current={after['current']}.",
      'CT 평가코드와gateway timeout경계수정을반영해두서비스만재생성. 나머지서비스ID보존='+str(result['container_ids_preserved'])+'. 기존볼륨·키·ADMIN_TOKEN 보존. DB접속/재수집/벡터재생성/학습/재발행없음.',
      '', '7. 파일·실행',
      '변경: api_gateway/transport.py, tests/test_gateway_transport.py, evaluation/collector.py, benchmark.py, evaluation/README.md, dashboard/README.md. 추가: evaluation/request_accounting.py, profile_worker.py, tests/test_eval_accounting.py.',
      '도구: tools/m7_second_state.py, m7_second_perf.py, m7_second_analysis.py, m7_second_report.py. 새증거 evaluation/reports/m7_followup2/. SPEC와서비스계산코드변경없음.',
      'docker compose build ct-pipeline; docker compose up -d --no-deps ct-pipeline',
      'Get-Content tools/m7_second_perf.py -Raw | docker exec -i pickwear-ct-pipeline-1 python - profile / quiet / normal # 각각따로실행; 기존label재사용거부',
      '.\\.venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests -v',
      '.\\.venv\\Scripts\\python.exe -X utf8 tools/m7_second_analysis.py',
      '', '8. 남은 화면 조작 체크리스트와 판정',
      '수동완료: 같은Windows127.0.0.1:8501접속/9탭. 운영관리대시보드이며M8고객화면아님.',
      '미확인 조작1: 추천탭에서페르소나/가중치변경→추천실행→상품·점수분해·trace 표시확인.',
      '미확인 조작2: 코디탭에서20만원일반생성→상품고정→모든세트고정표시→슬롯교체대안/예산확인.',
      '미확인 조작3: 라이브누적숫자기록→짧은sim실행→라이브새로고침후숫자증가→sim중지확인. 자동API검수기록을시각적확인으로대체하지않음.',
      '필요한명령: docker exec pickwear-simulator-1 python -m simulator.main start --users 1 --rps 1 --duration 30 ; 종료확인은동일진입점 status, 조기종료는 stop. 이번차수는브라우저확인이막혀새sim을불필요하게돌리지않음.',
      '통과: 누락없는원장·실패주입회귀·보충집계, 현재두조건개인화/교체p95, AI0·보존. 원인미확인: 과거3초장기지연의근본원인/파일대기기여. 실패이력삭제없음.',
      'M7전체수용은라이브숫자변화등남은수동/브라우저조작확인전보류. M8구현시작하지않음. 현재성능통과만으로과거실패원인해결을선언하지않음.']
    if final:
        lines+=['', '9. 최종 회귀에서 확인된 별도 timeout 경계 결함',
            'full_tests_final.txt 230개 중1실패(외부 wait_for 취소 후 두번째호출),3skip. 이 실패를삭제하거나통과로바꾸지않았다.',
            'deadline_before.txt: wall clock에양의잔여가있도록고정하고wait_for가전체남은예산을소진하도록주입. 수정전2호출로실패, 수정후1호출로통과(deadline_after.txt의24관련회귀). 실제Windows잔여시계값의발생기전은별도미확인.',
            'api_gateway/transport.py: asyncio.wait_for의전체남은예산TimeoutError에는즉시break. HTTP오류의남은예산내재시도, 최대2시도, 3초검색/2초추천, AI허용정책, 응답필드불변.',
            '과거3초장기지연의근본원인으로이결함을확대해석하지않음. 마지막수정은서비스경계동작에영향을주므로quiet_final/normal_final을각1회실행했다. 이전quiet/normal도보존했고빠른결과선별하지않음.',
            '최종두회차의일반검색/추천smoke도각200과기존trace/버전확인. 코디준비요청200. 정상상품/점수/제약은두최종회차각100개일치. 의도한차이는예산만료후불필요한추가시도차단뿐.',
            'full_tests_deadline_fix.txt가최종수정후전체회귀증거. 이전full_tests.txt/full_tests_final.txt는각각당시결과로보존.']
    target='M7_SECOND_FOLLOWUP_FINAL_REPORT.txt' if final else 'M7_SECOND_FOLLOWUP_REPORT.txt'
    with (ROOT/'evaluation/reports'/target).open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps({'mismatches':mismatches,'semantic_comparisons':comparisons,'ai_delta':result['ai_operational_delta']},ensure_ascii=False))
if __name__=='__main__':main()
