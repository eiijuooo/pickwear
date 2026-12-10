import {DevInfo} from '../DevInfo';
import {InactiveStyles} from './InactiveStyles';
import type {StyleContext,StyleOption} from '../styleTypes';
import type {SearchResponse} from '../types';

export function StyleResult({style,result,options,order,open}:{style:StyleContext;result?:SearchResponse;options?:StyleOption[];order:string;open:()=>void}){
  const applied=result?.applied_style||style,coverage=result?.style_coverage;
  const names=applied.style_ids.map(k=>options?.find(o=>o.key===k)?.name||k).join(' · ')||'지정 안 함';
  const message=!result?'결과를 받으면 실제 적용 범위를 표시해요.':order==='similarity'?'현재 순위에는 스타일 미적용':!applied.style_ids.length?'스타일 우대 없음':!coverage?'후보의 직접 근거 수는 확인하지 못했어요.':coverage.direct_match_count===0?'이번 후보에는 선택 스타일의 직접 근거가 없어 스타일 가산이 없어요.':'선택한 스타일의 직접 근거가 있는 상품을 우대했어요. 순위 변화는 보장하지 않아요.';
  const warning=!!result&&order!=='similarity'&&applied.style_ids.length>0&&(!coverage||coverage.direct_match_count===0);
  return <div className="compact-conditions style-result" aria-label="스타일 적용 범위"><div className="style-result-main"><p>{order==='similarity'?`저장 스타일: ${names} · 현재 순위에는 스타일 미적용`:!result?`저장 스타일: ${names}`:`${warning?'요청':'적용'} 스타일: ${names}`}</p><button onClick={open}>사용자 설정</button></div>
    {warning&&<p className="fallback-line">{message}</p>}
    <InactiveStyles ids={applied.style_ids} options={options}/><details><summary>추천 이유</summary>{!warning&&order!=='similarity'&&<p>{message}</p>}<p>같은 검색 후보 안에서 스타일 근거가 있는 상품을 우대해요. ‘사진과 비슷한 순·관련도순’에는 이 우대를 적용하지 않아요.</p><DevInfo>{coverage&&<p>후보 {coverage.candidate_count}개 중 직접 근거 {coverage.direct_match_count}개</p>}<small>{applied.label_scope==='test_fixture_not_ai_quality'?'기능 검수용 고정 라벨 · AI 분류 품질 검증 아님':applied.label_scope==='ai_review_candidate_not_published'?'AI 관찰 후보 · 발행·사람 검수 전':'부분 발행 라벨'} · {applied.labeled_items}/{applied.catalog_items}개. 미분류는 스타일이 없다는 뜻이 아니에요.</small></DevInfo></details></div>;
}
