import {afterEach,it,expect,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import {WishlistProvider,WishButton,WishError,Wishlist} from '../src/customer/Wishlist';
import {request} from '../src/api';
import {initialControls} from '../src/state';
vi.mock('../src/memberSession',()=>({MEMBER_MODE:true,currentMember:()=>({id:'test'}),memberEpoch:()=>0,memberHeaders:()=>({}),MEMBER_ERRORS:{}}));
vi.mock('../src/api',()=>({request:vi.fn(),imageUrl:(id:string)=>'/api/images/'+id}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
const row:any={item_id:'001',snapshot:{name:'검정 바지',brand:'상표',price:20000},current:{available:true,price:20000,item:{item_id:'001',name:'검정 바지',brand:'상표',price:20000}}};
it('keeps a failed wish unsaved and retries once while duplicate clicks are locked',async()=>{
 const mock=vi.mocked(request);mock.mockResolvedValueOnce({items:[]} as any);
 render(<WishlistProvider><WishButton id="001"/><WishError id="001"/></WishlistProvider>);await waitFor(()=>expect(mock).toHaveBeenCalledTimes(1));
 mock.mockRejectedValueOnce(Error('저장 실패'));fireEvent.click(screen.getByRole('button',{name:'♡ 상품 찜'}));
 expect(await screen.findByRole('alert')).toHaveProperty('textContent','저장 실패');expect(screen.getByRole('button').getAttribute('aria-pressed')).toBe('false');
 let resolve:(value:any)=>void=()=>{};mock.mockImplementationOnce(()=>new Promise(r=>{resolve=r;}));mock.mockResolvedValueOnce({items:[row]} as any);
 fireEvent.click(screen.getByRole('button'));fireEvent.click(screen.getByRole('button'));expect(mock).toHaveBeenCalledTimes(3);resolve({saved:true});
 await screen.findByRole('button',{name:'♥ 찜 해제'});expect(mock).toHaveBeenCalledTimes(4);
});
it('blocks unavailable wishes from comparison/fixing but preserves snapshot and removal',async()=>{
 vi.mocked(request).mockResolvedValue({items:[{...row,current:{available:false,price:null,item:null,message:'레깅스 제외'}}]} as any);
 const pick=vi.fn();render(<WishlistProvider><Wishlist controls={initialControls} change={vi.fn()} close={vi.fn()} pick={pick}/></WishlistProvider>);
 await screen.findByRole('heading',{name:'검정 바지'});expect((screen.getByRole('button',{name:'이 옷으로 코디 →'}) as HTMLButtonElement).disabled).toBe(true);
 expect((screen.getByRole('button',{name:'비교에 담기'}) as HTMLButtonElement).disabled).toBe(true);expect(screen.getByText(/레깅스 제외/)).toBeTruthy();expect(screen.getByText('찜 당시 20,000원')).toBeTruthy();
 expect((screen.getByRole('button',{name:'♥ 찜 해제'}) as HTMLButtonElement).disabled).toBe(false);expect(pick).not.toHaveBeenCalled();
});
it('keeps selected comparisons when closed and reopened',async()=>{
 vi.mocked(request).mockResolvedValue({items:[row]} as any);
 render(<WishlistProvider><Wishlist controls={initialControls} change={vi.fn()} close={vi.fn()} pick={vi.fn()}/></WishlistProvider>);
 fireEvent.click(await screen.findByRole('button',{name:'비교에 담기'}));
 fireEvent.click(screen.getByRole('button',{name:'비교 닫기'}));
 expect(screen.queryByRole('region',{name:'두 상품 비교'})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'선택한 1개 다시 비교'}));
 expect(screen.getByRole('region',{name:'두 상품 비교'})).toBeTruthy();
 expect(screen.getByText('1/2개 선택')).toBeTruthy();
});

it('shows a failed mutation only on the affected product',async()=>{
 const mock=vi.mocked(request);mock.mockResolvedValueOnce({items:[]} as any);
 render(<WishlistProvider><WishButton id="001"/><WishError id="001"/><WishButton id="002"/><WishError id="002"/></WishlistProvider>);
 await waitFor(()=>expect(mock).toHaveBeenCalledTimes(1));mock.mockRejectedValueOnce(Error('저장 실패'));
 fireEvent.click(screen.getAllByRole('button',{name:'♡ 상품 찜'})[1]);
 await screen.findByRole('alert');expect(screen.getAllByRole('alert')).toHaveLength(1);
 expect(screen.getAllByRole('button')[0].nextElementSibling?.getAttribute('role')).not.toBe('alert');
});

it('uses an accessible heart without triggering the surrounding product selection',async()=>{
 const mock=vi.mocked(request),pick=vi.fn();mock.mockResolvedValueOnce({items:[]} as any);
 render(<WishlistProvider><div onClick={pick}><WishButton id="001"/></div></WishlistProvider>);
 await waitFor(()=>expect(mock).toHaveBeenCalledTimes(1));mock.mockResolvedValueOnce({saved:true} as any).mockResolvedValueOnce({items:[row]} as any);
 const heart=screen.getByRole('button',{name:'♡ 상품 찜'});expect(heart.textContent).toBe('');expect(heart.querySelector('svg')).toBeTruthy();
 fireEvent.click(heart);await screen.findByRole('button',{name:'♥ 찜 해제'});
 expect(pick).not.toHaveBeenCalled();expect(heart.getAttribute('aria-pressed')).toBe('true');
});
