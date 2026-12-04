"""Final first-50 evidence and stop report. No new requests or publication."""
from datetime import datetime,timezone
import html
import json
import subprocess
from .paths import ROOT,OUT,read,save,sha
from .progress import snapshot

DOC=ROOT/'docs/CATALOG_LABELING_PILOT_20261203.md'
FOLDER=OUT/'full-labeling'


def manifest():
    review=read(FOLDER/'pilot-review.json');metrics=read(FOLDER/'pilot-metrics.json')
    source=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    files={p.relative_to(FOLDER).as_posix():sha(p) for p in FOLDER.rglob('*') if p.is_file() and p.name not in ('result-manifest.json','runner.lock')}
    value={'reporting_source_sha':source,'execution_source':read(FOLDER/'execution-manifest.json'),
        'approved_target_count':9646,'attempted':50,'no_generation_attempt_yet':9596,
        'HTTP_success':50,'JSON_success':50,'automatic_contract_valid':50,
        'limited_agent_screening_candidates':47,'agent_content_hold':3,'human_reviewers':0,
        'new_published':0,'existing_published':24,'existing_held':10,'deployment_performed':False,
        'whole_classification_success':False,'continue_gate':False,'stop_reason':'repeated_visual_target_and_visibility_errors',
        'cost_and_time':metrics,'source_observations_modified':False,'hashes':files,'report_sha256':sha(DOC),
        'pending_work':['sales-target/visibility contract correction','remaining 9596 observations','held-item retries require separate approval',
            'complete artifact admission and search/outfit/swap comparison','final operating approval'],
        'operating_rollback':'No operating change was made; preserve current e097ef5 frontend, bdd7a9d backend, v20261203-1800 and 24 labels.'}
    save(FOLDER/'result-manifest.json',value)
    print(json.dumps({'manifest':str(FOLDER/'result-manifest.json'),'sha256':sha(FOLDER/'result-manifest.json'),
        'new_published':0,'pending':9596},ensure_ascii=False))


def main():
    import sys
    if '--refresh-manifest' in sys.argv:manifest();return
    progress,_=snapshot();review=read(FOLDER/'pilot-review.json');metrics=read(FOLDER/'pilot-metrics.json')
    impact=read(FOLDER/'connection-impact.json');operating=read(FOLDER/'operating-readback.json')
    holds=read(FOLDER/'quality-holds.json');plan=read(OUT/'labeling-plan.json')
    rows=[]
    for key,row in holds.items():
        issue=row['issue'];rows.append(f'<article><img src="inputs/{key}.image" alt="판매 상품 {key}"><div><h3>{key}</h3><p>{html.escape(issue["reason"])}</p><p>모델의 present: {", ".join(issue["features"])}</p><p>원응답 보존 · 내용 보류 · 사람 판단 아님</p><p><a href="receipts/{row["job_sha256"]}.json">원응답·사용량</a> · <a href="validation/{row["job_sha256"]}.json">자동 검사 원기록</a></p></div></article>')
    effect_rows=''.join(f'<tr><td>{c["case"]}</td><td>{c["same_search_order"]}</td><td>{c["same_first_set"]}</td><td>{c["same_swap_order"]}</td></tr>' for c in impact['cases'])
    page=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>전수 라벨링 첫 50개 결과</title><style>body{{font:16px/1.7 system-ui,sans-serif;color:#24243e;background:#f6f5f2;margin:0}}main{{max-width:1050px;margin:auto;padding:24px 16px}}h1{{font-size:29px}}h2{{margin-top:34px}}section,article{{padding:20px;border:1px solid #d8d7e3;border-radius:14px;background:white;margin:18px 0}}.status{{background:#fff2df}}article{{display:flex;gap:22px}}article img{{width:260px;max-height:360px;object-fit:contain}}article div{{flex:1}}a{{color:#383b84}}table{{width:100%;border-collapse:collapse}}th,td{{padding:9px;text-align:left;border-bottom:1px solid #ddd;overflow-wrap:anywhere}}code{{overflow-wrap:anywhere}}@media(max-width:600px){{article{{display:block}}article img{{width:100%;max-height:320px}}main{{padding:18px 12px}}section,article{{padding:16px}}}}</style>
<main><h1>전수 라벨링: 첫 50개 결과</h1><section class="status"><b>반복된 관찰 오류로 확산 중단 · 전체 분류 미완료</b><p>9,646개 중 50개 시도 / 9,596개 미시도. API·JSON·자동 계약 검사는 50개 통과했지만, 사진 대조에서 3개를 내용 보류했습니다. 나머지 47개도 잠정 후보이며 사람 검증이나 운영 발행 결과가 아닙니다.</p>
<p><a href="../../../docs/CATALOG_LABELING_PILOT_20261203.md">보고서</a> · <a href="result-manifest.json">결과 manifest</a> · <a href="pilot-review.json">50개 대조 기록</a> · <a href="execution-manifest.json">고정 실행 조건</a></p></section>
<h2>1. 실제 요청·비용</h2><p>2026-12-03 20:23:17–20:25:21 KST, 2분 4.25초. 생성50·토큰조회50·재시도0·임베딩0·429/호출 실패0. 입력105,606·출력17,365토큰, 응답에 별도 thinking 토큰은 보고되지 않았습니다.</p>
<p>usage × 승인 단가 = <b>$0.052449</b>, 미확정 예약 $0, 남은 상한 $24.947551(세전). 세금·환율·최종 청구서는 포함하지 않습니다. 24.14개/분의 단순 환산은 12/4 03:02경이며, 현재 품질 중단으로 완료 예상 시각은 확정할 수 없습니다.</p><p><a href="pilot-metrics.json">실측</a> · <a href="progress-summary.json">진행 집계</a> · <a href="approval.json">사용자 실행 승인 범위</a></p>
<h2>2. 중단 원인이 된 실제 사진</h2>{''.join(rows)}
<p>50개는 확정 큐의 앞부분이며 균형 표본이나 전체 정확도 평가가 아닙니다. 접사·겹쳐 입은 옷의 정보 혼입은 ID/해시/JSON 검사만으로 검출되지 않았습니다. 다른 상품도 모든 특징이 정확하다고 보증하지 않습니다.</p>
<p>{' · '.join(f'<a href="pilot-contact-{n}.jpg">사진 모음 {n}</a>' for n in range(1,6))}</p>
<h2>3. 시연 연결 영향: 제한된 무호출 비교</h2><p>보류3개를 제외한 잠정47개만 메모리에서 더했습니다. 실제 계산기·ASGI gateway/search/rec, 메모리 Redis입니다. 발행 artifact 적재·실제 운영 Redis·새 HTTP 브라우저 검수를 대신하지 않습니다.</p>
<table><tr><th>시나리오</th><th>검색 순서 같음</th><th>첫 코디 같음</th><th>교체 순서 같음</th></tr>{effect_rows}</table>
<p>두 검색의 반환12개에는 신규 라벨이 없었습니다. 태현의 대안1015441은 스트릿 기여0→0.02가 생겼지만 첫 대안 순위를 유지했습니다. 라벨 수 증가나 이 점수 변화는 착용 품질 향상 근거가 아닙니다.</p><p><a href="connection-impact.json">실제 입력·응답·계산 결과</a> · <a href="connection-harness-first.json">검수 도구 첫 실패 보존</a></p>
<h2>4. 운영과 재개 경계</h2><p>운영 배포·이미지·설정·카탈로그·24개 라벨·공통 검색 원장은 유지했습니다. 본 작업의 생성50회는 별도 승인 원장에 기록했습니다. 계정·저장 코디는 쓰지 않았고, 읽기 시 찜/이벤트 집계의 외부 변화는 되돌리지 않았습니다.</p>
<p>전체 신규 라벨 발행0. STOP과 첫50개 검토 게이트를 유지합니다. 동일 입력 재호출은 하지 않았습니다. 대상 식별과 관찰 가능 영역 계약을 보완한 뒤 미시도 큐의 바인딩과 비용 잔량을 이어야 합니다. 이미 시도한3개 재검수는 이번 재시도0 승인에 포함되지 않습니다.</p>
<p><a href="operating-readback.json">운영 읽기 확인</a> · <a href="../index.html">이전 무료 정제·실제 라이브 리허설 자료</a> · <a href="https://frontend-production-4a46f225.up.railway.app/">유지 중인 고객 화면</a></p></main></html>'''
    (FOLDER/'index.html').write_text(page,encoding='utf8')
    text=f'''# 승인된 전수 라벨링 첫 50개 실행·품질 중단 — 2026-12-03

## 결론

승인된9,646개 중50개를 실제 호출했다. 반복된 판매 대상 혼입과 관찰 가능 범위 오류 때문에 사용자 지시에 따라 다음9,596개를 보내지 않았다. 전수 분류는 미완료이며 새 라벨 운영 발행·Railway 업로드/빌드/배포·카탈로그 전환은0건이다.

## 실행 범위·실측

- 승인 묶음6a43cda, 실행 제어 소스5420223. 확정 큐 SHA256 `{plan['queue_sha256']}`, plan SHA256 `{review['plan_sha256']}`. 원래 큐·프롬프트·관찰 계약visible-features-v5·스타일r2·보너스0.02는 변경하지 않았다.
- 모델gemini-3.1-flash-lite / 시작 메타데이터3.1-flash-lite-05-2026. 50응답의 modelVersion은gemini-3.1-flash-lite다. 상품당 기존 원본 이미지1장, 무신사 상세 재크롤링0, 이미지 지문50/50 일치, 누락/손상0.
- 실제 실행20:23:17~20:25:21 KST, **124.25초 / 24.14상품·생성시도/분**. 최대4동시, 5초 고정대기 없음. 전체 HTTP120RPM·입력400kTPM 이내 앱 제어이며 공급자 계정 잔여 쿼터를 확인했다는 뜻이 아니다. 공유 쿼터 변경·한도 증액 없음.
- HTTP200 50, JSON50, 자동 계약50. 생성50회(실패 포함 상한9,646 중), countTokens50, 재시도0, 임베딩0, 429/전송실패/시간초과/파싱실패0. HTTPX REST의 transport retries=0. 429는 원응답 보존 후 실패상품을 재전송하지 않고 미시도 요청만 대기·감속한다. 반복/일일 제한은 정지한다. 이 제한 분기는 무호출 검사에서 확인했고 실제429는 없었다.
- 입력105,606·후보출력17,365토큰. 별도 thinking 토큰은 응답에 보고되지 않았으므로 내부thinking0을 실측했다고 표현하지 않는다. usage×입력$0.25/100만·출력(thinking포함)$1.50/100만 = **$0.052449**. 실제 청구서 확인이 아닌 응답 토큰 단가 환산이다. 미확정/진행중 예약$0, 남은 상한$24.947551. 세금·환율 제외. [공식 단가]({plan['pricing']['source']}).
- 동일 사용량 분포의 전체 환산은$10.11846. 동일 처리량을 계속 유지했을 때12/4 03:02:47에 해당한다. 실제로는 품질 중단했으므로 완료 ETA 없음. 현재 처리량으로 당일 완료를 약속하지 않는다. 평균 공급자 생성 응답2.68초 외에 이미지 확보·토큰조회·네트워크/검증이 전체 경과에 포함되며 개별 이미지 전송 지연을 별도로 실측하지 않았다.

## 원응답과 내용 판정의 분리

| 단계 | 수량 |
|---|---:|
| 신규 승인 대상 | 9,646 |
| 실제 생성 시도 / HTTP·JSON·자동계약 통과 | 50 / 50 |
| 자동 스타일 직접근거 / 중립 | 38 / 12 |
| 에이전트 사진 대조 후 잠정 후보 | 47 (직접근거36·중립11) |
| 내용 보류 | 3 (대상 혼입2·관찰 범위1) |
| 호출·파싱·계약 실패 | 0 |
| 미시도 | 9,596 |
| 새 운영 발행 / 새 사람 검수 | 0 / 0 |

기존 발행24(직접근거20·중립4)와 보류10은 재호출하지 않았다. 과거 라벨 원장29/30 및 이전11회 원장의 파일 해시는 그대로다. 이번50회는 기존 원장을 초기화하거나 잔여1회를 재사용하지 않고 명시 승인된 별도 원장에 누적했다.

- **1180665**: 대상 검은 플리스 아우터에 함께 입은 청바지의 `denim_structure/washed_surface`를 부여. 명확한 대상 혼입.
- **1491139**: 대상 흰색 셔츠에 검은 이너의 `tshirt_structure/knit_structure`를 혼합. 흰 셔츠와 검은 이너가 모두같은top 구간에 있어 큰 위치 크롭만으로 분리하기 어렵다.
- **1622534**: 허리/포켓 접사에서 전체 `regular_outline`을 단정. 전체실루엣을 관찰할 수 없으므로 중립 결과도 보류.

원응답과 자동 계산 결과는 수정하지 않았다. `quality-holds.json`에 별도 사유를 보존하고 `provisional-labels.json`에서3개를 제외했다. 47개는 제한된 에이전트 시각 점검에서 큰 오류를 발견하지 않은 후보일 뿐 전 특징 정확도·사람검수·발행승인이 아니다. 50개는 정렬된 큐 앞부분이고 독립 균형 표본이 아니다. 1391412의 워싱/앞주름,1538592의 작은체크/지배적장식 경계는 불확실성을 남겼다.

## 원인과 재개 전 최소 보완

현재 프롬프트는 판매 대상을category_l1(top/pants/outer)로만 지정한다. 객체 ID·이미지 SHA는 맞아도 같은사진의 다른옷 특징이 섞였는지 자동 JSON 검사가 알 수 없다. 관찰 범위를 확인하는 별도 출력도 없어 접사에서 실루엣을 추정해도 기존 대조쌍 규칙은 통과했다.

1. 이미 확보된 단독컷·상품 영역/세부품목의 식별값을 입력과 연결한다. 원본과 영역의 해시를 보존한다. 가격·브랜드·상품명으로 스타일을 채우지 않는다.
2. 겹쳐 입은 상품(1491139)에는 단순 상반신 크롭을 해결로 간주하지 않는다. 대상단독이미지 또는 명확한 영역 분리가 필요하다. 확보할 수 없으면 그상품은 내용보류다.
3. 전체윤곽·표면·여밈 등의 관찰 가능 영역과 실제특징을 분리하고 모순이면 보류한다. 기존 원응답을 임의 교정해 통과시키지 않는다.
4. 수정 계약·입력 바인딩의 지문을 고정한 뒤 미시도9,596개를 이어갈 수 있도록 준비해야 한다. 첫50개는 원장을 유지하며 재호출하지 않는다. 보류3개의 재검수는 이번 재시도0 승인을 넘으므로 별도 대상/최대호출을 확인하기 전 실행하지 않는다. 추가 유료 호출은 요청하지 않고 원인·결과를 먼저 제출한다.

현재 `full-labeling/STOP`과 `pilot-review.json`의 continue=false가 실행을 차단한다. 성공·실패·보류를 포함한 이미 시도된50개는 동일원장에서 중복호출되지 않는다. 단순히STOP을 지우는 것으로 정상 재개 승인이나 품질 통과가 되지 않는다.

## 검색·코디·교체 영향과 운영

잠정47개만 메모리에서 보탠 제한된무호출 비교를 수행했다. 검색은 같은 실제캐시 반환후보를 기존StyleStore.reorder로 계산했고 코디·교체는 실제gateway/search/rec ASGI를 실행했다. Redis는 메모리 어댑터다. 새 발행artifact의적재나 실제운영Redis/HTTPS 배포 검수로 대신하지 않는다.

- 지원·태현 모두 검색12개의 순서·첫 코디·첫 교체순서가 같았다. 새47개가 두검색후보에는 없었다. 태현의 상의1387524는 스타일분류상태가 생겼어도 선택한스트릿의 직접근거는0이다. 대안1015441은 스트릿기여0→0.02가 생겼지만 기존첫대안순서를 유지했다.
- 고정바지·지원아우터·예산·교체합계/차액·명시긴팔/얇음은 계산으로 확인했다. 원래두시연첫세트도 재현했다. 기존저장본/회원/찜자료는 수정하지 않았다. 신규착용판단이나 구매의향은 없다.
- 첫연결검수도구는rec가StyleStore를 요청시점에 지연초기화하는데 주입을 일찍끝내 metadata불일치를 만들었다. 첫실패`connection-harness-first.json`을 보존하고 도구 범위를 맞춘 뒤 같은입력으로 통과했다. 운영 장애나 고객 소스 결함으로 집계하지 않았다.
- 실제운영 읽기: frontend e097ef5·backend bdd7a9d, 카탈로그v20261203-1800·24라벨·complete-first-v1·스타일r2·0.02, 배포/이미지/설정/볼륨/가격보호해시 유지. 공통검색원장은임베딩26/103·생성28/34 그대로다. 본작업생성50회와 구분한다.
- DB읽기집계는회원5·코디7·세션22 그대로였고 찜2→3·이벤트23→24 변화가 있었다. 본작업은DB쓰기나개별사용자행조회를하지않았으며 외부사용중변화를 되돌리지 않았다. 모든 사용자 상태가 비트단위로 같다고 주장하지 않는다.

전체 라벨 확대 적용 전에는 보류가 발행되지 않는artifact적재, 전체범위의 후보/순위/계절/고정/교체/금액, 캐시·구형문맥, 실제Redis/HTTPS와두사용자라이브시연을 최종 묶음으로 검수해야 한다. 이번에는 새발행·업로드·배포·가격·카탈로그전환을 하지 않았다. 운영 복귀는 불필요하며 기존 성공이미지를 유지한다. 전수 분류/품질이 완료되지 않아 운영 적용 묶음은 승인 요청하지 않는다.

## 자료

`output/catalog-final-20261203/full-labeling/index.html`에서 원본사진·50개모음·원응답/usage·내용보류·원장/checkpoint·실측·연결실험·운영읽기·manifest를 확인한다. 원응답에는요청사진base64·API키·실제회원자료가없다. 상시서버·병행운영환경은 만들지 않았다.
'''
    DOC.write_text(text,encoding='utf8');manifest()


if __name__=='__main__':main()
