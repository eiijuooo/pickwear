"""Summarize this M9 run without modifying previous evidence."""
import json
from collections import Counter
from datetime import datetime,timezone,timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REPORTS=ROOT/'evaluation/reports'
DEST=REPORTS/'m9'


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    before=read(DEST/'restart_before.json');after=read(DEST/'restart_after.json');final=read(DEST/'final.json')
    simulation=read(DEST/'simulator_observed.json');stopped=read(DEST/'simulator_after_stop.json')
    run=ROOT/'data/runtime/simulator'/simulation['run_id']/'requests.jsonl'
    records=[json.loads(x) for x in run.read_text(encoding='utf-8').splitlines()]
    with (DEST/'simulator_requests.jsonl').open('x',encoding='utf-8') as out:out.write(run.read_text(encoding='utf-8'))
    smokes={p.parent.name:read(p) for p in sorted(REPORTS.glob('m9-smoke-*/summary.json'))}
    fallback=[]
    for name in smokes:
        for line in (REPORTS/name/'http.jsonl').read_text(encoding='utf-8').splitlines():
            entry=json.loads(line);body=entry.get('response')
            if entry['stage'].startswith('recommend') and body:
                fallback.append({'run':name,'stage':entry['stage'],'request_id':body['request_id'],
                                 'degraded':body.get('degraded'),'model_type':body.get('model_type'),
                                 'fallback_persona_count':sum(r.get('reason')=='fallback_persona' for r in body.get('recommendations',[])),
                                 'rec_trace':[t for t in body['trace'] if t.get('stage') in ('rec','fallback')]})
    evidence={'at_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(),
        'volumes_preserved':before['volumes']==after['volumes'],
        'features_preserved':{u:after['features'][u]==v for u,v in before['features'].items()},
        'preserved_files_changed':final['changed_preserved_files'],'env_unchanged':final['env_unchanged'],
        'raw_count':final['raw_count'],'published_count':final['published_count'],
        'current':final['current'],'provider_delta':final['provider_delta'],
        'static_matches':final['static_matches'],'operator_admin_access':final['operator_admin_access'],
        'counts':final['health']['gateway']['counts'],'services':{s:v['health'] for s,v in final['containers'].items()},
        'simulation':{'run_id':simulation['run_id'],'requests':simulation['requests'],
            'status':simulation['status'],'after_stop_requests':stopped['requests'],
            'no_more_traffic':simulation['requests']==stopped['requests'] and simulation['observed_at']==stopped['observed_at'],
            'paths':dict(Counter(r['path'] for r in records)),'synthetic':True,
            'event_total_before':after['stats']['event_total'],'event_total_after':final['stats']['event_total']},
        'recommendation_observations':fallback,
        'browser':{'status':'unconfirmed','tool':'Windows computer-use @oai/sky',
            'error':'get_window selected returned Edge 1509884, but helper reported window id 656448 not found; one rebind also failed',
            'url_safety_block':False,'new_visual_passes':[],
            'user_prior_manual':'same Windows Chrome/Edge 8501 access and 9 tabs only; not automated acceptance'}}
    with (DEST/'integration_summary.json').open('x',encoding='utf-8') as f:json.dump(evidence,f,ensure_ascii=False,indent=2)
    smoke_lines='\n'.join(f"- {name}: {r['status']}, {r['attempts']} attempts, delta={r['provider_delta']}, error={r['error']}" for name,r in smokes.items())
    changed='''frontend/src/useApp.ts, state.ts, App.tsx; frontend/tests/hooks.test.tsx; frontend/README.md
docker-compose.yml, .env.example, README.md, dashboard/Dockerfile, ct_pipeline/Dockerfile
common/operator_start.py, common/operator_client.py, ct_pipeline/monitor.py, simulator/main.py
tools/smoke_test.sh, tools/smoke_test.py, tools/m9_state.py, tools/m9_report.py, tools/README_M9.md
tests/test_smoke.py, 새 m9 및 m9-smoke-* 증거·본 보고서'''
    text=f'''M9 로컬 전체 실행·스모크 및 M8 보완 보고
보고서 작성 시각: {evidence['at_kst']}
서비스·카운터·보존 최종 확인 시각: {final['at_kst']} (m9/final.json).
현재: {final['current']}, Windows Docker context desktop-linux, Compose 5.5.1, project pickwear.
고객 http://127.0.0.1:3000 / 관리 http://127.0.0.1:8501: 같은 Windows PC의 HTTP 경로 확인.
이는 이번 최종 코드의 실제 브라우저 조작 통과나 외부 서버 배포 완료를 뜻하지 않는다.

1. 변경 및 통합 확인
{changed}
outfit_pick 기록 실패가 고정 코디를 막는 코드를 수정했다. 실패 안내를 결과 갱신에도 유지하고
독립 코디 생성을 계속한다. 같은 결과/상품/이벤트 재전송은 같은 event_id, 동시 중복 클릭은 차단한다.
가중치·점수식·후보수·시간제한·AI사용 지점은 변경하지 않았다.
실패 주입 hooks 테스트에서 기록 실패→고정 코디→동일 event_id 재시도를 확인했다.
이 항목은 프런트 의존성 실패 주입이며 운영 Redis를 중단한 실장애 검수로 표현하지 않는다.
같은 사용자 정상→예산1원 부족→20만원 복원→재조합→교체는 실제 HTTP 통과.
최신 풀 정책을 유지했다. 이전 검수처럼 사용자를 바꾸거나 교체를 부족 요청 앞으로 옮기지 않았다.
프런트 회귀도 shortfall 이후 restored 보드 ID로 swap하는 것을 확인한다.
초기 fallback_persona는 M8 browser_observations.json에만 관측 요약이 있고 당시 원시 request/trace는 없다.
이번 recommendation 원장에서는 재현되지 않았다. 과거 timeout/시작지연을 확정 원인으로 쓰지 않는다.
현재 코드는 rec 실패 trace + degraded rec + fallback 단계를 보존한다. 정상 rec로 재표시하지 않았다.

2. 실행 구성 및 전체 재시작
상시9개와 profile pipeline 작업을 분리. 일반 up으로 data-pipeline은 실행되지 않았다.
Redis/MinIO 자체health→검색/추천health→gateway→UI/CT/sim 순서. 순환 의존성 없음.
데이터는 앱 RO, raw 마운트 없음. CT/sim은 비HTTP 역할로 heartbeat, UI는 실제 HTTP health.
simulator unless-stopped, 대기 serve 시작; 완료 job 재생 없음. CT_RUN_EVAL=0 감시만 실행.
수동 runtime dashboard/ct .env 의존 제거: 루트.env 토큰만 Compose가 전달하고 operator_start가
tmpfs /tmp/operator.env(0600)를 만든 뒤 자식 환경에서 제거한다. AI키를 운영자 역할에 추가하지 않았다.
루트.env 자체 변경 없음. ADMIN_TOKEN 누락은 시작 실패, 인증 해제 없음. 두 역할의 관리 접근200.
프로젝트명/볼륨/피처/카탈로그는 restart_before.json에 기록했다.
docker compose down (1회, -v 없음) 후 docker compose up -d 실행.
최초 up은 configs.content가 readonly 서비스에 지원되지 않아 dashboard/CT 시작 실패했다.
restart_up.txt 보존. readonly를 해제하지 않고 위 tmpfs 전달로 수정·두 역할 빌드 후 up -d 재실행.
전체 down은 반복하지 않았다. 최종9개 healthy(services_final.txt). 첫 시도 성공으로 표현하지 않는다.
두 named volume 이름/생성시각 동일, 재시작 전 검수 사용자 피처 JSON 동일.
재시작 후 고객 정적파일과 빌드파일 일치, nginx health/API/이미지 연결 및 API404 JSON 확인.
관리 인증 없음/오류/정상 = {final['auth_statuses']}. 관리8501 stcore health200.
최종 simulator는 작업을 자동재개하지 않았다. 별도 명시적 1명/RPS1/25초 검수에서
HTTP {simulation['requests']}건 실행 후 completed, stop 뒤 수와 시각 증가 없음.
합성 이벤트 총수 {after['stats']['event_total']}→{final['stats']['event_total']}; 실제 사용자 성과가 아니다.
UI의 라이브 숫자를 실제 눈으로 확인했다는 뜻도 아니다.

3. 실제 스모크 명령과 결과
& 'C:/Program Files/Git/bin/bash.exe' tools/smoke_test.sh
& 'C:/Program Files/Git/bin/bash.exe' tools/smoke_test.sh --no-ai
BASE_URL 기본3000, SEARCH_BASE_URL 기본8002. WindowsApps WSL별칭 대신 실제 Git Bash 실행.
기본과 --no-ai 모두 현재 실제 gateway/search AI OFF 확인. 실 AI ON/인터넷 차단 검수 아님.
온보딩/확정/추천/클릭 및 중복/피처/추천변화/검색 후보·가격/일반·고정코디/
같은사용자예산복구/교체·더보기제외/상품·상대이미지/JSON404/메타데이터를 검사했다.
실패 시 exit1와 stage, 응답없음 status=null, 전후 카운터 조회실패는 실패로 처리한다.
{smoke_lines}
첫 사전 스모크 실패는 도구 기대 키 compatibility/budget_fit와 실제 *_score의 불일치였다.
서비스 결과를 바꾸지 않고 검사 계약을 수정했고 원장/실패 회차를 보존했다.
최종 재시작 뒤 기본과 --no-ai는 각각 통과. 카운터 누적 초기화 없음.

4. 테스트
프런트 최종29 passed: frontend_tests_complete.txt. Python과 합산하지 않는다.
타입+프로덕션 빌드 통과: frontend_build_complete.txt. 실행 JS/CSS 일치.
Python 전체238 실행/235 passed/3 skipped: python_tests_final.txt.
그3개는 이번 별도 실제 Redis UUID namespace 실행에서3 passed: redis_tests.txt.
즉 전체 테스트 집합238개 모두 검증 범위에 포함하되 전체 회차의 skip3 자체를 지우지 않는다.
Redis의 공급자 경계 테스트는 격리 fake provider이며 실제 공급자 호출이 아니다.
이전 M8 27개/229pass3skip, M7 218개/관련34개 기록을 이번 수치로 대체하지 않았다.
샌드박스 임시 파일 rename/접근 실패 회차와 잘못된 tests.test_ct_simulator 명령은 보존했다.
정상 host 전체 회귀에서 실제 tests.test_ct 포함 통과. 프런트 테스트 fixture 타입오류 후 수정/재빌드 기록도 보존.
의미 없는 전체 성능 재측정은 하지 않았다. 과거 실패나 M7 최종회귀를 덮어쓰지 않았다.

5. 실제 화면 검수의 한계
허용 computer-use가 반환한 Edge 창 재선택 후에도 존재하지 않는 창ID 오류를 냈다.
URL 안전차단 우회나 다른 제어 방법으로 우회하지 않고 중단. 이번 새 시각 통과 항목 없음.
M8 최종 검색→고정→교체, 취향복원/빠른조작, 슬라이더 단독 변화·2초표시,
더보기/부족/빈대안, 파일선택/오류/사진단독503 안내, 좁은폭 조작은 미확인 유지.
모바일 실기기도 없음: 별도 미확인. API/테스트/빌드를 브라우저 통과로 대신하지 않는다.
M7 사용자 기존 수동8501접속/9탭 확인은 그대로 보존한다. 관리 추천조건/점수/trace,
일반·고정·교체, 시뮬레이터 전후 라이브변화의 수동3항목은 여전히 미확인.

6. 보존·AI
원천{final['raw_count']}개·발행/current{final['published_count']}개와 이전 보고/증거 해시 변경0.
.env 해시동일, 키·ADMIN_TOKEN·모델·시간제한 보존. 번들 비밀값 일치0.
catalog_version {final['current']}; counts={json.dumps(evidence['counts'],ensure_ascii=False)}.
운영 gateway/search AI_DISABLED=1. 실제 공급자 구간차분 {final['provider_delta']}.
원천DB 접근/수정·재수집·벡터 재생성·학습·재발행·볼륨삭제 없음.
보존 근거 before/restart_before/restart_after/final/integration_summary.json.

7. 수용 판정 및 인계
M7: 전체 수용 미확인(수동3항목). 기존 완료 기능을 다시 미완료 구현으로 되돌리지 않는다.
M8: 코드·계약보완/회귀·HTTP 통과, 최종 화면 필수 조작 미확인 → 전체 수용 미확인.
M9 SPEC13.2 로컬9서비스·파이프라인분리·.sh 및 --no-ai/호출차분0: 통과.
재시작·데이터·인증·실행번들: 수정 후 통과. 최초up 실패 기록은 남김.
M9 로컬 스모크 통과가 M7/M8 시각 미확인이나 M4 실AI 성공을 뜻하지 않는다.
열린항목: M4 A4/A5 실제 출력/생성캐시, 정식 팀검토 검색평가셋/질의벡터 품질평가,
실물 모바일과 위 화면검수, 물리적 네트워크 차단 및 새PC/외부배포.
M10 인계: 기존 발행묶음/MinIO 내보내기·가져오기, prod포트/사이트인증/HTTPS,
서버 내부 smoke search-health 접근 위치를 준비해야 한다. 이번에는 구현·배포하지 않았다.
M9에서 정지한다.
'''
    with (REPORTS/'M9_REPORT.txt').open('x',encoding='utf-8') as f:f.write(text)
    followup='''M8 보완 보고 — M9 회차와 구분
새 근거: evaluation/reports/m9/integration_summary.json, frontend_tests_complete.txt,
frontend_build_complete.txt, m9-smoke-* 원장. 이전 M8_REPORT/complete_verification/preservation_final 보존.
수정: outfit_pick 기록 실패 안내를 유지하면서 고정 코디 계속 생성, 재시도 event_id 유지.
동시중복방지/실패 저장 성공으로 표시하지 않음. 프런트29회귀 통과. 점수식 변경 없음.
같은사용자 정상코디→부족→예산복원→재조합→교체 실제HTTP 통과. 최신풀 계약 재설계 없음.
실행번들/소스 빌드 일치, 실제AI0. 상세 테스트·보존·명령은 M9_REPORT.txt.
과거 fallback_persona 당시 원시trace는 없어 원인 미확인; 이번 추천 원장은 fallback 재현 없음.
실제 브라우저 도구: get_window가 반환 목록의 Edge1509884 대신 존재하지 않는656448 오류.
한 번 재선택 후 동일. URL안전차단 아님, 우회하지 않음. 이번 새 화면 통과 없음.
남은 화면: 최종 검색→고정→교체, 복원/빠른저장, 슬라이더단독 결과/2초표시,
더보기·부족·빈대안, 사진선택·잘못된파일·AIoff503, 좁은폭 조작. 실물모바일 별도미확인.
M7 수동3항목은 관리화면 별도열린항목. 사용자 이전접속/9탭확인을 자동확인으로 바꾸지 않음.
M4 A4/A5 출력·생성캐시 미완료/운영AIoff 유지. M8 전체수용을 완료로 올리지 않는다.
'''
    with (REPORTS/'M8_FOLLOWUP_REPORT.txt').open('x',encoding='utf-8') as f:f.write(followup)
    print(json.dumps({'reports':['M8_FOLLOWUP_REPORT.txt','M9_REPORT.txt'],'integration':str(DEST/'integration_summary.json')},ensure_ascii=False))


if __name__=='__main__':main()
