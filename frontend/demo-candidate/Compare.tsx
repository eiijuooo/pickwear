import {imageUrl} from '../src/api';
import {money,discountPercent} from '../src/Card';
import type {Item} from '../src/types';
export function Compare({items,close,pick,remove,browse}:{items:Item[];close:()=>void;pick:(item:Item)=>void;remove?:(id:string)=>void;browse?:()=>void}){
  return <section className="compare-panel" aria-label="두 상품 비교"><header><h2>두 상품을 나란히 비교해 보세요</h2><button onClick={close}>비교 닫기</button></header>
    <p><b>{items.length}/2개 선택</b> · 아래 상품의 ‘비교에 담기’로 골라 주세요. 바꾸려면 선택한 상품을 먼저 빼면 돼요.</p>
    <button onClick={browse}>상품 목록에서 선택</button>
    <div className="compare-grid">{items.map(item=><article key={item.item_id}><img src={imageUrl(item.item_id)} alt={item.name}/><h3>{item.name}</h3>
      <strong>{money(item.price)}</strong><p>할인 {typeof item.discount_rate==='number'?discountPercent(item.discount_rate):'정보 없음'}</p>
      <p>후보 내 취향 점수 {item.personal_components?.persona_norm?.toFixed(3)??'미제공'}</p>
      {remove&&<button aria-label={`${item.name} 비교에서 빼기`} onClick={()=>remove(item.item_id)}>비교에서 빼기</button>}
      <button onClick={()=>pick(item)}>이 옷으로 코디 →</button></article>)}</div>
    <small>가격·할인은 확인일 기준이며, 취향 점수는 소재 품질의 실측값이 아닙니다. 닫거나 정렬을 바꿔도 선택은 유지돼요.</small>
  </section>;
}
