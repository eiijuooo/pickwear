import {DevInfo} from '../DevInfo';
import {imageUrl} from '../api';
import {money,discountPercent} from '../Card';
import type {Item} from '../types';
export function Compare({items,close,pick,remove,browse}:{items:Item[];close:()=>void;pick:(item:Item)=>void;remove?:(id:string)=>void;browse?:()=>void}){
  return <section className="compare-panel" aria-label="두 상품 비교"><header><h2>두 상품을 나란히 비교해 보세요</h2><button onClick={close}>비교 닫기</button></header>
    <p><b>{items.length}/2개 선택</b>{items.length===0?' · 상품 목록에서 비교할 옷을 담아 주세요.':''}</p>
    <button onClick={browse}>상품 목록에서 선택</button>
    <div className="compare-grid">{items.map(item=><article key={item.item_id}><img src={imageUrl(item.item_id)} alt={item.name}/><h3>{item.name}</h3>
      <strong>{money(item.price)}</strong><p>할인 {typeof item.discount_rate==='number'?discountPercent(item.discount_rate):'정보 없음'}</p>
      <details><summary>상품 정보</summary><p>가격 확인 {item.price_checked_at?new Date(item.price_checked_at).toLocaleDateString('ko-KR'):'정보 없음'}</p><DevInfo><p>후보 내 취향 점수 {item.personal_components?.persona_norm?.toFixed(3)??'미제공'}</p><p>취향 점수는 소재 품질의 실측값이 아닙니다.</p></DevInfo></details>
      {remove&&<button aria-label={`${item.name} 비교에서 빼기`} onClick={()=>remove(item.item_id)}>비교에서 빼기</button>}
      <button onClick={()=>pick(item)}>이 옷으로 코디 →</button></article>)}</div>
  </section>;
}
