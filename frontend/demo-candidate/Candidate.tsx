import {useEffect,useRef,useState} from 'react';
import {APP_NAME} from '../src/config';
import {readImage} from '../src/api';
import {Latest,visibleItems} from '../src/state';
import {useApp} from '../src/useApp';
import {Preferences} from '../src/Preferences';
import {ResultPreferences} from '../src/SearchContext';
import {Conditions} from './Conditions';
import {TracePanel} from '../src/TracePanel';
import {ItemCard} from './ItemCard';
import {Compare} from './Compare';
import {Outfit} from './Outfit';
const MAX_COMPARE=2;
export default function Candidate(){
  const app=useApp(),{s,patch,dispatch}=app,items=visibleItems(s);
  const file=useRef<HTMLInputElement>(null),input=useRef<HTMLInputElement>(null),upload=useRef(new Latest());
  const comparison=useRef<HTMLDivElement>(null),products=useRef<HTMLDivElement>(null),compareButton=useRef<HTMLButtonElement>(null);
  const [comparing,setComparing]=useState(false),[selected,setSelected]=useState<string[]>([]);
  const [compareNotice,setCompareNotice]=useState('');
  const candidates=selected.map(id=>items.find(i=>i.item_id===id)).filter((x):x is NonNullable<typeof x>=>!!x);
  useEffect(()=>{document.title=APP_NAME+' · 화면 후보';},[]);
  useEffect(()=>{window.scrollTo({top:0,behavior:'smooth'});},[s.screen]);
  useEffect(()=>{if(selected.length)setCompareNotice(`검색 조건이 바뀌어 비교 선택 ${selected.length}개를 해제했어요.`);setSelected([]);setComparing(false);},[s.controls.query,s.controls.image]);
  useEffect(()=>{if(s.results){const remaining=selected.filter(id=>items.some(i=>i.item_id===id));if(remaining.length!==selected.length){setCompareNotice(`현재 결과에 없는 상품 ${selected.length-remaining.length}개를 비교에서 뺐어요.`);setSelected(remaining);}}},[s.results]);
  const closeCompare=()=>{setComparing(false);compareButton.current?.focus();};
  const remove=()=>{upload.current.cancel();dispatch({type:'controls',value:{image:undefined,imageName:undefined}});patch({screen:'find',error:'',errorCode:undefined});input.current?.focus();};
  return <><header className="demo-header"><a className="brand" href="/">{APP_NAME}</a><nav><button aria-current={s.screen==='find'?'page':undefined} onClick={()=>patch({screen:'find'})}>옷 찾기</button><button aria-current={s.screen==='board'?'page':undefined} onClick={()=>patch({screen:'board'})}>코디 보드</button><button onClick={()=>patch({drawer:true})}>내 취향</button></nav></header>
    <main className="demo-main">
      <details className="demo-search" data-screen={s.screen} open={s.screen==='find'} aria-label="옷 찾기 입력"><summary>사진·검색어 바꾸기</summary>{!s.controls.query&&!s.controls.image&&<div className="search-intro"><h1>어떤 옷을 찾고 있나요?</h1></div>}
        <div className="input-row"><button className="photo-add" onClick={()=>file.current?.click()}>＋ 사진 추가</button>
          <input ref={file} className="hidden-file" type="file" accept="image/png,image/jpeg" aria-label="사진 올리기" onChange={async e=>{const f=e.target.files?.[0];e.target.value='';if(!f)return;const job=upload.current.start();try{const bytes=await readImage(f);if(job.current()){dispatch({type:'controls',value:{image:bytes,imageName:f.name}});patch({screen:'find'});}}catch(error){if(job.current())app.fail(error);}}}/>
          <div className="keyword-input"><input ref={input} aria-label="찾고 싶은 옷" enterKeyHint="search" placeholder="또는 검색어로 찾기 · 예: 카키 바지" maxLength={200} value={s.controls.query} onKeyDown={e=>{if(e.key==='Enter'&&!e.nativeEvent.isComposing){patch({screen:'find',refresh:s.refresh+1});input.current?.blur();}}} onChange={e=>{dispatch({type:'controls',value:{query:e.target.value}});patch({screen:'find'});}}/><button aria-label="검색어 지우기" onClick={()=>dispatch({type:'controls',value:{query:''}})}>×</button></div>
          <button className="primary" onClick={()=>patch({screen:'find',refresh:s.refresh+1})}>검색</button>
        </div>
        {s.controls.image&&<div className="selected-photo"><img src={`data:image/png;base64,${s.controls.image}`} alt="선택한 검색 사진"/><span>{s.controls.imageName}</span><button onClick={remove}>사진 제거</button></div>}
        <button className="demo-general-outfit" onClick={()=>patch({screen:'board',anchor:undefined,refresh:s.refresh+1})}>옷을 고르지 않고 코디 추천받기 →</button>
      </details>
      {s.error&&<div className="error" role="alert">{s.error}{s.controls.image&&s.errorCode==='image_embedding_unavailable'?<button onClick={remove}>사진 빼고 검색어 입력</button>:s.errorCode==='preference_not_saved'?<button onClick={()=>void app.save()}>취향 다시 저장</button>:<button onClick={()=>patch({refresh:s.refresh+1,error:''})}>다시 시도</button>}</div>}
      {s.errorCode==='preference_not_saved'&&<p className="fallback-line">변경한 취향은 아직 저장되지 않았어요. 연결이 복구된 뒤에도 잠시 대기할 수 있으니 조금 뒤 다시 저장해 주세요.</p>}
      {s.notice&&<p role="status" className="notice">{s.notice}</p>}
      {s.busy&&<p className="loading" role="status">결과를 불러오고 있어요…</p>}
      {s.screen==='find'?<>
        <div className="demo-heading result-heading"><h2>{s.controls.query?`“${s.controls.query}”`:s.controls.image?'사진과 비슷한 옷':'지금 둘러볼 옷'} <small>{s.results?`${items.length}개`:s.error?'검색 중단':'조회 중'}</small></h2>
          <button ref={compareButton} aria-expanded={comparing} onClick={()=>{setComparing(!comparing);setCompareNotice('');}}>두 상품 비교{candidates.length>0?` (${candidates.length})`:''}</button></div>
        {compareNotice&&<p className="compare-notice" role="status">{compareNotice}</p>}
        {s.results?.similarity_results&&<div className="sort-line"><div className="chips"><button aria-pressed={s.order==='similarity'} onClick={()=>patch({order:'similarity'})}>유사도순</button><button aria-pressed={s.order==='personal'} onClick={()=>patch({order:'personal'})}>개인화순</button></div><p>{s.order==='similarity'?'검색 입력과의 유사도순이에요. 취향은 이 순위에 반영하지 않아요.':'같은 후보에 취향을 더해 정렬해요.'}</p></div>}
        <ResultPreferences state={s} open={()=>patch({drawer:true})} compact/>
        {s.results?.parsed_query&&<Conditions result={s.results}/>}
        {comparing&&<div ref={comparison} className="comparison-anchor"><Compare items={candidates} close={closeCompare} remove={id=>setSelected(ids=>ids.filter(x=>x!==id))} browse={()=>products.current?.scrollIntoView({behavior:'smooth',block:'start'})} pick={item=>void app.pick(item,s.results?.request_id)}/></div>}
        {s.results&&!items.length&&!s.busy&&<div className="empty"><p>맞는 옷을 찾지 못했어요. 검색어나 가격 조건을 바꿔 보세요.</p><button onClick={()=>{input.current?.focus();input.current?.select();}}>검색어 바꾸기</button></div>}
        {comparing&&<div className="compare-tray"><span aria-live="polite">{candidates.length}/{MAX_COMPARE}개 선택</span><button onClick={()=>comparison.current?.scrollIntoView({behavior:'smooth',block:'start'})}>{candidates.length===MAX_COMPARE?'선택한 두 상품 보기':'선택 방법 보기'}</button></div>}
        <div ref={products} className="demo-grid">{items.map(item=><ItemCard key={item.item_id} item={item} app={app} reference={s.results?.request_id} pick>{comparing&&<button aria-pressed={selected.includes(item.item_id)} disabled={!selected.includes(item.item_id)&&selected.length>=MAX_COMPARE} onClick={()=>setSelected(selected.includes(item.item_id)?selected.filter(id=>id!==item.item_id):[...selected,item.item_id])}>{selected.includes(item.item_id)?'비교에서 빼기':'비교에 담기'}</button>}</ItemCard>)}</div>
        <details className="technical"><summary>결과 개수 · 개인화 비중</summary><label>결과 개수 <input type="number" min="1" max="50" value={s.controls.top} onChange={e=>dispatch({type:'controls',value:{top:Math.min(50,Math.max(1,Number(e.target.value)))}})}/></label><label>검색 개인화 {Math.round(s.controls.personalization*100)}% <input type="range" min="0" max="1" step="0.01" value={s.controls.personalization} onChange={e=>dispatch({type:'controls',value:{personalization:Number(e.target.value)}})}/></label></details>
      </>:<Outfit app={app}/>}
      <details className="technical"><summary>처리 기록 자세히</summary><TracePanel meta={s.trace}/></details>
      <footer>가격은 표시된 확인일 기준입니다. 구매 전 판매처에서 확인해 주세요.</footer>
    </main><Preferences app={app}/></>;
}
