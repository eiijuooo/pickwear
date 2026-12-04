import {act,cleanup,renderHook} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {api} from '../src/api';
import {initialState} from '../src/state';
import {useOutfit} from '../src/customer/useOutfit';
import {quickRatios} from '../src/customer/Settings';
vi.mock('../src/api',()=>({ApiError:class extends Error{},api:{outfit:vi.fn(),swap:vi.fn()}}));
const meta={request_id:'board-1',catalog_version:'v-price',trace:[]};
const top={item_id:'top',name:'top',brand:'b',price:30000,slot:'top' as const,set_total_price:110000};
const anchor={item_id:'0007',name:'fixed',brand:'b',price:80000,slot:'bottom' as const,locked:true,set_total_price:110000};
const replacement={...top,item_id:'new-top',price:40000,set_total_price:120000,delta_price:10000};
const board={...meta,sets:[[top,anchor],[{...top,item_id:'second'},anchor]],budget:200000,set_count:2};
function app(){return {s:{...initialState('user'),preferencesReady:true},event:vi.fn().mockResolvedValue(undefined)} as any;}
beforeEach(()=>{vi.clearAllMocks();vi.mocked(api.outfit).mockResolvedValue(board);vi.mocked(api.swap).mockResolvedValue({...meta,request_id:'swap',swap_slot:'top',alternatives:[replacement],empty_reason:null});});
afterEach(cleanup);
it('keeps selected/replaced outfit when settings change until an explicit new request',async()=>{
 const a=app(),{result,rerender}=renderHook(()=>useOutfit(a));
 await act(async()=>result.current.generate(anchor.item_id));
 await act(async()=>result.current.swap('top'));
 act(()=>result.current.replace(replacement));
 expect(result.current.s.board?.sets[0].map(i=>i.item_id)).toEqual(['new-top','0007']);
 a.s={...a.s,controls:{...a.s.controls,budget:100000},confirmedRevision:1};rerender();
 expect(api.outfit).toHaveBeenCalledTimes(1);expect(result.current.s.board?.sets[0][0].set_total_price).toBe(120000);
 await act(async()=>result.current.generate(anchor.item_id));
 expect(api.outfit).toHaveBeenLastCalledWith(expect.objectContaining({budget:100000,anchor_item_id:'0007'}),expect.anything());
 expect(result.current.feedback).toBeUndefined();
});
it('drops a late alternative after changing sets or invalidating edited conditions',async()=>{
 const a=app(),{result}=renderHook(()=>useOutfit(a));await act(async()=>result.current.generate('0007'));
 let resolve!: (v:any)=>void;vi.mocked(api.swap).mockImplementationOnce(()=>new Promise(r=>resolve=r));
 let pending!:Promise<void>;act(()=>{pending=result.current.swap('top');});
 act(()=>result.current.selectSet(1));
 await act(async()=>{resolve({...meta,swap_slot:'top',alternatives:[replacement],empty_reason:null});await pending;});
 expect(result.current.s.swap).toBeUndefined();expect(result.current.s.activeSet).toBe(1);
 await act(async()=>result.current.swap('top'));act(()=>result.current.invalidateAlternatives());
 act(()=>result.current.replace(replacement));expect(result.current.s.board?.sets[1][0].item_id).toBe('second');
});
it('keeps string IDs, locked item, and server total/delta when replacing one slot',async()=>{
 const {result}=renderHook(()=>useOutfit(app()));await act(async()=>result.current.generate('0007'));
 await act(async()=>result.current.swap('bottom'));expect(api.swap).not.toHaveBeenCalled();
 await act(async()=>result.current.swap('top'));act(()=>result.current.replace(replacement));
 expect(result.current.s.board?.sets[0][1]).toMatchObject({item_id:'0007',locked:true,set_total_price:120000});
 expect(result.current.feedback?.after.delta_price).toBe(10000);
 expect(result.current.s.board?.sets[0].reduce((n,i)=>n+i.price,0)).toBe(120000);
});
it('never merges a new catalog alternative into retained old-price items',async()=>{
 const {result}=renderHook(()=>useOutfit(app()));await act(async()=>result.current.generate('0007'));
 vi.mocked(api.swap).mockResolvedValueOnce({...meta,catalog_version:'new-price',swap_slot:'top',alternatives:[replacement],empty_reason:null});
 await act(async()=>result.current.swap('top'));expect(result.current.s.board).toBeUndefined();expect(result.current.s.swap).toBeUndefined();expect(result.current.s.notice).toContain('새 코디');
});
it('only applies quick-choice percentages to keys supplied by the registry',()=>{
 expect(quickRatios(['x','y','z'],'z','x')).toEqual({x:30,y:0,z:70});
 expect(quickRatios(['x','y'],'x','')).toEqual({x:100,y:0});
});
it('drops old alternatives when a different tab changes confirmed ratios without a local edit revision',async()=>{
 const a=app();a.s.confirmedRatios={a:100,b:0};
 const {result,rerender}=renderHook(()=>useOutfit(a));
 await act(async()=>result.current.generate('0007'));
 await act(async()=>result.current.swap('top'));
 expect(result.current.s.swap?.alternatives).toHaveLength(1);
 a.s={...a.s,confirmedRatios:{a:0,b:100}};rerender();
 expect(result.current.s.swap).toBeUndefined();
 act(()=>result.current.replace(replacement));
 expect(result.current.s.board?.sets[0][0].item_id).toBe('top');
 expect(api.outfit).toHaveBeenCalledTimes(1);
});
