import {useState} from 'react';
import {api,imageUrl} from '../src/api';
import {money,discountPercent,ScoreBars,Breakdown} from '../src/Card';
import type {Item} from '../src/types';
import type {useApp} from '../src/useApp';
export function ItemCard({item,app,reference,pick,children}:{item:Item;app:ReturnType<typeof useApp>;reference?:string;pick?:boolean;children?:React.ReactNode}){
  const [reason,setReason]=useState(''),[pending,setPending]=useState(false),[imageFailed,setImageFailed]=useState(false);
  const explain=async()=>{if(pending)return;setPending(true);try{const r=await api.explain({user_id:app.s.user,item_ids:[item.item_id],context:'',result_request_id:reference});setReason(`${r.reasons[0]} (${r.reason_source==='template'?'규칙 문장':r.trace.some(t=>t.stage==='A5'&&t.source==='cache')?'AI 문장 · 캐시':'AI 문장'} · ${r.reason_basis?.[0]==='recommendation_evidence'?'추천 계산 근거':'상품 요약'})`);}catch(e){app.fail(e);}finally{setPending(false);}};
  return <article className="demo-item" data-item-id={item.item_id}>
    <div className="item-image">{imageFailed?<div className="placeholder">사진을 불러오지 못했어요<br/>{item.name}</div>:<img src={imageUrl(item.item_id)} alt={item.name} loading="lazy" onError={()=>{setImageFailed(true);void app.event('image_error',item,reference).catch(app.fail);}}/>}{item.locked&&<span className="locked">고정한 옷</span>}</div>
    <div className="item-content"><small>{item.brand}</small><h3 title={item.name}>{item.name}</h3>
      <p className="item-price"><strong>{money(item.price)}</strong>{typeof item.discount_rate==='number'&&item.discount_rate>0&&<span>{discountPercent(item.discount_rate)} 할인</span>}</p>
      <small className="price-date">가격 확인 {item.price_checked_at?new Date(item.price_checked_at).toLocaleDateString('ko-KR'):'정보 없음'}</small>
      {pick&&<button className="primary" onClick={()=>void app.pick(item,reference)}>이 옷으로 코디 →</button>}
      {children}
      <details className="item-details"><summary>상품 정보 · 점수와 이유</summary>
        {typeof item.personal_components?.persona_norm==='number'&&<p>후보 내 취향 점수 {item.personal_components.persona_norm.toFixed(3)} · 서버 계산 상대값</p>}
        <p>API 점수 {item.score??item.item_score??'미제공'}</p><ScoreBars values={item.score_components}/><ScoreBars values={item.rerank_components}/>
        <Breakdown value={{personal:item.personal_components,combined:item.combined_components,reason:item.reason||item.candidate_reason}}/>
        {item.product_url&&/^https?:\/\//.test(item.product_url)&&<a href={item.product_url} target="_blank" rel="noopener noreferrer" onClick={()=>void app.event('click',item,reference).catch(app.fail)}>판매처 상품 보기 ↗</a>}
        <button disabled={pending} onClick={()=>void explain()}>이유 문장 보기</button>{reason&&<p>{reason}</p>}
      </details>
    </div>
  </article>;
}
