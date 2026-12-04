import type {Item} from '../types';
import {money} from '../Card';
import {BudgetSummary} from '../BudgetSummary';

/** Amounts come from the response; this component does not rank or compose. */
export function OutfitAmount({rows,budget,changed}:{rows:Item[];budget:number;changed:boolean}) {
  const total=rows[0]?.set_total_price;
  if(typeof total!=='number')return <p role="alert">합계를 확인하지 못했어요.</p>;
  return <section className="outfit-amount" aria-label="현재 코디 금액">
    <p><strong>{changed?'새 합계':'코디 합계'} {money(total)}</strong><span>남은 금액 {money(budget-total)}</span></p>
    {total>budget&&<p className="error" role="alert">예산을 초과했어요. 예산이나 구성을 확인해 주세요.</p>}
    <details><summary>상품별 금액 · 예산 {money(budget)}</summary><BudgetSummary rows={rows} budget={budget}/></details>
  </section>;
}
