import type {State} from '../src/state';
import type {Item,Slot} from '../src/types';
export interface SwapFeedback {before:Item;after:Item;slot:Slot;catalog:string;requestId:string;ids:string[];budget:number;set:number;revision:number}
export function feedbackFor(s:State,item:Item):SwapFeedback|undefined{
  if(!s.swap||!s.board||!s.swapContext)return;
  const rows=s.board.sets[s.activeSet],before=rows.find(i=>i.slot===s.swap!.swap_slot);
  if(!before||before.item_id===s.anchor)return;
  return {before,after:item,slot:s.swap.swap_slot,catalog:s.board.catalog_version,requestId:s.swap.request_id,
    ids:rows.map(i=>i.slot===s.swap!.swap_slot?item.item_id:i.item_id),budget:s.controls.budget,set:s.activeSet,revision:s.preferenceRevision};
}
export function feedbackIsCurrent(s:State,f:SwapFeedback){
  const rows=s.board?.sets[s.activeSet];
  return !!rows&&s.board?.catalog_version===f.catalog&&(s.board.last_swap_request_id??s.board.request_id)===f.requestId&&s.controls.budget===f.budget&&s.activeSet===f.set&&s.preferenceRevision===f.revision
    &&rows.length===f.ids.length&&rows.every((r,i)=>r.item_id===f.ids[i])&&rows[0].set_total_price===f.after.set_total_price;
}
