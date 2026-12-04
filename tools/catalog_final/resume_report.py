"""Readable local result entry; no server, publication, or operating deployment."""
from datetime import datetime, timezone
import html
import json
import subprocess
from .paths import ROOT, OUT, read, save, sha
from .resume_prepare import FOLDER, RESUME
from .resume_control import active_manifest_path

DOC = ROOT/'docs/CATALOG_LABELING_RESUME_20261203.md'


def main():
    import sys
    if '--manifest-only' not in sys.argv:
        summary = read(RESUME/'final-summary.json'); pilot = read(RESUME/'pilot-summary.json')
        partition = summary['partition']; status = '전체 대상 시도 완료' if summary['all_targets_attempted'] else '전수 분류 미완료'
        if summary['STOP_present']: status += ' · 실행 중단'
        labels = {'style_evidence':'직접 스타일 근거 후보','neutral_basic':'중립 후보','outside_supported':'현재 지원 스타일 외',
            'content_hold':'내용 보류','call_parse_contract_failure':'호출·파싱·계약 실패','image_hold':'이미지·지문 보류',
            'unattempted':'미시도','incomplete_or_inflight':'미완료·진행 중 상태'}
        rows = ''.join('<tr><td>'+labels[k]+'</td><td>'+f'{n:,}'+'</td></tr>' for k,n in partition.items())
        cost = summary['known_token_price_cost_usd']; reserved = summary['unconfirmed_or_inflight_reserve_usd']
        reason = summary.get('stop_reason') or '해당 실행 범위 종료. 미확인 품질은 남아 있습니다.'
        impact_path = RESUME/'connection-impact.json'
        impact = read(impact_path) if impact_path.exists() else None
        impact_text = '미발행 라벨의 실제 ASGI 연결 비교는 아직 완료되지 않았다. 저장된 검색 후보의 계산 대조와 운영 Redis·HTTPS 검수는 별개다.'
        if impact and impact.get('cases'):
            impact_text = 'AI_DISABLED=1, 실제 gateway/search/rec ASGI 코드와 메모리 Redis 어댑터로 두 시나리오를 비교했다. '
            impact_text += ' / '.join(f"{r['case']}: 검색 순서 {'유지' if r['same_search_order'] else '변경'}, 첫 코디 {'유지' if r['same_first_set'] else '변경'}, 교체 순서 {'유지' if r['same_swap_order'] else '변경'}" for r in impact['cases'])
            impact_text += '. 고정·예산·합계·차액을 검사했지만 실제 Redis·네트워크·운영 발행 검수는 아니다.'
        effect_lines = []
        brief_path = RESUME/'connection-impact-summary.json'
        if brief_path.exists():
            for case in read(brief_path)['cases']:
                before = case['before_first_set']; after = case['after_first_set']
                effect_lines.append(f"{case['input']['name']}: 검색 후보 12개 중 선택 스타일 직접 근거 "
                    f"{case['coverage_before']['direct_match_count']}→{case['coverage_after']['direct_match_count']}개. "
                    f"첫 코디 {', '.join(r['item_id'] for r in before)} → {', '.join(r['item_id'] for r in after)}, "
                    f"{sum(r['price'] for r in before):,}→{sum(r['price'] for r in after):,}원 "
                    f"(차액 {case['first_set_price_difference']:+,}원), 세트 점수 차이 {case['first_set_score_difference']:+.6f}.")
        effect_text = '\n\n'.join(effect_lines)
        active_name = active_manifest_path(RESUME).name
        gallery = ''.join(f'<a href="pilot-contact-{n}.jpg">다음 50개 대표·경계 사진 {n}</a> ' for n in range(1,4))
        body = f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>전수 라벨링 재개 결과</title><style>body{{font:16px/1.7 system-ui,sans-serif;background:#f6f5f2;color:#24243e;margin:0}}main{{max-width:1000px;margin:auto;padding:24px 16px}}section{{background:white;border:1px solid #dbd8e4;border-radius:12px;padding:20px;margin:16px 0}}h1{{font-size:28px}}h2{{font-size:22px}}a{{color:#383b84}}table{{width:100%;border-collapse:collapse}}td,th{{padding:8px;border-bottom:1px solid #ddd;text-align:left}}code{{overflow-wrap:anywhere}}.notice{{background:#fff2dc}}@media(max-width:600px){{main{{padding:16px 12px}}section{{padding:15px}}}}</style>
<main><h1>전수 라벨링 재개 결과</h1><section class="notice"><strong>{status}</strong>
<p>승인 대상 9,646개 중 실제 생성 시도 {summary['generation_attempts']:,}회입니다. 운영 발행은 0개이며, 자동 분류 후보를 사람 검증 완료나 스타일 정확도로 표현하지 않습니다.</p>
<p><a href="../../../../docs/CATALOG_LABELING_RESUME_20261203.md">보고서</a> · <a href="result-manifest.json">결과 manifest</a> · <a href="final-summary.json">최종 집계</a></p></section>
<h2>처리 결과</h2><table><tr><th>구분</th><th>상품 수</th></tr>{rows}</table>
<p>기존 발행 24개·보류 10개는 재호출하지 않았습니다. 처음 시도한 50개와 원관찰·내용 보류 3개도 보존했습니다.</p>
<h2>비용과 시간</h2><section><p>응답 토큰 단가 환산 <b>${cost:.6f}</b> · 미확정/진행 중 예약 ${reserved:.6f} · 남은 상한 ${summary['remaining_cap_usd']:.6f} (세전). 실제 청구서 확인은 아닙니다.</p>
<p>실제 요청 구간 합계 {summary['execution_elapsed_seconds']/60:.2f}분 · {summary['effective_attempts_per_minute']:.2f}시도/분. 검수·수정 대기를 포함한 시간과 구분했습니다. 임베딩·자동 재시도 0회입니다.</p>
<p>다음 50개는 41.14초·$0.06622975·429/호출 실패 0회였습니다. 4→6→8개 병렬로 확인한 뒤 지속 실행했습니다. 프로젝트 실계정 쿼터 자체를 확인한 것은 아닙니다.</p></section>
<h2>무엇을 보완했는가</h2><p>판매 대상의 세부 품목·색은 위치 식별 힌트로만 사용했습니다. 실제 보이는 대상 설명과 윤곽·표면·여밈 관찰 가능 여부를 분리했습니다. 접사와 부분 사진, 스웨트팬츠의 상의 구조 특징 경계는 보류하며 원응답을 고쳐 통과시키지 않습니다.</p>
<p>1,510회 시점에 검사기가 국소 드레이프와 ‘없음’ 응답까지 전체 형태 추정으로 묶어 중단했습니다. 두 상품은 계속 보류하며, 1,459개 원응답의 후보/보류 판정은 바꾸지 않았습니다. 중단 후 생성 전 취소 5건을 공급자 실패로 집계한 문제도 분리했습니다. <a href="stop-analysis-r3.json">중단 원인과 무호출 재검사</a></p>
<section class="notice"><h2>4,004회에서 다시 중단한 이유</h2><p>5735660·5745830 바지의 일반 지퍼 덮개를 특별한 숨김 여밈으로 사용한 공통 근거 오류를 사진에서 확인했습니다. 같은 근거를 쓴 19개를 격리했고, 그중 새로 자동 후보에서 보류로 옮긴 것은 18개입니다. 나머지 17개까지 모두 오분류로 확정하지 않았습니다.</p>
<p>원관찰·원검사·원장은 수정하지 않았습니다. r4 보완 검사로 19개를 무호출 재검사해 보류했으며, 이 보완판으로 유료 호출을 재개하지 않았습니다. 22:28:15 KST에 진행 중 요청까지 종료됐고 현재 완료 예상 시각은 없습니다.</p>
<p><a href="semantic-stop-trigger.json">중단 증거</a> · <a href="semantic-quality-holds.json">19개 격리 기록</a> · <a href="semantic-guard-revalidation.json">무호출 재검사</a></p></section>
<section><h2>중단 근거 사진</h2><div style="display:flex;flex-wrap:wrap;gap:16px"><figure style="margin:0;flex:1;min-width:120px"><a href="boundary-5735660.png"><img src="boundary-5735660.png" style="width:100%;max-height:360px;object-fit:contain" alt="5735660 바지 원본 이미지"></a><figcaption>5735660 · 일반 바지 여밈</figcaption></figure><figure style="margin:0;flex:1;min-width:120px"><a href="boundary-5745830.png"><img src="boundary-5745830.png" style="width:100%;max-height:360px;object-fit:contain" alt="5745830 바지 원본 이미지"></a><figcaption>5745830 · 일반 바지 여밈</figcaption></figure></div><p>상품 전체가 부적격이라는 뜻이 아닙니다. 이 사진에서 반환된 특정 스타일 근거를 보류했습니다.</p></section>
<p>{gallery}</p><p><a href="pilot-review.json">대표 18개 에이전트 사진 대조 기록</a> · <a href="held-and-failed.json">보류·실패 사유</a> · <a href="item-checkpoints.jsonl">상품별 체크포인트</a> · <a href="reconciliation.json">원장·중복·지문 대조</a></p>
<h2>종료 상태와 운영 경계</h2><p><code>{html.escape(reason)}</code></p>
<p>계속 사용할 수 있는 자동 후보와 별도 확인이 필요한 보류를 구분합니다. 실패 상품 재호출, 신규 운영 라벨 발행, Railway 배포 및 카탈로그 전환은 이번 실행 승인에 포함하지 않습니다.</p>
<p><a href="unpublished-observations.json">미발행 관찰 후보</a> · <a href="{active_name}">실제 실행·검사 버전</a> · <a href="screening-log.json">추가 대표 사진 대조</a> · <a href="../index.html">처음 50개 중단 기록</a> · <a href="../../index.html">무료 정제·시연 검수</a></p>
<p>검색·코디·교체 적용 전에는 새 계약 artifact 적재, 후보·순위·고정·조건·합계, 기존 저장본, 실제 Redis·HTTPS와 지원·태현 시연을 확인해야 합니다. 현재 운영에는 반영하지 않았습니다.</p></main></html>'''
        body = body.replace('</main>', '<h2>지원·태현 연결 범위</h2><p>'+html.escape(impact_text)+'</p>'+
            ''.join('<p>'+html.escape(line)+'</p>' for line in effect_lines)+
            ('<p><a href="connection-impact.json">무호출 연결 비교 원자료</a> · <a href="connection-impact-summary.json">상품·점수·금액 요약</a></p>' if impact_path.exists() else '')+
            '<p>직접 근거 노출과 함께 가격 상승·조합 점수 하락이 있었다는 관찰입니다. 사람이 더 입고 싶어 하는지는 확인하지 않았습니다.</p></main>')
        (RESUME/'index.html').write_text(body,encoding='utf8')
        table = '\n'.join('| '+labels[k]+' | '+f'{n:,}'+' |' for k,n in partition.items())
        text = f'''# 전수 라벨링 재개 결과 — 2026-12-03

{status}. 실제 생성 {summary['generation_attempts']:,}/9,646회이며 운영 발행·배포는 0건이다.

## 결과와 비용

| 구분 | 수 |
|---|---:|
{table}

HTTP 200 {summary['HTTP_200']}개, JSON 성공 {summary['JSON_success']}개, 구조 검사 통과 {summary['schema_pass']}개를 내용 판정·발행과 구분한다. 기존 24개 발행·10개 보류는 재호출하지 않았다. 사람 검수자는 0명이다.

응답 토큰 단가 환산 ${cost:.6f}, 미확정/진행 중 예약 ${reserved:.6f}, 남은 세전 상한 ${summary['remaining_cap_usd']:.6f}. 입력/이미지 $0.25·출력(thinking 포함) $1.50/100만 토큰은 [공식 단가](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite)를 확인했다. 최종 청구액·세금·환율은 확인하지 않았다. 임베딩·재시도 0회, 같은 상품의 생성 중복 0회다.

첫 실행 {summary['started_at_kst']}, 마지막 실행 종료 {summary['latest_finish_kst']}. 실제 실행 구간 합계 {summary['execution_elapsed_seconds']:.2f}초, 실효 {summary['effective_attempts_per_minute']:.2f}시도/분. 검수·수정 대기 포함 {summary['elapsed_including_review_seconds']/60:.2f}분과 구분한다. 현재 종료/중단 사유: `{reason}`.

## 다음 50개와 관찰 계약

다음 50개도 원래 전체 한도에 포함했다. 21:01:49~21:02:30 KST, 41.14초, 추가 $0.06622975, 429/호출 실패 0. 4→6→8 병렬로 처리했다. 첫 창의 72.9개/분은 지속 처리량과 같다고 보장하지 않는다. 최초 50개를 재호출하지 않고 동일 원장의 합계와 진행 중 예약을 보호했다.

visible-target-features-v6는 등록 세부 품목·색을 대상 식별에만 사용한다. 가격·브랜드·상품명·등록 핏·소재로 스타일을 채우지 않는다. 대상 설명·전체 윤곽·표면·여밈 가시성과 특징을 분리했다. 정책 style-v2-20261130-r2·점수식은 변경하지 않았다.

첫 자동 검사는 후보 46·보류 4였다. 대표·경계 18개를 사진 대조한 뒤 부분 사진의 윤곽 가산을 보수적으로 막는 target-visibility-guard-v6-r2를 추가했다. 새 호출 없이 원응답을 그대로 재검사해 후보 43·보류 7로 정리했다. 기존 자동 검사 파일과 원관찰을 보존하고 별도 검증 기록을 추가했다.

- 1753536/1759490: 접사와 윤곽 관찰 불가를 올바르게 응답했고 보류를 유지했다.
- 1738717/1802833 등: 부분 사진에서 전체 상품 라벨을 확정하지 못하므로 부분 사진 전체를 자동 편입하지 않는다.
- 1804765: 판매 대상이 스웨트팬츠라고 정확히 식별됐다. sweat_structure의 상의/하의 의미 경계이며 상의 사진을 가져왔다고 단정하지 않는다. 특징 범위가 명확하지 않아 보류를 유지했다.
- 1670498과 셔츠 대표: 판매 대상 외 바지·이너 특징을 가져오는지 대조했다. 18개 표본 대조를 전체 정확도나 사람 만족도로 확대하지 않는다.

개별 불명확·접사·부분 사진은 보류하고 계속한다. 50개 이동 구간 안에서 대상 혼입/가시성 모순 또는 계약·파싱·공급자 오류가 2건 반복되면 확산을 멈춘다. 429는 해당 상품 재호출 없이 다음 미시도 요청을 감속하며 반복/일일 한도는 중단한다. [공급자 쿼터는 프로젝트 공유](https://aistudio.google.com/docs/rate-limits)이고 실계정 잔량은 메타데이터 API로 확인할 수 없었다. 상한 변경이나 계정 우회는 하지 않았다.

## 1,510회 시점의 중단과 검사기 보완

21:35 KST 자동 중단 기록은 보존했다. 4424923은 부분 사진에서 실제 보이는 국소 드레이프를 반환했다. 4459067은 보이지 않는 작업복형 재단을 `absent`로 적었다. 전자는 정책의 드레이프 정의와 전체 윤곽 검사를 과도하게 묶은 검사기 문제였고, 후자는 관찰 불가와 없음의 구분 오류지만 긍정적인 전체 형태 생성은 아니었다. 둘 다 부분 사진 보류로 남겼다.

target-visibility-guard-v6-r3는 실제 긍정 윤곽 추정과 근거 없는 부재 응답을 구분한다. 보류를 없애거나 원응답을 수정하지 않는다. 카라티의 단일 상품 경계도 셔츠+이너 혼입으로 단정하지 않고 보류한다. 기존 v6 원응답 1,459개를 무호출 재검사했고 후보/보류 편입 변화는 0개다. 원검증과 변경 사유는 별도로 보존했다. 실제 공급자 503은 1건이며 중단 후 생성 전 취소 5건이 추가 공급자 실패로 잡힌 집계 결함을 수정했다.

같은 원장·예산으로 미시도 8,136개를 재개했다. 토큰 계산만 끝난 5개는 원래 프롬프트와 계산값을 그대로 재사용하며 생성은 처음 한 번만 보낸다. 나머지는 국소 주름과 전체 비례를 구분한 새 프롬프트 지문을 기록했다. 비용 예약은 보수적인 입력+전체 출력 상한을 계속 유지한다. 요청 속도는 실제 countTokens 입력+1,024 안전 여유로 계산하며 120 HTTP RPM·400,000 TPM·최대 8개 병렬의 실행 상한은 그대로다. 실입력이 속도 예약을 초과해도 중단한다.

## 4,004회 시점의 실제 공통 관찰 오류와 최종 중단

22:28:15 KST에 요청을 모두 마치고 중단했다. 5735660·5745830 바지 사진의 일반 지퍼 덮개가 특별한 `concealed_closure`로 반환돼 미니멀 직접 근거가 된 오류를 확인했다. 5429645는 특수 허리 구조가 있을 수 있어 경계 사례로 남겼고, 5834780 재킷은 실제 덮개가 보이므로 같은 관찰 오류로 단정하지 않는다. 재킷의 미니멀 등급은 별도의 정책 의미 경계다.

같은 바지 여밈 근거를 쓴 19개를 격리했다. 18개는 자동 후보에서 새로 보류됐고 1개는 이미 보류였다. 사진에서 확인한 오류는 2개이며 19개 전체를 확인된 오분류로 집계하지 않는다. 원응답과 원검증·원장 상태는 보존하고 별도 보류 overlay를 적용했다. 이 격리 결과까지 반영한 내용 보류 합계는 {partition['content_hold']}개다.

`target-visibility-guard-v6-r4-proposed`는 바지의 숨김 여밈 응답을 추가 시각 근거 확인 전까지 보류한다. 없는 특징을 삭제해 정상 라벨로 만들지 않는다. 19개 원응답의 무호출 재검사와 관련 30개 검사는 통과했다. r4는 유료 실행에 사용하지 않았으며, 실제 마지막 실행 코드는 48fc62c다. 첫 50개의 실행 commit 필드가 없는 기록은 원래 execution manifest의 소스 파일 해시로 추적하고 새 SHA를 지어 넣지 않는다.

재개 후 대표·경계 에이전트 사진 대조는 64개다(다음 50개 중18, 추가40, 검사기 중단2, 최종 중단4). 사람 검수는 0명이다. 표본은 위험 사례를 골랐으므로 전체 오류율·정확도 계산에 사용하지 않는다. 일반 속도 창의 53.41시도/분은 기록하되 공통 오류가 남아 현재 완료 예상 시각은 철회한다.

미시도 5,642개 중 3개는 countTokens만 완료했고 생성은 보내지 않았다. 나머지 5,639개와 함께 원래 승인 한도에 남는다. 새 allowance를 더하거나 실패 상품을 재호출하지 않는다. 공급자 503 한 건(2859018)은 토큰 사용량 미확정이므로 $0.008014를 계속 예약하며 비용 0으로 만들지 않는다. 응답 원장 비용은 ${cost:.8f}, 미확정 예약 포함 ${cost+reserved:.8f}다. 실패·재시도·수정 호출을 몰래 더하지 않았다.

## 검색·코디·교체와 데모 영향

{impact_text}

{effect_text}

지원은 5269389가 검색 7→5위, 태현은 5529623이 6→4위가 됐다. 두 상품의 스타일 가산은 각각 0→0.013333이며 기본 관련도는 동일하게 유지했다. 검색 최초 후보 수는 각각12개로 고정했으므로 전체 카탈로그 후보 확보 개선을 뜻하지 않는다. 코디는 라벨 추가가 실제 후보·순위를 바꾼 반사실 비교이며 첫 코디의 두 기존 결과는 저장된 이전 입력 결과와 일치했다. 증가한 가격과 떨어진 세트 점수를 숨기지 않는다.

지원의 첫 교체 대안은 6080167로 같고 새 아우터 가격 때문에 교체 합계가 158,280→162,200원으로 변했다(교체 차액은 -16,420원 유지). 태현은 현재 상의가 달라져 첫 교체 대안도 1015441→3272946으로 변했고 각각의 현재 코디 대비 교체 차액은 +4,000/+6,400원, 교체 합계는80,220/86,620원이다. 이는 다른 현재 코디를 유지한 비교이므로 같은 상의에서의 단독 교체 점수 변화로 해석하지 않는다.

첫 샌드박스 실행은 Windows asyncio의 내부 socketpair 생성에서 대기해 애플리케이션 요청 전에 멈췄다. 45초 제한 스택 기록을 보존한 후 샌드박스 밖의 동일 무호출 ASGI 실행은 완료했다. 이 환경 제약을 실제 Redis·운영 앱 장애로 기록하지 않는다. 앱 서버 리스너·로컬 실행 서비스·운영 저장소는 사용하거나 변경하지 않았다.

새 직접 근거·중립·지원 스타일 외 후보는 {partition['style_evidence']+partition['neutral_basic']+partition['outside_supported']:,}개이며 모두 미발행이다. 보류557개와 호출 실패1개는 스타일 점수에 넣지 않았다. 일부 계산 결과를 전체 카탈로그의 분류 정확도 또는 지원·태현의 구매·착용 의향으로 확대하지 않는다.

## 보존·운영 적용 전 남은 일

원래 큐·첫 50개 원응답/검증 파일·과거 원장 해시를 재대조했다. 동일 SQLite 원장의 사용량을 누적했고 승인량을 새로 더하지 않았다. 원관찰·usage를 먼저 저장하고 구조·내용을 검증한다. 보류 상품을 정상 스타일로 임의 변환하지 않는다.

미발행 관찰 후보와 상품별 사유는 같은 디렉터리 JSON에 보관했다. 현재 파일은 승인된 운영 artifact가 아니다. 실제 정책·카탈로그·라벨·회원·찜·저장 코디·가격·인증·볼륨을 변경하지 않았다. 운영 복귀 작업도 필요 없다.

완료되지 않은 호출과 보류·실패가 있으면 전수 분류 성공으로 표시하지 않는다. 실패한 상품 재호출에는 별도 범위가 필요하다. 전체 적용 전에는 v6 관찰과 기존 발행 계약의 호환 검증, 후보 범위/순위/계절/엄격 조건/고정/교체/금액, 저장본과 구형 탭, 실제 Redis·HTTPS, 지원·태현 시연 영향을 묶어 확인해야 한다. 현재 운영 라벨 확대·카탈로그 전환을 승인 요청하거나 수행하지 않았다.

## 결과 위치

`output/catalog-final-20261203/full-labeling/resume-v6-20261203/index.html` 및 `final-summary.json`, `held-and-failed.json`, `item-checkpoints.jsonl`, `unpublished-observations.json`, `reconciliation.json`, `result-manifest.json`.
'''
        DOC.write_text(text,encoding='utf8')
    files = {p.relative_to(RESUME).as_posix():sha(p) for p in RESUME.rglob('*') if p.is_file() and p.name != 'result-manifest.json'}
    value = {'at': datetime.now(timezone.utc).isoformat(), 'source_sha':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'report_sha256':sha(DOC), 'hashes':files, 'shared_ledger_sha256_at_completion':sha(FOLDER/'execution.sqlite3'),
        'summary':read(RESUME/'final-summary.json'), 'publication':False, 'deployment':False}
    save(RESUME/'result-manifest.json',value)
    print(json.dumps({'report':str(DOC),'manifest_sha256':sha(RESUME/'result-manifest.json')},ensure_ascii=False))


if __name__ == '__main__': main()
