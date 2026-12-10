import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen} from '@testing-library/react';
import {TracePanel} from '../src/TracePanel';
import {Product} from '../src/customer/Product';
import {Conditions} from '../src/customer/Conditions';

afterEach(()=>{cleanup();window.history.replaceState(null,'','/');});
const meta={trace:[{stage:'Q4',source:'index',ms:12,in:2,out:2}],request_id:'review',catalog_version:'review'};
const item={item_id:'example',name:'예제 상품',brand:'',price:20000,score:.75,score_components:{persona_fit:.4}};
const app={s:{styleOptions:[]},event:vi.fn(),fail:vi.fn()} as any;
it('requires dev=1 for raw trace and API scores, without removing the customer actions',()=>{
 const view=render(<><TracePanel meta={meta}/><Product item={item} app={app} onPick={vi.fn()}/></>);
 expect(screen.queryByText(/API 점수/)).toBeNull();
 expect(screen.queryByText('실제 처리 기록')).toBeNull();
 expect(screen.getByRole('button',{name:'이 옷으로 코디 →'})).toBeTruthy();
 window.history.replaceState(null,'','/?dev=0');view.rerender(<TracePanel meta={meta}/>);
 expect(screen.queryByText('실제 처리 기록')).toBeNull();
 window.history.replaceState(null,'','/?dev=1');view.rerender(<><TracePanel meta={meta}/><Product item={item} app={app}/></>);
 expect(screen.getByText('실제 처리 기록')).toBeTruthy();
 expect(screen.getByText('API 점수 0.75')).toBeTruthy();
 expect(app.event).not.toHaveBeenCalled();
});
it('keeps a customer fallback warning without exposing diagnostic data',()=>{
 render(<TracePanel meta={{...meta,degraded:['redis']}}/>);
 expect(screen.getByRole('status').textContent).toContain('일부 연결이 불안정');
 expect(screen.queryByText('실제 처리 기록')).toBeNull();
 expect(screen.queryByText('redis')).toBeNull();
});
it('renders unresolved response expressions as escaped text and keeps photo fallback visible',()=>{
 const expression='<img src=x onerror=alert(1)>';
 render(<Conditions result={{...meta,parsed_query:{},trace:[{stage:'Q3',unresolved:['와이드',expression]},{stage:'Q4',input_types:['image','text'],vector_inputs:['text']},{stage:'Q5',source:'index'},{stage:'Q6',conditions:{filters:{colors:['black'],price_max:60000}}}]} as any}/>);
 expect(screen.getByText(/‘와이드’,.*필터 조건으로 적용하지 못했어요/)).toBeTruthy();
 expect(screen.getByText(/사진은 이번 결과에 반영되지 않았어요/)).toBeTruthy();
 expect(document.querySelector('img')).toBeNull();
 expect(screen.getByText(/적용 조건 · 필수/).textContent).toContain('60,000');
});
