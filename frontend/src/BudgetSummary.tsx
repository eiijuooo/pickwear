import type { Item } from './types';
import { money } from './Card';
const SLOT_LABELS = {top:'상의',bottom:'바지',outer:'아우터'};
const SLOT_COLORS = {top:'var(--pw-chart-top)',bottom:'var(--pw-chart-bottom)',outer:'var(--pw-chart-outer)'};
export function BudgetSummary({rows,budget,label}:{rows:Item[];budget:number;label?:string}) {
  const total=rows[0]?.set_total_price;
  if(typeof total!=='number') return <p>예산 사용 정보 미제공</p>;
  return <section className="budget-summary" aria-label="예산 사용">
    <div className="budget-heading"><strong>{label&&`${label} `}{money(total)} <small>/ {money(budget)}</small></strong><p>남은 금액 {money(budget-total)}</p></div>
    <div className="budget-segments" role="img" aria-label={`예산 ${money(budget)} 중 ${money(total)} 사용, 남은 금액 ${money(budget-total)}`}>
      {rows.map(item=><span key={item.item_id} title={`${item.name} · ${money(item.price)}`} style={{width:`${budget>0?item.price/budget*100:0}%`,background:item.slot?SLOT_COLORS[item.slot]:'var(--pw-chart-other)'}} />)}
    </div>
    <div className="budget-legend">{rows.map(item=><span key={item.item_id}><i style={{background:item.slot?SLOT_COLORS[item.slot]:'var(--pw-chart-other)'}} />{item.slot?SLOT_LABELS[item.slot]:item.name} · {money(item.price)}</span>)}<small>남은 금액 안에서 다른 옷으로 바꿀 수 있어요.</small></div>
  </section>;
}
