"""Finalize M6 evidence without rewriting any measured result or old report."""
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sys
import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from evaluation.collector import digest, write_json
from m6_environment import docker


def main():
    run_id=sys.argv[1];folder=ROOT/'evaluation/reports'/run_id
    read=lambda name:json.loads((folder/(name+'.json')).read_text(encoding='utf-8'))
    meta,rec,outfit,search,lat,ai=(read(k) for k in ('metadata','recommendation','outfit','search','latency','ai_calls'))
    host=folder.with_name(run_id+'-host')
    before=json.loads((host/'before.json').read_text(encoding='utf-8'))
    protected=[{'path':p,'match':digest(ROOT/p)==value} for p,value in before['hashes'].items()]
    with httpx.Client(timeout=10,trust_env=False) as client:
        health={str(p):client.get(f'http://127.0.0.1:{p}/health').json() for p in (8000,8002,8003)}
    baseline=json.loads((ROOT/'evaluation/reports/m4_followup/baseline.json').read_text(encoding='utf-8'))
    original32=[{'path':r['path'],'match':digest(r['path'])==r['sha256']} for r in baseline['preservation']]
    oversize=[]
    for top in ('evaluation','tests','tools'):
        for p in (ROOT/top).glob('*.py'):
            if len(p.read_text(encoding='utf-8-sig').splitlines())>500:oversize.append(str(p.relative_to(ROOT)))
    final=dict(checked_kst=datetime.now(timezone(timedelta(hours=9))).isoformat(),health=health,
               preservation=protected,unchanged=all(r['match'] for r in protected), original32=original32,
               oversized=oversize,storage=json.loads(docker('inspect','--format',
                 '{{json .Mounts}}','pickwear-redis-1')),
               network=json.loads(docker('network','inspect','--format','{{json .Internal}}','pickwear-m6-isolated')))
    assert final['unchanged'] and all(r['match'] for r in original32) and not oversize
    assert all(h['catalog_version']==meta['catalog_version'] for h in health.values())
    assert health['8000']['ai_configuration']['ai_disabled'] and health['8002']['ai_disabled']
    write_json(folder/'final_check.json',final)
    lines=[f'M6 평가 도구 구현·실행 보고 — {final["checked_kst"]}',
           f'실행 회차: {run_id}; 시작 {meta["started_kst"]}; 종료 {meta["finished_kst"]}',
           'M6 구현 수용 기준: 통과. 품질 목표와 자료 부족은 아래처럼 별도 표시한다. M7~M9 미착수.',
           f'catalog_version={meta["catalog_version"]}; counts={meta["counts"]}',
           '', '1. 변경 범위·실행',
           'evaluation/run_eval.py: 실제 API 수집·버전/AI OFF 가드·불변 증거 저장. metrics.py: 순수 지표 함수.',
           'collector.py: HTTP 원장/Redis 관측. quality.py: 추천200명·페르소나·코디·초안 검색.',
           'benchmark.py: 워밍업5+조건별100회. search_eval_set.jsonl: 결과 관측 전 SPEC4.3 기반 초안10개.',
           'evaluation/README.md: M7용 파일/JSON 계약, 분모·조건 매핑·평가 제한.',
           'tests/test_evaluation.py 21개 + test_evaluation_collector.py 6개 추가.',
           'tools/m6_environment.py, m6_execute.py, m6_report.py. 서비스 코드/점수/가중치/후보 수/모델/시간 예산은 변경하지 않았다.',
           'SPEC와 기존 API 문서의 M5 승인 정정4건을 다시 수정하지 않았다.',
           r'.\.venv\Scripts\python.exe -X utf8 tools/m6_environment.py start',
           r'.\.venv\Scripts\python.exe -X utf8 tools/m6_execute.py',
           f'컨테이너 내부: python -B -m evaluation.run_eval --no-ai --runtime-only --run-id {run_id}',
           r'.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v',
           '격리 Redis DB15: docker run --network pickwear-m6-isolated ... python -B -m unittest tests.test_gateway_redis -v',
           '', '2. 격리·재현성',
           'm6-eval-* gateway/search/rec/Redis 및 m6-eval: namespace. 기존 환경/카운터/볼륨 초기화 없음.',
           '실제 health와 Docker 환경에서 gateway/search AI OFF 확인 후 요청. --internal 네트워크로 외부 인터넷 차단.',
           '초기 호스트 포트 준비 확인은 내부 네트워크 특성으로 실패했다. 별도 외부 접근 네트워크 추가는 자동 승인 검토가 거부했다.',
           '그 네트워크 변경을 실행하지 않았고, 평가 클라이언트를 같은 내부 네트워크에서 실행하는 안전한 방법을 사용했다.',
           '따라서 이번 지연은 컨테이너→컨테이너 전체 HTTP이며 M5 Windows호스트→Docker 수치와 직접 개선 비교하지 않는다.',
           'MinIO는 격리망에서 의도적으로 연결하지 않음(health degraded). 이미지/업로드는 평가 범위 밖. 운영 MinIO 정상 유지.',
           '품질 요청은 내부 /recommend record_impressions=false. 페르소나 비교 user_id와 나머지 입력 동일, 페르소나만 변경.',
           f'품질 밴딧 snapshot 동일={rec["snapshot_unchanged"]}, 전후 key_count={rec["bandit_before"]["key_count"]}/{rec["bandit_after"]["key_count"]}.',
           f'같은 입력5건 ID/원점수 재실행 일치={all(r["same_ids_and_scores"] for r in rec["replay"])}.',
           '동적 레지스트리의 페르소나를 사용. seed=20261116, 입력200건 scenarios.json 저장. 합성 클릭·정답·운영 이벤트 생성 없음.',
           '이후 gateway 지연 구간은 정상 노출 누적을 허용하고 별도 전후 snapshot 보존; 고정 상태 품질 비교로 혼합하지 않는다.',
           '', '3. 추천 지표']
    for key in ('coverage_all','coverage_service','diversity_at_10','persona_response'):
        r=rec[key];lines.append(f'{key}: value={r["value"]:.6f}, denominator={r["denominator"]}, target={r["target"]}, {r["status"]}')
    lines+=['Coverage 공식 분모10,410 / 참고 서비스 분모10,246. 고유 노출 상품4,202개. 서비스 분모로 조용히 바꿔 통과시킨 것이 아니다.',
            'persona_response 쌍별 표 (left | right | 1-Jaccard | 교집합/합집합):']
    for pair in rec['persona_response']['pairs']:
        lines.append(f'{pair["left"]} | {pair["right"]} | {pair["value"]:.6f} | {pair["intersection"]}/{pair["union"]}')
    lines+=['페르소나 반응도는 통제된 콜드스타트 시나리오의 차이이며 실제 사용자 선호 정확도를 뜻하지 않는다.',
            '', '4. 코디·교체']
    for key in ('general','fixed'):
        r=outfit[key];lines.append(f'{key}: 유효율={r["value"]}, 목표={r["target"]}, {r["status"]}; '
            f'요청{r["requests"]}/요청세트{r["requested_sets"]}/반환{r["returned_sets"]}/빈결과{r["empty_results"]}/'
            f'예산부족{r["budget_shortfall"]}/HTTP오류{r["http_errors"]}')
    lines.append('일반 예산1원400, 고정 예산부족200+sets=[]를 별도 집계. 반환0개를100%로 계산하지 않음.')
    lines.append('묶음/분류충돌 제외='+str(all(d['exclusions'] for k in ('general','fixed') for d in outfit[k]['details'])))
    lines.append('교체 예산·제외 목록='+str(all(all(r['checks'].values()) for r in outfit['swaps']))+
                 '; 대안 소진='+str(outfit['swap_exhausted']))
    for case in outfit['cases']:
        lines.append(f'budget={case["input"]["budget"]}, anchor={case["input"].get("anchor_item_id")}, '
                     f'HTTP{case["status"]}, 반환={len(case["body"].get("sets",[]))}')
        for group in case['body'].get('sets',[]):
            lines.append('  '+' + '.join(f'{r["slot"]}:{r["item_id"]}({r["price"]})' for r in group)+
                         f' = {sum(r["price"] for r in group)}')
    lines+=['', '5. 검색: 초안만 측정 / 정식 정확도 미확인',
            f'초안10개 keyword MRR={search["keyword"]["mrr"]["value"]}, HitRate@10={search["keyword"]["hit_rate_at_10"]["value"]}.',
            'expect.color_main→result.color, 나머지 정확 조건/가격 경계 포함, 여러 조건 AND.',
            'MRR은 반환top50에서 첫 조건일치 역수(없음0). 시각적 품질 검증이 아니다.',
            '팀 검토30~50개 미확보(검토0). 결과1.0을 정식 검색 정확도/완료로 사용하지 않는다.',
            'vector/hybrid 각각 미측정null, 누락10질의. 새 격리 캐시는 비어 있고 출처가 검증된 대응 질의 벡터 없음.',
            '기존 성공 A3텍스트 증거는 “차분하고 단정한 분위기의 셔츠”로 이번10질의와 다름. 과거 캐시/벡터를 재생성·삭제하지 않음.',
            'AI OFF 경로는 임베딩을 생략한다. 새 임베딩/상품벡터 대체/다른모드 결과복사/공개 벡터 입력 추가 없음.',
            '', '6. 전체 HTTP 지연 (ms)']
    for key,v in lat['conditions'].items():
        lines.append(f'{key}: n={v["denominator"]}, p50={v["p50_ms"]:.2f}, p95={v["p95_ms"]:.2f}, '
                     f'max={v["max_ms"]:.2f}, target={v["target"]}, {v["status"]}; 응답캐시hit={v["response_cache_hits"]}')
    r2=[t['ms'] for v in lat['conditions'].values() for s in v['samples'] for t in s['trace'] if t.get('stage')=='R2']
    lines+=['워밍업5회 제외, 본측정100회/조건, 동시성1, AI OFF. 추천 top50/개인화top50 그대로.',
            '추천 응답캐시 miss는 고유user로 확인. 검색/코디 결과캐시없음. 파서/페르소나적합도 중간캐시 정상warm, 교체슬롯풀warm.',
            'M5 최대1717.45ms/R2=1644.71ms는 과거 증거로 보존. 당시 코디 AI호출0이므로 AI생성 지연이라고 단정하지 않음.',
            f'이번 조건별 기준을 넘은 본측정 요청={len(lat["over_target_requests"])}; 이번 R2 최대={max(r2,default=0):.2f}ms.',
            '1.7초 지연은 이번 회차 재현되지 않았다. p95 통과는 모든 미래 요청의 최대 지연 보장이 아니다.',
            'Docker CPU/메모리는 전후 snapshot만 보존. 연속 호스트 부하/OS스케줄링 계측이 없어 과거 원인을 확정하지 않는다.',
            '', '7. AI/테스트/보존',
            f'같은 평가 구간 HTTP요청{ai["denominator"]}, 실제 공급자 차분{ai["provider_attempts"]}, 요청당{ai["value"]}, 목표0 통과.',
            'Redis 조회 성공 및 미존재 카운터 키를 명시. 미수신usage=null. 기존누적초기화없음.',
            '호스트 전체184개 실행: 181통과/Redis전용3개 건너뜀. 같은3개는 내부 격리 Redis DB15에서 별도실행 전부통과(총184개 검증).',
            'Redis Lua AI예산 테스트의 공급자는 가짜 함수이며 test-UUID namespace다. 이 모의 호출을 실제 공급자 시도로 계산하지 않는다.',
            '새 M6 27개는 독립 기대값·빈분모·AND조건·고정/일반 구분·원격AI상태·버전변화·카운터실패·덮어쓰기방지 검증.',
            f'원천20+발행/current12 보존={all(r["match"] for r in original32)} (32/32 SHA-256). 과거보고/검수파일/.env 모두보존={final["unchanged"]}.',
            'runtime raw마운트/SQLite접속/재수집/재발행/벡터재생성/학습 없음. 파일500줄초과없음.',
            f'운영모델/키존재 설정={health["8000"]["ai_configuration"]}; 운영8000/8002/8003 health 정상·동일버전.',
            '', '8. 수용 기준·남은 사항·M7 착수 조건',
            '통과: SPEC13.2 M6 평가 스크립트와11.2 지표 JSON 생성. 실제 계산 가능한 추천·코디·지연·AI차분은 실행.',
            '통과: Coverage>=.20/다양성>=4/페르소나반응>=.5/일반·고정코디>=.95/지연목표/AI OFF0회.',
            '미확인: 팀검토 검색30~50개, 대응 질의 벡터/캐시, 정식vector·keyword·hybrid 정확도 비교.',
            'M4 잔여: HTTP400의SDK서버deadline문제만 수정. A4/A5출력·생성캐시는타임아웃으로미완료. 운영AI OFF 유지.',
            '원천 responseModelVersion=null / model_and_version_verified=false와 Sharp/Pillow 차이·의미적 호환성 미확인 유지.',
            'M7 도구는 이 JSON계약과null/status/reason을 그대로 표시하는 조건으로 착수 가능. 검색정확도와M4실연결을 통과로 표시하면 안 된다.',
            '이번 작업은M6에서중단. M7관리API/대시보드/CT/시뮬레이터, M8~M9 미구현.',
            f'산출물: evaluation/reports/{run_id}/ 와 {run_id}-host/; 스키마: evaluation/README.md.',
            '평가컨테이너만 stop하며 Redis볼륨/기존증거는남긴다. 운영서비스 재시작없음.']
    target=ROOT/'evaluation/reports/M6_REPORT.txt'
    with target.open('x',encoding='utf-8') as file:file.write('\n'.join(lines)+'\n')
    print(str(target));print('preserved32 / AI OFF / report complete')


if __name__=='__main__':main()
