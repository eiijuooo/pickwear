import {afterEach,expect,it} from 'vitest';
import {render,screen,cleanup} from '@testing-library/react';
import {Conditions} from '../src/customer/Conditions';
import {SwapStyleBadge,SwapStyleNote} from '../src/customer/SwapStyleNote';
import {limitNotice,unconfirmedMessage} from '../src/searchLimitNotice';
import {searchGuidance} from '../src/searchGuidance';

afterEach(cleanup);
const base={request_id:'test',catalog_version:'v',trace:[]};
const limits=(scopes:string[],reset:string|null)=>({...base,trace:[{stage:'Q4',input_limits:{image:{limit_scope:scopes.length>1?'multiple':scopes[0],reset_at:reset,limit_blockers:scopes.map(scope=>({scope,reset_at:scope.endsWith('_daily')?reset:null}))}}}]});
it('shows actual daily reset in Korea, never infers run or provider reset',()=>{
 expect(limitNotice(limits(['photo_member_daily'],'2026-12-11T00:00:00Z'))).toContain('09:00');
 const run=limitNotice(limits(['run_embedding','photo_service_daily'],null));
 expect(run).toContain('누적');expect(run).toContain('모두 필요');expect(run).not.toContain('내일');
 expect(limitNotice(base)).toContain('아직 확인되지');
});
it('keeps original phrases and puts mood context in the existing disclosure',()=>{
 render(<Conditions result={{...base,parsed_query:{raw:'첫 출근 때 입을 단정한 바지',residual:'첫 때 단정한',preferred_terms:['셔츠']},trace:[
  {stage:'Q3',status:'fallback'},{stage:'Q4',vector_inputs:['text']},{stage:'Q5',source:'index'},
  {stage:'Q6',conditions:{filters:{category_l1:'pants'}},customer_guidance:{version:'query-coverage-v1',semantic_phrases:['단정한'],unconfirmed_phrases:[],unsupported_requirements:[]}}]}}/>);
 expect(screen.queryByText(/첫 때/)).toBeNull();expect(screen.queryByText(/추가 해석 없이/)).toBeNull();
 expect(screen.getByText(/분위기 표현/).closest('details')).not.toBeNull();
});
it('retains explicit unsupported requirements and photo-preserving text failure',()=>{
 render(<Conditions result={{...base,trace:[{stage:'Q4',input_types:['image','text'],vector_inputs:['image']},{stage:'Q5',source:'index'},
 {stage:'Q6',conditions:{filters:{colors:['black']}},customer_guidance:{version:'query-coverage-v1',unsupported_requirements:[{expression:'오늘 배송 가능한 면 100% 바지',requirements:['배송·도착 시점','소재 함량']}]}}]}}/>);
 expect(screen.getByText(/배송·도착 시점·소재 함량/).closest('details')).toBeNull();
 expect(screen.getByText(/문장 전체의 의미 비교는 적용하지 못/)).toBeTruthy();
 expect(screen.queryByText('문장 전체를 유사도 검색에 사용했어요.')).toBeNull();
});
it('does not replay a stitched old residual and handles Korean particles',()=>{
 expect(searchGuidance({...base,parsed_query:{raw:'첫 출근 때 입을 단정한 바지',residual:'첫 때 단정한'},trace:[{stage:'Q3',status:'fallback'}]}).residual).toBe('');
 expect(unconfirmedMessage('와이드')).toContain('’는');expect(unconfirmedMessage('단정한')).toContain('’은');
 expect(unconfirmedMessage('10cm')).toMatch(/^별도 조건/);
});
it('distinguishes direct, neutral, unknown and confirmed other style',()=>{
 render(<>{['direct','neutral','unconfirmed','other_style'].map(kind=><SwapStyleBadge key={kind} item={{item_id:kind,name:kind,price:1,brand:'',swap_style_kind:kind}}/>)}</>);
 for(const text of ['선택 스타일 근거 있음','기본템 후보','스타일 근거 미확인','스타일 외 후보'])expect(screen.getByText(text)).toBeTruthy();
});
it('explains absent evidence without claiming the catalog has no matching product',()=>{
 render(<SwapStyleNote response={{...base,swap_slot:'top',alternatives:[],empty_reason:null,style_selection:{policy:'swap-direct-evidence-v1',reason:'no_direct_candidate',candidate_count:3,direct_count:0,applied:false}}}/>);
 expect(screen.getByText(/이번 교체 후보에는/)).toBeTruthy();expect(screen.queryByText(/전체 상품/)).toBeNull();
});
