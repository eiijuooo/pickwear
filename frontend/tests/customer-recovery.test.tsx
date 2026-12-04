import {act,cleanup,fireEvent,render,renderHook,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {api,ApiError} from '../src/api';
import {initialState} from '../src/state';
import {useOutfit} from '../src/customer/useOutfit';
import {OutfitPanel} from '../src/customer/OutfitPanel';
vi.mock('../src/api',async importOriginal=>({...await importOriginal<typeof import('../src/api')>(),api:{outfit:vi.fn(),swap:vi.fn()}}));
const meta={request_id:'board',catalog_version:'v',trace:[]};
const top={item_id:'top',name:'top',brand:'b',price:30000,slot:'top' as const,set_total_price:110000};
const pants={...top,item_id:'fixed',slot:'bottom' as const,price:80000,locked:true};
const board={...meta,sets:[[top,pants]],budget:200000,set_count:1};
const alt={...top,item_id:'next',price:40000,set_total_price:120000,delta_price:10000};
const app=()=>({s:{...initialState('user'),preferencesReady:true},event:vi.fn().mockResolvedValue(undefined)} as any);
beforeEach(()=>{vi.clearAllMocks();vi.mocked(api.outfit).mockResolvedValue(board);vi.mocked(api.swap).mockResolvedValue({...meta,swap_slot:'top',alternatives:[alt],empty_reason:null});});
afterEach(cleanup);
it.each([[409,'style_outfit_context_expired'],[503,'style_profile_unavailable'],[409,'style_context_changed']] as const)('keeps the exact board but removes stale alternatives after %s %s',async(status,code)=>{
 const {result}=renderHook(()=>useOutfit(app()));
 await act(async()=>result.current.generate('fixed'));
 await act(async()=>result.current.swap('top'));
 vi.mocked(api.swap).mockRejectedValueOnce(new ApiError(status,{...meta,error:code}));
 await act(async()=>result.current.swap('top'));
 expect(result.current.s.board).toEqual(board);
 expect(result.current.s.anchor).toBe('fixed');expect(result.current.s.swap).toBeUndefined();
 act(()=>result.current.replace(alt));expect(result.current.s.board?.sets[0][0].item_id).toBe('top');
 expect(result.current.feedback).toBeUndefined();
 await act(async()=>result.current.generate(result.current.s.anchor,result.current.s.controls));
 expect(result.current.s.errorCode).toBeUndefined();expect(result.current.s.error).toBe('');
 expect(api.outfit).toHaveBeenLastCalledWith(expect.objectContaining({anchor_item_id:'fixed',budget:200000}),expect.anything());
});

it('requires confirmed settings before rebuilding a retained stale-context board, and permits a failed lookup retry',()=>{
 const style={style_ids:['casual'],feature_version:1},generate=vi.fn(),retryRestore=vi.fn();
 const a={...app(),s:{...app().s,style},retryRestore};
 const outfit={s:{...initialState('user'),board,anchor:'fixed',style,errorCode:'style_context_changed',error:'설정이 바뀌었어요.'},
  generate,invalidateAlternatives:vi.fn(),preferencesChanged:false,recoveryRequired:true} as any;
 const {rerender}=render(<OutfitPanel app={a} outfit={outfit} back={()=>{}}/>);
 fireEvent.click(screen.getByRole('button',{name:'최신 사용자 설정 불러오기'}));expect(retryRestore).toHaveBeenCalledOnce();expect(generate).not.toHaveBeenCalled();
 rerender(<OutfitPanel app={{...a,s:{...a.s,preferencesReady:false}}} outfit={outfit} back={()=>{}}/>);
 expect((screen.getByRole('button',{name:'최신 사용자 설정 불러오기'}) as HTMLButtonElement).disabled).toBe(false);
 rerender(<OutfitPanel app={{...a,s:{...a.s,style:{...style,feature_version:2},controls:{...a.s.controls,target_audience:'women'}}}} outfit={outfit} back={()=>{}}/>);
 fireEvent.click(screen.getByRole('button',{name:'같은 고정 상품으로 코디 다시 요청'}));
 expect(generate).toHaveBeenCalledWith('fixed',expect.objectContaining({budget:200000,target_audience:'women'}));
});
