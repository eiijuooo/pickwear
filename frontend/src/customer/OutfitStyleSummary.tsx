import {DevInfo} from '../DevInfo';
import {InactiveStyles} from './InactiveStyles';
import type {Item} from '../types';
import type {StyleContext,StyleOption} from '../styleTypes';

const SLOTS:Record<string,string>={top:'상의',bottom:'바지',outer:'아우터'};
export function OutfitStyleSummary({style,rows,anchor,options,changed,children}:{style:StyleContext;rows:Item[];anchor?:string;options?:StyleOption[];changed:boolean;children?:React.ReactNode}){
  const names=style.style_ids.map(k=>options?.find(o=>o.key===k)?.name||k).join(' · ')||'지정 안 함';
  const named=(r:Item)=>`${r.locked||r.item_id===anchor?'고정 ':''}${SLOTS[r.slot||'']||'상품'}`;
  const direct=rows.filter(r=>(r.style_evidence?.support||0)>0);
  const unclassified=rows.filter(r=>!r.style_evidence||r.style_evidence.status==='unlabeled');
  const held=rows.filter(r=>['held','undeterminable'].includes(r.style_evidence?.status||''));
  return <div className="outfit-applied-style" aria-label="코디 스타일 근거"><p>요청한 스타일: {names}{changed?' · 현재 설정과 다름':''}</p>
    {style.style_ids.length>0&&rows.length>0&&!direct.length&&<p className="fallback-line">이 세트에는 선택 스타일의 직접 근거가 없어요.</p>}
    <InactiveStyles ids={style.style_ids} options={options}/><details><summary>코디 추천 이유</summary>
      {style.style_ids.length>0&&rows.length>0&&<div className="style-slot-scope">{direct.length>0&&<p>직접 근거: {direct.map(named).join(' · ')}</p>}{unclassified.length>0&&<p>아직 미분류: {unclassified.map(named).join(' · ')}</p>}{held.length>0&&<p>판정 보류: {held.map(named).join(' · ')}</p>}</div>}
      <p>상품별 직접 근거로 우대하며, 세트 전체의 스타일·착용 적합성을 검증한 결과는 아니에요. 중립으로 확인된 상품과 아직 미분류인 상품은 서로 다른 상태예요. {style.style_ids.length===2&&'두 스타일 중 하나에 맞는 상품을 우대하며, 균형 있게 섞는다는 뜻은 아니에요. '}<DevInfo>{style.label_scope==='ai_review_candidate_not_published'?'발행 전 AI 라벨 후보':'부분 발행 라벨'} {style.labeled_items}개 · 설정 v{style.feature_version}</DevInfo></p>{children}</details></div>;
}
