import {useEffect,useRef,useState} from 'react';
import {APP_NAME} from '../config';
import {readImage} from '../api';
import {Latest,visibleItems,initialControls} from '../state';
import {useApp} from '../useApp';
import {useStyleApp} from '../useStyleApp';
import {StyleSettings} from './StyleSettings';
import {StyleResult} from './StyleResult';
const STYLE_MODE=import.meta.env.VITE_STYLE_V2==='1';
const useCustomerApp=STYLE_MODE?useStyleApp:useApp;
import {ResultPreferences} from '../SearchContext';
import {TracePanel,ServiceNotice} from '../TracePanel';
import {DevInfo} from '../DevInfo';
import {searchGuidance} from '../searchGuidance';
import {Settings} from './Settings';
import {Product} from './Product';
import {Conditions} from './Conditions';
import {NextOutfitConditions} from './NextOutfitConditions';
import {Compare} from './Compare';
import {OutfitPanel} from './OutfitPanel';
import {useOutfit} from './useOutfit';
import {Icon} from './Illustrations';
import {StepIndicator} from './StepIndicator';
import {Start} from './Start';
import {MemberHome} from './MemberHome';
import {MemberHeader,CustomerFooter} from './MemberHeader';
import {Completion} from './Completion';
import {loadJourney, saveJourney, markPage, type Resume, type Journey, type Page, type Selection} from './journeyStorage';
import {useStepNavigation} from './useStepNavigation';
import {readOrCreateCustomerId,isIdentityEvent} from './identity';
import './quality.css';
import './disclosure.css';
import {MEMBER_MODE} from '../memberSession';
import {Closet} from './Closet';
import {WishlistProvider,Wishlist} from './Wishlist';
const MAX_COMPARE=2;
export default function Customer() {
  const [identity,setIdentity]=useState(readOrCreateCustomerId);
  useEffect(()=>{const changed=(event:Event)=>{if(!isIdentityEvent(event))return;const next=readOrCreateCustomerId();setIdentity(previous=>{if(previous!==next)setBoot(b=>({...b,resume:undefined}));return next;});};
    window.addEventListener('storage',changed);window.addEventListener('customer-id-changed',changed);
    return()=>{window.removeEventListener('storage',changed);window.removeEventListener('customer-id-changed',changed);};},[]);
  const [boot,setBoot]=useState<{ready:boolean;user?:string;resume?:Resume}>({ready:false});
  useEffect(()=>{let live=true;const user=readOrCreateCustomerId();void loadJourney().then(resume=>{if(live)setBoot({ready:true,user,resume});});return()=>{live=false;};},[]);
  return boot.ready?<WishlistProvider key={identity}><CustomerFlow resume={boot.user===identity?boot.resume:undefined}/></WishlistProvider>:<div className="pickwear"><div className="app-shell"><p role="status">화면을 불러오고 있어요…</p></div></div>;
}
export function CustomerFlow({resume}:{resume?:Resume}) {
  const [page,setPage]=useState<Page>(resume?.page||'start'),[mobileBoard,setMobileBoard]=useState(false);
  const [closetOpen,setClosetOpen]=useState(false);
  const [wishOpen,setWishOpen]=useState(false);
  const app=useCustomerApp({enabled:page==='search',initial:resume?{controls:{...resume.controls,
    target_audience:initialControls.target_audience,fit_pref:initialControls.fit_pref,
    color_pref:initialControls.color_pref,price_pref:initialControls.price_pref,description:''},order:resume.order}:undefined}),{s,patch,dispatch}=app,outfit=useOutfit(app),items=visibleItems(s);
  const [query,setQuery]=useState(resume?.query||''),[photo,setPhoto]=useState(resume?.photo),[uploading,setUploading]=useState(false);
  const [searchOpen,setSearchOpen]=useState(true),focusSearch=useRef(false);
  const [comparing,setComparing]=useState(resume?.comparing||false),[selected,setSelected]=useState<string[]>(resume?.selected||[]),[compareNotice,setCompareNotice]=useState('');
  const [storageNotice,setStorageNotice]=useState('');
  const [selection,setSelection]=useState<Selection|undefined>(resume?.selection);
  const snapshot:Journey={controls:s.controls,order:s.order,query,photo,comparing,selected,selection};
  const snapshotRef=useRef(snapshot);snapshotRef.current=snapshot;
  const persist=()=>saveJourney(s.user,snapshotRef.current).catch(()=>{setStorageNotice('이 브라우저에서는 검색 화면을 기억하지 못했어요. 새로고침하면 1단계부터 시작해 주세요.');});
  const enter=async()=>{await persist();try{markPage(s.user,'search');}catch{}setMobileBoard(false);setPage('search');window.scrollTo({top:0,behavior:'instant'});};
  const navigation=useStepNavigation(s,enter);
  useEffect(()=>{if(s.preferencesReady&&page!=='start')void persist();},[s.controls,s.order,query,photo,comparing,selected,selection,s.preferencesReady,page]);
  const file=useRef<HTMLInputElement>(null),input=useRef<HTMLInputElement>(null),upload=useRef(new Latest()),results=useRef<HTMLElement>(null),compareButton=useRef<HTMLButtonElement>(null);
  const candidates=selected.map(id=>items.find(i=>i.item_id===id)).filter((x):x is NonNullable<typeof x>=>!!x);
  const photoOmitted=!!s.results&&(searchGuidance(s.results).photoOmitted||!!s.controls.image&&s.results.search_mode==='keyword');
  useEffect(()=>{if(s.results?.request_id&&(s.controls.query||s.controls.image)&&items.length&&!s.error)setSearchOpen(false);},[s.results?.request_id]);
  useEffect(()=>{if(s.error||s.results&&!items.length)setSearchOpen(true);},[s.error,s.results]);
  useEffect(()=>{if(searchOpen&&focusSearch.current){input.current?.focus();focusSearch.current=false;}},[searchOpen]);
  const editSearch=()=>{focusSearch.current=true;setSearchOpen(true);if(searchOpen){input.current?.focus();focusSearch.current=false;}};
  useEffect(()=>{document.title=APP_NAME+' · 맞춤 의류 탐색';},[]);
  useEffect(()=>()=>upload.current.cancel(),[]);
  useEffect(()=>{if(s.results){setSelected(ids=>{const remaining=ids.filter(id=>items.some(i=>i.item_id===id));if(remaining.length!==ids.length)setCompareNotice(`현재 검색 결과에 없는 상품 ${ids.length-remaining.length}개를 비교에서 뺐어요.`);return remaining;});}},[s.results]);
  const go=(p:Page)=>{setClosetOpen(false);setWishOpen(false);try{markPage(s.user,p);}catch{}setPage(p);window.scrollTo({top:0,behavior:'instant'});};
  const openCloset=()=>{setWishOpen(false);setClosetOpen(true);window.scrollTo({top:0,behavior:'instant'});};
  const openWishlist=()=>{setClosetOpen(false);setWishOpen(true);window.scrollTo({top:0,behavior:'instant'});};
  const finish=async(value:Selection)=>{outfit.invalidateAlternatives();setSelection(value);try{await saveJourney(s.user,{...snapshotRef.current,selection:value});}catch{setStorageNotice('이 브라우저에서는 선택을 기억하지 못했어요. 현재 화면에서 확인해 주세요.');}go('complete');};
  const submit=()=>{if(uploading)return;dispatch({type:'controls',value:{query:query.trim(),image:photo?.bytes,imageName:photo?.name}});patch({results:undefined,trace:undefined,error:'',errorCode:undefined,refresh:s.refresh+1});setMobileBoard(false);input.current?.blur();};
  const remove=()=>{upload.current.cancel();setPhoto(undefined);setUploading(false);if(s.controls.image){dispatch({type:'controls',value:{image:undefined,imageName:undefined,query:''}});patch({results:undefined,trace:undefined,error:'',errorCode:undefined});}editSearch();};
  const pick=(item:Parameters<typeof outfit.pick>[0])=>{setMobileBoard(true);void outfit.pick(item,s.results?.request_id);};
  return <div className={`pickwear${MEMBER_MODE?' member-customer':''}`}><div className="app-shell"><MemberHeader memberMode={MEMBER_MODE} current={closetOpen?'closet':wishOpen?'wishlist':page==='start'?'home':page} home={()=>go('start')} search={()=>{setMobileBoard(false);go(s.preferencesReady&&s.style?'search':'settings');}} closet={openCloset} wishlist={openWishlist} settings={()=>go('settings')} board={()=>setMobileBoard(true)}/>
    {!closetOpen&&!wishOpen&&page!=='start'&&<StepIndicator page={page}/>}<p className="sr-only" role="status">{closetOpen?'내 코디':wishOpen?'저장한 상품':page==='start'?'첫 화면':page==='settings'?'1단계 사용자 설정':page==='search'?'2단계 상품 찾기':'3단계 완료'}</p>{storageNotice&&<p role="status" className="notice">{storageNotice}</p>}
    {closetOpen&&<Closet options={s.styleOptions} back={()=>{setMobileBoard(false);go(s.style?'search':'settings');}} edit={response=>{outfit.restoreSaved(response);setMobileBoard(true);go('search');}}/>}
    {wishOpen&&<Wishlist close={()=>go(s.style?'search':'settings')} controls={s.controls} change={value=>dispatch({type:'controls',value})} pick={item=>{go('search');pick(item);}}/>}<main hidden={closetOpen||wishOpen}>{page==='start'?(MEMBER_MODE?<MemberHome begin={()=>go('settings')} openWishlist={openWishlist} openCloset={openCloset}/>:<Start begin={()=>go('settings')} styleMode={STYLE_MODE}/>):page==='settings'?(STYLE_MODE?<StyleSettings app={app} proceed={navigation.proceed}/>:<Settings app={app} proceed={navigation.proceed} waiting={navigation.waiting}/>):page==='complete'&&selection?<Completion selection={selection} app={app} back={()=>{setMobileBoard(false);go('search');}} home={()=>go('start')}/>:<>
      <section className={`search-card surface${searchOpen?'':' is-compact'}`} data-mobile-board={mobileBoard}>
        {!searchOpen&&<div className="submitted-search">{s.controls.image&&<img className="submitted-photo" src={`data:image/png;base64,${s.controls.image}`} alt="제출한 검색 사진"/>}<p><strong>{s.controls.image?(photoOmitted?'사진 미반영 · ':'사진 · '):''}</strong>{s.controls.query||s.controls.imageName||'선택한 사진'}</p><button onClick={editSearch} aria-expanded={false}>검색 수정</button></div>}
        <div hidden={!searchOpen}><header className="section-heading"><h1>사진이나 검색어로 찾기<span className="title-dot">.</span></h1></header>
        <form className="search-inputs" onSubmit={e=>{e.preventDefault();submit();}}>
          <div className="photo-upload"><button type="button" onClick={()=>file.current?.click()} className="photo-add">{photo?<img src={`data:image/png;base64,${photo.bytes}`} alt="선택한 검색 사진"/>:<Icon name="image" size={28}/>}<span>{uploading?'사진 읽는 중…':photo?'사진 바꾸기':'사진 추가'}<small>JPG · PNG, 5MB 이하</small></span></button>{photo&&<button type="button" onClick={remove} aria-label="사진 제거">×</button>}</div>
          <input ref={file} className="hidden-file" aria-label="사진 올리기" type="file" accept="image/png,image/jpeg" onChange={async e=>{const f=e.target.files?.[0];e.target.value='';if(!f)return;const job=upload.current.start();setUploading(true);try{const bytes=await readImage(f);if(job.current()){setPhoto({bytes,name:f.name});patch({error:'',errorCode:undefined});}}catch(error){if(job.current())app.fail(error);}finally{if(job.current())setUploading(false);}}}/>
          <div className="text-search"><label htmlFor="clothing-search">검색어 입력 <small>사진과 함께 써도 돼요</small></label><div className="search-field"><Icon name="search"/><input id="clothing-search" ref={input} aria-label="찾고 싶은 옷" value={query} maxLength={200} enterKeyHint="search" placeholder="예: 카키 바지 · 6만원 이하" onChange={e=>setQuery(e.target.value)}/><button className="primary" disabled={uploading} type="submit">찾기 →</button></div></div>
        </form></div>
      </section>
      {MEMBER_MODE&&<div className="mobile-workspace-tabs"><button aria-pressed={!mobileBoard} onClick={()=>setMobileBoard(false)}>상품 목록</button><button aria-pressed={mobileBoard} onClick={()=>setMobileBoard(true)}>코디 보드</button></div>}
      <div className="workspace" data-mobile-board={mobileBoard}><section ref={results} className="search-results">
        {s.error&&<div className="error" role="alert">{s.error}{s.errorCode==='preference_not_saved'?<button onClick={()=>void app.save()}>취향 다시 저장</button>:<><button onClick={submit}>다시 시도</button>{s.controls.image&&<button onClick={remove}>사진 빼고 검색어 입력</button>}</>}</div>}
        <header className="section-heading result-heading"><h2>{photoOmitted?'검색어 결과 · 사진 미반영':s.controls.image?s.controls.query?'사진 + 검색어 결과':'사진 검색 결과':s.controls.query?`“${s.controls.query}” 검색 결과`:'둘러볼 상품'} <small>{s.results?`${items.length}개`:s.busy?'조회 중':''}</small></h2><button ref={compareButton} aria-expanded={comparing} onClick={()=>setComparing(!comparing)}>두 상품 비교 {candidates.length>0&&`(${candidates.length})`}</button></header>
        {s.results?.similarity_results&&<div className="sort-line"><div className="choices"><button aria-pressed={s.order==='similarity'} onClick={()=>patch({order:'similarity'})}>{s.controls.image&&!photoOmitted?'사진과 비슷한 순':'관련도순'}</button><button aria-pressed={s.order==='personal'} onClick={()=>patch({order:'personal'})}>설정 반영순</button></div>{!STYLE_MODE&&<small>{s.order==='similarity'?'검색 입력 기준 · 저장 취향 미적용':'같은 검색 후보에 저장된 취향을 반영해요.'}</small>}</div>}
        {s.style?<StyleResult style={s.style} result={s.results} options={s.styleOptions} order={s.order} open={()=>go('settings')}/>:<ResultPreferences state={s} open={()=>go('settings')} compact/>}
        {s.results?.parsed_query&&<Conditions result={s.results}/>}<ServiceNotice meta={s.trace}/>
        <NextOutfitConditions value={s.controls} change={value=>dispatch({type:'controls',value})}/>
        {compareNotice&&<p role="status">{compareNotice}</p>}
        {comparing&&<Compare items={candidates} close={()=>{setComparing(false);compareButton.current?.focus();}} remove={id=>setSelected(ids=>ids.filter(x=>x!==id))} browse={()=>results.current?.querySelector('.product-grid')?.scrollIntoView({behavior:'smooth'})} pick={pick}/>}
        {s.busy&&<p className="loading" role="status">상품을 불러오고 있어요…</p>}
        {s.results&&!items.length&&!s.busy&&<div className="empty">맞는 옷을 찾지 못했어요. 검색어나 가격 조건을 바꿔 보세요.<button onClick={editSearch}>검색어 바꾸기</button></div>}
        <div className="product-grid">{items.map(item=><Product key={item.item_id} item={item} app={app} reference={s.results?.request_id} onPick={pick} selected={item.item_id===outfit.s.anchor}><button onClick={()=>void finish({kind:'item',items:[item],catalogVersion:s.results!.catalog_version,requestId:s.results?.request_id})}>이 상품으로 선택 마치기 →</button>{comparing&&<button aria-pressed={selected.includes(item.item_id)} disabled={!selected.includes(item.item_id)&&selected.length>=MAX_COMPARE} onClick={()=>setSelected(ids=>ids.includes(item.item_id)?ids.filter(id=>id!==item.item_id):[...ids,item.item_id])}>{selected.includes(item.item_id)?'비교에서 빼기':'비교에 담기'}</button>}</Product>)}</div>
        <details className="technical"><summary>{STYLE_MODE?'검색 설정':'결과 개수 · 설정 반영 강도'}</summary><label>결과 개수<input aria-label="결과 개수" type="number" min="1" max="50" value={s.controls.top} onChange={e=>dispatch({type:'controls',value:{top:Math.max(1,Math.min(50,Number(e.target.value)))}})}/></label>{!STYLE_MODE&&<label>설정 반영 강도 {Math.round(s.controls.personalization*100)}%<input type="range" min="0" max="1" step="0.01" value={s.controls.personalization} onChange={e=>dispatch({type:'controls',value:{personalization:Number(e.target.value)}})}/></label>}<DevInfo><TracePanel meta={s.trace}/></DevInfo></details>
      </section><aside className="outfit-column"><OutfitPanel app={app} outfit={outfit} openCloset={()=>setClosetOpen(true)} complete={()=>{const b=outfit.s.board;if(b)void finish({kind:'outfit',items:b.sets[outfit.s.activeSet],budget:b.budget,catalogVersion:b.catalog_version,requestId:b.request_id});}} back={()=>{setMobileBoard(false);results.current?.scrollIntoView({behavior:'smooth',block:'start'});}}/></aside></div>
    </>}</main><CustomerFooter/>
  </div></div>;
}
