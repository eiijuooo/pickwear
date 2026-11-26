import {useEffect,useRef,useState} from 'react';
import {BudgetSummary} from '../src/BudgetSummary';
import {money,ScoreBars} from '../src/Card';
import type {useApp} from '../src/useApp';
import type {Item} from '../src/types';
import {imageUrl} from '../src/api';
import {ItemCard} from './ItemCard';
import {feedbackFor,feedbackIsCurrent,type SwapFeedback} from './swapFeedback';
const SLOT_LABELS={top:'상의',bottom:'바지',outer:'아우터'};
export function Outfit({app}:{app:ReturnType<typeof useApp>}){
  const {s,patch,dispatch}=app,board=s.board,rows=board?.sets[s.activeSet]||[],info=rows[0];
  const [feedback,setFeedback]=useState<SwapFeedback>();
  const summary=useRef<HTMLDivElement>(null),alternatives=useRef<HTMLElement>(null),budgetInput=useRef<HTMLInputElement>(null);
  const fixed=rows.find(i=>i.locked||i.item_id===s.anchor);
  const currentFeedback=feedback&&feedbackIsCurrent(s,feedback)?feedback:undefined;
  useEffect(()=>{if(currentFeedback)summary.current?.scrollIntoView({behavior:'smooth',block:'start'});},[currentFeedback]);
  useEffect(()=>{if(s.swap)alternatives.current?.scrollIntoView({behavior:'smooth',block:'start'});},[s.swap]);
  const replace=(item:Item)=>{const f=feedbackFor(s,item);if(!f)return;dispatch({type:'replace',item,slot:f.slot,context:s.swapContext});setFeedback(f);};
  return <section className="demo-outfit"><header className="demo-heading"><div><p className="step-caption">마지막 단계 · 한 벌씩 바꿔 보세요</p><h1>{s.anchor?'고른 옷으로 만든 코디':'예산에 맞춘 코디'}</h1></div>
    <button onClick={()=>patch({screen:'find'})}>다른 옷 찾기</button></header>
    {info&&<div className="board-overview" aria-label="현재 코디 요약">{fixed&&<img src={imageUrl(fixed.item_id)} alt="고정한 옷"/>}<div><small>{fixed?'고정한 옷 · '+fixed.name:'고정 없음 · 한 벌씩 바꿀 수 있어요'}</small><strong>현재 합계 {money(info.set_total_price!)}</strong></div><button onClick={()=>{budgetInput.current?.scrollIntoView({behavior:'smooth',block:'center'});budgetInput.current?.focus({preventScroll:true});}}>예산 변경</button></div>}
    <div className="outfit-options"><label>코디 예산 <input ref={budgetInput} aria-label="예산 원" type="number" min="1" step="1000" value={s.controls.budget} onChange={e=>dispatch({type:'controls',value:{budget:Math.max(1,Number(e.target.value))}})}/>원</label>
      <label>계절 <select aria-label="계절" value={s.controls.season} onChange={e=>dispatch({type:'controls',value:{season:e.target.value}})}>{[['','전체'],['spring','봄'],['summer','여름'],['fall','가을'],['winter','겨울']].map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
      <label>아우터 <select aria-label="아우터" value={s.controls.include_outer} onChange={e=>dispatch({type:'controls',value:{include_outer:e.target.value}})}><option value="auto">자동</option><option value="yes">포함</option><option value="no">제외</option></select></label>
      <label>세트 수 <input type="number" aria-label="세트 수" min="1" max="5" value={s.controls.set_count} onChange={e=>dispatch({type:'controls',value:{set_count:Math.min(5,Math.max(1,Number(e.target.value)))}})}/></label>
      {s.anchor&&<button onClick={()=>patch({anchor:undefined})}>고정 해제</button>}
    </div>
    {s.controls.season&&<p className="season-note">선택한 계절과 실제 구성은 다를 수 있어요. 소매·기장을 확인해 주세요.</p>}
    {board?.budget_shortfall&&<div className="notice">고른 옷을 포함하려면 최소 {money(board.budget_shortfall.min_required)}이 필요해요. <button onClick={()=>dispatch({type:'controls',value:{budget:board.budget_shortfall!.min_required}})}>최소 예산으로 올리기</button></div>}
    {board&&!rows.length&&!board.budget_shortfall&&<p className="empty">맞는 조합이 없어요. 예산이나 아우터 조건을 바꿔 주세요.</p>}
    <div ref={summary} className="outfit-summary" aria-live="polite">
      {currentFeedback&&<div className="swap-feedback" role="status"><strong>{SLOT_LABELS[currentFeedback.slot]}를 바꿨어요</strong><p>{currentFeedback.before.name} → <b>{currentFeedback.after.name}</b></p>
        <p>{money(currentFeedback.before.price)} → {money(currentFeedback.after.price)} · 차액 {typeof currentFeedback.after.delta_price==='number'?`${currentFeedback.after.delta_price>0?'+':''}${money(currentFeedback.after.delta_price)}`:'미제공'} · 새 합계 <b>{money(currentFeedback.after.set_total_price!)}</b></p></div>}
      {info&&<BudgetSummary rows={rows} budget={board!.budget}/>}
    </div>
    <div className="set-tabs chips" aria-label="코디 세트 선택">{board?.sets.map((set,n)=><button disabled={s.busy} key={n} aria-pressed={n===s.activeSet} onClick={()=>patch({activeSet:n,swap:undefined})}>{n+1}안 · {typeof set[0]?.set_total_price==='number'?money(set[0].set_total_price):'합계 미제공'}</button>)}</div>
    {info&&!rows.some(i=>i.slot==='top')&&<section className="missing-top" aria-label="상의 없는 코디 안내"><strong>이 조합에는 상의가 없어요.</strong>
      <p>{rows.some(i=>!i.locked&&i.item_id!==s.anchor)?`${rows.filter(i=>!i.locked&&i.item_id!==s.anchor).map(i=>i.slot?SLOT_LABELS[i.slot]:'옷').join(' · ')}는 바꿀 수 있어요.`:'고정한 옷을 유지한 조합이에요.'} 다른 세트도 확인하거나 예산을 바꿔 보세요.</p>
      {s.controls.include_outer!=='no'&&s.anchor!==rows.find(i=>i.slot==='outer')?.item_id&&<button disabled={s.busy} onClick={()=>dispatch({type:'controls',value:{include_outer:'no'}})}>아우터 제외하고 다시 찾기</button>}
      <small>상의가 포함되거나 계절에 맞는 조합이 나오는지는 결과를 확인해 주세요.</small>
    </section>}
    <div className="demo-outfit-grid">{rows.map(item=><div key={item.item_id} className="slot" data-slot={item.slot}><h2>{item.slot&&SLOT_LABELS[item.slot]} <span>{item.locked||item.item_id===s.anchor?'고정한 옷':'바꿀 수 있는 옷'}</span></h2>
      <ItemCard item={item} app={app} reference={board?.request_id}>{!item.locked&&item.item_id!==s.anchor&&<button className="primary" disabled={s.busy} onClick={()=>void app.swap(item.slot!)}>{item.slot&&SLOT_LABELS[item.slot]} 바꾸기</button>}</ItemCard></div>)}</div>
    {s.swap&&<section ref={alternatives} className="swap-alternatives"><h2>다른 {SLOT_LABELS[s.swap.swap_slot]} 고르기</h2><p>고정한 옷은 그대로 두고 선택한 한 벌만 바꿔요.</p>
      {!s.swap.alternatives.length&&<p>{s.swap.empty_reason==='budget'?'남은 예산으로 고를 대안이 없어요.':'조건에 맞는 대안을 모두 보았어요.'}</p>}
      <div className="demo-grid">{s.swap.alternatives.map(item=><ItemCard key={item.item_id} item={item} app={app} reference={s.swap!.request_id}>
        <p className="swap-price">교체 후 합계 {money(item.set_total_price!)}<br/>차액 {item.delta_price!>0?'+':''}{money(item.delta_price!)}</p>
        <button className="primary" disabled={s.busy} onClick={()=>replace(item)}>이 옷으로 교체</button></ItemCard>)}</div>
      <button disabled={s.busy||!s.swap.alternatives.length} onClick={()=>void app.swap(s.swap!.swap_slot)}>다른 대안 더 보기</button><button onClick={()=>summary.current?.scrollIntoView({behavior:'smooth',block:'start'})}>현재 코디로 돌아가기</button></section>}
    {info&&<details className="technical"><summary>코디 점수 자세히</summary><p>세트 점수 {info.set_score?.toFixed(3)??'미제공'}</p><ScoreBars values={Object.fromEntries(['item_mean_score','compatibility_score','query_match_score','budget_fit_score'].filter(k=>typeof info[k]==='number').map(k=>[k,info[k] as number]))}/></details>}
  </section>;
}
