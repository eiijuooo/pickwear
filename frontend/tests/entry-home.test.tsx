import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
vi.hoisted(()=>{vi.stubEnv('VITE_STYLE_V2','1');vi.stubEnv('VITE_ACCOUNT_AUTH','1');});
import Customer from '../src/customer/Customer';
import {MemberGate} from '../src/customer/MemberGate';
import {setMember} from '../src/memberSession';
import {APP_NAME} from '../src/config';
vi.mock('../src/customer/journeyStorage',()=>({loadJourney:vi.fn().mockResolvedValue(undefined),saveJourney:vi.fn().mockResolvedValue(undefined),markPage:vi.fn()}));

const member={id:'00000000-0000-4000-8000-000000000111',username:'test-member',csrf:'test-only',expires_at:4102444800};
const meta={trace:[],request_id:'entry-test',catalog_version:'test-catalog'};
const style={policy_version:'test-policy',label_version:'test-label',feature_version:1,style_ids:['classic'],target_audience:'women'};
let logged=false,loginFailure=false;
let requests:{path:string;method:string;body:any}[]=[];
beforeEach(()=>{
  localStorage.clear();sessionStorage.clear();setMember();logged=false;loginFailure=false;requests=[];
  vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
  vi.spyOn(globalThis,'fetch').mockImplementation(async(url,init)=>{
    const path=String(url),body=init?.body?JSON.parse(String(init.body)):undefined;
    requests.push({path,method:init?.method||'GET',body});
    const reply=(value:object,status=200)=>new Response(JSON.stringify({...meta,...value}),{status});
    if(path.endsWith('/account/me'))return reply({member:logged?member:null});
    if(path.endsWith('/account/login')||path.endsWith('/account/register')){
      if(loginFailure)return reply({error:'invalid_credentials'},401);
      logged=true;return reply({member});
    }
    if(path.endsWith('/account/logout')){logged=false;return reply({logged_out:true});}
    if(path==='/api/styles')return reply({...style,styles:[{key:'classic',name:'클래식',description:'시험용 설명',available:true,selectable:true}]});
    if(path.startsWith('/api/features/'))return reply({features:{feature_version:1,preferences:{preference_mode:'style_v2',style_ids:['classic'],target_audience:'women'}}});
    if(path==='/api/wishlist')return reply({items:[]});
    if(path==='/api/closet')return reply({outfits:[]});
    if(path==='/api/style-profile')return reply({stored:true,applied_style:style});
    if(path==='/api/recommend')return reply({results:[],applied_style:style});
    throw new Error('unexpected entry API: '+path);
  });
});
afterEach(()=>{cleanup();setMember();vi.restoreAllMocks();});
const mount=()=>render(<MemberGate><Customer/></MemberGate>);
async function login(){
  fireEvent.change(await screen.findByLabelText('아이디'),{target:{value:'test-member'}});
  fireEvent.change(screen.getByLabelText('비밀번호'),{target:{value:'test-only-password'}});
  fireEvent.click(screen.getByRole('button',{name:'로그인'}));
  await screen.findByRole('button',{name:'탐색 시작'});
  await waitFor(()=>expect(window.scrollTo).toHaveBeenCalledWith({top:0,behavior:'instant'}));
  await waitFor(()=>expect(requests.some(r=>r.path.startsWith('/api/features/'))).toBe(true));
}
it('shows the introduction and existing login together; no member/search APIs before login',async()=>{
  mount();await screen.findByLabelText('아이디');
  expect(screen.getByRole('heading',{level:1}).textContent).toContain('사진이나 문장으로');
  expect(screen.getByLabelText('서비스 사용 예시').querySelector('input,button,a,[tabindex]')).toBeNull();
  expect(screen.queryByRole('button',{name:'탐색 시작'})).toBeNull();
  expect(requests.map(r=>r.path)).toEqual(['/api/account/me']);
});
it('retains login inputs on failure, then opens member home without issuing a search',async()=>{
  mount();loginFailure=true;
  fireEvent.change(await screen.findByLabelText('아이디'),{target:{value:'test-member'}});
  fireEvent.change(screen.getByLabelText('비밀번호'),{target:{value:'test-only-password'}});
  fireEvent.click(screen.getByRole('button',{name:'로그인'}));
  await screen.findByRole('alert');
  expect((screen.getByLabelText('아이디') as HTMLInputElement).value).toBe('test-member');
  expect((screen.getByLabelText('비밀번호') as HTMLInputElement).value).toBe('test-only-password');
  expect(screen.queryByRole('button',{name:'저장한 상품'})).toBeNull();
  loginFailure=false;fireEvent.click(screen.getByRole('button',{name:'로그인'}));
  await screen.findByRole('button',{name:'탐색 시작'});
  expect(requests.filter(r=>r.path==='/api/account/login')).toHaveLength(2);
  expect(requests.some(r=>/recommend|personalized-search|budget-set/.test(r.path))).toBe(false);
});
it('uses existing wishlist and closet APIs from home without forcing settings or a new outfit',async()=>{
  mount();await login();
  fireEvent.click(screen.getByRole('button',{name:'저장한 상품'}));
  await screen.findByRole('heading',{name:'내 찜 상품'});
  expect(screen.getByRole('status').textContent).toBe('저장한 상품');
  expect(requests.some(r=>r.path==='/api/wishlist')).toBe(true);
  fireEvent.click(screen.getByRole('button',{name:APP_NAME+' 첫 화면'}));
  fireEvent.click(within(screen.getByRole('navigation',{name:'주요 메뉴'})).getByRole('button',{name:'내 코디'}));
  await screen.findByRole('heading',{name:'아직 저장한 코디가 없어요'});
  expect(requests.some(r=>r.path==='/api/closet')).toBe(true);
  expect(requests.some(r=>/style-profile|recommend|budget-set/.test(r.path))).toBe(false);
});
it('starts exploration at confirmed settings, then uses the existing search step',async()=>{
  mount();await login();fireEvent.click(screen.getByRole('button',{name:'탐색 시작'}));
  await screen.findByRole('heading',{name:'사용자 설정'});
  await waitFor(()=>expect((screen.getByRole('button',{name:'저장하고 상품 찾기 →'}) as HTMLButtonElement).disabled).toBe(false));
  expect(screen.queryByLabelText('찾고 싶은 옷')).toBeNull();
  expect(screen.getByRole('button',{name:'✓ 여성'}).getAttribute('aria-pressed')).toBe('true');
  fireEvent.click(screen.getByRole('button',{name:'저장하고 상품 찾기 →'}));
  await screen.findByLabelText('찾고 싶은 옷');
  expect(document.querySelector('[aria-current=step]')?.textContent).toBe('2상품 찾기');
  expect(requests.filter(r=>r.path==='/api/style-profile')).toHaveLength(1);
  expect(requests.find(r=>r.path==='/api/style-profile')?.body).toMatchObject({user_id:member.id,target_audience:'women',style_ids:['classic']});
});
it('unmounts saved views on session expiry and uses the same public entry again',async()=>{
  mount();await login();fireEvent.click(within(screen.getByRole('navigation',{name:'주요 메뉴'})).getByRole('button',{name:'내 코디'}));
  await screen.findByRole('heading',{name:'아직 저장한 코디가 없어요'});
  await act(async()=>window.dispatchEvent(new Event('member-session-expired')));
  await screen.findByRole('button',{name:'로그인'});
  expect(screen.queryByRole('heading',{name:'아직 저장한 코디가 없어요'})).toBeNull();
  expect(screen.getByRole('heading',{level:1}).textContent).toContain('사진이나 문장으로');
});
