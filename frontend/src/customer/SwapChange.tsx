import type {Item} from '../types';
import type {SwapFeedback} from './useOutfit';
import {SavedImage} from './SavedConditions';
import {money} from '../Card';
const SLOTS:Record<string,string>={top:'상의',bottom:'바지',outer:'아우터'};
export function SwapChange({value,rows}:{value:SwapFeedback;rows:Item[]}) {
  const kept=rows.filter(i=>i.slot!==value.slot);
  return <div className="swap-feedback" role="status"><strong>{SLOTS[value.slot]}를 바꿨어요</strong>
    <div className="swap-change-pictures"><figure><SavedImage compact id={value.before.item_id} name={value.before.name}/><figcaption>교체 전</figcaption></figure><span aria-hidden="true">→</span><figure><SavedImage compact id={value.after.item_id} name={value.after.name}/><figcaption>현재 적용</figcaption></figure>
      <div><b>차액 {value.after.delta_price!>0?'+':''}{money(value.after.delta_price!)}</b><p>{kept.map(i=>SLOTS[i.slot||'']||'상품').join(' · ')} 유지</p></div></div>
    <details><summary>바뀐 상품명 확인</summary><p>{value.before.name} → {value.after.name}</p></details>
  </div>;
}
