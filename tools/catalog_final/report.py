"""One local evidence entrance; no response replay or operating deployment."""
import html
import json
import subprocess
from datetime import datetime,timedelta,timezone
from .paths import ROOT,OUT,DATA,VERSION,LIVE,read,save,sha

TITLE='카탈로그 정제·전수 라벨링 실행 준비'
KST=timezone(timedelta(hours=9))


def main():
    scope=read(OUT/'labeling-scope.json');plan=read(OUT/'labeling-plan.json')
    delta=read(OUT/'count-differences.json');before=read(OUT/'operating-baseline.json')
    after=read(OUT/'operating-after.json');demo=read(OUT/'demo-comparison.json')
    verification=read(OUT/'verification.json');expiry=read(OUT/'cache-expiry-checks.json')
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    now=datetime.now(KST);model=read(OUT/'provider-metadata.json')
    rows=''.join(f'<tr><td>{r}</td><td>{v["row"]["deployment"]}</td><td><code>{v["row"]["image"]}</code></td></tr>' for r,v in before['services'].items())
    photos=''.join(f'<figure><img src="images/{key}.image" alt="{label}"><figcaption>{key} · {label}</figcaption></figure>' for key,label in
        [('7389753','신규 제외: 하프 타이즈'),('7366351','검토 → 제외: 하체 타이츠'),('1100326','유지: 카고 조거'),('3579885','유지: 트랙 팬츠'),('1882525','유지: 바람막이')])
    cases=[];scripts=[]
    for row in demo:
        key=row['case'];case=row['input'];oldA=row['old_demo_A'];newA=row['candidate_automated_A'];newB=row['candidate_automated_B']
        timing=''.join(f'<tr><td>{r["name"]}</td><td>{r["status"]}</td><td>{r["ms"]} ms</td></tr>' for r in row['requests'])
        top=''.join(f'<li>{i["item_id"]} · {html.escape(i["name"])} · {i["price"]:,}원</li>' for i in row['search_top5'])
        cases.append(f'''<article><h3>{case['name']} · 실제 격리 리허설</h3><p>{html.escape(case['query'])}</p>
        <p>검색 순서·첫 코디·첫 교체 대안: 기존 운영 기록과 동일. 사진·문장·A4는 유효한 성공 캐시를 사용했습니다. 신규 호출 0회.</p>
        <details><summary>실제 상위 5개</summary><ol>{top}</ol></details>
        <p>기존 시연 선택 A {oldA['total']:,}원 / 자동 조작 A {newA['total']:,}원 / 재편집 B {newB['total']:,}원.
        다른 대안을 누른 결과이며 정제로 가격이나 정책이 바뀐 것이 아닙니다. 새 착용 선호 판단은 없습니다.</p>
        <div class="shots"><a href="candidate/{key}/04-results-full.png"><img src="candidate/{key}/04-results-first.png" alt="1440 검색 첫 화면"></a>
        <a href="candidate/{key}/12-mobile-390-full.png"><img class="phone" src="candidate/{key}/12-mobile-390-first.png" alt="390 별도 브라우저 저장본 첫 화면"></a></div>
        <p><a href="candidate/{key}/09b-swap-two-full.png">교체 후 전체 화면</a> · <a href="candidate/{key}/13-A-B-full.png">A/B 저장 목록</a> · <a href="candidate/{key}/flow.json">실제 요청·응답</a></p>
        <details><summary>단계별 실제 응답 시간</summary><table><tr><th>단계</th><th>HTTP</th><th>클릭→응답</th></tr>{timing}</table></details></article>''')
        scripts.append(f'''### {case['name']}: {'첫 출근복' if key=='jiwon' else '여름 동아리 공연'}

1. 로그인 → 시작하기 → {'여성·클래식' if key=='jiwon' else '남성·스트릿'} 설정 → 상품 찾기.
2. `references/{case['file']}` 사진과 “{case['query']}”를 입력. “사진은 형태 참고, 문장은 검정·6만원 상한을 더합니다.”
3. 실제 상위 후보를 찜하고 두 상품 비교. 상품별 가격과 판매 링크 확인 후 바지 `{row['first_set'][1]['item_id']}`가 반환된 경우 선택한다. 다른 결과를 강제로 재정렬하지 않는다.
4. 계절 {case['season']}·아우터 {case['outer']}·예산 {case['budget']:,}원 → 이 옷으로 코디. “예산은 실제 구매 구성의 합계입니다.”
5. {'안에 입을 얇은 긴팔 → 이 조건으로 상의 대안 보기' if key=='jiwon' else '상의 바꾸기'} → 반환 대안 선택 → 다음 대안. 고정 바지{'와 아우터' if key=='jiwon' else ''} 유지와 차액을 함께 확인한다.
6. 코디 저장 → 내 코디 상세 → 별도 브라우저 같은 시험 계정 로그인 → 동일 구성 확인. 저장본 다시 편집 → 실제 대안 선택 → 새 이름 저장. A 원본은 유지한다.

운영에서 확정한 A는 {oldA['total']:,}원이다. 이번 자동 리허설 A {newA['total']:,}원·B {newB['total']:,}원은 테스트가 반환 순서대로 다른 대안을 고른 결과다. **후보의 자동 선택을 기존 운영 선택이나 사람 판단으로 대체하지 않는다.**
''')
    htmltext=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{TITLE}</title><style>body{{font:16px/1.65 system-ui,sans-serif;color:#252641;background:#f7f6f3;margin:0}}main{{max-width:1100px;margin:auto;padding:28px 18px}}h1{{font-size:29px}}h2{{margin-top:36px}}article,section{{background:white;border:1px solid #dedde8;border-radius:14px;padding:20px;margin:16px 0}}.notice{{background:#efedff}}.photos,.shots{{display:flex;gap:14px;flex-wrap:wrap}}figure{{margin:0;max-width:190px}}figure img{{width:100%;height:215px;object-fit:contain}}.shots a{{flex:1;min-width:200px}}.shots img{{max-width:100%;max-height:540px;object-fit:contain}}.phone{{width:250px}}table{{width:100%;border-collapse:collapse;font-size:14px}}td,th{{padding:8px;border-bottom:1px solid #ddd;text-align:left;overflow-wrap:anywhere}}code{{font-size:12px;overflow-wrap:anywhere}}a{{color:#383b84}}summary{{cursor:pointer;font-weight:600}}@media(max-width:500px){{main{{padding:16px 10px}}section,article{{padding:15px}}figure{{max-width:45%}}}}</style>
    <main><h1>{TITLE}</h1><p>{now.strftime('%Y-%m-%d %H:%M KST')} · 유료 실행과 운영 전환은 별도 승인 대기</p>
    <section class="notice"><b>무료 정제·검수 완료 / 전수 라벨링 미실행 / 운영 미변경</b><p>10,410 = 적격 9,680 + 제외 372 + 검토 358. 신규 생성·임베딩 0회.</p>
    <p><a href="../../docs/CATALOG_FINAL_CANDIDATE_20261203.md">통합 보고서</a> · <a href="candidate-manifest.json">후보 manifest</a> · <a href="labeling-plan.json">비용·상한</a> · <a href="https://frontend-production-4a46f225.up.railway.app/">현재 운영 고객 화면</a></p></section>
    <h2>1. 전수 정제</h2><p>초기 r1 대비 레깅스·하체 타이즈 70개(등록 레깅스64 + 다른 품목6)를 제외했습니다. 현재 운영에서 추가로 빠질 상품은 7389753 하나입니다. 이미 검토 대기였던 7366351도 명확한 하체 타이츠로 제외로 옮겨 예상 집계와 1개 차이가 납니다.</p>
    <p><a href="additional-leggings.csv">70개 전체 ID·판매명 CSV</a> · <a href="count-differences.json">단계별 차이</a> · <a href="audit-summary.json">전체 분할</a> · <a href="verification.json">서버·색인 검수</a></p><div class="photos">{photos}</div>
    <h2>2. 전수 라벨링 준비</h2><p>신규 <b>9,646개</b>. 기존 발행24(직접근거20·중립4)와 보류10 유지. 15개는 원본 지문, 9개는 기존 축소·JPEG 변환을 재현해 지문을 확인했습니다.</p>
    <p>gemini-3.1-flash-lite / {model['version']} / 상품당 원본 이미지1장. 기존29회 영수증: 평균 입력 {plan['measurement']['input_mean']:.1f}·출력 {plan['measurement']['output_mean']:.1f}토큰. 기본 예상 <b>${plan['estimate']['base_usd']:.2f}</b>, 제안 비용 한도 <b>$25</b>(세전). 생성 최대9,646·재시도0·임베딩0.</p>
    <p>예전 $160은 9,717 × $0.016144 = $156.87을 반올림한 최대 예약액입니다. 실제 청구 예상이 아니며 추가 재시도 예산도 아니었습니다. 새 실행은 실제 사용액 + 불명확/진행 중 예약을 합해 상한 전에 멈춥니다.</p>
    <p>계정 RPM·TPM·남은 RPD는 미확인입니다. 기존 모델 GET은 버전만 확인했습니다. 승인 후 50개/분이면 약193분, 30개/분이면322분이며 이미지 준비·쿼터·실패로 늘어날 수 있습니다. Batch는 가격이 절반이지만24시간 목표이므로 오늘 완료 수단으로 약속하지 않습니다.</p>
    <p><a href="labeling-scope.json">전체 대상·재사용·17개 벡터 없음</a> · <a href="label-image-readback.json">이미지 지문</a> · <a href="labeling-dry-run.json">무호출 실행 준비 확인</a> · <a href="https://aistudio.google.com/docs/models/gemini-3.1-flash-lite#pricing">공식 단가</a></p>
    <h2>3. 실제 두 사용자 리허설</h2><p>실제 프런트 → 검증된 시험 TLS/nginx → HTTP gateway/search/rec → 별도 SQLite WAL. Redis는 메모리 어댑터이고 운영 전환 검수는 아닙니다. 응답 재생·녹화 영상으로 대신하지 않았습니다. 임시 프로세스는 종료했습니다.</p>{''.join(cases)}
    <p><a href="demo-comparison.json">전후 상세 대조</a> · <a href="cache-evidence.json">실제 TTL·원장</a> · <a href="cache-expiry-checks.json">복사본 만료 대체 경로</a> · <a href="runtime-evidence.json">실행 방식</a></p>
    <h2>4. 운영 보존·전환 경계</h2><p>운영 프런트 e097ef5, 백엔드 bdd7a9d, 카탈로그 v20261203-1800 유지. 후보 {VERSION}는 미발행이며 신규 라벨 발행도0개입니다. 스타일 r2·0.02·complete-first-v1·가격 확인일은 유지했습니다.</p>
    <details><summary>현재 성공 배포와 복귀 이미지</summary><table><tr><th>역할</th><th>배포</th><th>이미지</th></tr>{rows}</table></details>
    <p>이후 승인 시 영향은 rec/search/gateway의 카탈로그와 공통 적격성 코드입니다. 프런트 번들은 같으므로 불필요한 재배포를 하지 않습니다. 역할의 데이터·artifact 일치 후 노출하며, 실패 시 바꾼 역할만 이전 이미지·v1800 설정으로 복원합니다. /state 회원DB·WAL·SHM·찜·저장본·원장·볼륨은 삭제하지 않습니다.</p>
    <p><a href="operating-baseline.json">작업 전</a> · <a href="operating-after.json">작업 후 읽기 확인</a></p></main></html>'''
    (OUT/'index.html').write_text(htmltext,encoding='utf8')
    frozen='\n'.join(f"- `{role}`: deployment `{v['row']['deployment']}` / `{v['row']['image']}`" for role,v in before['services'].items())
    text=f'''# {TITLE} — 2026-12-03

무료 후보 검수 완료. 전수 유료 라벨링·새 라벨 발행·운영 업로드/빌드/포인터 전환은 미실행이다. 시작 HEAD `1670b23`, 후보 소스 `{head}`. 기존 미커밋 문서·도구는 보존했다.

## 수량과 실제 변경

- 전체10,410 = 적격9,680 + 제외372 + 검토358. r1 대비70개(레깅스64, 조거2, 바이크팬츠1, 쇼츠1, 부츠컷1, 타이즈1). 전체 목록: `output/catalog-final-20261203/additional-leggings.csv`.
- 운영v1800의 적격9,681 중 `7389753` 하프 타이즈 한 개가 새로 제외된다. `7366351`은 검토→제외이므로 예상371/359 대신372/358이다. 두 단독 판매 사진도 확인했다. 판매명이 다른 옷의 레깅스 코디를 언급하는 경우·TIGHT FIT JOGGER는 제외하지 않는다.
- 원본은 읽기 전용. 제외 원본·이미지 참조·검토 목록을 별도 보관했다. 가격·가격 확인일·기존 유형 점수·잔여 벡터는 전부 동일하다. 적격9,680 중9,663개 벡터가 있고17개는 기존 벡터 없음으로 별도 기록했다. 17개도 사진 라벨링 대상에서 임의 제외하지 않는다.
- v1935 후보의 items/assets/FAISS/vector IDs/neighbors/대표상품/centroid/정책 manifest를 함께 갱신했다. 실제 구조 검사와 제외 벡터 재검색 검사를 수행했다. 전체 객체 저장소 새 전수 GET은 하지 않았고, 기존 검증을 재사용했다.

## 검수와 시연

- 적격성·원장 회귀14개 통과, ASGI/시험SQLite 경계73개 통과. 실제 HTTP/nginx/SQLite 브라우저 시나리오71개 확인. 메모리 Redis를 실제 Redis로 기록하지 않는다. 현재 프런트 타입 검사·Vite 빌드 통과, JS/CSS 지문은 운영과 같다.
- 검색·추천·옛 캐시·고정 ID·옛 교체 pool·찜 진입·저장본 재편집에서 신규 제외 ID를 차단했다. 과거 저장 이름/가격/구성은 보존하고 재선택 사유를 표시했다. 회원 A/B 소유권 검사는 시험 SQLite에서 확인했다.
- 두 입력의 성공 캐시를 현재 TTL 그대로 복사해 사진·문장·A4 각각 사용했다. 3개 만료 분기는 복사본 메모리에서만 검수했다. 사진 유지+규칙 대체 / 전부 만료시 키워드 / 사진만 실패를 구분한다. 첫 만료 검수 도구가 고객의 `preference_mode=style_v2`를 누락한 실패 로그를 보존했고 올바른 계약으로 재검수했다. 앱 오류로 집계하지 않았다.
- 검색 순서·첫 코디·첫 대안이 기존 운영 근거와 동일하다. 자동 조작은 실제 반환 대안을 순서대로 골랐으며 기존 발표 선택과 다른 금액을 정제 효과로 해석하지 않는다. 새로운 사람 평가0명/0건. 스타일 정확도·착용 의향·새 사진 일반화는 미검증이다.

{''.join(scripts)}

## 실행·복구 방법

기존 운영 발표 주소: https://frontend-production-4a46f225.up.railway.app/ . 이미 사용 중인 비공개 접속 설정과 기존 시연 계정을 사용한다. 비밀번호는 이 자료에 포함하지 않는다.

후보 재실행: 저장소 루트에서 `.\\.venv\\Scripts\\python.exe -m tools.catalog_final.prepare_runtime`(현재 캐시 읽기만) 후 `node tools/catalog_final/rehearsal.cjs`. 임시 포트·별도 시험 계정/SQLite를 사용하고 종료 시 소유 프로세스를 정리한다. 실제 사용 주소·CA 검증 방식은 `runtime-evidence.json`에 기록했다. 다른 컴퓨터나 휴대폰 접속 주소가 아니다.

사진 오류 때는 사진을 제거하고 `바지`로 검색, 현재 바지 고정→상의 있는 세트→교체로 이어간다. 문장 실패/사진 유지 표시는 실제 trace를 따른다. 저장 실패는 현재 구성을 유지하고 동일 요청 재시도한다. 세션 만료는 재로그인 후 내 코디에서 복원한다. 409는 현재 선택 기준을 확인하고 새 편집 문맥에서 다시 구성한다. 실패를 성공처럼 설명하지 않는다.

## 전수 라벨링 수량·비용·실행 준비

- 신규9,646 = 적격9,680 - 발행24 - 보류10. 발행 상태20직접근거/4중립을 그대로 보존한다. 새 처리0·실패0·미처리9,646·신규 발행0. 기존41개 관찰 파일은34개 ID에 대한 이력이며 별도 신규 재사용 대상은 없다.
- 24개 중15개는 현재 객체 원본 SHA와 직접 일치. 9개는 과거 도구의 `EXIF→RGB→최대768→JPEG90` 변환을 원본 또는 썸네일에 재현해 정확한 SHA 일치를 확인했다. 단순 유사 사진이나 임의 해시 수정으로 통과시키지 않았다. 크롭·원관찰·이전 사람 판단은 보존했다.
- 모델`gemini-3.1-flash-lite`, 무료 GET 버전`{model['version']}`. 입력사진1장, 실제 원본 크기, mediaResolution 명시 없음, 간결한30특징 구조화 출력, MINIMAL thinking, 최대출력4,096. 이름/가격/브랜드는 판정 입력에서 제외한다. 품질·보온·다른 옷의 특징을 추정하면 보류 대상이며 자동 검사는 시각 정확도를 보장하지 않는다.
- [공식 단가]({plan['pricing']['source']}): 입력100만토큰당$0.25, 출력(thinking포함)$1.50. 이미지 **입력 분석**이며 이미지 생성 요금이 아니다. 별도 Context cache/Batch 할인은 예상에 넣지 않았다.
- 기존29영수증: 평균 입력{plan['measurement']['input_mean']:.2f}, 출력{plan['measurement']['output_mean']:.2f}, 최대 실제출력348. 기본 `9646×(2115.28×0.25+346.72×1.5)/1,000,000` ≈ **$10.12**. 추가 재시도·반복검수0회이므로 추가 예상0. 신규 이미지 분포/관찰 결과/불명확 실패비용은 달라질 수 있다. 세금·환율·인프라 비용 제외.
- 과거$160=`9717×(40000×0.25+4096×1.5)/1,000,000=$156.871248`의 반올림 예약 상한. 실제 출력4096으로 사용했다는 뜻이 아니며 재시도 여유도 포함하지 않았다. 새 동일 최악 예약 합은$155.725024. **제안 실제 지출 상한$25**는 전수 완료 보장이 아니라 중단선이다.
- 기존 라벨 원장29/30, 실사용 기록$0.03041825·예약누계$0.22394를 보존한다. 그보다 이전 별도 원장11회·$0.011222도 따로 남겼다. 남은1회를 새 전수 실행 승인으로 사용하지 않았다.
- 신규 원장은 실제 사용액 + 사용량 불명확/진행중 예약으로$25 상한을 검사하고 완료 영수증의 남는 예약만 해제한다. 호출수·기존 사용량은 초기화하지 않는다. 상품 지문별 유일 checkpoint, 단일 실행 잠금, 최대4worker, 전체 HTTP120RPM(토큰조회+생성), 입력 예약400kTPM로 제한한다. **이 값은 제안 앱 제한이고 확인된 공급자 쿼터가 아니다.** 429·인증/전송 실패는 전역 중단, 출력/이미지 오류는 보류, 연속2건 오류는 중단. 자동재시도0.
- 계정 RPM/TPM/RPD는 미확인이다. [공식 한도 설명](https://aistudio.google.com/docs/rate-limits)에 따르면 프로젝트 단위이고 모델GET만으로 남은 쿼터를 알 수 없다. 이전5초 대기는 실험용 pacing이며 새 후보에서 제거했다. 공급자값을 임의 증액하지 않는다.
- {now.strftime('%H:%M KST')} 기준 승인 직후50상품/분이면 약193분 후 {(now+timedelta(minutes=9646/50)).strftime('%m/%d %H:%M')}, 30/분이면322분 후 {(now+timedelta(minutes=9646/30)).strftime('%m/%d %H:%M')}. 이미지 준비·계정 제한·실패/검증 대기로 늘어날 수 있어 오늘 완료를 보장하지 않는다. 5초대기+기존 평균응답2.49초를 직렬 적용하면 요청 처리만약20시간이다. [Batch](https://aistudio.google.com/docs/batch-api)는50%가격·24시간 목표여서 당일 확정 수단으로 택하지 않았다.
- 승인 전 실행: `python -m tools.catalog_final.label_run`은 무호출 dry-run. 승인 후 특정 plan SHA/queue SHA/상한과 사용자 승인 기록에 연결한 JSON을 `--execute --approval <비공개 승인기록 경로>`로 전달한다. `full-labeling/STOP` 생성으로 안전중단, 같은 명령으로 미처리 항목 재개. 수신됐으나 검증되지 않은 영수증은 `python -m tools.catalog_final.recover`로 무호출 복구한다. 불명확한 이미 시도한 항목은 자동 재호출하지 않는다. 원관찰 보류를 임의 승인하거나 운영 발행하지 않는다.

## 운영 보존·반영·복귀

운영 프런트e097ef5 / 백엔드bdd7a9d / v20261203-1800 / 스타일r2·24라벨·보너스0.02 / complete-first-v1 유지. 배포·이미지·설정·카탈로그·라벨·프런트번들·회원DB 집계가 작업 전후 같았다. 공통 원장은26/103임베딩·28/34생성 그대로이며 본 작업 생성/임베딩/라벨 호출0, 비용$0이다. 모델GET1회는 유료 생성 실검수가 아니다.

{frozen}

최종 전환 승인 전 운영 업로드/원격빌드/카탈로그 전환/새라벨 발행을 하지 않는다. 후보는 rec→search→gateway의 공통 적격성 코드와 일치하는v1935파생자료가 영향 범위다. 이 단계 프런트는 운영과 동일번들이므로 불필요한 재배포 대상이 아니다. 실제 새 컨테이너/Redis/운영 포인터 전환 검수는 승인 후 수행해야 한다.

복귀는 바뀐 gateway→search→rec 이미지와 기존v1800 설정·artifact를 위 성공본으로 복원한다. 프런트를 별도로 바꿨다면 먼저 위frontend이미지로 복원한다. 데이터가 코드와 함께 되돌아가야 하면 이전 카탈로그·발행artifact를 먼저 맞춘다. `/state/customer/accounts.sqlite3`·WAL/SHM·설정·찜·저장본A/B·캐시·AI원장·볼륨은 삭제하지 않는다. 기존운영catalog/data위치와설정해시는 `operating-baseline.json`에고정했다. 비밀값은내보내지않았다.

전수 이미지 스타일 분류와 운영 반영은 미완료다. 이 보고서가 전수 라벨 발행 또는 새 이미지의 추천 정확도 확인을 의미하지 않는다.
'''
    (ROOT/'docs/CATALOG_FINAL_CANDIDATE_20261203.md').write_text(text,encoding='utf8')
    source_files=['Pickwear_설계_SPEC.md','common/catalog_admission.py','common/catalog_eligibility.py','tools/two_persona_demo/runtime.py',
        'tests/test_catalog_lower_tights.py','tests/test_catalog_label_execution.py']
    source_files += [p.relative_to(ROOT).as_posix() for p in (ROOT/'tools/catalog_final').rglob('*') if p.suffix in ('.py','.cjs')]
    artifacts={p.relative_to(OUT).as_posix():sha(p) for p in OUT.rglob('*') if p.is_file() and p.name!='candidate-manifest.json'
        and 'full-labeling' not in p.parts}
    manifest={'source_sha':head,'source_files_sha256':{p:sha(ROOT/p) for p in source_files},
        'catalog':VERSION,'catalog_manifest_file_sha256':sha(DATA/'index'/VERSION/'manifest.json'),
        'eligibility_policy':read(OUT/'audit-summary.json')['policy_version'],
        'style_policy':plan['policy_version'],'style_policy_sha256':plan['policy_sha256'],
        'labels':{'inherited':24,'held':10,'new':0,'candidate_sha256':sha(OUT/'artifacts/style-label-candidate.json'),
            'published_existing_sha256':sha(LIVE/'style-label-release.json'),'new_publication':False},
        'counts':delta['counts'],'labeling_pending':9646,'labeling_approval':False,
        'full_labeling_complete':False,'operating_deployed':False,'remote_build_performed':False,
        'candidate_backend_image':None,'frontend_assets':before['http']['assets'],
        'tests':{'python':14,'actual_http_browser':71,'asgi_sqlite':73,'cache_expiry':3,'typecheck':'passed','frontend_build':'passed'},
        'reuse_old_checks':True,'provider_calls':0,'read_only_model_metadata':1,'operating_baseline':'operating-baseline.json',
        'operating_after':'operating-after.json','rollback_images':{k:v['row'] for k,v in before['services'].items()},
        'evidence_sha256':artifacts,'report_sha256':sha(ROOT/'docs/CATALOG_FINAL_CANDIDATE_20261203.md')}
    save(OUT/'candidate-manifest.json',manifest)
    print({'index':str(OUT/'index.html'),'source':head,'manifest_sha256':sha(OUT/'candidate-manifest.json')})


if __name__=='__main__':main()
