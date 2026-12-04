import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {Settings} from '../src/customer/Settings';
import {initialState} from '../src/state';

const personas=['a','b','c'].map(key=>({key,name:'유형 '+key.toUpperCase(),description:'서버 설명 '+key,profile:{}}));
const custom={a:31.6,b:30.4,c:38};
let app:any;
beforeEach(()=>{
  localStorage.clear();
  app={s:{...initialState('settings-review'),personas,preferencesReady:true,saved:true,
    ratios:custom,confirmedRatios:custom,saveStatus:'저장된 취향'},
    preferences:vi.fn(),ratios:vi.fn(),dispatch:vi.fn(),save:vi.fn()};
});
afterEach(cleanup);
const show=()=>render(<Settings app={app} proceed={vi.fn()}/>);
const group=(name:string)=>within(screen.getByRole('group',{name}));
const primary=()=>group('주로 반영할 유형');
const secondary=()=>group('함께 반영할 유형');
const preset=(name:string)=>group('반영 비율').getByRole('button',{name});

it('keeps all four question contracts in ordered rows with visible choices',()=>{
  show();
  expect([...document.querySelectorAll('.question-grid .settings-row-label')].map(e=>e.textContent))
    .toEqual(['01쇼핑 대상','02핏','03색','04가격 성향']);
  expect(screen.queryByRole('combobox')).toBeNull();
  expect(group('01 쇼핑 대상').getByRole('button',{name:'전체'}).getAttribute('aria-pressed')).toBe('true');
  for(const [name,choice,value] of [['02 핏','상관없음',{fit_pref:'any'}],['03 색','무채색 위주',{color_pref:'neutral'}],['04 가격 성향','저렴하게',{price_pref:'low'}]] as const){
    fireEvent.click(group(name).getByRole('button',{name:choice}));
    expect(app.preferences).toHaveBeenLastCalledWith({...value,description:''});
  }
});

it('shows server descriptions on the selectable cards and identifies unsaved ratios',()=>{
  app.s={...app.s,saveStatus:'저장 중…'};show();
  for(const p of personas)expect(within(primary().getByRole('button',{name:p.name})).getByText(p.description)).toBeTruthy();
  expect(screen.getByText('저장할 비율')).toBeTruthy();
  expect(screen.getByText(/검색·코디·교체에는 전달되지 않아요/)).toBeTruthy();
});

it('shows every custom percentage without silently replacing it with two types',()=>{
  show();
  const current=screen.getByLabelText('현재 반영 비율');
  for(const amount of ['31.6%','30.4%','38%'])expect(within(current).getByText(amount)).toBeTruthy();
  expect(primary().getByRole('button',{name:'유형 C'}).getAttribute('aria-pressed')).toBe('true');
  expect(secondary().getByRole('button',{name:'유형 A'}).getAttribute('aria-pressed')).toBe('true');
  for(const ratio of ['100:0','70:30','50:50'])expect(preset(ratio).getAttribute('aria-pressed')).toBe('false');
  expect(app.ratios).not.toHaveBeenCalled();
  for(const detail of document.querySelectorAll('details'))expect(detail.open).toBe(false);
});

it('uses type buttons as a draft and saves only an explicit preset through the existing ratio action',()=>{
  show();fireEvent.click(primary().getByRole('button',{name:'유형 B'}));
  fireEvent.click(secondary().getByRole('button',{name:'유형 A'}));
  expect(app.ratios).not.toHaveBeenCalled();
  expect(localStorage.getItem('customer_quick_types:settings-review')).toBeNull();
  fireEvent.click(preset('70:30'));
  expect(app.ratios).toHaveBeenCalledExactlyOnceWith({a:30,b:70,c:0});
  expect(localStorage.getItem('customer_quick_types:settings-review')).toBeNull();
});

it('offers only 100:0 when no secondary is chosen, without claiming the custom values were already saved',()=>{
  show();fireEvent.click(secondary().getByRole('button',{name:'없음'}));
  expect((preset('70:30') as HTMLButtonElement).disabled).toBe(true);
  expect((preset('50:50') as HTMLButtonElement).disabled).toBe(true);
  expect((preset('100:0') as HTMLButtonElement).disabled).toBe(false);
  expect(within(screen.getByLabelText('현재 반영 비율')).getByText('31.6%')).toBeTruthy();
  expect(app.ratios).not.toHaveBeenCalled();fireEvent.click(preset('100:0'));
  expect(app.ratios).toHaveBeenCalledExactlyOnceWith({a:0,b:0,c:100});
});

it('restores equal-weight type labels only for matching server-confirmed values',()=>{
  const view=show();fireEvent.click(primary().getByRole('button',{name:'유형 B'}));
  fireEvent.click(secondary().getByRole('button',{name:'유형 A'}));fireEvent.click(preset('50:50'));
  const next={a:50,b:50,c:0};app.s={...app.s,ratios:next,saveStatus:'저장 중…'};
  view.rerender(<Settings app={app} proceed={vi.fn()}/>);
  expect(localStorage.getItem('customer_quick_types:settings-review')).toBeNull();
  app.s={...app.s,confirmedRatios:next,saveStatus:'저장 완료'};view.rerender(<Settings app={app} proceed={vi.fn()}/>);
  view.unmount();show();
  expect(primary().getByRole('button',{name:'유형 B'}).getAttribute('aria-pressed')).toBe('true');
  expect(secondary().getByRole('button',{name:'유형 A'}).getAttribute('aria-pressed')).toBe('true');
  expect(preset('50:50').getAttribute('aria-pressed')).toBe('true');
  cleanup();app.s={...app.s,ratios:{c:100},confirmedRatios:{c:100}};show();
  expect(primary().getByRole('button',{name:'유형 C'}).getAttribute('aria-pressed')).toBe('true');
  expect(secondary().getByRole('button',{name:'없음'}).getAttribute('aria-pressed')).toBe('true');
});

it('retains actual direct adjustment values and does not issue an onboarding or AI analysis request',()=>{
  show();fireEvent.click(screen.getByText('현재 비율 확인 · 직접 조절'));
  const slider=screen.getByRole('slider',{name:'유형 A 비율'}) as HTMLInputElement;
  expect(slider.value).toBe('31.6');fireEvent.change(slider,{target:{value:'40'}});
  expect(app.ratios).toHaveBeenCalledTimes(1);expect(app.ratios.mock.calls[0][0].a).toBe(40);
  expect(app.preferences).not.toHaveBeenCalled();
});

it('does not resave an already confirmed preset and leaves save failure recovery in the settings page',()=>{
  app.s={...app.s,ratios:{a:100},confirmedRatios:{a:100}};show();fireEvent.click(preset('100:0'));
  expect(app.ratios).not.toHaveBeenCalled();cleanup();
  app.s={...app.s,errorCode:'preference_not_saved',saveStatus:'저장 실패 · 다시 저장해 주세요'};show();
  fireEvent.click(screen.getByRole('button',{name:'다시 저장'}));expect(app.save).toHaveBeenCalledTimes(1);
});
