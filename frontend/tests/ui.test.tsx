import {act,cleanup,fireEvent,render} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import App from '../src/App';
import {TracePanel} from '../src/TracePanel';
import {initialState} from '../src/state';
import {readImage} from '../src/api';
const mocked=vi.hoisted(()=>({dispatch:vi.fn(),patch:vi.fn(),fail:vi.fn()}));
vi.mock('../src/useApp',()=>({useApp:()=>({s:initialState('user'),...mocked})}));
vi.mock('../src/api',()=>({readImage:vi.fn()}));
beforeEach(()=>{window.history.replaceState(null,'','/?dev=1');vi.clearAllMocks();vi.stubGlobal('scrollTo',vi.fn());});
afterEach(()=>{window.history.replaceState(null,'','/');cleanup();vi.unstubAllGlobals();});
it('keeps a newer upload when an older decode completes late',async()=>{
 let finish:(s:string)=>void=()=>{};
 vi.mocked(readImage).mockImplementationOnce(()=>new Promise(r=>{finish=r;})).mockResolvedValueOnce('new-image');
 const ui=render(<App/>);const input=ui.getByLabelText('사진 올리기');
 fireEvent.change(input,{target:{files:[new File(['old'],'old.png',{type:'image/png'})]}});
 await act(async()=>{fireEvent.change(input,{target:{files:[new File(['new'],'new.png',{type:'image/png'})]}});});
 await act(async()=>finish('old-image'));
 expect(mocked.dispatch).toHaveBeenCalledTimes(1);
 expect(mocked.dispatch).toHaveBeenCalledWith({type:'controls',value:{image:'new-image',imageName:'new.png'}});
});
it('renders actual trace order/counts without summing nested times',()=>{
 const ui=render(<TracePanel meta={{request_id:'r',catalog_version:'v',trace:[{stage:'Q4',name:'먼저',in:7,out:3,ms:30,source:'rule'},{stage:'Q3',name:'그다음',in:3,out:2,ms:20,source:'skipped'}]}}/>);
 const rows=ui.getAllByRole('row');expect(rows[1].textContent).toContain('Q4');expect(rows[2].textContent).toContain('Q3');expect(rows[1].textContent).toContain('7 → 3');expect(ui.getByText('이 응답에 호출 정보가 없습니다.',{exact:false})).toBeTruthy();
});
