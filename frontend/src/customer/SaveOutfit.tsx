import {useEffect,useRef,useState} from 'react';
import type {useOutfit} from './useOutfit';
import {closetApi} from './closetApi';
export function SaveOutfit({outfit,disabled,open}:{outfit:ReturnType<typeof useOutfit>;disabled:boolean;open:()=>void}) {
  const {s}=outfit,rows=s.board?.sets[s.activeSet]||[];
  const signature=JSON.stringify([s.user,s.board?.request_id,rows.map(i=>i.item_id),s.controls.top_requirement]);
  const [name,setName]=useState('나의 코디'),[busy,setBusy]=useState(false),[saved,setSaved]=useState(false),[error,setError]=useState('');
  const context=useRef(signature),live=useRef(true),pending=useRef(false),key=useRef(crypto.randomUUID());context.current=signature;
  useEffect(()=>{key.current=crypto.randomUUID();setSaved(false);setError('');setName('나의 코디');},[signature]);
  useEffect(()=>()=>{live.current=false;},[]);
  const save=async()=>{if(saved||pending.current||disabled||!s.board)return;pending.current=true;setBusy(true);setError('');const committed=context.current;
    try{await closetApi.save({name:name.trim(),idempotency_key:key.current,outfit_request_id:s.board.request_id,
      item_ids:rows.map(i=>i.item_id),top_requirement:s.controls.top_requirement||null});
      if(live.current&&committed===context.current)setSaved(true);
    }catch(e){if(live.current&&committed===context.current)setError(e instanceof Error?e.message:'코디를 저장하지 못했어요.');}
    finally{pending.current=false;if(live.current)setBusy(false);}
  };
  return <section className="save-outfit" aria-label="코디 저장">
    {!saved&&<label>코디 이름<input aria-label="코디 이름" maxLength={80} value={name} disabled={busy} onChange={e=>{setName(e.target.value);key.current=crypto.randomUUID();setError('');}}/></label>}
    <button className="primary outfit-bookmark" data-saved={saved} aria-busy={busy} disabled={saved||disabled||busy||!name.trim()} onClick={()=>void save()}>
      <svg aria-hidden="true" viewBox="0 0 24 24" fill={saved?'currentColor':'none'} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M7 3h10a2 2 0 0 1 2 2v16l-7-4-7 4V5a2 2 0 0 1 2-2Z"/></svg>
      {saved?'저장됨':busy?'저장 중…':error?'다시 저장':'코디 저장'}
    </button>
    {saved&&<p className="save-status" role="status">내 코디에 저장했어요. <button onClick={open}>내 코디 보기 →</button></p>}
    {error&&<p role="alert" className="error">{error} 현재 상품 선택은 유지했어요.</p>}
  </section>;
}
