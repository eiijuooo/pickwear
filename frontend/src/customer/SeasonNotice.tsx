import {money} from '../Card';
import type {Item,OutfitSeasonContext} from '../types';

export const SEASONS:Record<string,string>={spring:'봄',summer:'여름',fall:'가을',winter:'겨울'};
const SLEEVES:Record<string,string>={long:'긴팔',short:'반팔',sleeveless:'민소매',three_quarter:'7부 소매'};
const THICKNESS:Record<string,string>={thin:'얇음',normal:'보통 두께',thick:'두꺼움'};

export function SeasonEvidence({item}:{item:Item}) {
  const value=item.season_suitability;if(!value)return null;
  const e=value.evidence;
  return <small className="season-evidence">{SEASONS[value.season]} 상의 기준 · {SLEEVES[e.sleeve||'']||'소매 정보 없음'} · {THICKNESS[e.thickness||'']||'두께 정보 없음'}{value.status==='conflict'?' · 계절과 다른 대안':value.status==='uncertain'?' · 적합 여부 확인 필요':''}</small>;
}

export function SeasonBasis({info}:{info?:OutfitSeasonContext}) {
  return info?<p>{SEASONS[info.season]} · {info.season==='summer'?'짧은 소매·얇은 상의를':'두꺼운 긴팔·니트를'} 먼저 보여드려요. 카탈로그의 계절·소매·두께·품목 기준이며 실제 착용감은 사진과 상품 설명도 확인해 주세요.</p>:null;
}
export function SeasonNotice({info,onBudget,showAnchor=true,rows,showBasis=true}:{info?:OutfitSeasonContext;onBudget?:(amount:number)=>void;showAnchor?:boolean;rows?:Item[];showBasis?:boolean}) {
  if(!info)return null;
  const top=rows?.find(r=>r.slot==='top');
  if(!showBasis&&!(showAnchor&&info.anchor_conflict)&&rows!==undefined&&!['conflict','uncertain'].includes(top?.season_suitability?.status||''))return null;
  return <div className="season-guidance" role="status">
    {showBasis&&<SeasonBasis info={info}/>}
    {showAnchor&&info.anchor_conflict&&<p className="notice">고정한 옷의 계절 정보가 {SEASONS[info.season]}과 다르지만 선택은 유지했어요. 계절을 바꾸거나 고정을 해제할 수 있어요.</p>}
    {rows===undefined&&info.suitable_top_count===0&&<div className="notice">{info.minimum_budget?'남은 예산에서 계절에 맞는 상의를 찾지 못했어요.':'현재 조건에서 계절에 맞는 상의 후보가 부족해요.'} 다른 세트나 예산을 확인해 주세요.
      {info.minimum_budget&&onBudget&&<button onClick={()=>onBudget(info.minimum_budget!)}>상의 조건을 위한 최소 {money(info.minimum_budget)}으로 다시 찾기</button>}
    </div>}
    {rows===undefined&&info.missing_top_sets>0&&<p className="season-note">일부 세트에는 상의가 없어요. 상의가 있는 다른 세트나 아우터 제외·예산 변경을 확인해 주세요.</p>}
    {rows===undefined&&info.fallback_sets>info.missing_top_sets&&info.suitable_top_count>0&&<p className="season-note">일부 상의는 계절 우선 기준과 달라요. 다른 세트나 상의 교체를 확인해 주세요.</p>}
    {top?.season_suitability&&['conflict','uncertain'].includes(top.season_suitability.status)&&<p className="season-note">현재 상의는 {SEASONS[info.season]} 상의 우선 기준을 충족하지 못했거나 정보가 부족해요. 다른 상의나 세트를 확인해 주세요.</p>}
  </div>;
}
