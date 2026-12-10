import {useEffect,useRef,useState} from 'react';
import {money} from '../Card';
import {closetApi,SavedOutfit,EditOutfit} from './closetApi';
import type {StyleOption} from '../styleTypes';
import {MEMBER_ERRORS} from '../memberSession';
import {SavedConditions,SavedImage} from './SavedConditions';
const SLOT_NAMES={top:'상의',bottom:'바지',outer:'아우터'};
export function Closet({back,edit,options=[]}:{back:()=>void;edit:(response:EditOutfit)=>void;options?:StyleOption[]}) {
  const [records,setRecords]=useState<SavedOutfit[]>([]),[selected,setSelected]=useState<SavedOutfit>(),[busy,setBusy]=useState(false),[error,setError]=useState(''),[confirm,setConfirm]=useState(false);
  const revision=useRef(0),live=useRef(true);
  const run=async<T,>(task:()=>Promise<T>,apply:(value:T)=>void)=>{const id=++revision.current;setBusy(true);setError('');try{const value=await task();if(live.current&&id===revision.current)apply(value);}catch(e){if(live.current&&id===revision.current)setError(e instanceof Error?e.message:'불러오지 못했어요.');}finally{if(live.current&&id===revision.current)setBusy(false);}};
  const load=()=>run(closetApi.list,r=>setRecords(r.outfits));
  useEffect(()=>{void load();return()=>{live.current=false;revision.current++;};},[]);
  const remove=()=>selected&&run(()=>closetApi.delete(selected.id),()=>{setRecords(rows=>rows.filter(r=>r.id!==selected.id));setSelected(undefined);setConfirm(false);});
  return <section className="closet-page" aria-label="내 코디"><header className="section-heading"><div><span className="eyebrow">저장한 코디</span><h1>내 코디</h1></div><button disabled={busy} onClick={selected?()=>{setSelected(undefined);setConfirm(false);setError('');}:back}>{selected?'목록으로 ←':'상품 찾기 ←'}</button></header>
    <p>저장 당시 구성과 가격이에요.</p>
    {busy&&<p role="status">불러오는 중…</p>}{error&&<p className="error" role="alert">{error}<button disabled={busy} onClick={()=>void(selected?run(()=>closetApi.detail(selected.id),r=>setSelected(r.outfit)):load())}>다시 불러오기</button></p>}
    {selected?<article className="surface saved-detail"><header className="section-heading"><h2>{selected.name}</h2><span>{new Date(selected.saved_at*1000).toLocaleDateString('ko-KR')}</span></header>
      <div className="saved-items">{selected.snapshot.items.map(item=><div key={item.item_id}><SavedImage id={item.item_id} name={item.name}/><small>{item.locked?'고정한 옷':SLOT_NAMES[item.slot!]}</small><h3>{item.name}</h3><b>{money(item.price)}</b>{item.product_url&&/^https?:\/\//.test(item.product_url)&&<a href={item.product_url} target="_blank" rel="noreferrer">판매처 보기 ↗</a>}</div>)}</div>
      <div className="saved-total"><strong>저장 합계 {money(selected.snapshot.total)}</strong><span>남은 예산 {money(selected.snapshot.remaining)}</span></div>
      {selected.current?.items.some(i=>!i.catalog_present||i.price_changed)&&<p className="notice">현재 정보가 달라요. {selected.current.items.filter(i=>!i.catalog_present||i.price_changed).map(i=>`${selected.snapshot.items.find(s=>s.item_id===i.item_id)?.name}: ${i.eligibility?.message||(i.catalog_present?money(i.current_price!):'현재 카탈로그에 없음')}`).join(' · ')}</p>}
      <SavedConditions record={selected} options={options}/>
      {selected.edit_available===false&&<p className="notice" role="status">{MEMBER_ERRORS[selected.edit_error||'']||'현재 정보를 확인하지 못했어요. 저장한 코디는 그대로예요.'}<button disabled={busy} onClick={()=>void run(()=>closetApi.detail(selected.id),r=>setSelected(r.outfit))}>현재 정보 다시 확인</button></p>}
      <div className="saved-actions"><button className="primary" disabled={busy||selected.edit_available===false} onClick={()=>void run(()=>closetApi.edit(selected.id),edit)}>이 구성 다시 편집</button><button disabled={busy} onClick={()=>setConfirm(true)}>삭제</button></div>
      {confirm&&<div className="delete-confirm" role="alert"><p>이 저장 코디를 삭제할까요?</p><button disabled={busy} className="delete-action" onClick={()=>void remove()}>삭제 확인</button><button disabled={busy} onClick={()=>setConfirm(false)}>취소</button></div>}
    </article>:!records.length&&!busy&&!error?<div className="surface closet-empty"><h2>아직 저장한 코디가 없어요</h2><p>마음에 드는 조합을 고른 뒤 ‘코디 저장’을 눌러 보세요.</p><button className="primary" onClick={back}>상품 찾기 →</button></div>:<div className="closet-grid">{records.map(row=><article className="surface closet-card" key={row.id}><div className="closet-collage">{row.snapshot.items.map(item=><SavedImage key={item.item_id} id={item.item_id} name={item.name}/>)}</div><h2>{row.name}</h2><strong>{money(row.snapshot.total)}</strong><small>{new Date(row.saved_at*1000).toLocaleDateString('ko-KR')} 저장</small><button className="primary" disabled={busy} onClick={()=>void run(()=>closetApi.detail(row.id),r=>setSelected(r.outfit))}>코디 보기</button></article>)}</div>}
  </section>;
}
