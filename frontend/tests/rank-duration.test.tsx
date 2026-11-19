import {act,cleanup,render} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import App from '../src/App';
import {initialState} from '../src/state';
import type {useApp} from '../src/useApp';
const stub=vi.hoisted(()=>({app:null as unknown as ReturnType<typeof useApp>}));
vi.mock('../src/useApp',()=>({useApp:()=>stub.app}));
afterEach(()=>{cleanup();vi.useRealTimers();vi.unstubAllGlobals();});
it('shows the actual two-place rise for a common item then removes it at 2000ms',()=>{
 vi.useFakeTimers();vi.stubGlobal('scrollTo',vi.fn());
 const row=(id:string)=>({item_id:id,name:id,brand:'fixture',price:10});
 const s=initialState('fixture-user');
 const meta={request_id:'fixture',catalog_version:'fixture',trace:[]};
 stub.app={s:{...s,results:{...meta,recommendations:[row('A'),row('B'),row('C')]}},patch:vi.fn(),dispatch:vi.fn(),event:vi.fn()} as unknown as ReturnType<typeof useApp>;
 const ui=render(<App/>);expect(ui.queryByText('↑ 2')).toBeNull();
 stub.app={...stub.app,s:{...stub.app.s,previous:['A','B','C'],rankUntil:Date.now()+2000,
 results:{...meta,recommendations:[row('C'),row('A'),row('B')]}}};
 ui.rerender(<App/>);
 expect(ui.getByText('↑ 2').closest('article')?.textContent).toContain('C');
 expect(ui.container.querySelectorAll('.rank')).toHaveLength(1);
 act(()=>vi.advanceTimersByTime(1999));expect(ui.getByText('↑ 2')).toBeTruthy();
 act(()=>vi.advanceTimersByTime(1));expect(ui.queryByText('↑ 2')).toBeNull();
});
