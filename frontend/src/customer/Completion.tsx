import {Product} from './Product';
import {BudgetSummary} from '../BudgetSummary';
import {money} from '../Card';
import type {useApp} from '../useApp';
import type {Selection} from './journeyStorage';

export function Completion({selection,app,back,home}:{selection:Selection;app:ReturnType<typeof useApp>;back:()=>void;home:()=>void}) {
  return <section className="completion-page surface" aria-label="선택 완료">
    <header><span className="completion-check" aria-hidden="true">✓</span><h1>선택을 마쳤어요<span className="title-dot">.</span></h1><p>{selection.kind==='outfit'?'고른 코디를 확인하고 판매처에서 상품을 살펴보세요.':'고른 상품을 판매처에서 확인해 보세요.'}</p></header>
    <p className="muted">이 브라우저에 선택 내용을 기억해요. 구매나 주문이 완료된 것은 아니에요.</p>
    {selection.kind==='outfit'&&typeof selection.budget==='number'?<BudgetSummary rows={selection.items} budget={selection.budget}/>:<p className="selection-price">선택한 상품 가격 <strong>{money(selection.items[0].price)}</strong></p>}
    <div className="completion-products">{selection.items.map(item=><Product key={item.item_id} item={item} app={app} reference={selection.requestId}/>)}</div>
    <div className="completion-actions"><button onClick={back}>상품 찾기로 돌아가기</button><button className="primary" onClick={home}>첫 화면으로</button></div>
  </section>;
}
