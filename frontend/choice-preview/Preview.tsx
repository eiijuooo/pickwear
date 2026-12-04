import {useEffect,useRef,useState} from 'react';
import {APP_NAME} from '../src/config';
import {searchGuidance} from '../src/searchGuidance';
import type {Item} from '../src/types';
import {Shell} from './Shell';
import {money,image,queryExample,storedTaste,record,sleep,SAVE_DELAY} from './types';
import type {Fixtures,Taste} from './types';
import {PhotoPicker,isOriginal} from './PhotoPicker';

export function Preview({data,variant}:{data:Fixtures;variant:'a'|'b'}) {
  const key='choice-taste:'+variant;
  const [taste,setTaste]=useState<Taste>(()=>storedTaste(key)),[draft,setDraft]=useState(taste);
  const [saved,setSaved]=useState(localStorage.getItem(key)?'저장된 취향':'비교 시작 취향'),[drawer,setDrawer]=useState(false);
  const [mode,setMode]=useState<'photo'|'keyword'>('photo'),[query,setQuery]=useState(''),[error,setError]=useState('');
  const [ready,setReady]=useState(false),[photo,setPhoto]=useState<File>(),[photoValid,setPhotoValid]=useState(false),[photoChecking,setPhotoChecking]=useState(false);
  const photoRevision=useRef(0);
  const [order,setOrder]=useState<'similarity'|'personal'>('similarity'),[compare,setCompare]=useState<string[]>([]);
  const [anchor,setAnchor]=useState<string>(),[setIndex,setSetIndex]=useState(0),[swap,setSwap]=useState(false),[replacement,setReplacement]=useState<Item>();
  const [outerMode,setOuterMode]=useState<'auto'|'no'>('auto'),[swapSlot,setSwapSlot]=useState<'top'|'outer'>('top');
  const [delta,setDelta]=useState<{old:Item;next:Item}>(),[busy,setBusy]=useState(false),[saveFail,setSaveFail]=useState(false);
  const input=useRef<HTMLInputElement>(null);
  const body=mode==='photo'?data.tastes[taste]:data.keywordTastes[taste];
  const rows=(order==='similarity'?body.similarity_results:body.personalized_results)?.slice(0,12)||[];
  const guidance=searchGuidance(body), persona=data.personas.find(x=>x.key===taste)!;
  const snapshot=anchor?(outerMode==='no'?data.noOuterBoards?.[taste]?.[anchor]:data.boards[taste][anchor]):undefined;
  const selected=snapshot?.board.sets[setIndex]||[];
  const displayed:Item[]=selected.map(r=>!replacement?r:r.slot===swapSlot?{...replacement,slot:swapSlot,locked:false}:
    {...r,set_score:replacement.set_score,set_total_price:replacement.set_total_price});
  const total=replacement?.set_total_price??selected[0]?.set_total_price;
  const swapResponse=swapSlot==='top'?snapshot?.swaps[setIndex]:anchor?data.boardExtras?.[taste][anchor]?.[setIndex]?.[swapSlot]:undefined;
  const alternatives=swapResponse?.alternatives||[];
  const swapLabel=swapSlot==='top'?'상의':'아우터';
  useEffect(()=>{if(delta)document.querySelector('.choice-change')?.scrollIntoView({block:'start'});},[delta]);
  useEffect(()=>{if(swap)document.getElementById('swap-list')?.scrollIntoView({block:'start'});},[swap]);
  function resetBoard(){setSetIndex(0);setReplacement(undefined);setSwap(false);setDelta(undefined);setSwapSlot('top');}
  function clearSearch(){setReady(false);setError('');setAnchor(undefined);resetBoard();setCompare([]);}
  async function choosePhoto(file:File){
    const revision=++photoRevision.current;clearSearch();setPhoto(file);setPhotoValid(false);setPhotoChecking(true);
    try{const valid=await isOriginal(file,data.original_sha256);if(revision===photoRevision.current)setPhotoValid(valid);}
    catch{if(revision===photoRevision.current)setError('사진을 읽지 못했어요. 다시 선택해 주세요.');}
    finally{if(revision===photoRevision.current)setPhotoChecking(false);}
    record(variant,'photo_selected',{name:file.name});
  }
  async function save(){if(busy)return;setBusy(true);setSaved('저장 중…');await sleep(SAVE_DELAY);
    if(saveFail){setSaved('저장 실패 · 다시 저장해 주세요');record(variant,'save_failed');}
    else{localStorage.setItem(key,draft);setTaste(draft);setSaved('저장 완료');resetBoard();record(variant,'taste_saved',{taste:draft});}
    setBusy(false);
  }
  function search(){clearSearch();record(variant,'search_submit');
    if(photo){
      if(!photoValid||query.trim()){setError('이 사진·검색어 조합은 재생 자료에 없어요. 제공된 사진만 선택하고 검색어를 비워 주세요.');return;}
      setMode('photo');setReady(true);record(variant,'search_replayed',{mode:'photo'});return;
    }
    if(query.trim()!==queryExample){setError('이 미리보기에는 이 검색어의 응답이 없어요. 제공된 검색어로 비교해 주세요.');return;}
    setMode('keyword');setReady(true);setError('');record(variant,'keyword_return');
  }
  function conditions(){return <><p><b>필수 조건</b> {guidance.known?guidance.filters.join(' · ')||'추가 조건 없음':'구분 정보 없음'}</p>
    <p><b>순위에 반영</b> {guidance.ranking.join(' · ')||'별도 속성 가산 없음'}</p>
    {guidance.fallback&&<p>{guidance.fallback}</p>}{guidance.residual&&<p>별도 해석 안 됨: {guidance.residual}</p>}
    {guidance.relaxed&&<p>완화: {guidance.relaxed}</p>}{guidance.photoOmitted&&<p>이 결과에는 사진이 반영되지 않았어요.</p>}
    {guidance.textVectorUsed&&<p>문장 전체도 유사도 검색에 사용했어요.</p>}</>;}
  function card(item:Item,i:number,board=false){return <article className="choice-card" data-item-id={item.item_id} key={item.item_id}>
    <div className="choice-photo"><img src={image(item)} alt={item.name} loading={i<4?'eager':'lazy'}/>{item.locked?<b className="tag">고정한 바지</b>:!board&&<b className="rank">{i+1}</b>}</div>
    <div className="choice-card-body"><small>{item.brand}</small><h3>{item.name}</h3><div className="choice-price"><strong>{money(item.price)}</strong><span>{Number(item.discount_rate)>0?Math.round(Number(item.discount_rate)*100)+'% 할인':''}</span></div>
      <small>가격 확인 {item.price_checked_at?.slice(0,10)||'정보 없음'}</small>
      <details><summary>점수·근거</summary><pre>{JSON.stringify({personal:item.personal_components,score:item.score,set_score:item.set_score},null,2)}</pre><small>서버 반환/운영 함수 계산값 · 실제 소재 품질 측정 아님</small></details>
      {board?!item.locked&&(item.slot==='top'||(anchor&&item.slot==='outer'&&data.boardExtras?.[taste][anchor]?.[setIndex]?.outer))&&<button disabled={!!replacement} onClick={()=>{setSwapSlot(item.slot==='outer'?'outer':'top');setSwap(true);record(variant,'open_swap',{slot:item.slot});}}>{replacement?'교체 완료':item.slot==='outer'?'아우터 바꾸기':'상의 바꾸기'}</button>:<>
        {variant==='a'&&<button aria-pressed={compare.includes(item.item_id)} onClick={()=>setCompare(compare.includes(item.item_id)?compare.filter(k=>k!==item.item_id):[...compare.slice(-1),item.item_id])}>비교 담기</button>}
        <button className="choice-primary" onClick={()=>{setAnchor(item.item_id);setOuterMode('auto');resetBoard();record(variant,'anchor_pick',{item:item.item_id});window.scrollTo(0,0);}}>이 바지로 코디 만들기</button></>}
    </div></article>;}
  return <Shell variant={variant}><div className={'choice-app variant-'+variant}>
    <header className="choice-header"><a className="choice-brand" href={'/?variant='+variant}>{APP_NAME}</a><div className="choice-search"><input ref={input} aria-label="찾고 싶은 옷" placeholder={queryExample} value={query} onChange={e=>{clearSearch();setQuery(e.target.value);}} onKeyDown={e=>{if(e.key==='Enter'&&!photoChecking)search();}}/><button disabled={photoChecking} onClick={search}>검색</button></div><button onClick={()=>{setDraft(taste);setDrawer(true);record(variant,'taste_open');}}>취향 바꾸기</button></header>
    <main className="choice-main">
      <nav className="choice-nav"><button aria-current={!anchor?'page':undefined} onClick={()=>{setAnchor(undefined);setReplacement(undefined);}}>옷 찾기</button><span>→</span><span>고른 옷으로 코디</span></nav>
      {!anchor?<>
        {!ready&&!error&&<PhotoPicker choose={f=>void choosePhoto(f)} name={photo?.name} onError={setError}/>}
        {photo&&!ready&&!error&&<div className="choice-start"><span>{photoChecking?'사진 확인 중…':'사진을 선택했어요.'}</span><button className="choice-primary" disabled={photoChecking} onClick={search}>선택한 사진 검색</button><button onClick={()=>{photoRevision.current++;setPhoto(undefined);setPhotoChecking(false);clearSearch();}}>사진 제거</button></div>}
        {variant==='b'&&<div className="choice-next"><b>{ready?'1. 마음에 드는 바지를 골라 주세요':'사진을 선택하고 검색해 보세요'}</b><span>{ready?'고른 바지는 그대로 두고 상의를 바꿔 볼 수 있어요.':'검색 뒤 후보를 비교하고 고른 옷으로 코디를 이어 갑니다.'}</span></div>}
        {(ready||error)&&<>
        <div className="choice-heading"><div className="photo-title">{mode==='photo'&&<img src="/original.png" alt="검색 원본"/>}<div><small>{mode==='photo'?'원본 사진과 비교':'검색어로 찾은 옷'}</small><h1>{mode==='photo'?'비슷한 바지 찾기':'검색 결과'}</h1></div></div><div className="choice-sort"><button aria-pressed={order==='similarity'} onClick={()=>{setOrder('similarity');record(variant,'sort',{order:'similarity'});}}>유사도순</button><button aria-pressed={order==='personal'} onClick={()=>{setOrder('personal');record(variant,'sort',{order:'personal'});}}>개인화순</button></div></div>
        <div className="choice-context"><span>{order==='similarity'?'개인화순에 사용할 취향':'적용 취향'} · <b>{persona.name} 100%</b></span><small role="status">{saved}</small>{variant==='b'&&<button onClick={()=>{setDraft(taste);setDrawer(true);}}>비교 기준 바꾸기</button>}
          {ready&&!error&&<details><summary>적용 조건</summary>{conditions()}</details>}</div>
        {error?<div role="alert" className="choice-error"><strong>{error}</strong><button onClick={()=>{photoRevision.current++;setPhoto(undefined);setPhotoChecking(false);clearSearch();setMode('keyword');input.current?.focus();record(variant,'remove_photo');}}>사진 빼고 검색어 입력</button></div>:<>
          {variant==='a'&&compare.length>0&&<section className="choice-comparison"><h2>고른 후보 비교</h2><div>{compare.map(id=>{const r=rows.find(x=>x.item_id===id)!;return <article key={id}><img src={image(r)} alt={r.name}/><strong>{r.name}</strong><b>{money(r.price)}</b><span>{Math.round(Number(r.discount_rate)*100)}% 할인</span><small>취향 점수 {r.personal_components?.persona_norm?.toFixed(3)??'미제공'}</small></article>;})}</div><p>가격·할인·취향 점수의 차이입니다. 원단의 실제 품질 비교는 아닙니다.</p></section>}
          <section className="choice-grid" aria-label="검색 상품">{rows.map((r,i)=>card(r,i))}</section>
          <details className="choice-trace"><summary>상세 처리 기록</summary><pre>{JSON.stringify(body.trace,null,2)}</pre></details></>}
        </>}
        {!ready&&!photo&&!error&&<p className="choice-empty-start">아직 검색하지 않았어요. 사진을 선택하거나 검색어를 입력해 주세요.</p>}
      </>:<>
        {variant==='b'&&<div className="choice-next"><b>{selected.some(r=>r.slot==='top')?'2. 바지는 고정됐어요. 상의를 바꿔 보세요':'2. 고정한 바지와 가능한 조합을 확인해 주세요'}</b><span>교체 전후 옷과 금액을 확인할 수 있어요.</span></div>}
        <h1>고른 바지로 만든 코디</h1><p>고정한 옷은 유지하고 다른 칸을 비교해요.</p>
        {snapshot?.board.budget_shortfall?<div className="choice-error">예산이 부족해요. 최소 {money(snapshot.board.budget_shortfall.min_required)}이 필요합니다. <button onClick={()=>setAnchor(undefined)}>다른 바지 고르기</button><small>예산 변경은 이 미리보기 기록에 포함되지 않았어요.</small></div>:<>
          <div className="choice-budget"><div><small>코디 예산 {money(snapshot?.board.budget||200000)}</small><strong data-testid="board-total">{typeof total==='number'?money(total):'합계 미제공'}</strong></div><span>남은 금액 {typeof total==='number'?money((snapshot?.board.budget||200000)-total):'미제공'}</span><small>{persona.name} 100% · 계절 전체 · 오프라인 계산 재생</small></div>
          <div className="choice-sets">{snapshot?.board.sets.map((s,i)=><button key={i} aria-pressed={i===setIndex} onClick={()=>{setSetIndex(i);setReplacement(undefined);setSwap(false);setDelta(undefined);}}>{i+1}안 · {money(s[0].set_total_price!)}</button>)}</div>
          {!!selected.length&&!selected.some(r=>r.slot==='top')&&<div role="status" className="choice-error"><span>이 세트에는 상의가 없어요. 지금 바꿀 수 있는 옷은 아우터입니다. 위의 다른 세트를 고르거나 상의가 있는 조건을 확인해 주세요.</span>{anchor&&data.noOuterBoards?.[taste]?.[anchor]&&<button onClick={()=>{setOuterMode('no');resetBoard();record(variant,'outer_excluded');}}>상의가 있는 조합 보기 · 아우터 제외</button>}<button onClick={()=>{setAnchor(undefined);resetBoard();}}>다른 바지 고르기</button></div>}
          {outerMode==='no'&&<p role="status">아우터 제외 조건 · 같은 고정 바지와 예산입니다. <button onClick={()=>{setOuterMode('auto');resetBoard();}}>아우터 자동 조건으로 돌아가기</button></p>}
          {delta&&<div className="choice-change" role="status"><b>{swapLabel} 교체 완료 · 바지는 그대로</b><span>{delta.old.name} → {delta.next.name}</span><span>{money(delta.old.price)} → {money(delta.next.price)} · 차액 {money(delta.next.delta_price!)}</span><span>합계 {money(selected[0].set_total_price!)} → {money(delta.next.set_total_price!)} · 남은 금액 {money(snapshot!.board.budget-delta.next.set_total_price!)}</span><button onClick={()=>{setReplacement(undefined);setDelta(undefined);setSwap(false);}}>원래 세트로 돌아가 다시 비교</button></div>}
          <section className="choice-board">{displayed.map((r,i)=>card(r,i,true))}</section>
          {swap&&<section id="swap-list" className="choice-swaps"><h2>{swapLabel} 교체 대안</h2><small>현재 {setIndex+1}안에서 계산한 대안입니다.</small><div>{alternatives.map(r=><article key={r.item_id}><img src={image(r)} alt={r.name}/><h3>{r.name}</h3><b>{money(r.price)}</b><p>교체 후 {money(r.set_total_price!)}<br/>차액 {money(r.delta_price!)}</p><button onClick={()=>{setReplacement({...r,slot:swapSlot});setDelta({old:selected.find(x=>x.slot===swapSlot)!,next:r});setSwap(false);record(variant,'swap_chosen',{id:r.item_id,total:r.set_total_price,slot:swapSlot});}}>이 {swapLabel}로 교체</button></article>)}</div>{!alternatives.length&&<p>이 조건에서 더 보여 줄 대안이 없어요.</p>}</section>}
          <details className="choice-trace"><summary>세트 점수·처리 기록</summary><pre>{JSON.stringify({score:replacement?.set_score??selected[0]?.set_score,trace:replacement?swapResponse?.trace:snapshot?.board.trace},null,2)}</pre></details>
        </>}
      </>}
      <details className="choice-sim"><summary>검수용 재생 설정</summary><button onClick={()=>{setAnchor(undefined);setError('사진 검색 이용 한도에 도달했어요. 검색어로 계속 찾을 수 있어요.');setMode('photo');}}>사진 한도 오류 표본</button><label><input type="checkbox" checked={saveFail} onChange={e=>setSaveFail(e.target.checked)}/> 저장 실패 표본</label><small>실제 장애를 발생시키지 않습니다.</small></details>
    </main>
    {drawer&&<div className="choice-backdrop"><section role="dialog" aria-label="취향 조절" className="choice-drawer"><button onClick={()=>setDrawer(false)}>닫기 ×</button><h2>어떤 기준으로 비교할까요?</h2><p>같은 후보에서 비교할 두 취향을 준비했어요.</p>{(['value','quality'] as Taste[]).map(t=><button className="taste-option" key={t} aria-pressed={draft===t} onClick={()=>setDraft(t)}><strong>{data.personas.find(p=>p.key===t)?.name} 100%</strong><small>{data.personas.find(p=>p.key===t)?.description}</small></button>)}<p role="status">{saved}</p><button className="choice-primary" disabled={busy} onClick={()=>void save()}>{saved.startsWith('저장 실패')?'다시 저장':'저장하고 결과 갱신'}</button><small>화면 비교용 브라우저 저장입니다. 다른 비율·자유 입력 분석은 재생하지 않아요.</small></section></div>}
  </div></Shell>;
}
