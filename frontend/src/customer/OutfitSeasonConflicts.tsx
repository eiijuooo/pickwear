import type {Item} from '../types';
import {SEASONS} from './SeasonNotice';
const SLOTS:Record<string,string>={top:'상의',bottom:'바지',outer:'아우터'};
const THICKNESS:Record<string,string>={thin:'얇음',normal:'보통 두께',thick:'두꺼움'};

export function OutfitSeasonConflicts({rows,anchor,keep,find,disabled}:{rows:Item[];anchor?:string;keep:()=>void;find:()=>void;disabled:boolean}) {
  const conflicts=rows.filter(r=>r.season_registration?.status==='not_listed');
  if(!conflicts.length)return null;
  const fixed=conflicts.some(r=>r.locked||r.item_id===anchor);
  return <div className="season-guidance" role="status" aria-label="현재 코디의 등록 계절 차이">
    <strong>등록 계절이 다른 옷이 있어요.</strong>
    <p className="season-conflict-summary">{conflicts.map(r=>(r.locked||r.item_id===anchor?'고정 ':'')+(SLOTS[r.slot||'']||'상품')).join(' · ')}의 등록 정보는 요청한 {SEASONS[conflicts[0].season_registration!.requested]}과 달라요.</p>
    <details><summary>상품별 계절 정보 확인</summary>{conflicts.map(r=>{const e=r.season_registration!;return <p key={r.item_id}>
      {r.locked||r.item_id===anchor?'고정 ':''}{SLOTS[r.slot||'']||'상품'} · {r.name}: {e.registered.map(k=>SEASONS[k]||k).join('·')} 등록
      {THICKNESS[e.thickness||'']?` · ${THICKNESS[e.thickness!]}`:''}. 요청한 {SEASONS[e.requested]}은 등록되어 있지 않아요.
    </p>;})}
    <small>상의의 계절 등급이 코디 전체의 계절 적합성이나 보온성을 보장하지 않아요. 사진 속 별도 이너는 포함하지 않았어요.</small></details>
    {fixed&&<div className="season-actions"><button disabled={disabled} onClick={keep}>고정 유지하고 다시 추천</button><button onClick={find}>검색에서 다른 고정 상품 고르기</button></div>}
  </div>;
}
