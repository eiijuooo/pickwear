import {useEffect,useState} from 'react';
import CurrentApp from '../src/App';
import {api,ApiError} from '../src/api';
import {Shell} from './Shell';
import {queryExample,storedTaste,sleep,SAVE_DELAY,record} from './types';
import type {Fixtures,Taste} from './types';
import type {SelectResponse} from '../src/types';
import {PhotoPicker} from './PhotoPicker';
import {createSearchGate} from './searchGate';
const KEY='choice-taste:current';
const gate=createSearchGate();

export function installReplay(data:Fixtures) {
  let taste:Taste=storedTaste(KEY);
  const meta={request_id:'preview-browser',catalog_version:data.catalog,trace:[],ai:{provider_calls:0}};
  function noRecord():never{throw new ApiError(422,{...meta,error:'이 미리보기에 없는 조건입니다. 같은 사진·두 취향·20만원 조건을 사용해 주세요.'});}
  api.personas=async()=>({...meta,personas:data.personas,default_scores:{[taste]:100}});
  api.features=async()=>({...meta,persona_source:'preview_browser',features:{persona_scores:{[taste]:100},
    preferences:{target_audience:'men',preferred_fit:'regular'}}});
  api.recommend=async()=>({...meta,similarity_results:[],personalized_results:[]});
  api.search=async(p,signal)=>{
    const q=p as Record<string,unknown>;if(signal?.aborted)throw new DOMException('Aborted','AbortError');
    record('current','search_waiting_for_submit');
    await gate.wait(signal);
    if(typeof q.image_base64==='string'){
      const bytes=Uint8Array.from(atob(q.image_base64),c=>c.charCodeAt(0));
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(v=>v.toString(16).padStart(2,'0')).join('');
      if(digest!==data.original_sha256)return noRecord();
      if(q.query)return noRecord();
      record('current','search_replayed',{mode:'photo'});
      return structuredClone(data.tastes[taste]);
    }
    if(q.query===queryExample)return structuredClone(data.keywordTastes[taste]);
    return noRecord();
  };
  api.select=async(p):Promise<SelectResponse>=>{
    const ratios=(p as {persona_scores:Record<string,number>}).persona_scores;
    const nonzero=Object.keys(ratios).filter(k=>ratios[k]>0);
    if(nonzero.length!==1||!['value','quality'].includes(nonzero[0]))return noRecord();
    await sleep(SAVE_DELAY);taste=nonzero[0] as Taste;localStorage.setItem(KEY,taste);
    record('current','taste_saved',{taste});return {...meta,stored:true,persona_scores:{[taste]:100}};
  };
  api.outfit=async(p)=>{
    const q=p as Record<string,unknown>;
    const snapshots=q.include_outer==='no'?data.noOuterBoards?.[taste]:data.boards[taste];
    if(q.budget!==200000||q.season||!snapshots?.[String(q.anchor_item_id)])return noRecord();
    return structuredClone(snapshots[String(q.anchor_item_id)].board);
  };
  api.swap=async(p)=>{
    const q=p as {item_ids:string[];swap_slot:string};
    for(const [anchor,sample] of Object.entries(data.boards[taste])) {
      const i=sample.board.sets.findIndex(rows=>rows.map(r=>r.item_id).join('|')===q.item_ids.join('|'));
      if(i>=0){const result=q.swap_slot==='top'?sample.swaps[i]:data.boardExtras?.[taste][anchor]?.[i]?.[q.swap_slot];if(result)return structuredClone(result);}
    }
    if(q.swap_slot==='top')for(const sample of Object.values(data.noOuterBoards?.[taste]||{})){
      const i=sample.board.sets.findIndex(rows=>rows.map(r=>r.item_id).join('|')===q.item_ids.join('|'));if(i>=0&&sample.swaps[i])return structuredClone(sample.swaps[i]!);
    }
    return noRecord();
  };
  api.event=async()=>({...meta,stored:true}); // fixture acknowledgement, never sent over the network
  api.onboarding=async()=>noRecord();
  api.explain=async()=>noRecord();
}

export function Baseline() {
  const [submitted,setSubmitted]=useState(false),[name,setName]=useState<string>(),[error,setError]=useState('');
  useEffect(()=>{
    // Match the comparison's initial similarity order without altering production source.
    const observer=new MutationObserver(()=>{
      if(!document.querySelector('.product-grid .card'))return;
      const button=Array.from(document.querySelectorAll('button')).find(b=>b.textContent==='유사도순');
      if(button){observer.disconnect();button.click();}
    });
    observer.observe(document.getElementById('root')!,{subtree:true,childList:true});
    const change=(event:Event)=>{const t=event.target as HTMLInputElement;
      if(t.matches('[aria-label="찾고 싶은 옷"],[aria-label="사진 올리기"]')){
        gate.invalidate();setSubmitted(false);setError('');
        if(t.type==='file')setName(t.files?.[0]?.name);
      }
    };
    const click=(event:MouseEvent)=>{const button=(event.target as Element).closest('button');
      if(button?.closest('.searchbox')&&button.textContent==='검색'){
        gate.submit();setSubmitted(true);record('current','search_submit');
      }
      if(button?.textContent==='사진 제거'||button?.textContent==='사진 빼고 검색어 입력'){
        gate.invalidate();setSubmitted(false);setName(undefined);
      }
    };
    document.addEventListener('change',change,true);document.addEventListener('input',change,true);document.addEventListener('click',click,true);
    return()=>{observer.disconnect();document.removeEventListener('change',change,true);document.removeEventListener('input',change,true);document.removeEventListener('click',click,true);};
  },[]);
  const choose=(file:File)=>{
    const input=document.querySelector<HTMLInputElement>('input[aria-label="사진 올리기"]');
    if(input){const dt=new DataTransfer();dt.items.add(file);input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));setName(file.name);record('current','photo_selected',{name:file.name});}
  };
  return <Shell variant="current"><div className="baseline-replay" data-search-submitted={submitted}>
    {!submitted&&<><PhotoPicker choose={choose} name={name} onError={setError}/>{error&&<p role="alert">{error}</p>}</>}
    <CurrentApp/>
  </div></Shell>;
}
