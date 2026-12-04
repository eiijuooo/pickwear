import type {Item} from '../types';
import {SavedImage} from './SavedConditions';
import {money} from '../Card';

export function OutfitChoices({sets,active,busy,choose}:{sets:Item[][];active:number;busy:boolean;choose:(n:number)=>void}) {
  return <div className="outfit-choices"><div className="set-tabs" aria-label="코디 세트 선택">
    {sets.map((rows,n)=><button key={n} disabled={busy} aria-pressed={active===n} aria-label={`조합 ${n+1} 선택${active===n?' · 적용 중':''}`} onClick={()=>choose(n)}>
      <span className="set-pictures">{rows.map(item=><SavedImage compact key={item.item_id} id={item.item_id} name={item.name}/>)}</span>
      <span><b>조합 {n+1}{active===n?' · 적용 중':''}</b><small>{typeof rows[0]?.set_total_price==='number'?money(rows[0].set_total_price):'합계 미제공'}</small></span>
    </button>)}
  </div>{sets.length>1&&<small>조합은 바로 적용돼요 · 저장은 별도로 해 주세요.</small>}</div>;
}
