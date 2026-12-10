import type {Item,SwapResponse} from '../types';

const LABELS:Record<string,string>={direct:'선택 스타일 근거 있음',neutral:'기본템 후보',
  unconfirmed:'스타일 근거 미확인',other_style:'스타일 외 후보'};

export function SwapStyleBadge({item}:{item:Item}){
  const text=typeof item.swap_style_kind==='string'?LABELS[item.swap_style_kind]:'';
  return text?<p className="support-note">{text}</p>:null;
}

export function SwapStyleNote({response}:{response:SwapResponse}){
  const info=response.style_selection;
  if(!info||info.policy!=='swap-direct-evidence-v1')return null;
  const text=info.reason==='no_direct_candidate'
    ?'이번 교체 후보에는 선택 스타일의 직접 근거가 없어요. 다른 조건에 맞는 후보를 보여드려요.'
    :info.reason==='direct_below_season_priority'
    ?'선택 스타일 근거가 있는 후보도 있지만, 계절 조건에 더 맞는 후보를 먼저 보여드려요.'
    :'계절·예산 조건을 지키면서 선택 스타일 근거가 있는 후보를 먼저 보여드려요.';
  return <p className="support-note">{text}</p>;
}
