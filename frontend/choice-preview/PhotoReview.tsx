import {useState} from 'react';
import {download,image,money} from './types';
import type {Fixtures} from './types';
import {automatedReview,reviewParticipant} from './study';
const FEATURES=['품목','색','핏·실루엣','기장','포켓'];
const NOTES=[
  '올리브 긴 바지·큰 앞포켓이 닮음. 원본 상품 ID 근거가 없어 동일 상품 확정 보류.',
  '녹색 긴 바지·패치 포켓이 닮음. 더 짙은 녹색과 다리 폭·밑단 비율 차이.',
  '올리브·긴 기장·직선 통이 닮음. 뒤쪽으로 보이는 사진이라 앞포켓 확인 불가.',
  '긴 바지·사각 앞포켓이 닮음. 회색·갈색 기운과 통 비율 차이.',
  '카키·큰 앞포켓이 닮음. 사진상 다리 비율이 짧고 통이 넓어 보임. 실착 길이 미확인.'
];
type Entry={order:number[];features:Record<string,Record<string,string>>;choice:string;reason:string;seen:string;sealed?:string;revealed?:string};
function initial(key:string):Entry {
  const old=localStorage.getItem(key);if(old)return JSON.parse(old);
  const order=[0,1,2,3,4];
  for(let i=order.length-1;i>0;i--){const random=crypto.getRandomValues(new Uint32Array(1))[0];const j=random%(i+1);[order[i],order[j]]=[order[j],order[i]];}
  if(order.every((r,i)=>r===i))order.reverse();
  const entry={order,features:{},choice:'미응답',reason:'',seen:'미응답'};
  localStorage.setItem(key,JSON.stringify(entry));return entry;
}
export function PhotoReview({data}:{data:Fixtures}) {
  const [key]=useState(()=>{
    const id=reviewParticipant();
    return 'choice-photo-answer:'+id;
  });
  const [entry,setEntry]=useState(()=>initial(key));
  const update=(v:Partial<Entry>)=>setEntry(old=>{const next={...old,...v};localStorage.setItem(key,JSON.stringify(next));return next;});
  const rows=data.photo.similarity_results!.slice(0,5);
  return <section id="photo"><h2>2. 대신 고르고 싶은 바지가 있나요?</h2>
    <p>사진 1장과 기존 상위 후보 5개입니다. 먼저 검색 순위 없이 품목·색·핏·기장·포켓을 비교해 주세요. 사진의 표시 순서는 검색 순위와 다릅니다.</p>
    <label>이 원본과 검색 결과를 이전에 본 적이 있나요? <select value={entry.seen} onChange={e=>update({seen:e.target.value})}><option>미응답</option><option>처음 봄</option><option>이전에 봄</option><option>기억나지 않음</option></select></label>
    <div className="review-photo-compare"><aside><img src="/original.png" alt="비교 원본 바지"/><b>원본 · 테스트 바지.png</b><small>원본 상품 ID 미확인</small></aside>
      <div className="review-top5">{entry.order.map((rank,i)=>{const item=rows[rank],label=String.fromCharCode(65+i);return <article key={item.item_id} data-photo-label={label}>
        <b>후보 {label}</b><img src={image(item)} alt={'후보 '+label+'의 상품 사진'}/><p>{money(item.price)}</p>
        {FEATURES.map(feature=><label key={feature}>{feature}<input aria-label={'후보 '+label+' '+feature} placeholder="닮은 점 / 다른 점 / 확인 불가" value={entry.features[label]?.[feature]||''} onChange={e=>update({features:{...entry.features,[label]:{...entry.features[label],[feature]:e.target.value}},sealed:undefined})}/></label>)}
        {entry.revealed&&<div className="photo-revealed"><strong>검색 {rank+1}위 · {item.item_id}</strong><p>{item.name}</p><p>기존 시각 관찰: {NOTES[rank]}</p></div>}
      </article>;})}</div></div>
    <label>사고 싶은 대체 상품 <select aria-label="사고 싶은 대체 상품" value={entry.choice} onChange={e=>update({choice:e.target.value,sealed:undefined})}><option>미응답</option><option>없음</option>{entry.order.map((_,i)=><option key={i}>{'후보 '+String.fromCharCode(65+i)}</option>)}</select></label>
    <label>선택한 이유 / 고를 상품이 없는 이유 <textarea aria-label="사진 선택 이유" value={entry.reason} onChange={e=>update({reason:e.target.value,sealed:undefined})}/></label>
    <button disabled={entry.choice==='미응답'||!entry.reason.trim()||entry.seen==='미응답'} onClick={()=>update({sealed:new Date().toISOString()})}>내 선택 기록 완료</button>
    <button disabled={!entry.sealed} onClick={()=>update({revealed:new Date().toISOString()})}>기록 후 실제 순위·기존 관찰 보기</button>
    <button onClick={()=>download('사진-대체상품-선택.json',{scope:'Single known photo; human self-report; unfilled fields are unverified',participant:reviewParticipant(),entry,mapping:entry.order.map((rank,i)=>({label:String.fromCharCode(65+i),item_id:rows[rank].item_id,rank:rank+1})),automation:automatedReview()})}>사진 선택표 내려받기</button>
    <p>1위 상품과 원본이 같은 제품인지는 미확정입니다. 이전에 결과를 보았거나 순위를 공개한 뒤 수정한 답변은 처음 보는 사람의 판단과 구분합니다. 원단 품질·실착 기장은 사진만으로 확인할 수 없습니다.</p>
  </section>;
}
