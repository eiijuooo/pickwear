import type {StyleOption} from '../styleTypes';

export function inactiveStyles(ids:string[], options?:StyleOption[]) {
  return ids.filter(id=>options?.find(o=>o.key===id)?.selectable===false);
}
export function InactiveStyles({ids,options,remove}:{ids:string[];options?:StyleOption[];remove?:(key:string)=>void}) {
  const inactive=inactiveStyles(ids,options);
  if(!inactive.length)return null;
  return <div className="notice inactive-styles" role="status">
    <p>이전 선택 {inactive.map(id=>options?.find(o=>o.key===id)?.name||id).join(' · ')}은 보존돼 있지만 현재 스타일 우대에는 적용하지 않아요. 다른 스타일로 바꾸지 않았어요.</p>
    {remove&&inactive.map(id=><button key={id} onClick={()=>remove(id)}>{options?.find(o=>o.key===id)?.name||id} 이전 선택 해제</button>)}
  </div>;
}
