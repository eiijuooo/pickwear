"""Summarize all follow-up rounds, including failures. Never replace past reports."""
import hashlib,json
from collections import defaultdict
from pathlib import Path
from datetime import datetime,timezone,timedelta
import numpy as np
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'evaluation/reports/m7_followup'
TARGET={'/api/recommend':200,'/api/search':200,'/api/personalized-search':200,'/api/budget-set':500,'/api/outfit/swap':100}
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def main():
    before=read(DEST/'before.json');after=read(DEST/'after.json')
    mismatch=[p for p,h in before['hashes'].items() if after['hashes'].get(p)!=h]
    rounds={};records={}
    for name in ('quiet_before','normal_before','quiet_after','normal_after'):
        grouped=defaultdict(list)
        with (DEST/name/'http.jsonl').open(encoding='utf-8') as f:
            for line in f:
                r=json.loads(line)
                if r['phase']=='latency':grouped[r['path']].append(r)
        records[name]=grouped;out={}
        for path,target in TARGET.items():
            rows=grouped[path];times=[r['ms'] for r in rows]
            out[path]={'n':len(rows),'target_ms':target,'p50_ms':float(np.percentile(times,50)) if times else None,
                'p95_ms':float(np.percentile(times,95)) if times else None,'max_ms':max(times) if times else None,
                'http_failures':sum(r['status']!=200 for r in rows),'response_cache_hits':sum(r['body'].get('cache_hit') is True for r in rows),
                'degraded_responses':sum(bool(r['body'].get('degraded')) for r in rows)}
            out[path]['status']='unconfirmed' if len(rows)!=100 else ('pass' if out[path]['p95_ms']<=target and not out[path]['http_failures'] else 'fail')
        rounds[name]=out
    comparisons={}
    fields=('recommendations','results','similarity_results','personalized_results','sets','alternatives','applied_weights','set_scores')
    for pair in (('quiet_before','quiet_after'),('normal_before','normal_after'),('quiet_before','normal_after')):
        checks=[]
        for path in TARGET:
            a,b=records[pair[0]][path],records[pair[1]][path]
            differing=[]
            for i,(x,y) in enumerate(zip(a,b)):
                xx={k:x['body'][k] for k in fields if k in x['body']};yy={k:y['body'][k] for k in fields if k in y['body']}
                if xx!=yy:differing.append({'sample':i,'before_request_id':x['body']['request_id'],'after_request_id':y['body']['request_id'],
                    'before_degraded':x['body'].get('degraded'),'after_degraded':y['body'].get('degraded')})
            checks.append({'path':path,'compared':min(len(a),len(b)),'different':len(differing),'differences':differing})
        comparisons[' -> '.join(pair)]=checks
    sims=[]
    for name in ('20261116-133456-f5ca4cc2','20261116-133619-7751b02d'):
        rows=[json.loads(l) for l in (ROOT/'data/runtime/simulator'/name/'requests.jsonl').read_text(encoding='utf-8').splitlines()]
        sims.append({'run_id':name,'requests':len(rows),'paths':dict(__import__('collections').Counter(r['path'] for r in rows)),
                     'status_codes':sorted({r['status'] for r in rows})})
    result={'at_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),'rounds':rounds,'semantic_comparisons':comparisons,
        'preservation_mismatches':mismatch,'env_unchanged':before['env_hash']==after['env_hash'],'current':after['current'],
        'operational_ai_delta':{k:after['stats']['ai_calls'][k]-v for k,v in before['stats']['ai_calls'].items()},
        'isolated_ai':read(DEST/'isolated_ai_counters.json'),'simulations':sims,
        'simulator_stop':read(DEST/'simulator_stop.json'),'simulator_after_wait':read(DEST/'simulator_after_wait.json')}
    source=read(DEST/'dashboard_image_source.json')
    result['dashboard_image_source_matches']=source['source_sha256']==hashlib.sha256((ROOT/'dashboard/streamlit_app.py').read_bytes()).hexdigest()
    result['unchanged_service_ids']={n:before['containers'][n]['id']==after['containers'][n]['id'] for n in ('search-engine','rec-models','redis','minio','simulator')}
    with (DEST/'summary.json').open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    lines=[f"M7 보완 보고 — {result['at_kst']}",
      '결론: 실제 Streamlit 시작 오류 수정·서버 세션 검증 완료. 실제 브라우저 검수 미확인, 성능 변동 잔존으로 M7 전체 수용 보류. M8 시작하지 않음.',
      '', '1. 접속 오류와 실행 환경',
      'Windows C:\\Users\\오하은\\Documents\\ChatGPT\\pickwear / Docker context desktop-linux.',
      '수정 전 dashboard 로그: /app/dashboard/streamlit_app.py:4, from common.operator_client import OperatorClient -> ModuleNotFoundError: No module named common.',
      '원인 확정: streamlit 스크립트 디렉터리는 /app/dashboard이며 형제 common 패키지 경로가 실제 이미지에 없었다. 이전 AppTest만 PYTHONPATH=/app을 별도 전달해 이 결함을 가렸다.',
      'dashboard/Dockerfile ENV PYTHONPATH=/app 추가. form-* 수정은 이미 소스에 있었으며 보존. 최종 실행 소스 SHA와 호스트 일치='+str(result['dashboard_image_source_matches']),
      '호스트 127.0.0.1 및 localhost의 루트/health 200, redirect 없음. [::1] 연결 거부: Compose는 의도적으로 127.0.0.1만 공개. 리스너/proxy 증거 별첨.',
      '컨테이너 server.address=0.0.0.0:8501, 공개127.0.0.1:8501. gateway URL=http://api-gateway:8000; 내부health/adminstats200. 컨테이너 localhost를 Windows localhost로 취급하지 않음.',
      'ADMIN_TOKEN root/두 투영 파일 일치. /run/settings/.env를 OperatorClient 시작 시 읽고 cache_resource에 보관. 인증을 해제하지 않았고 키/토큰은 출력·변경하지 않음.',
      '수정한 dashboard/api-gateway/ct-pipeline만 이미지 반영. 시작 시각·이미지ID·restartcount·mount·CPU/memory제한은 before.json/after.json. 초기 quiet 진입 전 CT를 한번 중지/시작했으며 당시 평가 워커 없음. 최종 orphan 없음.',
      '', '2. 브라우저/서버 검수 구분',
      'Computer Use가 Chrome의 현재 URL을 안전하게 확인하지 못해 이번 turn UI 제어 중단. 안전 차단 우회 없음. 실제 화면/콘솔/실패 네트워크/탭 조작/브라우저 라이브 숫자는 미확인.',
      'Codex 웹 미리보기의 실제 URL 안전 실패 자체는 이번 도구에서 재검증하지 못함. 웹앱의 ModuleNotFoundError와 도구 제한을 구분.',
      '실제 WebSocket handshake 및 스크립트 실행 완료, 예외0,9탭 확인(websocket_final.txt). HTTP200/AppTest를 브라우저 통과로 쓰지 않음.',
      'AppTest 실제 API: 추천20·점수분해/trace, 일반3세트, 고정7394080 모든세트, 교체6, 규칙온보딩, 평가/A-B/CT/파이프라인,401/404/503오류 표시 통과.',
      '초기 AppTest는 동적 탭 상태를 전송하지 못해 rec 상태 없음으로 실패. 기존 실패 파일 보존. 설치된1.55의 등록된 string_value 위젯 규약을 테스트 harness에 전달한 후 통과. 제품 우회코드 추가 없음.',
      '확인 주소: 같은 Windows 호스트의 http://127.0.0.1:8501 (관리 대시보드; M8 고객 화면 아님). 호스트 HTTP/WS 확인 범위이며 브라우저 정상 확인을 주장하지 않음.',
      '', '3. 확인된 병목과 최소 수정',
      'admin_reports.report가 매 요청마다 완료된 모든 M6 회차의5개 JSON을 재파싱. 수정전 report trace 최대4406.26ms, 전체HTTP7202.69ms 관측.',
      '경로·mtime_ns·size 기반 bounded16-set 캐시 도입. 새 회차 선택, 전체 집합의손상/누락 검증, null/fail·응답필드 유지. 점수식/가중치/후보수/성능목표 변경 없음.',
      'Streamlit 기본 탭은 숨겨진 탭도 매번 실행. 공식1.55 on_change=rerun/.open 사용해 활성 탭만 조회. 초기 조회12개에서4개(personas/stats/events/bandit)로 감소. 모든 탭 유지.',
      '공식근거 https://docs.streamlit.io/1.55.0/develop/api-reference/layout/st.tabs',
      '리포트 순서 recommendation/outfit/search/latency/ab: 수정전7202.69/1792.60/1686.54/2144.62/270.34ms, 수정후355.65/297.34/288.04/537.86/138.38ms. 단발 프로파일이며100회 p95로 주장하지 않음.',
      '', '4. 지연 — 모든 회차 보존',
      '과거 M7 실패 회차 그대로 유지: 추천193.29, 검색342.22, 개인화421.55, 코디411.32, 교체130.64ms(p95). 과거 M6 빠른 회차로 대체하지 않음.',
      '새 경로: CT 컨테이너 evaluator -> 같은 컨테이너 loopback gateway/search/rec 3프로세스. M6 최초 독립컨테이너와 자원/전송경로가 다름. 운영8000 전체 지연 측정으로 일반화하지 않음.',
      '워밍업5/본측정100, 동시성1, top_n/top_k50, 검색어 검정 와이드 슬랙스, 코디200000(검색어없음), 교체150000/동일3ID. 추천 unique user 응답캐시 miss; 중간 intent/persona-fit warm, swap pool warm. namespace 회차별분리/빈초기밴딧, 같은 시퀀스로 노출 누적.',
      'quiet: 무거운 eval/AB/AppTest/simulator 동시 실행 없음, CT 기본60초 감시는 유지. quiet_before 초반에는 관리자5리포트 단발 진단이 겹쳤으므로 엄격한 무부하 기준이 아님. 이 한계를 보존.',
      'normal: CT 감시 + 기존 대시보드12조회 패턴을 한 사이클 후5초 간격으로 API 재생. 수정전후 동일 부하로 캐시 효과 비교; 최종 lazy UI보다 보수적인 부하. 실제 브라우저 자동갱신 부하로 표현하지 않음.',
      'normal_before: 검색까지100/개인화100 후 코디 중15초 ReadTimeout 및 종료wait10초 초과. 실제 최종 자식프로세스 종료 확인. 부분 표본·timeout 보존, 미측정 교체0을 정상0ms로 채우지 않음.',
      '각 회차 p50/p95/max(ms), n, 판정:']
    for name,conditions in rounds.items():
        lines.append(name)
        for path,r in conditions.items():
            fmt=lambda x:'null' if x is None else f'{x:.2f}'
            lines.append(f"  {path}: {fmt(r['p50_ms'])}/{fmt(r['p95_ms'])}/{fmt(r['max_ms'])}, n={r['n']}, target={r['target_ms']}, {r['status']}, HTTP실패={r['http_failures']}, response_cache_hits={r['response_cache_hits']}")
    lines+=['normal_after 다섯 p95 통과이나 quiet_after 개인화/교체 실패가 남음. 최대 지연을 p95로 숨기지 않음. 통과까지 재측정 반복하지 않음.',
      '단계근거: quiet_after 개인화 max3008.41ms에서 rec HTTP2004ms 후 fallback779ms. 코디 max3261.16ms에서 O3약3002ms. normal_before 추천/검색/개인화/코디 모두 지연하여 개인화만의 문제 아님.',
      '서버 응답 직렬화/내부 HTTP/원격 request_id와 단계trace는 원시http.jsonl·trace_analysis.json. 외부 HTTP와 단계합 사이 대기 증가도 관측. 샘플별 CPU attribution/스케줄링 원인은 미확인; AI나 계산식 탓으로 단정하지 않음.',
      '컨테이너별 CPU/메모리 제한0, VM 메모리7.55GiB. normal_before 종료근처 MemAvailable약3.29GB, loadavg5.91. OOM/CPU hard-limit 증거없음. Windows CPU누적은 현재사용률이 아니므로 병목원인으로 사용하지 않음.',
      '지연 잔존은 별도 동일환경 CPU/대기 프로파일링 필요. 후보수·점수정책을 바꾸어 목표를 맞추지 않음.',
      '', '5. 회귀·AI·보존·합성 이벤트',
      '전체218개:호스트215pass+격리Redis3개별도pass. 관련34개와 중복이므로 합산하지 않음. 회귀에는 시작 경로, 캐시 재사용/새회차/손상/누락, 인증/null/CT잠금·경계·중지계약 포함.',
      '동일 입력 응답 상품·점수필드 비교는 summary.json semantic_comparisons. timeout/fallback/밴딧 진행 차이가 있는 회차는 동등성 통과로 처리하지 않음. 서비스 계산 코드 수정 없음.',
      '운영 AI 공급자 차분='+str(result['operational_ai_delta'])+'; 격리4namespace 실제Redis조회 모두0(누적 초기화없음). 실패회차는 완료metadata 없음: 최종 해당 namespace카운터0과 AI OFF guards를 별도증거로 보존.',
      '운영 AI_DISABLED=1·기존 모델/키/시간예산 유지. M4 A4/A5 출력·생성캐시 실연결은 여전히 미완료.',
      '짧은 sim 전용 사용자: '+json.dumps(sims,ensure_ascii=False),
      '마지막 시뮬레이터 stop 직후/대기후='+json.dumps([result['simulator_stop'],result['simulator_after_wait']],ensure_ascii=False),
      '관리 누적 이벤트19→31(새 sim 합성자료); 브라우저 시각적 숫자 증가 확인은 미확인. 자연종료30회차와 별도 실행중중지 회차 구분. 실제 사용자 성과로 해석하지 않음.',
      f"보존: 기존 {len(before['hashes'])}개 증거/원천/발행 파일 대조 불일치={mismatch}. 원천20+발행/current12 포함. .env SHA동일={result['env_unchanged']}. current={result['current']}. 재수집/DB연결/벡터재생성/학습/재발행없음.",
      '기존 search/rec/redis/minio/simulator 컨테이너ID 보존='+str(result['unchanged_service_ids'])+'; 볼륨 삭제/초기화 없음.',
      '', '6. 변경 파일·실행 명령',
      'dashboard/Dockerfile, dashboard/streamlit_app.py, dashboard/README.md, api_gateway/admin_reports.py, tests/test_m7_followup.py.',
      'tools/m7_followup_state.py, m7_followup_perf.py, m7_followup_dashboard.py, m7_streamlit_socket.py, m7_followup_report.py. SPEC 변경 없음.',
      'docker compose build dashboard api-gateway ct-pipeline; docker compose up -d --no-deps dashboard api-gateway ct-pipeline',
      'Get-Content tools/m7_streamlit_socket.py -Raw | docker exec -i pickwear-dashboard-1 python -',
      'Get-Content tools/m7_followup_dashboard.py -Raw | docker exec -i pickwear-dashboard-1 python -',
      'Get-Content tools/m7_followup_perf.py -Raw | docker exec -i pickwear-ct-pipeline-1 python - <새 evidence label> # 기존label 재사용 거부',
      '.\\.venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests -v',
      'docker exec pickwear-simulator-1 python -m simulator.main start --users 1 --rps 1 --duration 60',
      'docker exec pickwear-simulator-1 python -m simulator.main stop / status',
      '', '7. 수용 판정',
      '통과: 확정 접속 원인 수정·실행이미지 반영·호스트 HTTP/WS, 내부gateway/auth, AppTest주요조작, 관리API리포트와 null표시, 단위·통합회귀, 시뮬레이터 지표·종료, AI0/데이터보존.',
      '실패: quiet_after 개인화·교체 p95; normal_before timeout/부분측정. normal_after통과만으로 전체성능 안정화 판정하지 않음.',
      '미확인: 실제브라우저9탭/추천·일반고정코디·교체·온보딩/콘솔·네트워크·라이브변화, Codexpreview안전실패재현, 지연장기꼬리의시스템별원인. M4생성검수·정식검색평가 한계 유지.',
      'M7 전체 수용 보류. M8 착수 전 실제 브라우저 수동 또는 허용 도구 검수와 남은 성능 원인 확인 필요. 이번 M8 구현 안 함.']
    target=ROOT/'evaluation/reports/M7_FOLLOWUP_REPORT.txt'
    with target.open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps({'report':str(target),'mismatches':mismatch,'ai_delta':result['operational_ai_delta'],'comparisons':{k:[(r['path'],r['compared'],r['different']) for r in v] for k,v in comparisons.items()}},ensure_ascii=False))
if __name__=='__main__':main()
