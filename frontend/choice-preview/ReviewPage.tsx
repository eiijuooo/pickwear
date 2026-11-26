import {useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {download,image,money,loadFixtures} from './types';
import type {Fixtures} from './types';
import type {Item,SwapResponse} from '../src/types';
import './choice.css';
import './review.css';
import {PhotoReview} from './PhotoReview';
import {automatedReview,reviewParticipant} from './study';
import {OutfitDiagnostics} from './OutfitDiagnostics';
import './followup.css';
type Pair={purpose:string;params:{budget:number;season:string;anchor_item_id?:string};variants:Record<string,{sets:Item[][];swaps:SwapResponse[]}>};
const choices=['미응답','그대로 입겠다','한 벌 바꾸면 입겠다','고를 조합이 없다'];
function OutfitForm({id,rows,swap,onChange}:{id:string;rows:Item[];swap?:SwapResponse;onChange:(id:string,v:unknown)=>void}) {
  const [key]=useState(()=>'choice-wear-answer:'+reviewParticipant()+':'+id);
  const [old]=useState(()=>JSON.parse(localStorage.getItem(key)||'{}'));
  const [choice,setChoice]=useState(old.choice||'미응답'),[alternative,setAlternative]=useState(old.alternative||'미응답'),[reason,setReason]=useState(old.reason||''),[swapReason,setSwapReason]=useState(old.swapReason||'');
  const update=(c=choice,a=alternative,r=reason,s=swapReason)=>{const value={choice:c,alternative:a,reason:r,swapReason:s};localStorage.setItem(key,JSON.stringify(value));onChange(id,value);};
  return <article className="review-outfit"><h3>{id} · {money(rows[0].set_total_price!)}</h3>
    <div className="review-items">{rows.map(r=><div key={r.item_id}><img src={image(r)} alt={r.name}/><small>{r.locked?'고정 · ':''}{r.item_id}</small><p>{r.name}</p><b>{money(r.price)}</b></div>)}</div>
    <label>이 목적이라면 <select value={choice} onChange={e=>{setChoice(e.target.value);update(e.target.value);}}>{choices.map(x=><option key={x}>{x}</option>)}</select></label>
    <label>이유·바꾸고 싶은 상품 <input value={reason} onChange={e=>{setReason(e.target.value);update(choice,alternative,e.target.value);}}/></label>
    <details><summary>이 세트의 실제 계산된 상의 교체 대안 보기</summary><div className="review-alternatives">{swap?.alternatives.map(r=><div key={r.item_id}><img src={image(r)} alt={r.name}/><small>{r.item_id}</small><p>{r.name}</p><b>{money(r.price)}</b><p>교체 후 {money(r.set_total_price!)}</p></div>)}</div><label>고를 만한 상의 <select value={alternative} onChange={e=>{setAlternative(e.target.value);update(choice,e.target.value);}}><option>미응답</option><option>없음</option>{swap?.alternatives.map(r=><option key={r.item_id} value={r.item_id}>{r.item_id} · {r.name}</option>)}</select></label><small>다른 슬롯을 바꾸고 싶다면 이유에 적어 주세요. 그 슬롯 대안은 이번 비교 범위 밖입니다.</small></details>
    <label>이 교체 대안을 고른 이유 / 대안이 없는 이유 <input value={swapReason} onChange={e=>{setSwapReason(e.target.value);update(choice,alternative,reason,e.target.value);}}/></label>
  </article>;
}
export function Review({data}:{data:Fixtures}) {
  useEffect(()=>{
    const reveal=()=>requestAnimationFrame(()=>document.getElementById(location.hash.slice(1))?.scrollIntoView({block:'start'}));
    reveal();window.addEventListener('hashchange',reveal);return()=>window.removeEventListener('hashchange',reveal);
  },[]);
  const [answers,setAnswers]=useState<Record<string,unknown>>({});
  const pairs=['walk','pants'].map(k=>[k,data.evaluation[k] as Pair] as const);
  const history=data.evaluation.historical as {purpose:string;set:Item[];note:string};
  const update=(id:string,v:unknown)=>setAnswers(old=>({...old,[id]:v}));
  function exportAnswers(){
    const prefix='choice-wear-answer:'+reviewParticipant()+':';const stored:Record<string,unknown>={};
    for(let i=0;i<localStorage.length;i++){const key=localStorage.key(i)!;if(key.startsWith(prefix))stored[key.slice(prefix.length)]=JSON.parse(localStorage.getItem(key)!);}
    download('코디-선택표.json',{scope:'human self-report; unfilled answers are missing',participant:reviewParticipant(),automation:automatedReview(),answers:{...stored,...answers}});
  }
  return <main className="review-main"><nav><a href="/">미리보기 A</a> · <a href="/?variant=b">미리보기 B</a> · <a href="/current.html">현재 화면</a></nav>
    <h1>코디 선택 · 사진 비교</h1><p>사람 평가자는 아직 0명입니다. 아래 선택은 직접 작성할 평가표이며, 계산 통과가 착용 의향을 뜻하지 않습니다.</p>
    <section id="outfits"><h2>1. 목적에 맞는 조합을 고를 수 있나요?</h2><p>같은 50후보·20만원·남성/레귤러·클릭 없음, 각 목적 안에서 계절과 고정 상품을 같게 두었습니다. 두 취향의 이름은 X/Y로 가렸습니다.</p>
      <p>운영 코드를 사용한 오프라인 계산 2목적 × 2취향 × 3세트입니다. 새로운 실제 HTTP 검수 결과는 아닙니다.</p>
      {pairs.map(([key,p])=><section key={key}><h2>{p.purpose}</h2><p>가을 입력 · 예산 {money(p.params.budget)}{p.params.anchor_item_id&&' · 고정 '+p.params.anchor_item_id}</p><div className="review-pairs">{Object.entries(p.variants).map(([label,v])=><div key={label}><h3>조건 {label}</h3>{v.sets.map((rows,i)=><OutfitForm key={i} id={key+'-'+label+'-'+(i+1)} rows={rows} swap={v.swaps[i]} onChange={update}/>)}</div>)}</div></section>)}
      <h2>기존 실패 후보 · 반바지 + 패딩</h2><p>{history.purpose}. {history.note}</p><OutfitForm id="historical-padding-shorts" rows={history.set} onChange={update}/><p>상의만 바꿔도 반바지와 패딩은 남습니다. 이 사례의 용도 문제를 상의 교체만으로 해결했다고 평가하지 않습니다.</p>
      <button onClick={exportAnswers}>작성한 코디 선택표 내려받기</button>
    </section>
    <OutfitDiagnostics data={data}/>
    <PhotoReview data={data}/>
    <section><h2>3. 현재 화면과 두 안 비교</h2><p>처음에는 목표만 전달합니다. “이 사진과 비슷한 옷을 골라 코디를 만들고, 상의만 바꿔 보세요.”</p><p><a href="/current.html">현재 화면</a> · <a href="/?variant=a">A: 사진·가격을 빠르게 나란히 비교</a> · <a href="/?variant=b">B: 고르기→고정→교체의 다음 행동</a> · <a href="/mobile.html">390px 나란히 보기</a></p><p>처음 쓰는 사람 3명이면 첫 화면을 현재/A/B로 한 명씩 나눌 수 있습니다. 같은 사람이 세 안을 순서대로 쓰면 학습 효과를 별도로 적습니다.</p><p>첫 클릭·도움 요청은 각 화면의 브라우저 기록으로 남고, 막힌 지점·완료·저장 인지는 ‘첫 사용 과제·기록’에서 직접 적습니다. 아직 결과는 미응답입니다.</p></section>
  </main>;
}
loadFixtures().then(data=>createRoot(document.getElementById('root')!).render(<Review data={data}/>));
