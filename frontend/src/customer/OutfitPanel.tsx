import {SwapStyleNote,SwapStyleBadge} from './SwapStyleNote';
import {DevInfo} from '../DevInfo';
import {useEffect,useRef,useState} from 'react';
import {OutfitAmount} from './OutfitAmount';
import {OutfitChoices} from './OutfitChoices';
import './outfit-final.css';
import {money,ScoreBars} from '../Card';
import {TracePanel} from '../TracePanel';
import type {useApp} from '../useApp';
import type {Controls} from '../types';
import type {useOutfit} from './useOutfit';
import {Product} from './Product';
import {SeasonNotice,SeasonBasis,SEASONS} from './SeasonNotice';
import {OutfitStyleSummary} from './OutfitStyleSummary';
import {OutfitCompletionNotice} from './OutfitCompletionNotice';
import {OutfitSeasonConflicts} from './OutfitSeasonConflicts';
import {TopRequirementControl} from './TopRequirementControl';
import {TopConditionPanel} from './TopConditionPanel';
import {MEMBER_MODE} from '../memberSession';
import {SaveOutfit} from './SaveOutfit';
import {OutfitOverview} from './OutfitOverview';
import {SwapChange} from './SwapChange';
import './member-mobile.css';
const SLOTS={top:'상의',bottom:'바지',outer:'아우터'};
const MIN_BUDGET=1, MAX_SETS=5;
function focusRegion(node:HTMLElement|null){
  node?.focus({preventScroll:true});
  node?.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth',block:'start'});
}
export function OutfitPanel({app,outfit,back,complete,openCloset}:{app:ReturnType<typeof useApp>&{retryRestore?:()=>Promise<void>};outfit:ReturnType<typeof useOutfit>;back:()=>void;complete?:()=>void;openCloset?:()=>void}) {
  const {s,generate}=outfit,board=s.board,rows=board?.sets[s.activeSet]||[],info=rows[0];
  const [draft,setDraft]=useState<Controls>({...app.s.controls});
  const summary=useRef<HTMLDivElement>(null),review=useRef<HTMLDivElement>(null),topPanel=useRef<HTMLDivElement>(null),alternatives=useRef<HTMLElement>(null),swapButton=useRef<HTMLButtonElement|null>(null);
  useEffect(()=>{setDraft(c=>({...c,query:app.s.controls.query,target_audience:app.s.controls.target_audience}));},[app.s.controls.query,app.s.controls.target_audience]);
  useEffect(()=>{if(!board)setDraft({...app.s.controls});},[board?.request_id,app.s.controls.budget,app.s.controls.season,app.s.controls.include_outer,app.s.controls.set_count]);
  useEffect(()=>{if(board&&'editing_saved_id' in board)setDraft({...s.controls});},[board?.request_id]);
  useEffect(()=>{if(s.swap)focusRegion(alternatives.current);},[s.swap?.request_id]);
  useEffect(()=>{if(outfit.feedback)focusRegion(review.current);},[outfit.feedback]);
  const update=(v:Partial<Controls>)=>{outfit.invalidateAlternatives();setDraft(c=>({...c,...v}));app.dispatch({type:'controls',value:v});};
  const changed=!!board&&(outfit.preferencesChanged||s.preferenceRevision!==app.s.confirmedRevision||['budget','season','include_outer','set_count','target_audience','query'].some(k=>draft[k as keyof Controls]!==s.controls[k as keyof Controls]));
  const refreshNeeded=s.errorCode==='style_context_changed'&&(!app.s.preferencesReady||JSON.stringify(app.s.style)===JSON.stringify(s.style));
  const reselectNeeded=s.errorCode==='catalog_item_ineligible';
  const recover=()=>{if(reselectNeeded){back();return;}if(refreshNeeded){void app.retryRestore?.();return;}if(outfit.recoveryRequired){void generate(s.anchor,{...s.controls,target_audience:app.s.controls.target_audience});return;}request();};
  const request=(patch:Partial<Controls>={},anchor=s.anchor)=>{const next={...draft,...patch};setDraft(next);app.dispatch({type:'controls',value:patch});void generate(anchor,next);};
  const closeAlternatives=()=>{outfit.invalidateAlternatives();swapButton.current?.focus();};
  const topInfo=(s.swap?.swap_slot==='top'?s.swap.top_requirement_context:undefined)||(!board?.sets.length?board?.top_requirement_context:undefined);
  const emptySwap=s.swap?.empty_reason==='top_requirement_not_applied'?'현재 상의는 선택한 조건과 달라요. 먼저 상의 대안을 적용하거나 상의 조건을 해제해 주세요.':
    s.swap?.empty_reason==='budget'?'남은 예산으로 고를 대안이 없어요. 예산을 바꿔 새 코디를 받아 보세요.':'조건에 맞는 대안을 모두 보았어요. 다른 세트를 확인해 주세요.';
  const evidence=<>{board&&s.controls.season&&!board.season_context&&<p>계절은 조합 점수에 반영돼요. 모든 상품의 소매·보온을 보장하지 않으니 사진도 확인해 주세요.</p>}{!draft.top_requirement&&<SeasonBasis info={board?.season_context}/>}<DevInfo><p>세트 점수 {info?.set_score?.toFixed(3)??'미제공'}</p><ScoreBars values={Object.fromEntries(['item_mean_score','compatibility_score','query_match_score','budget_fit_score'].filter(k=>typeof info?.[k]==='number').map(k=>[k,info![k] as number]))}/></DevInfo><TracePanel meta={s.trace}/><p>{MEMBER_MODE?'저장한 코디는 내 계정에 보관돼요. 저장하지 않은 구성은 현재 탭에서만 유지돼요.':'코디는 현재 탭에서 유지돼요. 새로고침하면 코디를 다시 요청해야 해요.'}</p></>;
  return <section className="outfit-panel surface" aria-label="코디 보드">
    <header className="section-heading"><h2>코디 보드</h2><button className="back-search" onClick={back}>검색 결과로 ←</button></header>
    {MEMBER_MODE&&<OutfitOverview rows={rows} anchor={s.anchor}/>}
    {board&&<OutfitChoices sets={board.sets} active={s.activeSet} busy={s.busy} choose={outfit.selectSet}/>}
    {info&&MEMBER_MODE&&<nav className="outfit-jumps" aria-label="현재 코디에서 이동"><button onClick={()=>{const details=topPanel.current?.querySelector('details');if(details){details.open=true;focusRegion(details.querySelector('summary'));}}}>상의 조건·교체</button><button onClick={()=>focusRegion(review.current)}>결과·경고 확인 후 저장</button></nav>}
    <div className="outfit-products">{rows.map(item=><div key={item.item_id} data-slot={item.slot}><h3>{item.slot&&SLOTS[item.slot]} <small>{item.locked||item.item_id===s.anchor?'고정한 옷':item.item_id===outfit.feedback?.after.item_id?'현재 상품 · 교체 적용됨':'현재 상품 · 교체 가능'}</small></h3><Product compact={MEMBER_MODE} item={item} app={app} reference={board?.request_id} selected={item.item_id===s.anchor}>{!item.locked&&item.item_id!==s.anchor&&<button disabled={s.busy||changed||outfit.recoveryRequired} onClick={e=>{swapButton.current=e.currentTarget;void outfit.swap(item.slot!);}}>{item.item_id===outfit.feedback?.after.item_id?`다음 ${SLOTS[item.slot!]} 대안 보기`:`${SLOTS[item.slot!]} 바꾸기`}</button>}</Product></div>)}</div>
    <div ref={topPanel}><TopConditionPanel key={outfit.feedback?.after.item_id||'current'} value={draft.top_requirement}><TopRequirementControl value={draft.top_requirement} info={topInfo} hasBoard={!!rows.length}
      locked={rows.some(i=>i.slot==='top'&&(i.locked||i.item_id===s.anchor))}
      disabled={s.busy||changed||outfit.recoveryRequired||!app.s.preferencesReady}
      onChange={value=>{outfit.setTopRequirement(value);setDraft(c=>({...c,top_requirement:value}));app.dispatch({type:'controls',value:{top_requirement:value}});}}
      onAlternatives={()=>{swapButton.current=document.activeElement instanceof HTMLButtonElement?document.activeElement:null;void outfit.swap('top');}}/></TopConditionPanel></div>
    {s.swap&&<section ref={alternatives} tabIndex={-1} aria-label="다음 교체 대안" className="swap-alternatives"><header className="section-heading"><h3>다음 교체 대안 · {SLOTS[s.swap.swap_slot]}</h3><button onClick={closeAlternatives}>대안 닫기</button></header><SwapStyleNote response={s.swap}/>{!s.swap.alternatives.length&&<p>{emptySwap}</p>}<div className="alternative-grid">{s.swap.alternatives.map(item=><Product key={item.item_id} item={item} app={app} reference={s.swap!.request_id}><SwapStyleBadge item={item}/><p>교체 후 {money(item.set_total_price!)}<br/>차액 {item.delta_price!>0?'+':''}{money(item.delta_price!)}</p><button className="primary" disabled={s.busy||rows.some(r=>r.item_id===item.item_id)} onClick={()=>outfit.replace(item)}>{rows.some(r=>r.item_id===item.item_id)?'현재 적용된 상품':'이 옷으로 교체'}</button></Product>)}</div><button disabled={s.busy||!s.swap.alternatives.length} onClick={()=>void outfit.swap(s.swap!.swap_slot)}>다른 대안 더 보기</button></section>}
    <div ref={review} tabIndex={-1} className="outfit-review" aria-label="변경 결과·경고·저장">
    {outfit.feedback&&<SwapChange value={outfit.feedback} rows={rows}/>}
    <div className="outfit-before-save">
    {info&&!rows.some(i=>i.slot==='top')&&<div className="missing-top"><strong>이 조합에는 상의가 없어요.</strong><p>{rows.filter(i=>!i.locked&&i.item_id!==s.anchor).map(i=>i.slot?SLOTS[i.slot]:'옷').join(' · ')||'고정 상품 외의 옷'}를 확인하거나 다른 세트·예산을 골라 보세요.</p>{draft.include_outer!=='no'&&!rows.some(i=>i.slot==='outer'&&(i.locked||i.item_id===s.anchor))&&<button onClick={()=>request({include_outer:'no'})}>아우터 제외하고 다시 찾기</button>}</div>}
    {!draft.top_requirement&&<SeasonNotice info={board?.season_context} rows={rows} onBudget={amount=>request({budget:amount})} showAnchor={!rows.some(r=>r.season_registration)} showBasis={false}/>}
    <OutfitSeasonConflicts rows={rows} anchor={s.anchor} disabled={s.busy||changed||!app.s.preferencesReady} keep={()=>request()} find={back}/>
    </div>
    <div ref={summary} className="outfit-summary" aria-live="polite">
      {info&&rows.filter(i=>i.locked||i.item_id===s.anchor).map(i=><p className="fixed-summary" key={i.item_id}><strong>고정한 옷</strong> · {i.name} · {money(i.price)}</p>)}
      {info&&<OutfitAmount rows={rows} budget={board!.budget} changed={!!outfit.feedback}/>}
      {info&&MEMBER_MODE&&<SaveOutfit outfit={outfit} disabled={s.busy||!!s.error||changed||outfit.recoveryRequired} open={()=>openCloset?.()}/>}
      {info&&complete&&<button className="primary complete-outfit" disabled={s.busy||!!s.error||typeof info.set_total_price!=='number'} onClick={complete}>완료 화면에서 보기 →</button>}
    </div>
    </div>
    <div className="outfit-settings"><label className="budget-label">코디 예산 <input aria-label="코디 예산" type="number" min={MIN_BUDGET} step="1000" value={draft.budget} onChange={e=>update({budget:Math.max(MIN_BUDGET,Number(e.target.value))})}/>원<small>코디에 포함된 옷의 합계</small></label>
      <details><summary>계절 · 아우터 · 세트 수</summary><div className="outfit-options"><label>계절<select aria-label="계절" value={draft.season} onChange={e=>update({season:e.target.value})}>{[['','전체'],['spring','봄'],['summer','여름'],['fall','가을'],['winter','겨울']].map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label><label>아우터<select aria-label="아우터" value={draft.include_outer} onChange={e=>update({include_outer:e.target.value})}><option value="auto">자동</option><option value="yes">포함</option><option value="no">제외</option></select></label><label>세트 수<input aria-label="세트 수" type="number" min="1" max={MAX_SETS} value={draft.set_count} onChange={e=>update({set_count:Math.max(1,Math.min(MAX_SETS,Number(e.target.value)))})}/></label></div></details>
      {changed&&<p className="notice">설정이 바뀌었어요. 현재 코디는 {SEASONS[s.controls.season]||'계절 전체'} 조건이에요. 아래 버튼으로 새 코디를 받은 뒤 옷을 교체해 주세요.</p>}
      <button className="primary" disabled={s.busy||!app.s.preferencesReady||app.s.preferenceRevision!==app.s.confirmedRevision} onClick={()=>request()}>{board?'새 설정으로 코디 받기':s.anchor?'고른 옷으로 코디 받기':'옷을 고르지 않고 코디 받기'}</button>
      {s.anchor&&<button onClick={()=>{void generate(undefined,draft);}}>고정 해제하고 코디 받기</button>}
    </div>

    {!board&&!s.busy&&!s.error&&<div className="outfit-empty"><span aria-hidden="true">＋</span><h3>마음에 드는 옷이 있나요?</h3><p>상품의 ‘이 옷으로 코디’를 누르거나<br/>예산만 정해 코디를 받아 보세요.</p></div>}
    {s.busy&&<p role="status" className="loading">코디를 확인하고 있어요…</p>}{s.error&&<div className="error" role="alert">{s.error}{outfit.recoveryRequired&&<p>현재 고정 상품과 합계는 보관했어요. 교체는 완료되지 않았어요.</p>}<button disabled={s.busy||!reselectNeeded&&!refreshNeeded&&!app.s.preferencesReady} onClick={recover}>{reselectNeeded?'상품 찾기에서 다른 옷 고르기':refreshNeeded?'최신 사용자 설정 불러오기':outfit.recoveryRequired?'같은 고정 상품으로 코디 다시 요청':'코디 다시 요청'}</button></div>}{s.notice&&<p role="status" className="notice">{s.notice}</p>}
    {board?.budget_shortfall&&<div className="notice">고른 옷을 포함하려면 최소 {money(board.budget_shortfall.min_required)}이 필요해요.<button onClick={()=>request({budget:board.budget_shortfall!.min_required})}>최소 예산으로 다시 찾기</button></div>}
    {board&&!rows.length&&!board.budget_shortfall&&!board.outfit_context&&<p className="empty">조건에 맞는 코디가 없어요. 예산이나 아우터 조건을 바꿔 다시 요청해 주세요.</p>}
    <OutfitCompletionNotice info={board?.outfit_context} onNoOuter={()=>request({include_outer:'no'})} onSearch={back}/>

    {board?.applied_style?<OutfitStyleSummary style={board.applied_style} rows={rows} anchor={s.anchor} options={app.s.styleOptions} changed={changed}>{evidence}</OutfitStyleSummary>:info&&<details><summary>코디 추천 이유</summary>{evidence}</details>}
  </section>;
}
