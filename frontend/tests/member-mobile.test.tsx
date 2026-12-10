import {MemberHeader} from '../src/customer/MemberHeader';
import {afterEach,expect,it,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {SavedConditions} from '../src/customer/SavedConditions';
import {OutfitPanel} from '../src/customer/OutfitPanel';
import {MemberGate} from '../src/customer/MemberGate';
import {setMember} from '../src/memberSession';
// This suite checks the member UI independently of the caller's build flags.
vi.mock('../src/memberSession', async importOriginal => ({
 ...await importOriginal<typeof import('../src/memberSession')>(), MEMBER_MODE:true,
}));
afterEach(()=>{cleanup();setMember();vi.restoreAllMocks();});
const controls={budget:200000,season:'winter',include_outer:'auto',set_count:3,target_audience:'women',query:''};
it('registration followed by logout returns to login, not another registration form',async()=>{
 vi.spyOn(globalThis,'fetch').mockImplementation(async url=>new Response(JSON.stringify(String(url).endsWith('/register')?{member:{id:'test',username:'new-user',csrf:'test'}}:{member:null})));
 render(<MemberGate><MemberHeader memberMode current="home" home={vi.fn()} search={vi.fn()} closet={vi.fn()} wishlist={vi.fn()} settings={vi.fn()} board={vi.fn()}/><p>고객 화면</p></MemberGate>);
 fireEvent.click(await screen.findByRole('button',{name:'처음이라면 계정 만들기'}));
 fireEvent.change(screen.getByLabelText('아이디'),{target:{value:'new-user'}});
 fireEvent.change(screen.getByLabelText('비밀번호'),{target:{value:'test-password-only'}});
 fireEvent.click(screen.getByRole('button',{name:'가입하고 시작하기'}));
 fireEvent.click(await screen.findByRole('button',{name:'로그아웃'}));
 expect(await screen.findByRole('button',{name:/^로그인$/})).toBeTruthy();
 expect(screen.queryByRole('button',{name:'가입하고 시작하기'})).toBeNull();
});
it.each([['yes','포함'],['no','제외']])('shows the actual API outer value %s in Korean', (value,label)=>{
 const record:any={snapshot:{params:{...controls,include_outer:value},total:100000,remaining:100000,applied_style:{style_ids:[]}}};
 render(<SavedConditions record={record} options={[]}/>);
 expect(screen.getByText(new RegExp('아우터 '+label))).toBeTruthy();
 expect(screen.queryByText(/확인 필요/)).toBeNull();
});
it('set navigation and visible season conflict precede saving without a second save control',()=>{
 const rows:any[]=[{item_id:'001',name:'고정 바지',price:59900,slot:'bottom',locked:true,set_total_price:113700,season_registration:{status:'not_listed',registered:['spring','summer'],requested:'winter',thickness:'thin'}},{item_id:'002',name:'얇은 긴팔',price:23900,slot:'top',sleeve:'long',thickness:'thin',set_total_price:113700},{item_id:'003',name:'아우터',price:29900,slot:'outer',set_total_price:113700}];
 const app:any={s:{controls,preferencesReady:true,confirmedRevision:1,preferenceRevision:1,styleOptions:[]},dispatch:vi.fn(),event:vi.fn(),fail:vi.fn()};
 const outfit:any={s:{board:{sets:[rows],budget:200000,request_id:'source'},anchor:'001',activeSet:0,controls,preferenceRevision:1},generate:vi.fn(),invalidateAlternatives:vi.fn(),setTopRequirement:vi.fn(),swap:vi.fn(),selectSet:vi.fn()};
 const {container}=render(<OutfitPanel app={app} outfit={outfit} back={vi.fn()}/>);
 const save=screen.getByRole('button',{name:'코디 저장'});
 const warning=screen.getByText('등록 계절이 다른 옷이 있어요.');
 expect(warning.compareDocumentPosition(save)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
 expect(screen.getByText('고정 바지의 등록 정보는 요청한 겨울과 달라요.')).toBeTruthy();
 expect(container.querySelector('.set-tabs')!.compareDocumentPosition(container.querySelector('.outfit-products')!)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
 expect(screen.getAllByRole('button',{name:'코디 저장'})).toHaveLength(1);
 expect(screen.getByRole('button',{name:'상의 바꾸기'})).toBeTruthy();
 expect(screen.queryByRole('button',{name:'바지 바꾸기'})).toBeNull();
 expect(container.querySelectorAll('.outfit-products [data-item-id]')).toHaveLength(3);
});
