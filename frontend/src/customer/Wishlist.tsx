import {createContext,useContext,useEffect,useRef,useState,type ReactNode} from 'react';
import {request,imageUrl} from '../api';
import {MEMBER_MODE,currentMember} from '../memberSession';
import {money} from '../Card';
import type {Item,Controls} from '../types';
import {Compare} from './Compare';
import {NextOutfitConditions} from './NextOutfitConditions';
import './wishlist.css';
type Wish={item_id:string;snapshot:Pick<Item,'name'|'price'|'product_url'>;current:{available:boolean;price:number|null;message:string|null;item:Item|null}};
type Model={items:Wish[];busy:boolean;error:string;errorId:string|null;toggle:(id:string)=>Promise<void>;reload:()=>Promise<void>};
const Context=createContext<Model|null>(null),CHANGE='pickwear-wishlist-changed';
export function WishlistProvider({children}:{children:ReactNode}){
 const [items,setItems]=useState<Wish[]>([]),[busy,setBusy]=useState(false),[error,setError]=useState(''),[errorId,setErrorId]=useState<string|null>(null);
 const revision=useRef(0),pending=useRef(false),alive=useRef(true);
 const reload=async()=>{const rev=++revision.current;try{const r=await request<{items:Wish[]}>('/api/wishlist');if(alive.current&&rev===revision.current){setItems(r.items);setError('');setErrorId(null);}}catch(e){if(alive.current&&rev===revision.current&&!(e instanceof DOMException&&e.name==='AbortError'))setError(e instanceof Error?e.message:'찜을 불러오지 못했어요.');}};
 useEffect(()=>{alive.current=true;if(MEMBER_MODE)void reload();const changed=(e:StorageEvent)=>{if(e.key===CHANGE&&MEMBER_MODE)void reload();};window.addEventListener('storage',changed);return()=>{alive.current=false;revision.current++;window.removeEventListener('storage',changed);};},[]);
 const toggle=async(id:string)=>{if(pending.current)return;pending.current=true;setBusy(true);setError('');setErrorId(id);revision.current++;
  try{const saved=items.some(i=>i.item_id===id);await request('/api/wishlist/'+encodeURIComponent(id),saved?undefined:{},undefined,saved?'DELETE':undefined);await reload();try{localStorage.setItem(CHANGE,JSON.stringify({user:currentMember()?.id,at:Date.now()}));}catch{}}
  catch(e){if(alive.current&&!(e instanceof DOMException&&e.name==='AbortError'))setError(e instanceof Error?e.message:'찜을 저장하지 못했어요. 다시 눌러 주세요.');}
  finally{pending.current=false;if(alive.current)setBusy(false);}};
 return <Context.Provider value={{items,busy,error,errorId,toggle,reload}}>{children}</Context.Provider>;
}
export function WishButton({id}:{id:string}){const m=useContext(Context);if(!MEMBER_MODE||!m)return null;const saved=m.items.some(i=>i.item_id===id);
 return <button className="wish-button" disabled={m.busy} aria-label={saved?'♥ 찜 해제':'♡ 상품 찜'} title={saved?'찜 해제':'상품 찜'} aria-pressed={saved} aria-busy={m.busy&&m.errorId===id} onClick={e=>{e.stopPropagation();void m.toggle(id);}}><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z"/></svg></button>;}
export function WishError({id}:{id:string}){const m=useContext(Context);return MEMBER_MODE&&m?.error&&(!m.errorId||m.errorId===id)?<small className="wish-error" role="alert">{m.error}</small>:null;}
function WishImage({id,name}:{id:string;name:string}){const [failed,setFailed]=useState(false);return failed?<div className="placeholder">사진을 불러오지 못했어요</div>:<img src={imageUrl(id)} alt={name} onError={()=>setFailed(true)}/>;}
export function Wishlist({close,pick,controls,change}:{close:()=>void;pick:(item:Item)=>void;controls:Controls;change:(value:Partial<Controls>)=>void}){const m=useContext(Context),[selected,setSelected]=useState<string[]>([]),[comparing,setComparing]=useState(true);
 useEffect(()=>{setSelected(ids=>ids.filter(id=>m?.items.some(w=>w.item_id===id&&w.current.available)));},[m?.items]);
 if(!m)return null;const compared=selected.map(id=>m.items.find(w=>w.item_id===id)?.current.item).filter((i):i is Item=>!!i);
 return <section className="wishlist-panel"><header><div><h1>내 찜 상품</h1><p>찜한 상품 {m.items.length}개</p></div><button onClick={close}>상품 찾기로 돌아가기</button></header>
 {m.error&&!m.errorId&&<p role="alert">{m.error} <button onClick={()=>void m.reload()}>다시 불러오기</button></p>}
 {!m.items.length&&!m.error&&<p>상품 사진 오른쪽 위의 하트를 눌러 계정에 보관해 보세요.</p>}
 {!!m.items.length&&<><NextOutfitConditions value={controls} change={change}/><p>비교 {compared.length}/2개 선택</p></>}
 {!!compared.length&&!comparing&&<button onClick={()=>setComparing(true)}>선택한 {compared.length}개 다시 비교</button>}
 {!!compared.length&&comparing&&<Compare items={compared} close={()=>setComparing(false)} pick={pick} remove={id=>setSelected(ids=>ids.filter(x=>x!==id))} browse={()=>document.querySelector('.wish-grid')?.scrollIntoView({behavior:'smooth'})}/>}
 <div className="wish-grid">{m.items.map(w=><article key={w.item_id} data-wish-id={w.item_id}><div className="wish-image"><WishImage id={w.item_id} name={w.snapshot.name}/><WishButton id={w.item_id}/></div><div><h2>{w.snapshot.name}</h2><p>찜 당시 {money(w.snapshot.price)}</p>{w.current.price!==null&&w.current.price!==w.snapshot.price&&<p>현재 {money(w.current.price)}</p>}{!w.current.available&&<p role="status">{w.current.message} · 저장 기록은 유지돼요.</p>}<WishError id={w.item_id}/><button disabled={!w.current.available||!w.current.item||selected.length>=2&&!selected.includes(w.item_id)} onClick={()=>setSelected(ids=>ids.includes(w.item_id)?ids.filter(x=>x!==w.item_id):[...ids,w.item_id])}>{selected.includes(w.item_id)?'비교에서 빼기':'비교에 담기'}</button><button className="outfit-button" disabled={!w.current.available||!w.current.item} onClick={()=>{if(w.current.item)pick(w.current.item);}}>이 옷으로 코디 →</button>{w.snapshot.product_url&&/^https?:\/\//.test(w.snapshot.product_url)&&<a href={w.snapshot.product_url} target="_blank" rel="noopener noreferrer">판매처에서 확인 ↗</a>}</div></article>)}</div></section>;
}
