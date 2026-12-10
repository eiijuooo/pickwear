import {useState} from 'react';
import {DevInfo} from '../DevInfo';
import {api,imageUrl} from '../api';
import {money,discountPercent,ScoreBars,Breakdown} from '../Card';
import type {Item} from '../types';
import type {useApp} from '../useApp';
import {SeasonEvidence} from './SeasonNotice';
import {WishButton,WishError} from './Wishlist';
export const STYLE_STATES:Record<string,string>={style_evidence:'스타일 근거 있음',neutral_basic:'중립 기본템',unlabeled:'아직 분류하지 않음',held:'판정 보류',undeterminable:'관찰 정보 부족 · 판정 불가',outside_supported:'현재 지원 스타일 외'};
export function Product({item,app,reference,onPick,selected,children,compact=false}:{item:Item;app:ReturnType<typeof useApp>;reference?:string;onPick?:(item:Item)=>void;selected?:boolean;children?:React.ReactNode;compact?:boolean}) {
  const [failed,setFailed]=useState(false),[reason,setReason]=useState(''),[pending,setPending]=useState(false);
  const excluded=item.outfit_eligibility?.eligible===false;
  const explain=async()=>{if(pending)return;setPending(true);try{
    const r=await api.explain({user_id:app.s.user,item_ids:[item.item_id],context:'',result_request_id:reference});
    setReason(`${r.reasons[0]} (${r.reason_source==='template'?'규칙 문장':r.trace.some(t=>t.stage==='A5'&&t.source==='cache')?'AI 문장 · 캐시':'AI 문장'} · ${r.reason_basis?.[0]==='recommendation_evidence'?'추천 계산 근거':'상품 요약'})`);
  }catch(e){setReason(e instanceof Error?e.message:'이유를 불러오지 못했어요.');}finally{setPending(false);}};
  return <article className={`product-card${selected?' in-outfit':''}`} data-item-id={item.item_id}>
    <div className="product-image">{failed?<div className="placeholder">사진을 불러오지 못했어요</div>:<img src={imageUrl(item.item_id)} alt={item.name} loading="lazy" onError={()=>{setFailed(true);void app.event('image_error',item,reference).catch(()=>{});}}/>}{(item.locked||selected)&&<span className="locked">고정한 옷</span>}{!compact&&<WishButton id={item.item_id}/>}</div>
    <div className="product-info">{!compact&&<small>{item.brand}</small>}<h3 title={item.name}>{item.name}</h3><p className="product-price"><strong>{money(item.price)}</strong>{typeof item.discount_rate==='number'&&item.discount_rate>0&&<span>{discountPercent(item.discount_rate)} 할인</span>}</p>
      {item.purchase_unit&&<small className="purchase-note">{item.purchase_unit.count}팩 묶음 판매 · 표시 가격은 전체 구매 금액이에요. 낱벌 코디에서는 제외돼요.</small>}
      {item.image_observation?.garment_visible===false&&<small className="purchase-note">포장·상품 정보 사진이에요. 이 사진으로 옷의 외형을 확인하기 어려워요.</small>}
      {item.outfit_visual_context?.whole_garment_visible===false&&<small className="purchase-note">이 사진은 지퍼 부분만 보여 전체 모양은 확인하기 어려워요. 판매처 사진을 확인하거나 다른 옷으로 바꿔 보세요.</small>}
      {excluded&&<small className="purchase-note">이 상품은 현재 코디 후보에서 제외되어 있어요. 검색·판매처 확인은 가능해요.</small>}
      {onPick&&<button className="outfit-button" disabled={excluded||item.purchase_unit?.outfit_eligible===false} onClick={()=>onPick(item)}>{item.purchase_unit?.outfit_eligible===false?'묶음 상품은 코디 고정 제외':excluded?'코디 고정 대상 제외':selected?'이 옷으로 코디 다시 받기':'이 옷으로 코디'} →</button>}
      {['conflict','uncertain'].includes(item.season_suitability?.status||'')&&<SeasonEvidence item={item}/>}
      {compact&&item.slot==='top'&&<small>{({long:'긴팔',short:'반팔',sleeveless:'민소매'} as Record<string,string>)[String(item.sleeve)]||'소매 미확인'} · {({thin:'얇음',normal:'보통',thick:'두꺼움'} as Record<string,string>)[String(item.thickness)]||'두께 미확인'}</small>}
      {!compact&&<WishError id={item.item_id}/>}{children}
      {!compact&&item.product_url&&/^https?:\/\//.test(item.product_url)&&<a className="seller-link" href={item.product_url} target="_blank" rel="noopener noreferrer" onClick={()=>void app.event('click',item,reference).catch(app.fail)}>판매처 상품 보기 ↗</a>}
      <details className="product-details"><summary>상품 정보</summary>
        {compact&&<><p>{item.brand}</p>{item.product_url&&/^https?:\/\//.test(item.product_url)&&<a className="seller-link" href={item.product_url} target="_blank" rel="noopener noreferrer">판매처 상품 보기 ↗</a>}</>}
        <p>{item.name}</p><p className="price-date">가격 확인 {item.price_checked_at?new Date(item.price_checked_at).toLocaleDateString('ko-KR'):'정보 없음'}</p>
        <SeasonEvidence item={item}/>
        <details className="recommendation-reason"><summary>추천 이유</summary>
        {item.style_evidence&&<><p>{STYLE_STATES[item.style_evidence.status]} · 선택 스타일 직접 근거: {(item.style_evidence.matched_styles as string[]||[]).map(k=>app.s.styleOptions?.find(o=>o.key===k)?.name||k).join(' · ')||'확인된 근거 없음'}</p><small>이 값은 스타일 규칙의 근거이며 품질·만족 확률이 아니에요. {item.style_evidence.scope==='test_fixture_not_ai_quality'?'기능 검수용 고정 라벨':item.style_evidence.human_status==='reviewed'?'사람 검수 기록 있음':'사람 검수 미완료'}</small></>}
        <DevInfo>        {typeof item.personal_components?.persona_norm==='number'&&<p>후보 내 취향 점수 {item.personal_components.persona_norm.toFixed(3)} · 서버 계산 상대값</p>}
        <p>API 점수 {item.score??item.item_score??'미제공'}</p><ScoreBars values={item.score_components}/><ScoreBars values={item.rerank_components}/>
        <Breakdown value={{personal:item.personal_components,combined:item.combined_components,style:item.style_evidence,style_bonus:item.style_bonus,style_base:item.style_base_score,reason:item.reason||item.candidate_reason}}/>
</DevInfo>
        <button disabled={pending} onClick={()=>void explain()}>이유 문장 보기</button>{reason&&<p role="status">{reason}</p>}
        </details>
      </details>
    </div>
  </article>;
}
