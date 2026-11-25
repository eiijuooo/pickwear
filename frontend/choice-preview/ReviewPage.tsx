import {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {download,image,money} from './types';
import type {Fixtures} from './types';
import type {Item,SwapResponse} from '../src/types';
import './choice.css';
import './review.css';
type Pair={purpose:string;params:{budget:number;season:string;anchor_item_id?:string};variants:Record<string,{sets:Item[][];swaps:SwapResponse[]}>};
const choices=['미응답','그대로 입겠다','한 상품을 바꾸면 입겠다','고를 조합이 없다'];
const photoNotes=[
  ['긴 올리브 바지·직선 통·큰 앞포켓이 닮음','주름·밑단 각도가 다름. 원본 상품 ID가 없어 동일 상품 확정은 보류'],
  ['긴 바지·녹색 계열·큰 패치 포켓이 닮음','원본보다 진한 녹색으로 보이고 다리 폭·밑단 비율이 다름'],
  ['올리브 색·긴 기장·여유 있는 직선 통이 닮음','뒤쪽으로 보이는 사진이라 앞포켓 모양은 확인할 수 없음'],
  ['긴 바지·앞쪽 사각 포켓·직선 실루엣이 닮음','원본보다 회색·갈색 기운이 강하고 구김과 통 비율이 다름'],
  ['카키 올리브·넓은 앞포켓·긴 바지라는 점이 닮음','보이는 다리 길이 비율이 짧고 통이 넓어 보임. 실착 기장은 미확인'],
];
function OutfitForm({id,rows,swap,onChange}:{id:string;rows:Item[];swap?:SwapResponse;onChange:(id:string,v:unknown)=>void}) {
  const [choice,setChoice]=useState('미응답'),[alternative,setAlternative]=useState('미응답'),[reason,setReason]=useState('');
  const update=(c=choice,a=alternative,r=reason)=>onChange(id,{choice:c,alternative:a,reason:r});
  return <article className="review-outfit"><h3>{id} · {money(rows[0].set_total_price!)}</h3>
    <div className="review-items">{rows.map(r=><div key={r.item_id}><img src={image(r)} alt={r.name}/><small>{r.locked?'고정 · ':''}{r.item_id}</small><p>{r.name}</p><b>{money(r.price)}</b></div>)}</div>
    <label>이 목적이라면 <select value={choice} onChange={e=>{setChoice(e.target.value);update(e.target.value);}}>{choices.map(x=><option key={x}>{x}</option>)}</select></label>
    <label>이유·바꾸고 싶은 상품 <input value={reason} onChange={e=>{setReason(e.target.value);update(choice,alternative,e.target.value);}}/></label>
    <details><summary>이 세트의 실제 계산된 상의 교체 대안 보기</summary><div className="review-alternatives">{swap?.alternatives.map(r=><div key={r.item_id}><img src={image(r)} alt={r.name}/><small>{r.item_id}</small><p>{r.name}</p><b>{money(r.price)}</b><p>교체 후 {money(r.set_total_price!)}</p></div>)}</div><label>고를 만한 상의 <select value={alternative} onChange={e=>{setAlternative(e.target.value);update(choice,e.target.value);}}><option>미응답</option><option>없음</option>{swap?.alternatives.map(r=><option key={r.item_id} value={r.item_id}>{r.item_id} · {r.name}</option>)}</select></label><small>다른 슬롯을 바꾸고 싶다면 이유에 적어 주세요. 그 슬롯 대안은 이번 비교 범위 밖입니다.</small></details>
  </article>;
}
export function Review({data}:{data:Fixtures}) {
  const [answers,setAnswers]=useState<Record<string,unknown>>({});
  const pairs=['walk','pants'].map(k=>[k,data.evaluation[k] as Pair] as const);
  const history=data.evaluation.historical as {purpose:string;set:Item[];note:string};
  const update=(id:string,v:unknown)=>setAnswers(old=>({...old,[id]:v}));
  return <main className="review-main"><nav><a href="/">미리보기 A</a> · <a href="/?variant=b">미리보기 B</a> · <a href="/current.html">현재 화면</a></nav>
    <h1>코디 선택 · 사진 비교</h1><p>사람 평가자는 아직 0명입니다. 아래 선택은 직접 작성할 평가표이며, 계산 통과가 착용 의향을 뜻하지 않습니다.</p>
    <section id="outfits"><h2>1. 목적에 맞는 조합을 고를 수 있나요?</h2><p>같은 50후보·20만원·남성/레귤러·클릭 없음, 각 목적 안에서 계절과 고정 상품을 같게 두었습니다. 두 취향의 이름은 X/Y로 가렸습니다.</p>
      <p>운영 코드를 사용한 오프라인 계산 2목적 × 2취향 × 3세트입니다. 새로운 실제 HTTP 검수 결과는 아닙니다.</p>
      {pairs.map(([key,p])=><section key={key}><h2>{p.purpose}</h2><p>가을 입력 · 예산 {money(p.params.budget)}{p.params.anchor_item_id&&' · 고정 '+p.params.anchor_item_id}</p><div className="review-pairs">{Object.entries(p.variants).map(([label,v])=><div key={label}><h3>조건 {label}</h3>{v.sets.map((rows,i)=><OutfitForm key={i} id={key+'-'+label+'-'+(i+1)} rows={rows} swap={v.swaps[i]} onChange={update}/>)}</div>)}</div></section>)}
      <h2>기존 실패 후보 · 반바지 + 패딩</h2><p>{history.purpose}. {history.note}</p><OutfitForm id="historical-padding-shorts" rows={history.set} onChange={update}/><p>상의만 바꿔도 반바지와 패딩은 남습니다. 이 사례의 용도 문제를 상의 교체만으로 해결했다고 평가하지 않습니다.</p>
      <button onClick={()=>download('코디-선택표.json',{scope:'human self-report; unfilled answers are missing',answers})}>작성한 코디 선택표 내려받기</button>
    </section>
    <section id="photo"><h2>2. 원본과 상위 5개</h2><p>표본 1장 · Codex 시각 관찰 1회 · 사람 정답 평가 0명. 우선 볼 특징: 긴 바지 → 올리브/카키 → 직선의 여유 있는 통 → 긴 기장 → 큰 앞포켓.</p><p>이미 보았던 표본의 재검토입니다. 새 사진에 대한 사전 정답 평가나 정식 정확도로 해석하지 않습니다.</p>
      <div className="review-photo-compare"><aside><img src="/original.png" alt="비교 원본 바지"/><b>원본 · 테스트 바지.png</b><small>카탈로그 상품 ID 출처는 미확인</small></aside><div className="review-top5">{data.photo.similarity_results?.slice(0,5).map((r,i)=><article key={r.item_id}><b>{i+1}위 · {r.item_id}</b><img src={image(r)} alt={r.name}/><h3>{r.name}</h3><b>{money(r.price)}</b><p><strong>맞은 점</strong> {photoNotes[i][0]}</p><p><strong>놓친 점</strong> {photoNotes[i][1]}</p></article>)}</div></div>
      <p><b>동일 상품 후보:</b> 1위 5339819는 원본과 같은 제품으로 보이나 동일 상품 확정은 미확인입니다. <b>다른 상품 중 유사 후보:</b> 2383020(전체 2위), 3792520(3위), 6880694(4위), 4396927(5위). 정확한 동일 상품 정답 없이 Recall@k를 계산하지 않습니다.</p>
      <p>대표 약점: 3위는 앞포켓을 확인할 수 없는 방향이고, 기존 6위 7243520은 남색이라 원본 색과 차이가 큽니다. 촬영 광원·노출 차이도 있으므로 실제 색과 기장은 확정하지 않습니다.</p>
    </section>
    <section><h2>3. 현재 화면과 두 안 비교</h2><p>처음에는 목표만 전달합니다. “이 사진과 비슷한 옷을 골라 코디를 만들고, 상의만 바꿔 보세요.”</p><p><a href="/current.html">현재 화면</a> · <a href="/?variant=a">A: 사진·가격을 빠르게 나란히 비교</a> · <a href="/?variant=b">B: 고르기→고정→교체의 다음 행동</a> · <a href="/mobile.html">390px 나란히 보기</a></p><p>처음 쓰는 사람 3명이면 첫 화면을 현재/A/B로 한 명씩 나눌 수 있습니다. 같은 사람이 세 안을 순서대로 쓰면 학습 효과를 별도로 적습니다.</p><p>첫 클릭·도움 요청은 각 화면의 브라우저 기록으로 남고, 막힌 지점·완료·저장 인지는 ‘첫 사용 과제·기록’에서 직접 적습니다. 아직 결과는 미응답입니다.</p></section>
  </main>;
}
fetch('/data.json').then(r=>r.json()).then(data=>createRoot(document.getElementById('root')!).render(<Review data={data}/>));
