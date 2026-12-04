import {act,cleanup,fireEvent,render,renderHook,within} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {useApp} from '../src/useApp';
import {Preferences} from '../src/Preferences';
import {api} from '../src/api';
import {adjustRatios,initialState} from '../src/state';
vi.mock('../src/api',()=>({ApiError:class extends Error{},api:{personas:vi.fn(),features:vi.fn(),recommend:vi.fn(),select:vi.fn()}}));
const meta={request_id:'isolated',catalog_version:'fixture',trace:[]};
beforeEach(()=>{
 vi.useFakeTimers();vi.clearAllMocks();localStorage.clear();
 vi.mocked(api.personas).mockResolvedValue({...meta,personas:[],default_scores:{a:51,b:49}});
 vi.mocked(api.features).mockResolvedValue({...meta,persona_source:'selected',features:{persona_scores:{a:51,b:49},preferences:{target_audience:'women',preferred_fit:'over'}}});
 vi.mocked(api.recommend).mockResolvedValue({...meta,recommendations:[]});
 vi.mocked(api.select).mockResolvedValue({...meta,stored:true,persona_scores:{a:70,b:30}});
});
afterEach(()=>{cleanup();vi.useRealTimers();});

it('coalesces ratio edits 100ms apart, saves last after 400ms, preserves audience and fit',async()=>{
 const {result}=renderHook(()=>useApp());
 await act(async()=>{await vi.advanceTimersByTimeAsync(800);});
 act(()=>result.current.ratios({a:60,b:40}));
 await act(async()=>{await vi.advanceTimersByTimeAsync(100);});
 act(()=>result.current.ratios({a:70,b:30}));
 await act(async()=>{await vi.advanceTimersByTimeAsync(399);});
 expect(api.select).not.toHaveBeenCalled();
 await act(async()=>{await vi.advanceTimersByTimeAsync(1);});
 expect(api.select).toHaveBeenCalledTimes(1);
 expect(api.select).toHaveBeenCalledWith({user_id:result.current.s.user,persona_scores:{a:70,b:30}});
 expect(result.current.s.controls).toMatchObject({target_audience:'women',fit_pref:'over'});
 expect(result.current.s.saveStatus).toBe('저장 완료');
});

it('keeps the existing zero-other rule: reducing a sole 100 distributes equally',()=>{
 expect(adjustRatios({a:100,b:0,c:0},'a',60)).toEqual({a:60,b:20,c:20});
 expect(adjustRatios({a:100},'a',60)).toEqual({a:100});
});

it('drawer traps both tab boundaries and returns focus to its opener on close',()=>{
 const opener=document.createElement('button');document.body.appendChild(opener);opener.focus();
 const s={...initialState('fixture-user'),drawer:true,ratios:{a:100},saveStatus:'저장 완료'};
 const patch=vi.fn();
 const app={s,patch,preferences:vi.fn(),ratios:vi.fn(),dispatch:vi.fn(),save:vi.fn()} as unknown as ReturnType<typeof useApp>;
 const ui=render(<Preferences app={app}/>);
 const buttons=within(ui.getByRole('dialog')).getAllByRole('button');const first=buttons[0],last=buttons.at(-1)!;
 expect(document.activeElement).toBe(first);
 fireEvent.keyDown(document,{key:'Tab',shiftKey:true});expect(document.activeElement).toBe(last);
 fireEvent.keyDown(document,{key:'Tab'});expect(document.activeElement).toBe(first);
 fireEvent.keyDown(document,{key:'Escape'});expect(patch).toHaveBeenCalledWith({drawer:false});
 ui.rerender(<Preferences app={{...app,s:{...s,drawer:false}}}/>);
 expect(document.activeElement).toBe(opener);opener.remove();
});
