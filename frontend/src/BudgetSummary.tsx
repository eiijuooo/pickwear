import type { Item } from './types';
import { money } from './Card';
import { BUDGET_WARN } from './config';
const SLOT_LABELS = {top:'상의',bottom:'바지',outer:'아우터'};
const SLOT_COLORS = {top:'#4f8577',bottom:'#9dbfb5',outer:'#1d4038'};
export function BudgetSummary({rows,budget}:{rows:Item[];budget:number}) {
  const total=rows[0]?.set_total_price;
  if(typeof total!=='number') return <p>예산 사용 정보 미제공</p>;
  return <section className="budget-summary" aria-label="예산 사용">
    <div className="budget-heading"><strong>{money(total)} <small>/ {money(budget)}</small></strong><p>남은 금액 {money(budget-total)}</p></div>
    <div className="budget-segments" role="img" aria-label={`예산 ${money(budget)} 중 ${money(total)} 사용, 기준선 ${BUDGET_WARN*100}%`}>
      {rows.map(item=><span key={item.item_id} title={`${item.name} · ${money(item.price)}`} style={{width:`${budget>0?item.price/budget*100:0}%`,background:item.slot?SLOT_COLORS[item.slot]:'#8ea99f'}} />)}
      <i className="budget-threshold" style={{left:`${BUDGET_WARN*100}%`}} aria-hidden="true" />
    </div>
    <div className="budget-legend">{rows.map(item=><span key={item.item_id}><i style={{background:item.slot?SLOT_COLORS[item.slot]:'#8ea99f'}} />{item.slot?SLOT_LABELS[item.slot]:item.name} · {money(item.price)}</span>)}<small>세로선: 예산의 {BUDGET_WARN*100}%</small></div>
  </section>;
}
