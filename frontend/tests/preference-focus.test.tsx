import {act, cleanup, fireEvent, render} from '@testing-library/react';
import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {useApp} from '../src/useApp';
import {Preferences} from '../src/Preferences';
import {api} from '../src/api';

// Client-only contract doubles: no gateway, Redis, or provider requests.
vi.mock('../src/api',()=>({ApiError:class extends Error{},api:{
  personas:vi.fn(),features:vi.fn(),recommend:vi.fn(),select:vi.fn(),
}}));
const meta={request_id:'focus-test',catalog_version:'fixture',trace:[]};
function Harness(){
  const app=useApp();
  return <><button onClick={()=>app.patch({drawer:true})}>Open preferences</button>
    <div aria-label="results">{app.s.results?.request_id}</div>
    <Preferences app={app}/></>;
}
beforeEach(()=>{
  vi.useFakeTimers();vi.clearAllMocks();localStorage.clear();
  vi.mocked(api.personas).mockResolvedValue({...meta,personas:['a','b'].map(key=>({
    key,name:`Fixture ${key}`,description:'Test only',profile:{},
  })),default_scores:{a:50,b:50}});
  vi.mocked(api.features).mockResolvedValue({...meta,persona_source:'selected',features:{
    persona_scores:{a:50,b:50},preferences:{target_audience:'women',preferred_fit:'over'},
  }});
  vi.mocked(api.recommend).mockResolvedValue({...meta,recommendations:[]});
});
afterEach(()=>{cleanup();vi.useRealTimers();});

it('preserves the same focused slider while save and result requests settle',async()=>{
  let finishSave!:(value:Awaited<ReturnType<typeof api.select>>)=>void;
  vi.mocked(api.select).mockImplementation(()=>new Promise(resolve=>{finishSave=resolve;}));
  const ui=render(<Harness/>);
  await act(async()=>{await vi.advanceTimersByTimeAsync(800);});
  fireEvent.click(ui.getByText('Open preferences'));
  const slider=ui.getAllByRole('slider')[0];slider.focus();
  fireEvent.change(slider,{target:{value:'60'}});
  await act(async()=>{await vi.advanceTimersByTimeAsync(100);});
  fireEvent.change(slider,{target:{value:'70'}});
  await act(async()=>{await vi.advanceTimersByTimeAsync(399);});
  expect(api.select).not.toHaveBeenCalled();
  expect(document.activeElement).toBe(slider);
  await act(async()=>{await vi.advanceTimersByTimeAsync(1);});
  expect(api.select).toHaveBeenCalledTimes(1);
  expect(vi.mocked(api.select).mock.calls[0][0]).toMatchObject({persona_scores:{a:70,b:30}});
  expect(ui.getByRole('status').textContent).toBe('저장 중…');
  expect(document.activeElement).toBe(slider);
  vi.mocked(api.recommend).mockResolvedValue({...meta,request_id:'updated',recommendations:[]});
  await act(async()=>{finishSave({...meta,stored:true,persona_scores:{a:70,b:30}});});
  await act(async()=>{await vi.advanceTimersByTimeAsync(800);});
  expect(ui.getByLabelText('results').textContent).toBe('updated');
  expect(ui.getAllByRole('slider')[0]).toBe(slider);
  expect(document.activeElement).toBe(slider);
  expect((ui.getByLabelText('쇼핑 대상') as HTMLSelectElement).value).toBe('women');
  expect(ui.getByRole('button',{name:'오버'}).getAttribute('aria-pressed')).toBe('true');
});

it('Escape restores the actual opener; reopening does not save unchanged preferences',async()=>{
  const ui=render(<Harness/>);
  await act(async()=>{await vi.advanceTimersByTimeAsync(800);});
  const opener=ui.getByText('Open preferences');opener.focus();fireEvent.click(opener);
  expect(document.activeElement).toBe(ui.getByLabelText('취향 서랍 닫기'));
  fireEvent.keyDown(document,{key:'Escape'});
  expect(ui.queryByRole('dialog')).toBeNull();expect(document.activeElement).toBe(opener);
  fireEvent.click(opener);
  await act(async()=>{await vi.advanceTimersByTimeAsync(800);});
  expect(api.select).not.toHaveBeenCalled();
  expect(ui.getByRole('status').textContent).toBe('저장된 취향');
});
