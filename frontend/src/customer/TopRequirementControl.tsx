import type {TopRequirement,TopRequirementContext} from '../types';
import {money} from '../Card';

export function TopRequirementControl({value,onChange,info,disabled,locked,hasBoard,onAlternatives}:{
  value?:TopRequirement;onChange:(v?:TopRequirement)=>void;info?:TopRequirementContext;
  disabled:boolean;locked:boolean;hasBoard:boolean;onAlternatives:()=>void;
}) {
  return <section className="top-requirement" aria-label="상의 조건">
    <strong>상의 조건</strong>
    <div className="choices">
      <button aria-pressed={!value} onClick={()=>onChange(undefined)}>지정 안 함</button>
      <button aria-pressed={!!value} disabled={locked} onClick={()=>onChange('thin_long_sleeve')}>안에 입을 얇은 긴팔</button>
    </div>
    {value&&<small>등록된 소매 ‘긴팔’·두께 ‘얇음’이 모두 맞는 상의만 찾아요. 겨울 보온성을 보장하지 않아요.</small>}
    {hasBoard&&!locked&&<><small>현재 코디는 유지돼요. 원하는 대안을 직접 선택하면 상의만 바뀌어요.</small>
      <button disabled={disabled} onClick={onAlternatives}>이 조건으로 상의 대안 보기</button></>}
    {locked&&<small>고정한 상의는 유지돼요. 다른 고정 상품을 고르면 상의 조건을 선택할 수 있어요.</small>}
    {value&&info&&<p role="status">{info.status==='available'?`조건에 맞는 대안 후보 ${info.candidate_count}개 · 상의에 쓸 수 있는 금액 ${money(info.top_budget_limit)}`:
      info.status==='budget'?'현재 바지·아우터를 유지한 잔액으로 맞는 상의가 없어요. 예산을 바꾸거나 다른 세트를 골라 주세요.':
      info.status==='fixed_top_conflict'?'고정한 상의의 등록값이 이 조건과 달라요. 조건을 해제하거나 다른 고정 상품을 골라 주세요.':
      '현재 조건의 상의 대안이 없어요. 조건을 해제하거나 다른 세트를 골라 주세요.'}</p>}
  </section>;
}
