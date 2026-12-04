import {act,cleanup,fireEvent,render,renderHook,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {api} from '../src/api';
import {initialState} from '../src/state';
import {useOutfit} from '../src/customer/useOutfit';
import {OutfitPanel} from '../src/customer/OutfitPanel';
import {SeasonNotice} from '../src/customer/SeasonNotice';
vi.mock('../src/api',()=>({ApiError:class extends Error{},imageUrl:(id:string)=>`/api/images/${id}`,api:{outfit:vi.fn(),swap:vi.fn()}}));
const meta={request_id:'season-board',catalog_version:'v-price',trace:[]};
const top={item_id:'shirt',name:'상의',brand:'b',price:12000,slot:'top' as const,set_total_price:191000};
const pants={item_id:'pants',name:'고정 바지',brand:'b',price:179000,slot:'bottom' as const,locked:true,set_total_price:191000};
const board={...meta,sets:[[top,pants]],budget:200000,set_count:1};
function app(){const s=initialState('season-user');return {s:{...s,preferencesReady:true,controls:{...s.controls,season:'summer',include_outer:'no'}},event:vi.fn().mockResolvedValue(undefined),dispatch:vi.fn()} as any;}
beforeEach(()=>{vi.stubGlobal('matchMedia',vi.fn(()=>({matches:false,addEventListener:vi.fn(),removeEventListener:vi.fn()})));HTMLElement.prototype.scrollIntoView=vi.fn();vi.clearAllMocks();vi.mocked(api.outfit).mockResolvedValue(board);vi.mocked(api.swap).mockResolvedValue({...meta,swap_slot:'top',alternatives:[],empty_reason:'no_candidates'});});
afterEach(cleanup);
it('season edit clears alternatives and requires a new board before swapping',async()=>{
 const a=app();a.dispatch.mockImplementation((action:any)=>{if(action.type==='controls')a.s.controls={...a.s.controls,...action.value};});function Harness(){const outfit=useOutfit(a);return <><button onClick={()=>void outfit.generate('pants')}>준비</button><OutfitPanel app={a} outfit={outfit} back={()=>{}}/></>;}
 render(<Harness/>);await act(async()=>fireEvent.click(screen.getByText('준비')));
 await act(async()=>fireEvent.click(screen.getByText('상의 바꾸기')));
 expect(screen.queryByText('다음 교체 대안 · 상의')).not.toBeNull();
 fireEvent.change(screen.getByLabelText('계절'),{target:{value:'winter'}});
 expect(screen.queryByText('다음 교체 대안 · 상의')).toBeNull();
 expect((screen.getByText('상의 바꾸기') as HTMLButtonElement).disabled).toBe(true);
 expect(screen.getByText(/현재 코디는 여름 조건/)).toBeTruthy();
 await act(async()=>fireEvent.click(screen.getByText('새 설정으로 코디 받기')));
 await act(async()=>fireEvent.click(screen.getByText('상의 바꾸기')));
 expect(api.outfit).toHaveBeenLastCalledWith(expect.objectContaining({season:'winter',anchor_item_id:'pants'}),expect.anything());
 expect(api.swap).toHaveBeenLastCalledWith(expect.objectContaining({season:'winter',item_ids:['shirt','pants']}),expect.anything());
});
it('summer winter summer ignores late HTTP promises even if transport ignores abort',async()=>{
 const a=app(),pending:Array<(v:any)=>void>=[];
 vi.mocked(api.outfit).mockImplementation(()=>new Promise(r=>pending.push(r)));
 const {result}=renderHook(()=>useOutfit(a));const jobs:Promise<void>[]=[];
 for(const season of ['summer','winter','summer'])act(()=>{result.current.invalidateAlternatives();jobs.push(result.current.generate('pants',{...a.s.controls,season}));});
 const value=(name:string)=>({...board,request_id:name,sets:[[{...top,item_id:name},pants]]});
 await act(async()=>{pending[2](value('latest-summer'));await jobs[2];});
 await act(async()=>{pending[1](value('old-winter'));pending[0](value('old-summer'));await Promise.all(jobs);});
 expect(result.current.s.board?.request_id).toBe('latest-summer');
 expect(result.current.s.board?.sets[0].map(x=>x.item_id)).toEqual(['latest-summer','pants']);
 await act(async()=>result.current.swap('top'));
 expect(api.swap).toHaveBeenLastCalledWith(expect.objectContaining({season:'summer'}),expect.anything());
});
it('shows fixed conflict and uses only the server minimum budget',()=>{
 const change=vi.fn();render(<SeasonNotice info={{policy_version:'v1',season:'winter',top_budget_limit:9100,suitable_top_count:0,minimum_budget:201800,anchor_conflict:true,fallback_sets:3,missing_top_sets:3}} onBudget={change}/>);
 expect(screen.getByText(/선택은 유지했어요/)).toBeTruthy();
 expect(screen.getByText(/일부 세트에는 상의가 없어요/)).toBeTruthy();
 expect(screen.queryByText(/일부 상의는 계절 우선 기준과 달라요/)).toBeNull();
 fireEvent.click(screen.getByText(/201,800원으로 다시 찾기/));expect(change).toHaveBeenCalledWith(201800);
});
