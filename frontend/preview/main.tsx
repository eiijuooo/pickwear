import React,{useState} from 'react';
import {createRoot} from 'react-dom/client';
import {APP_NAME} from '../src/config';
import {money,discountPercent} from '../src/Card';
import {searchGuidance} from '../src/searchGuidance';
import {TracePanel} from '../src/TracePanel';
import type {Item,SearchResponse,OutfitResponse,SwapResponse,Persona} from '../src/types';
import './preview.css';

type Fixtures={catalog:string;captured:string;cases:Record<string,SearchResponse>;tastes:Record<string,SearchResponse>;
  personas:Persona[];board:OutfitResponse;swap:SwapResponse;sourceFiles:Record<string,string>;anchor:string};
const variants={a:{name:'상품 먼저',lead:'옷을 먼저 보고, 필요할 때 조건을 확인해요.',note:'넓은 상품 목록 · 짧은 취향 표시 · 접힌 조건'},
  b:{name:'조건 한눈에',lead:'이번 결과에 무엇이 반영됐는지 확인해요.',note:'필수 조건과 순위 신호 구분 · 두 줄 안내'},
  c:{name:'취향 비교',lead:'같은 옷을 다른 기준으로 비교해요.',note:'취향 선택을 앞에 · 상품별 비교 근거'}};
const params=new URLSearchParams(location.search);
const initial=(params.get('variant')||'a') as keyof typeof variants;
const safeVariant=initial in variants?initial:'a';
const observedCases=[['photo','사진'],['text-cache','텍스트'],['combined','사진 + 텍스트'],['conditions','가격 조건']] as const;

function App({data}:{data:Fixtures}){
  const [variant,setVariant]=useState(safeVariant),[screen,setScreen]=useState(params.get('screen')==='board'?'board':'find');
  const [which,setWhich]=useState('photo'),[order,setOrder]=useState('personal'),[taste,setTaste]=useState('value');
  const [drawer,setDrawer]=useState(false),[setIndex,setSetIndex]=useState(0),[showSwap,setShowSwap]=useState(false),[replacement,setReplacement]=useState<Item>();
  const [errorPreview,setErrorPreview]=useState(false),[query,setQuery]=useState('');
  const current=which==='photo'?data.tastes[taste]:data.cases[which];
  const items=(order==='similarity'?current.similarity_results:current.personalized_results)||[];
  const persona=data.personas.find(p=>p.key===taste)!;
  const g=searchGuidance(current),rows=data.board.sets[setIndex];
  const displayed=rows.map(r=>r.slot==='top'&&replacement?replacement:r);
  const total=replacement?.set_total_price??rows[0].set_total_price!;
  const v=variants[variant];
  function chooseVariant(k:keyof typeof variants){setVariant(k);const u=new URL(location.href);u.searchParams.set('variant',k);history.replaceState(null,'',u);}
  function conditions(){return <>
    <div className="condition-row"><b>필수 조건</b><span>{g.filters.join(' · ')||'추가 조건 없음'}</span></div>
    <div className="condition-row"><b>순위에 반영</b><span>{g.ranking.join(' · ')||'별도 속성 가산 없음'}</span></div>
    {g.fallback&&<p className="guidance-note">{g.fallback}</p>}
    {g.photoOmitted&&<p>사진은 반영되지 않았어요. 검색어로 찾은 결과예요.</p>}
    {g.residual&&<p className="guidance-note">별도 해석 안 됨: “{g.residual}”</p>}
    {g.relaxed&&<p>완화한 조건: {g.relaxed}</p>}
    {g.textVectorUsed&&<small>문장 전체를 유사도 검색에 사용한 기록입니다.</small>}
  </>;}
  function tasteButtons(){return <div className="taste-choices">{Object.keys(data.tastes).map(k=><button key={k} aria-pressed={taste===k}
    onClick={()=>{setWhich('photo');setTaste(k);setOrder('personal');}}>{data.personas.find(p=>p.key===k)?.name} <small>100%</small></button>)}</div>;}
  function card(item:Item,i:number,board=false){return <article className="preview-card" key={item.item_id} data-item-id={item.item_id}>
    <div className="product-photo"><img src={'/preview-assets/'+item.item_id+'.image'} alt={item.name} loading={i<4?'eager':'lazy'}/>
      {board?(item.locked&&<span className="badge">고정한 옷</span>):<span className="position">{i+1}</span>}</div>
    <div className="card-content"><small className="brand-name">{item.brand}</small><h3 title={item.name}>{item.name}</h3>
      <div className="price"><strong>{money(item.price)}</strong>{typeof item.discount_rate==='number'&&item.discount_rate>0&&<span>{discountPercent(item.discount_rate)} 할인</span>}</div>
      <small className="checked">가격 확인 {item.price_checked_at?new Date(item.price_checked_at).toLocaleDateString('ko-KR'):'정보 없음'}</small>
      {variant==='c'&&item.personal_components&&<p className="preference-proof">후보 내 취향 점수 <b>{item.personal_components.persona_norm?.toFixed(3)??'미제공'}</b></p>}
      <details className="card-details"><summary>점수와 추천 근거</summary><p>서버가 반환한 값 · 소재 품질 실측 아님</p><pre>{JSON.stringify({score:item.score,personal:item.personal_components,combined:item.combined_components,set:item.set_score},null,2)}</pre></details>
      {board?<button disabled={!!item.locked||setIndex!==0||item.slot!=='top'} onClick={()=>setShowSwap(true)}>{item.locked?'고정 유지':item.slot==='top'?'다른 상의 보기':'아우터 대안 · 기록 없음'}</button>
        :<button className="card-action" disabled={item.item_id!==data.anchor} onClick={()=>{setScreen('board');setSetIndex(0);setReplacement(undefined);setShowSwap(false);window.scrollTo(0,0);}}>이 옷으로 코디 {item.item_id===data.anchor?'↗':'· 기록 없음'}</button>}
    </div></article>;}
  return <div className={'variant-'+variant}>
    <div className="preview-toolbar"><div><strong>디자인 비교</strong><span>검수 응답 재생 · 실제 검색·저장은 실행하지 않습니다</span></div>
      <div className="variant-tabs">{Object.entries(variants).map(([k,x])=><button key={k} aria-pressed={variant===k} onClick={()=>chooseVariant(k as keyof typeof variants)}>{k.toUpperCase()} {x.name}</button>)}</div>
      <details className="preview-settings"><summary>비교 설정</summary><label>화면 표본 <select value={which} onChange={e=>{setWhich(e.target.value);setErrorPreview(false);}}>{observedCases.map(([k,n])=><option value={k} key={k}>{n}</option>)}</select></label><button onClick={()=>setErrorPreview(!errorPreview)}>사진 오류 안내 보기</button><small>2026-11-24 격리 검수 기록 · {data.catalog}. 임의 검색/다른 상품 코디는 실행하지 않아요.</small></details>
    </div>
    <header><div className="header-inner"><a className="brand" href={'/?variant='+variant}>{APP_NAME}</a>
      <div className="search-field"><span>⌕</span><input aria-label="찾고 싶은 옷" value={query} placeholder={which==='photo'?'사진으로 비슷한 옷 찾기':'카키 바지 주말 산책'} onChange={e=>setQuery(e.target.value)}/><button onClick={()=>{setWhich('text-cache');setScreen('find');}}>검수 결과 보기</button></div>
      <button className="header-taste" onClick={()=>setDrawer(true)}>취향 바꾸기</button></div></header>
    <main><nav className="screen-tabs"><button aria-current={screen==='find'?'page':undefined} onClick={()=>setScreen('find')}>옷 찾기</button><button aria-current={screen==='board'?'page':undefined} onClick={()=>setScreen('board')}>코디 보드</button></nav>
      {screen==='find'?<>
        <div className="heading"><div><p className="eyebrow">{v.lead}</p><h1>{which==='photo'?'사진과 비슷한 옷':which==='combined'?'사진과 검색어로 찾은 옷':'검색어로 찾은 옷'} <span>{errorPreview?'검색 중단':`${items.length}개`}</span></h1></div>
          <div className="sort"><button aria-pressed={order==='similarity'} onClick={()=>setOrder('similarity')}>유사도순</button><button aria-pressed={order==='personal'} onClick={()=>setOrder('personal')}>개인화순</button></div></div>
        {errorPreview?<div role="alert" className="photo-error"><strong>사진 검색 이용 한도에 도달했어요.</strong><p>사진을 빼고 검색어로 계속 찾을 수 있어요.</p><button onClick={()=>{setErrorPreview(false);setWhich('keyword');document.querySelector<HTMLInputElement>('[aria-label="찾고 싶은 옷"]')?.focus();}}>사진 빼고 검색어 입력</button><small>한도 소진 검수 상황을 재생한 안내입니다.</small></div>:null}
        {!errorPreview&&<><div className="context-area">
          <section className="taste-summary"><div><span>{order==='similarity'?'개인화순에 사용할 취향':'현재 결과의 취향'}</span><strong>{which==='photo'?persona.name:data.personas.find(p=>p.key==='value')?.name} 100%</strong><small>저장 완료 · 검수 당시 상태</small></div><button onClick={()=>setDrawer(true)}>취향 바꾸기 ↗</button>{variant==='c'&&tasteButtons()}</section>
          {variant==='a'?<details className="conditions"><summary>검색에 사용한 조건 보기</summary>{conditions()}</details>:<section className="conditions"><div className="conditions-title">이번 검색에 사용한 조건</div>{conditions()}</section>}
        </div>
        {variant==='c'&&<p className="compare-note">같은 후보를 다른 취향으로 비교해요.</p>}
        <div className="result-layout"><section className="product-grid" aria-label="검색 상품">{items.map((item,i)=>card(item,i))}</section>
          <aside className="support"><details><summary>상세 처리 기록</summary><TracePanel meta={current}/></details><p>가격은 확인 시점 기준이에요. 구매 전 판매처에서 최종 가격을 확인해 주세요.</p></aside></div></>}
      </>:<>
        <div className="heading"><div><p className="eyebrow">고른 바지를 유지하고, 다른 옷을 비교해요.</p><h1>고른 옷으로 만든 코디</h1></div><button onClick={()=>setScreen('find')}>옷 찾기로</button></div>
        <section className="budget"><div><span>코디 예산</span><strong>{money(total)} <small>/ {money(data.board.budget)}</small></strong></div><span>남은 금액 {money(data.board.budget-total)}</span><progress max={data.board.budget} value={total}/><small>{data.personas.find(p=>p.key==='value')?.name} 100% · 남성·레귤러 조건의 검수 코디입니다. 합계·교체 차액은 서버 응답을 재생합니다.</small></section>
        <div className="set-tabs">{data.board.sets.map((r,i)=><button key={i} aria-pressed={setIndex===i} onClick={()=>{setSetIndex(i);setReplacement(undefined);setShowSwap(false);}}><b>{i+1}안</b> {money(r[0].set_total_price!)}</button>)}</div>
        <div className="board-grid">{displayed.map((item,i)=>card(item,i,true))}</div>
        {showSwap&&setIndex===0&&<section className="swaps"><h2>상의 교체 대안</h2><p>고정 바지는 그대로예요. 검수한 1안의 대안만 재생합니다.</p><div className="alternatives">{data.swap.alternatives.map(item=><article key={item.item_id}><img src={'/preview-assets/'+item.item_id+'.image'} alt={item.name}/><h3>{item.name}</h3><strong>{money(item.price)}</strong><p>교체 후 {money(item.set_total_price!)} · 차이 {money(item.delta_price!)}</p><button onClick={()=>{setReplacement({...item,slot:'top',locked:false});setShowSwap(false);}}>이 상의로 교체</button></article>)}</div></section>}
        <details className="board-trace"><summary>세트 점수·처리 기록</summary><p>세트 점수 {replacement?.set_score??rows[0].set_score}</p><TracePanel meta={replacement?data.swap:data.board}/></details>
      </>}
      <footer>{APP_NAME} · 같은 상품·취향·검수 응답으로 비교하는 미리보기 · {v.note}</footer>
    </main>
    {drawer&&<div className="backdrop" onClick={()=>setDrawer(false)}><section className="drawer" role="dialog" aria-modal="true" aria-label="취향 비교" onClick={e=>e.stopPropagation()}><button className="close" onClick={()=>setDrawer(false)}>닫기 ×</button><h2>어떤 기준으로 비교할까요?</h2><p>검수된 두 취향의 결과를 비교해요.</p>{tasteButtons()}<small>저장된 검수 응답을 전환합니다. 실제 취향 저장이나 AI 호출은 없어요.</small><details><summary>전체 취향 종류 보기</summary>{data.personas.map(p=><p key={p.key}><b>{p.name}</b> · {p.description}</p>)}</details></section></div>}
  </div>;
}
fetch('/data.json').then(r=>r.json()).then(data=>createRoot(document.getElementById('root')!).render(<App data={data}/>)).catch(()=>{document.body.textContent='검수 데이터 파일을 불러오지 못했어요.';});
