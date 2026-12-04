import {afterEach,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import Candidate from '../demo-candidate/Candidate';
import {initialState} from '../src/state';
import {ResultPreferences} from '../src/SearchContext';
const fixture=vi.hoisted(()=>({app:{} as any}));
vi.mock('../src/useApp',()=>({useApp:()=>fixture.app}));
const items=[{item_id:'a',name:'첫 상품',price:10000},{item_id:'b',name:'둘째 상품',price:20000}];
function setup(){
 vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
 fixture.app={s:{...initialState('unit'),preferencesReady:true,results:{request_id:'r',catalog_version:'v',trace:[],similarity_results:items,personalized_results:items}},patch:vi.fn(),dispatch:vi.fn()};
 const view=render(<Candidate/>);
 fireEvent.click(screen.getByRole('button',{name:'두 상품 비교'}));
 fireEvent.click(screen.getAllByRole('button',{name:'비교에 담기'})[0]);
 fireEvent.click(screen.getAllByRole('button',{name:'비교에 담기'})[0]);
 return view;
}
afterEach(()=>{cleanup();vi.restoreAllMocks();});
it('returns focus on close and retains selected products across reopen and sorting',()=>{
 const view=setup();fireEvent.click(screen.getByRole('button',{name:'비교 닫기'}));
 const toggle=screen.getByRole('button',{name:'두 상품 비교 (2)'});expect(document.activeElement).toBe(toggle);
 fireEvent.click(toggle);fixture.app.s={...fixture.app.s,order:'similarity'};view.rerender(<Candidate/>);
 expect(screen.getByRole('button',{name:'첫 상품 비교에서 빼기'})).toBeTruthy();
 expect(screen.getByRole('button',{name:'둘째 상품 비교에서 빼기'})).toBeTruthy();
});
it('explains cleared selections after changed search input, without old counts or comparison cards',()=>{
 const view=setup();fixture.app.s={...fixture.app.s,controls:{...fixture.app.s.controls,query:'다른 검색'},results:undefined};view.rerender(<Candidate/>);
 expect(screen.getByText('검색 조건이 바뀌어 비교 선택 2개를 해제했어요.')).toBeTruthy();
 expect(screen.getByRole('button',{name:'두 상품 비교'})).toBeTruthy();
 expect(screen.queryByRole('button',{name:'첫 상품 비교에서 빼기'})).toBeNull();
 expect(screen.queryByText('첫 상품')).toBeNull();
});
it('explains a missing candidate on refreshed results and keeps remaining count and removal consistent',()=>{
 const view=setup();fixture.app.s={...fixture.app.s,results:{...fixture.app.s.results,request_id:'r2',similarity_results:[items[1]],personalized_results:[items[1]]}};view.rerender(<Candidate/>);
 expect(screen.getByText('현재 결과에 없는 상품 1개를 비교에서 뺐어요.')).toBeTruthy();
 expect(screen.getByRole('button',{name:'두 상품 비교 (1)'})).toBeTruthy();
 expect(screen.getAllByText('1/2개 선택')).toHaveLength(2);
 fireEvent.click(screen.getByRole('button',{name:'둘째 상품 비교에서 빼기'}));
 expect(screen.getAllByText('0/2개 선택')).toHaveLength(2);
});
it('avoids duplicate unset status but retains visible saving and failure states',()=>{
 const s={...initialState('unit'),results:{request_id:'r',catalog_version:'v',trace:[],persona_source:'default'}};
 const view=render(<ResultPreferences state={s} open={()=>{}} compact/>);
 expect(screen.getByText('기본 취향 · 미저장')).toBeTruthy();expect(screen.queryByText('취향 미설정')).toBeNull();
 view.rerender(<ResultPreferences state={{...s,results:undefined,saveStatus:'저장 중…'}} open={()=>{}} compact/>);expect(screen.getByText('저장 중…')).toBeTruthy();
 view.rerender(<ResultPreferences state={{...s,results:undefined,saveStatus:'저장 실패 · 다시 저장해 주세요'}} open={()=>{}} compact/>);expect(screen.getByText('저장 실패 · 다시 저장해 주세요')).toBeTruthy();
});
