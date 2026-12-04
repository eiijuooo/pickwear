import type {Controls} from '../types';
import {money} from '../Card';
import {SEASONS} from './SeasonNotice';
const MIN_BUDGET=1;
const OUTER:Record<string,string>={auto:'아우터 자동',yes:'아우터 포함',no:'아우터 제외'};
/** Only the next outfit request changes; this never submits a search or replaces a board. */
export function NextOutfitConditions({value,change}:{value:Controls;change:(v:Partial<Controls>)=>void}) {
  return <details className="next-outfit-conditions"><summary>다음 코디 조건 · {SEASONS[value.season]||'계절 전체'} · {OUTER[value.include_outer]} · {money(value.budget)}</summary>
    <div className="outfit-options">
      <label>계절<select aria-label="다음 코디 계절" value={value.season} onChange={e=>change({season:e.target.value})}>{[['','전체'],['spring','봄'],['summer','여름'],['fall','가을'],['winter','겨울']].map(([v,n])=><option value={v} key={v}>{n}</option>)}</select></label>
      <label>아우터<select aria-label="다음 코디 아우터" value={value.include_outer} onChange={e=>change({include_outer:e.target.value})}>{Object.entries(OUTER).map(([v,n])=><option key={v} value={v}>{n}</option>)}</select></label>
      <label>코디 전체 예산<input aria-label="다음 코디 예산" type="number" min={MIN_BUDGET} step="1000" value={value.budget} onChange={e=>change({budget:Math.max(MIN_BUDGET,Number(e.target.value))})}/></label>
    </div><small>상품 검색의 가격 제한과 별개예요. 다음 ‘이 옷으로 코디’ 요청에 적용하며, 이미 고른 코디는 바꾸지 않아요.</small>
  </details>;
}
