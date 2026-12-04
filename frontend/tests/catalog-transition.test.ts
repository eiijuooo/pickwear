import { describe, it, expect } from 'vitest';
import { initialState, reducer, outfitContext } from '../src/state';
import type { Item, SwapResponse } from '../src/types';
const oldMeta={request_id:'board-old',catalog_version:'v20261119-2200',trace:[]};
const pants:Item={item_id:'2383006',name:'wide pants',brand:'fixture',price:63200,slot:'bottom',locked:true};
function opened(){
 const s=initialState('test');s.screen='board';s.anchor=pants.item_id;
 s.board={...oldMeta,sets:[[pants,{...pants,item_id:'shirt',slot:'top',locked:false,price:30000}]],budget:200000,set_count:1};
 s.swap={...oldMeta,request_id:'swap-old',swap_slot:'top',alternatives:[{...pants,item_id:'alt',slot:'top'}],empty_reason:null};
 s.swapContext=outfitContext(s);return s;
}
describe('catalog rollover while an outfit is open',()=>{
 it('never mixes old locked-item prices with a new catalog swap total',()=>{
  const s=opened(),incoming:SwapResponse={...s.swap!,request_id:'swap-new',catalog_version:'v20261125-0215'};
  const next=reducer(s,{type:'swap',value:incoming,key:'0:top',context:outfitContext(s)});
  expect(next.board).toBeUndefined();expect(next.swap).toBeUndefined();expect(next.seen).toEqual({});
  expect(next.refresh).toBe(s.refresh+1);expect(next.notice).toContain('상품 정보');
  expect(next.anchor).toBe(s.anchor);expect(next.controls).toEqual(s.controls);expect(next.ratios).toEqual(s.ratios);
 });
 it('keeps same-version alternatives and API totals untouched',()=>{
  const s=opened();const incoming={...s.swap!,request_id:'same-version',alternatives:[{...pants,item_id:'new-top',slot:'top' as const,set_total_price:99999}]};
  const next=reducer(s,{type:'swap',value:incoming,key:'0:top',context:outfitContext(s)});
  expect(next.board).toBe(s.board);expect(next.swap).toBe(incoming);expect(next.refresh).toBe(s.refresh);
 });
 it('refuses an old alternative button after a new board arrives',()=>{
  const s=opened(),context=outfitContext(s);
  const next=reducer(s,{type:'board',value:{...s.board!,catalog_version:'v20261125-0215',request_id:'board-new'}});
  expect(next.swap).toBeUndefined();
  expect(reducer(next,{type:'replace',item:s.swap!.alternatives[0],slot:'top',context})).toBe(next);
 });
});
