import {afterEach,expect,it,vi} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {SavedConditions,SavedImage,styleText} from '../src/customer/SavedConditions';
import {MemberGate} from '../src/customer/MemberGate';
import {setMember} from '../src/memberSession';
const options=[{key:'test_a',name:'검수 스타일 가',description:''},{key:'test_b',name:'검수 스타일 나',description:''}];
afterEach(()=>{cleanup();setMember();vi.restoreAllMocks();});
it('only two selected styles receive the OR explanation; no internal identifiers',()=>{
 expect(styleText([],options)).toBe('지정 안 함');
 expect(styleText(['test_a'],options)).toBe('검수 스타일 가');
 expect(styleText(['test_a','test_b'],options)).toContain('둘 중 하나에 맞는 상품을 우대');
 expect(styleText(['deleted_internal_key'],options)).not.toContain('deleted_internal_key');
 const record:any={snapshot:{params:{target_audience:'women',season:'winter',include_outer:'auto',budget:200000,top_requirement:'thin_long_sleeve'},total:100000,remaining:100000,applied_style:{style_ids:['test_a']},outfit_policy:'internal-policy'},edit_basis:{current:{target_audience:'men',style_ids:['test_b']}}};
 const {container}=render(<SavedConditions record={record} options={options}/>);
 expect(container.textContent).toContain('쇼핑 대상 여성 · 계절 겨울');
 expect(container.textContent).toContain('현재 쇼핑 대상 남성');
 expect(container.textContent).toContain('지금 화면에서 바꾼 편집 조건은 대신 적용하지 않아요');
 expect(container.textContent).not.toMatch(/internal-policy|thin_long_sleeve|women|winter/);
});
it('failed current image has a labelled fallback without replacing item identity',()=>{
 render(<SavedImage id="001" name="저장 상품"/>);
 fireEvent.error(screen.getByAltText('저장 상품'));
 expect(screen.getByRole('img',{name:'저장 상품 사진을 불러올 수 없음'})).toBeTruthy();
});
it('password bounds are visible before input with native autocomplete and no paste interceptor',async()=>{
 vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify({member:null})));
 render(<MemberGate><p>customer</p></MemberGate>);
 const input=await screen.findByLabelText('비밀번호');
 expect(input.getAttribute('aria-describedby')).toBe('member-password-help');
 expect(input.getAttribute('minlength')).toBe('12');expect(input.getAttribute('maxlength')).toBe('128');
 expect(input.getAttribute('autocomplete')).toBe('current-password');
 expect(screen.getByText('12~128자로 입력해 주세요.')).toBeTruthy();
 expect(screen.queryByText(/공용 암호/)).toBeNull();
 expect(screen.queryByText('customer')).toBeNull();
 expect(screen.getByText('회원 계정과 저장 안내')).toBeTruthy();
 expect(fireEvent.paste(input,{clipboardData:{getData:()=> 'test-password'}})).toBe(true);
 fireEvent.click(screen.getByRole('button',{name:'처음이라면 계정 만들기'}));
 expect(screen.getByLabelText('비밀번호').getAttribute('autocomplete')).toBe('new-password');
});
