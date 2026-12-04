import type {Item} from '../types';
import {SavedImage} from './SavedConditions';
const SLOTS:Record<string,string>={top:'상의',bottom:'바지',outer:'아우터'};

/** Same API items as the editable rows below; this is not a try-on image. */
export function OutfitOverview({rows,anchor}:{rows:Item[];anchor?:string}) {
  if(!rows.length)return null;
  return <div className="outfit-overview" aria-label="현재 구성 상품 사진">
    {rows.map(item=><figure key={item.item_id}>
      <SavedImage id={item.item_id} name={item.name}/>
      <figcaption>{SLOTS[item.slot||'']||'상품'}{(item.locked||item.item_id===anchor)&&<b> · 고정</b>}</figcaption>
    </figure>)}
  </div>;
}
