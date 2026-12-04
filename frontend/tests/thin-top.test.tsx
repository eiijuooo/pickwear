import {act,cleanup,fireEvent,render,renderHook,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {api} from '../src/api';
import {initialState} from '../src/state';
import {useOutfit} from '../src/customer/useOutfit';
import type {StyleContext} from '../src/styleTypes';
import {OutfitPanel} from '../src/customer/OutfitPanel';
vi.mock('../src/api',()=>({ApiError:class extends Error{},imageUrl:(id:string)=>`/api/images/${id}`,api:{outfit:vi.fn(),swap:vi.fn()}}));
const style:StyleContext={preference_mode:'style_v2',style_ids:['casual'],feature_version:1,
 target_audience:'women',policy_version:'r2',label_version:'labels24',catalog_version:'v25',
 label_scope:'partial',labeled_items:24,catalog_items:10246,bonus:0.02};
const meta={request_id:'original-board',catalog_version:'v25',trace:[],applied_style:style};
const top={item_id:'old-top',name:'top',brand:'b',price:30000,slot:'top' as const,set_total_price:150000};
const fixed={...top,item_id:'pants',slot:'bottom' as const,price:80000,locked:true};
const outer={...top,item_id:'outer',slot:'outer' as const,price:40000};
const first={...top,item_id:'thin-one',price:20000,delta_price:-10000,set_total_price:140000};
const second={...first,item_id:'thin-two',price:25000,delta_price:5000,set_total_price:145000};
const board={...meta,sets:[[top,fixed,outer]],budget:200000,set_count:1};
const response=(item:any)=>({...meta,request_id:'swap-trace',swap_slot:'top' as const,alternatives:[item],empty_reason:null});
function app(){return {s:{...initialState('user'),style,preferencesReady:true},event:vi.fn().mockResolvedValue(undefined),dispatch:vi.fn()} as any;}
beforeEach(()=>{vi.stubGlobal('matchMedia',vi.fn(()=>({matches:false,addEventListener:vi.fn(),removeEventListener:vi.fn()})));HTMLElement.prototype.scrollIntoView=vi.fn();vi.clearAllMocks();vi.mocked(api.outfit).mockResolvedValue(board);vi.mocked(api.swap).mockResolvedValue(response(first));});
afterEach(cleanup);
it('explicit condition preserves selected board, original snapshot and search; two swaps use current kept prices',async()=>{
 const a=app(),{result}=renderHook(()=>useOutfit(a));await act(async()=>result.current.generate('pants'));
 act(()=>result.current.setTopRequirement('thin_long_sleeve'));
 expect(result.current.s.board?.sets[0]).toEqual([top,fixed,outer]);expect(api.outfit).toHaveBeenCalledTimes(1);
 await act(async()=>result.current.swap('top'));act(()=>result.current.replace(first));
 expect(result.current.s.board?.request_id).toBe('original-board');
 vi.mocked(api.swap).mockResolvedValue(response(second));await act(async()=>result.current.swap('top'));
 expect(api.swap).toHaveBeenLastCalledWith(expect.objectContaining({top_requirement:'thin_long_sleeve',outfit_request_id:'original-board',item_ids:['thin-one','pants','outer']}),expect.anything());
 act(()=>result.current.replace(second));
 expect(result.current.s.board?.sets[0].map(i=>i.item_id)).toEqual(['thin-two','pants','outer']);
 expect(result.current.s.board?.sets[0].reduce((n,i)=>n+i.price,0)).toBe(145000);
 expect(result.current.feedback?.after.delta_price).toBe(5000);
});
it('condition removal invalidates late alternatives and feedback but never clears the retained board',async()=>{
 const {result}=renderHook(()=>useOutfit(app()));await act(async()=>result.current.generate('pants'));
 act(()=>result.current.setTopRequirement('thin_long_sleeve'));await act(async()=>result.current.swap('top'));
 act(()=>result.current.replace(first));let resolve!:(v:any)=>void;
 vi.mocked(api.swap).mockImplementationOnce(()=>new Promise(r=>resolve=r));let pending!:Promise<void>;
 act(()=>{pending=result.current.swap('top');});act(()=>result.current.setTopRequirement(undefined));
 await act(async()=>{resolve(response(second));await pending;});
 expect(result.current.s.swap).toBeUndefined();expect(result.current.feedback).toBeUndefined();
 expect(result.current.s.board?.sets[0][0].item_id).toBe('thin-one');
 await act(async()=>result.current.swap('top'));
 expect(vi.mocked(api.swap).mock.lastCall?.[0]).not.toHaveProperty('top_requirement');
});
it('new generation sends the restored explicit condition; a failed alternative leaves fixed/outer/total unchanged',async()=>{
 const a=app();a.s.controls.top_requirement='thin_long_sleeve';
 const {result}=renderHook(()=>useOutfit(a));await act(async()=>result.current.generate('pants'));
 expect(api.outfit).toHaveBeenLastCalledWith(expect.objectContaining({top_requirement:'thin_long_sleeve'}),expect.anything());
 vi.mocked(api.swap).mockRejectedValueOnce(new Error('failed'));
 await act(async()=>result.current.swap('top'));
 expect(result.current.s.board?.sets[0]).toEqual([top,fixed,outer]);expect(result.current.s.error).toBe('failed');
 expect(result.current.s.swap).toBeUndefined();expect(result.current.feedback).toBeUndefined();
});
it('asks to apply or clear the top condition instead of claiming outer alternatives are exhausted',async()=>{
 const a=app();function Harness(){const outfit=useOutfit(a);return <><button onClick={()=>void outfit.generate('pants')}>준비</button><OutfitPanel app={a} outfit={outfit} back={()=>{}}/></>;}
 render(<Harness/>);await act(async()=>fireEvent.click(screen.getByText('준비')));
 fireEvent.click(screen.getByText('안에 입을 얇은 긴팔'));
 vi.mocked(api.swap).mockResolvedValueOnce({...response(first),swap_slot:'outer',alternatives:[],empty_reason:'top_requirement_not_applied'});
 await act(async()=>fireEvent.click(screen.getByText('아우터 바꾸기')));
 expect(screen.getByText(/먼저 상의 대안을 적용하거나 상의 조건을 해제/)).toBeTruthy();
 expect(screen.queryByText(/대안을 모두 보았어요/)).toBeNull();
});
