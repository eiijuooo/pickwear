import {act,cleanup,fireEvent,render,waitFor} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import App from '../src/App';
import {api} from '../src/api';
import {TracePanel} from '../src/TracePanel';
import {Board} from '../src/Board';
import {BudgetSummary} from '../src/BudgetSummary';
import {ScoreBars} from '../src/Card';
import {initialState} from '../src/state';
import type {useApp} from '../src/useApp';
vi.mock('../src/api',()=>({ApiError:class extends Error{},imageUrl:(id:string)=>'/api/images/'+id,readImage:vi.fn(),api:{personas:vi.fn(),features:vi.fn(),recommend:vi.fn(),search:vi.fn(),outfit:vi.fn(),swap:vi.fn(),onboarding:vi.fn(),select:vi.fn(),event:vi.fn(),explain:vi.fn()}}));
const meta={request_id:'ui-only',catalog_version:'fixture-version',trace:[]};
const item={item_id:'0001',name:'검수 상품',brand:'검수 브랜드',price:20000,product_url:'https://example.invalid/0001'};
beforeEach(()=>{window.history.replaceState(null,'','/?dev=1');
 vi.clearAllMocks();localStorage.clear();vi.stubGlobal('scrollTo',vi.fn());
 vi.mocked(api.personas).mockResolvedValue({...meta,personas:[{key:'dynamic_a',name:'첫 동적 유형',description:'서버 설명',profile:{},color:'#123456'},{key:'dynamic_b',name:'둘째 동적 유형',description:'설명2',profile:{},color:'#654321'}],default_scores:{dynamic_a:50,dynamic_b:50}});
 vi.mocked(api.features).mockResolvedValue({...meta,features:{},persona_source:'default'});
 vi.mocked(api.recommend).mockResolvedValue({...meta,recommendations:[item]});
 vi.mocked(api.search).mockResolvedValue({...meta,similarity_results:[item],personalized_results:[{...item,item_id:'0002'}]});
 vi.mocked(api.select).mockResolvedValue({...meta,stored:true,persona_scores:{dynamic_a:100}});
 vi.mocked(api.onboarding).mockResolvedValue({...meta,stored:true,source:'rule',persona_scores:{dynamic_a:100}});
 vi.mocked(api.event).mockResolvedValue({...meta,stored:true});
});
afterEach(()=>{window.history.replaceState(null,'','/');cleanup();vi.unstubAllGlobals();});
async function drawer(){const ui=render(<App/>);await waitFor(()=>expect(api.personas).toHaveBeenCalled());fireEvent.click(ui.getByText('취향 미설정 · 설정하기'));return ui;}
it('keeps only two customer screens, not the prototype picker',()=>{
 const ui=render(<App/>);expect(ui.getByRole('navigation',{name:'화면'})).toBeTruthy();
 expect(ui.queryByText('04 상태 화면 모음')).toBeNull();expect(ui.queryByText('03 취향 서랍')).toBeNull();
});
it('keeps free text and the same DOM input across question changes',async()=>{
 const ui=await drawer();const input=ui.getByLabelText('내 취향을 문장으로');
 fireEvent.change(input,{target:{value:'실용적인 기본 옷'}});expect((ui.getByText('취향 다시 저장') as HTMLButtonElement).disabled).toBe(true);fireEvent.click(ui.getByText('오버'));
 expect(ui.getByLabelText('내 취향을 문장으로')).toBe(input);expect((input as HTMLTextAreaElement).value).toBe('실용적인 기본 옷');
 await waitFor(()=>expect(api.onboarding).toHaveBeenCalledWith(expect.objectContaining({fit_pref:'over',description:'실용적인 기본 옷'}),expect.anything()));
});
it('retains API enums for explicit audience and fit clearing',async()=>{
 const ui=await drawer();fireEvent.change(ui.getByLabelText('쇼핑 대상'),{target:{value:'all'}});
 fireEvent.click(ui.getAllByText('상관없음')[0]);
 await waitFor(()=>expect(api.onboarding).toHaveBeenCalledWith(expect.objectContaining({target_audience:'all',fit_pref:'any'}),expect.anything()));
});
it('uses dynamic personas and autosaves a 100 percent ratio without apply',async()=>{
 const ui=await drawer();const slider=await ui.findByRole('slider',{name:/첫 동적 유형/});fireEvent.change(slider,{target:{value:'100'}});
 await waitFor(()=>expect(api.select).toHaveBeenCalledWith(expect.objectContaining({persona_scores:{dynamic_a:100,dynamic_b:0}})));
 expect(api.explain).not.toHaveBeenCalled();expect(api.onboarding).not.toHaveBeenCalled();
});
it('closes the drawer on Escape',async()=>{
 const ui=await drawer();fireEvent.keyDown(document,{key:'Escape'});expect(ui.queryByRole('dialog')).toBeNull();
});
it('switches response lists without making another search',async()=>{
 const ui=render(<App/>);fireEvent.change(ui.getByLabelText('찾고 싶은 옷'),{target:{value:'조건 검수'}});
 await waitFor(()=>expect(api.search).toHaveBeenCalledTimes(1));await waitFor(()=>expect(ui.getByText('유사도순')).toBeTruthy());
 fireEvent.click(ui.getByText('유사도순'));await act(async()=>{await new Promise(r=>setTimeout(r,500));});expect(api.search).toHaveBeenCalledTimes(1);
});
it('does not mislabel A3 success plus A4 timeout as keyword-only',()=>{
 const ui=render(<TracePanel meta={{...meta,degraded:['ai_interpretation_timeout'],ai:{provider_calls:2},trace:[{stage:'Q4',name:'벡터화',source:'llm',status:'executed',in:1,out:1},{stage:'Q3',name:'보조 해석',source:'fallback',status:'fallback',in:1,out:1}]}}/>);
 expect(ui.queryByText(/AI OFF에서는 텍스트를 키워드로/)).toBeNull();expect(ui.getByText('AI 공급자 호출 2회')).toBeTruthy();expect(ui.getByText('Q4 · 벡터화')).toBeTruthy();
});
it('never invents provider count or missing set scores',()=>{
 const ui=render(<TracePanel meta={meta}/>);expect(ui.getByText('AI 공급자 호출 정보 미제공')).toBeTruthy();
});
function board(sets:ReturnType<typeof initialState>['board']){
 const s=initialState('fixture-user');s.screen='board';s.board=sets;s.anchor='0001';
 const app={s,patch:vi.fn(),dispatch:vi.fn(),swap:vi.fn(),event:vi.fn(),fail:vi.fn()} as unknown as ReturnType<typeof useApp>;
 return {app,ui:render(<Board app={app}/>)};
}
it.each(['top','bottom','outer'] as const)('keeps any %s anchor locked',slot=>{
 const {ui}=board({...meta,budget:200000,set_count:1,sets:[[{...item,slot,locked:true,set_total_price:20000}]]});
 expect(ui.getByText('고정한 옷')).toBeTruthy();expect(ui.queryByText('다른 옷으로')).toBeNull();expect(ui.queryByText('되돌리기')).toBeNull();
});
it('handles fewer sets and a true empty board without dummy cards',()=>{
 const {ui}=board({...meta,budget:200000,set_count:0,sets:[]});expect(ui.getByText(/조건에 맞는 코디가 없어요/)).toBeTruthy();expect(ui.queryByRole('article')).toBeNull();expect(ui.queryByText('3안')).toBeNull();
});
it('renders real price segments, legend and 85 percent marker without inventing a top',()=>{
 const ui=render(<BudgetSummary budget={200000} rows={[{...item,slot:'bottom',price:22900,set_total_price:191900},{...item,item_id:'outer',slot:'outer',price:169000}]}/>);
 expect(ui.getByText('바지 · 22,900원')).toBeTruthy();expect(ui.getByText('아우터 · 169,000원')).toBeTruthy();
 expect(ui.queryByText(/상의 ·/)).toBeNull();expect(ui.getByText('남은 금액 안에서 다른 옷으로 바꿀 수 있어요.')).toBeTruthy();
 expect(parseFloat((ui.container.querySelector('.budget-segments>span') as HTMLElement).style.width)).toBeCloseTo(11.45,6);
 expect(ui.getByText('남은 금액 8,100원')).toBeTruthy();
});
it('places budget before set tabs with API totals and scores',()=>{
 const {ui}=board({...meta,budget:200000,set_count:1,sets:[[{...item,slot:'top',set_total_price:20000,set_score:0.723}]]});
 expect(ui.getByRole('button',{name:/1안.*20,000원.*0.723/})).toBeTruthy();
 expect(ui.getByRole('region',{name:'예산 사용'}).compareDocumentPosition(ui.container.querySelector('.set-tabs')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});
it('shows Korean score labels without changing values',()=>{
 const ui=render(<ScoreBars values={{persona_fit:0.431}}/>);expect(ui.getByText('취향 적합도 · 0.431')).toBeTruthy();
});
