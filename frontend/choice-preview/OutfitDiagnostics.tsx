import {useState} from 'react';
import {image,money,download} from './types';
import type {Fixtures} from './types';
import {automatedReview,reviewParticipant} from './study';
export function OutfitDiagnostics({data}:{data:Fixtures}) {
  const [key]=useState(()=>'choice-missing-top:'+reviewParticipant());
  const [old]=useState(()=>JSON.parse(localStorage.getItem(key)||'{}'));
  const [selection,setSelection]=useState(old.selection||'미응답'),[reason,setReason]=useState(old.reason||'');
  const update=(selection:string,reason:string)=>localStorage.setItem(key,JSON.stringify({selection,reason}));
  const rows=data.boards.value['1734014'].board.sets[0],facts=data.missingTopFacts?.value;
  const extras=data.boardExtras?.value['1734014']?.[0]?.outer;
  return <section id="missing-top"><h2>별도 과제 · 상의가 없는 세트</h2>
    <p>20만원 안에서 이 바지를 고정하고 외출할 코디를 만들려 합니다. 지금 바꿀 수 있는 옷과, 상의가 필요한 경우 선택할 방법을 찾아 보세요.</p>
    <div className="review-items">{rows.map(r=><div key={r.item_id}><img src={image(r)} alt={r.name}/><b>{r.locked?'고정 바지':'아우터'} · {money(r.price)}</b><p>{r.name}</p></div>)}</div>
    <p>현재 합계 {money(rows[0].set_total_price!)}. 상의가 없으므로 상의 교체는 할 수 없습니다. 실제 아우터 교체 대안은 {extras?.alternatives.length??0}개입니다.</p>
    <label>다음에 할 선택 <select value={selection} onChange={e=>{setSelection(e.target.value);update(e.target.value,reason);}}><option>미응답</option><option>다른 세트 확인</option><option>아우터 제외하고 상의 포함</option><option>아우터만 교체</option><option>다른 바지 선택</option><option>계속할 방법을 모르겠음</option></select></label>
    <label>이유·막힌 점 <input value={reason} onChange={e=>{setReason(e.target.value);update(selection,e.target.value);}}/></label>
    <button onClick={()=>download('상의없는세트-선택.json',{participant:reviewParticipant(),automation:automatedReview(),selection,reason,scope:'human self-report; no automatic completion'})}>이 과제 기록 내려받기</button>
    <details><summary>후보·예산 예약 원인과 기존 대안 확인</summary>
      <p>고정 바지 이후 {money(facts?.remaining??21000)}이 남습니다. 이 금액 이하인 상의는 카탈로그에 {facts?.affordable_top_count}개가 있지만, 선택된 상의 풀은 아우터 예약금 11,900원을 더하면 모두 예산을 넘었습니다.</p>
      <p>가장 싼 카탈로그 상의 {facts?.cheapest_catalog_top.item_id}는 {money(facts?.cheapest_catalog_top.price??0)}입니다. 이 상품은 기존 보충 우선순위의 15개에 들지 않았습니다. 가격 계산 오류와 보충·예약 정책의 선택 결과를 구분합니다.</p>
      <p>기존 아우터 제외 조건에서는 같은 바지·예산으로 상의가 있는 세트 3개와 상의 교체가 가능합니다. 미리보기에서 ‘카키 바지’ 검색 → 1734014 고정으로 이 사례를 열 수 있습니다. 운영 정책은 바꾸지 않았습니다.</p>
    </details>
    <h2>계절 미지정과 늦가을 입력 비교</h2>
    <p>기존 반바지+패딩 요청을 같은 사용자 조건·빈 시험 클릭 상태로 다시 계산했습니다. 기존 계절 미지정 3세트의 ID·가격·합계 재현: {data.seasonReview?.historical_output_reproduced?'일치':'미확인'}. 아래는 HTTP가 아닌 운영 함수의 격리 계산입니다.</p>
    {Object.entries(data.seasonReview?.runs||{}).map(([key,value])=><details key={key} className="season-observation"><summary>{key==='unspecified'?'계절 미지정':key==='fall_soft'?'현재 가을 조건 · 순위 가산':'검토안 · 가을 필수 조건'} · {value.summary.sets}세트 / 상의 교체 가능한 세트 {value.summary.swappable_top_sets}개</summary>
      <div className="review-season-sets">{value.board.sets.map((set,i)=><article key={i}><h3>{i+1}안 · {money(set[0].set_total_price!)}</h3><div className="review-items">{set.map(r=><div key={r.item_id}><img src={image(r)} alt={r.name}/><small>{r.item_id}</small><p>{r.name}</p><p>카탈로그 계절: {Array.isArray(r.season)?r.season.join(', '):'정보 없음'}</p></div>)}</div></article>)}</div>
    </details>)}
    <p>가을 가산만으로는 반바지+패딩이 남습니다. 필수 조건 검토안은 가을 속성에 없는 상품을 제외하지만, 실제 보온·착용감이 좋다는 사람 평가는 아닙니다.</p>
  </section>;
}
