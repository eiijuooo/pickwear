import {act,cleanup,fireEvent,render,renderHook,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {api} from '../src/api';
import {initialState} from '../src/state';
import {useOutfit} from '../src/customer/useOutfit';
import {OutfitPanel} from '../src/customer/OutfitPanel';
import {OutfitSeasonConflicts} from '../src/customer/OutfitSeasonConflicts';
import {OutfitCompletionNotice} from '../src/customer/OutfitCompletionNotice';
import {BudgetSummary} from '../src/BudgetSummary';
import {SeasonNotice} from '../src/customer/SeasonNotice';
vi.mock('../src/api',()=>({ApiError:class extends Error{},imageUrl:(id:string)=>`/api/images/${id}`,api:{outfit:vi.fn(),swap:vi.fn()}}));
const meta={request_id:'original-outfit',catalog_version:'v25',trace:[]};
const style={preference_mode:'style_v2',style_ids:['casual'],policy_version:'r2',label_version:'24',feature_version:1,catalog_version:'v25'};
const top={item_id:'top',name:'현재 상의',brand:'b',price:30000,slot:'top' as const,set_total_price:110000};
const anchor={item_id:'pants',name:'고정 바지',brand:'b',price:80000,slot:'bottom' as const,locked:true,set_total_price:110000};
const replacement={...top,item_id:'new-top',name:'새 상의',price:40000,set_total_price:120000,delta_price:10000};
const board={...meta,applied_style:style,sets:[[top,anchor]],budget:200000,set_count:1};
function app(){return {s:{...initialState('uuid'),style,preferencesReady:true},event:vi.fn().mockResolvedValue(undefined),dispatch:vi.fn()} as any;}
beforeEach(()=>{vi.stubGlobal('matchMedia',vi.fn(()=>({matches:false,addEventListener:vi.fn(),removeEventListener:vi.fn()})));HTMLElement.prototype.scrollIntoView=vi.fn();vi.clearAllMocks();Element.prototype.scrollIntoView=vi.fn();vi.mocked(api.outfit).mockResolvedValue(board as any);vi.mocked(api.swap).mockResolvedValue({...meta,request_id:'swap-one',swap_slot:'top',alternatives:[replacement],empty_reason:null});});
afterEach(cleanup);

it('commits a saved outfit after transitioning its request context and preserves the search input',async()=>{
 const a=app();a.s.controls.query='기존 검색어';
 const {result}=renderHook(()=>useOutfit(a));
 act(()=>result.current.restoreSaved({...board,request_id:'fresh-edit',editing_saved_id:'saved',
   edit_params:{anchor_item_id:'pants',budget:200000,season:'winter',query:'',set_count:1,top_requirement:'thin_long_sleeve'}} as any));
 expect(result.current.s.board?.request_id).toBe('fresh-edit');
 expect(result.current.s.anchor).toBe('pants');expect(result.current.s.controls.top_requirement).toBe('thin_long_sleeve');
 expect(a.dispatch.mock.calls.at(-1)[0].value).not.toHaveProperty('query');
 await act(async()=>result.current.swap('top'));
 expect(api.swap).toHaveBeenLastCalledWith(expect.objectContaining({outfit_request_id:'fresh-edit',item_ids:['top','pants']}),expect.anything());
});

it('preserves original Redis snapshot ID through consecutive replacements and next requests',async()=>{
 const a=app(),{result}=renderHook(()=>useOutfit(a));await act(async()=>result.current.generate('pants'));
 await act(async()=>result.current.swap('top'));act(()=>result.current.replace(replacement));
 expect(result.current.s.board?.request_id).toBe('original-outfit');expect(result.current.s.board?.last_swap_request_id).toBe('swap-one');
 await act(async()=>result.current.swap('top'));
 expect(api.swap).toHaveBeenLastCalledWith(expect.objectContaining({outfit_request_id:'original-outfit',item_ids:['new-top','pants']}),expect.anything());
 expect(result.current.s.board?.sets[0][1]).toMatchObject({item_id:'pants',locked:true,set_total_price:120000});
});
it('labels applied row as current and opens next alternatives, never reapplies the same item',async()=>{
 const a=app();function Harness(){const outfit=useOutfit(a);return <><button onClick={()=>void outfit.generate('pants')}>준비</button><OutfitPanel app={a} outfit={outfit} back={()=>{}}/></>;}
 render(<Harness/>);await act(async()=>fireEvent.click(screen.getByText('준비')));
 await act(async()=>fireEvent.click(screen.getByText('상의 바꾸기')));fireEvent.click(screen.getByText('이 옷으로 교체'));
 expect(screen.getByText('현재 상품 · 교체 적용됨')).toBeTruthy();expect(screen.queryByText('이 옷으로 교체')).toBeNull();
 await act(async()=>fireEvent.click(screen.getByText('다음 상의 대안 보기')));
 const current=screen.getByRole('button',{name:'현재 적용된 상품'}) as HTMLButtonElement;expect(current.disabled).toBe(true);
 expect(screen.getByRole('heading',{name:'다음 교체 대안 · 상의'})).toBeTruthy();
});
it('reports both fixed pants and outer season evidence, with explicit non-mutating navigation',()=>{
 const keep=vi.fn(),find=vi.fn();const e={requested:'winter',registered:['spring','summer'],status:'not_listed' as const,thickness:'thin',scope:'registered_only'};
 const rows=[{...anchor,season_registration:e},{...top,item_id:'outer',name:'블레이저',slot:'outer' as const,season_registration:{...e,registered:['spring','fall'],thickness:'normal'}}];
 render(<OutfitSeasonConflicts rows={rows} anchor="pants" keep={keep} find={find} disabled={false}/>);
 expect(screen.getByText(/고정 바지 · 고정 바지/)).toBeTruthy();expect(screen.getByText(/아우터 · 블레이저/)).toBeTruthy();
 fireEvent.click(screen.getByText('검색에서 다른 고정 상품 고르기'));expect(find).toHaveBeenCalledOnce();expect(keep).not.toHaveBeenCalled();
 fireEvent.click(screen.getByText('고정 유지하고 다시 추천'));expect(keep).toHaveBeenCalledOnce();
});
it('does not call a bounded partial search a best outfit; preserves a usable next action',()=>{
 const find=vi.fn();render(<OutfitCompletionNotice info={{policy_version:'complete-style-v2',status:'selection_limit_reached',anchor_requires_inner:false,can_omit_outer:false,external_owned_clothes_assumed:false,wearing_suitability_verified:false,selection:{}}} onNoOuter={()=>{}} onSearch={find}/>);
 expect(screen.getByText(/일부 계산 결과를 최선/)).toBeTruthy();fireEvent.click(screen.getByText('검색에서 옷 고르기'));expect(find).toHaveBeenCalledOnce();
});
it('keeps server total and money left visible without a technical score threshold',()=>{
 render(<BudgetSummary rows={[top,anchor]} budget={200000}/>);
 expect(screen.getByText('남은 금액 90,000원')).toBeTruthy();expect(screen.queryByText(/세로선/)).toBeNull();
});
it('uses the applied replacement evidence rather than the original board seasonal counts',()=>{
 const info={season:'winter',suitable_top_count:3,fallback_sets:0,missing_top_sets:0} as any;
 const warm={...top,season_suitability:{season:'winter',status:'preferred',priority:3,evidence:{}}} as any;
 const light={...replacement,season_suitability:{season:'winter',status:'conflict',priority:0,evidence:{}}} as any;
 const {rerender}=render(<SeasonNotice info={info} rows={[warm,anchor]}/>);
 expect(screen.queryByText(/현재 상의는 겨울 상의 우선 기준/)).toBeNull();
 rerender(<SeasonNotice info={info} rows={[light,anchor]}/>);
 expect(screen.getByText(/현재 상의는 겨울 상의 우선 기준/)).toBeTruthy();
 rerender(<SeasonNotice info={{...info,fallback_sets:1}} rows={[warm,anchor]}/>);
 expect(screen.queryByText(/일부 상의는/)).toBeNull();
 expect(screen.queryByText(/현재 상의는 겨울 상의 우선 기준/)).toBeNull();
});
