import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {CustomerFlow as Customer} from '../src/customer/Customer';
vi.mock('../src/customer/journeyStorage',()=>({saveJourney:vi.fn().mockResolvedValue(undefined),markPage:vi.fn()}));
import {initialState} from '../src/state';
const fixture=vi.hoisted(()=>({app:{} as any}));
vi.mock('../src/useApp',()=>({useApp:()=>fixture.app}));
const meta={request_id:'request',catalog_version:'v',trace:[]};
const items=[{item_id:'a',name:'첫 상품',price:10000,brand:'b'},{item_id:'b',name:'두 번째 상품',price:20000,brand:'b'}];
beforeEach(()=>{
 vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
 fixture.app={s:{...initialState('test'),preferencesReady:true,results:{...meta,similarity_results:items,personalized_results:items}},patch:vi.fn(),dispatch:vi.fn(),event:vi.fn(),preferences:vi.fn(),ratios:vi.fn()};
});
afterEach(()=>{cleanup();vi.restoreAllMocks();});
it('continues from defaults, separates draft from submitted title and submits existing API controls',async()=>{
 fixture.app.s.controls.query='바지';render(<Customer/>);fireEvent.click(screen.getByRole('button',{name:'시작하기'}));fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));await screen.findByLabelText('찾고 싶은 옷');
 fireEvent.click(screen.getByRole('button',{name:'검색 수정'}));
 fireEvent.change(screen.getByLabelText('찾고 싶은 옷'),{target:{value:'아직 검색하지 않은 옷'}});
 expect(screen.getByRole('heading',{name:/“바지” 검색 결과/})).toBeTruthy();expect(fixture.app.dispatch).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'찾기 →'}));
 expect(fixture.app.dispatch).toHaveBeenCalledWith({type:'controls',value:{query:'아직 검색하지 않은 옷',image:undefined,imageName:undefined}});
 expect(fixture.app.patch).toHaveBeenCalledWith(expect.objectContaining({results:undefined,trace:undefined}));
});
it('collapses only successful submitted input and opens an empty or failed new search',async()=>{
 fixture.app.s.controls.query='바지';const view=render(<Customer/>);
 fireEvent.click(screen.getByRole('button',{name:'시작하기'}));fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));
 await screen.findByRole('button',{name:'검색 수정'});
 expect(screen.queryByRole('button',{name:'찾기 →'})).toBeNull();
 expect(document.querySelector('.submitted-search')?.textContent).toContain('바지');
 fireEvent.click(screen.getByRole('button',{name:'검색 수정'}));
 expect(document.activeElement).toBe(screen.getByLabelText('찾고 싶은 옷'));
 fixture.app.s={...fixture.app.s,order:'personal'};view.rerender(<Customer/>);
 expect(screen.getByRole('button',{name:'찾기 →'})).toBeTruthy();
 fixture.app.s={...fixture.app.s,results:{...meta,request_id:'empty',similarity_results:[],personalized_results:[]}};view.rerender(<Customer/>);
 expect(screen.queryByRole('heading',{name:'첫 상품'})).toBeNull();
 expect(screen.getByRole('button',{name:'검색어 바꾸기'})).toBeTruthy();
 fixture.app.s={...fixture.app.s,results:undefined,error:'연결 실패'};view.rerender(<Customer/>);
 expect(screen.getByRole('button',{name:'찾기 →'})).toBeTruthy();
});
it('does not name an omitted photo as the source of keyword-only ranking',async()=>{
 fixture.app.s.controls={...fixture.app.s.controls,image:'old',query:'바지'};
 fixture.app.s.results={...fixture.app.s.results,search_mode:'keyword',trace:[{stage:'Q4',status:'fallback',source:'rule'},{stage:'Q5',source:'keyword'}],parsed_query:{}};
 render(<Customer/>);fireEvent.click(screen.getByRole('button',{name:'시작하기'}));fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));await screen.findByLabelText('찾고 싶은 옷');
 expect(screen.getByRole('button',{name:'관련도순'})).toBeTruthy();
});
it('offers photo removal after a dependency failure, retaining the draft and input focus',async()=>{
 fixture.app.s.controls.image='old';fixture.app.s.error='검색 연결 실패';fixture.app.s.errorCode='search_unavailable';
 render(<Customer/>);fireEvent.click(screen.getByRole('button',{name:'시작하기'}));fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));await screen.findByLabelText('찾고 싶은 옷');fireEvent.change(screen.getByLabelText('찾고 싶은 옷'),{target:{value:'바지'}});
 fireEvent.click(screen.getByRole('button',{name:'사진 빼고 검색어 입력'}));expect((screen.getByLabelText('찾고 싶은 옷') as HTMLInputElement).value).toBe('바지');expect(document.activeElement).toBe(screen.getByLabelText('찾고 싶은 옷'));
});
it('keeps comparison on close and removes products absent in a new result',async()=>{
 const view=render(<Customer/>);fireEvent.click(screen.getByRole('button',{name:'시작하기'}));fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));await screen.findByLabelText('찾고 싶은 옷');fireEvent.click(screen.getByRole('button',{name:'두 상품 비교'}));fireEvent.click(screen.getAllByRole('button',{name:'비교에 담기'})[0]);
 fireEvent.click(screen.getByRole('button',{name:'비교 닫기'}));fireEvent.click(screen.getByRole('button',{name:'두 상품 비교 (1)'}));expect(screen.getByRole('button',{name:'첫 상품 비교에서 빼기'})).toBeTruthy();
 fixture.app.s.results={...meta,similarity_results:[items[1]],personalized_results:[items[1]]};view.rerender(<Customer/>);expect(screen.getByText(/현재 검색 결과에 없는 상품 1개/)).toBeTruthy();expect(screen.queryByRole('button',{name:'첫 상품 비교에서 빼기'})).toBeNull();
});

it('restores the welcome page and completes a chosen API product without requiring an outfit',async()=>{
 render(<Customer/>);
 expect(screen.getByRole('button',{name:'시작하기'})).toBeTruthy();
 expect(screen.queryByLabelText('진행 단계')).toBeNull();
 expect(screen.queryByLabelText('찾고 싶은 옷')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'시작하기'}));
 expect(document.querySelectorAll('.step-number')).toHaveLength(3);
 expect(document.querySelector('.customer-steps [aria-current=step]')?.textContent).toBe('1사용자 설정');
 fireEvent.click(screen.getByRole('button',{name:'상품 찾기 →'}));await screen.findByLabelText('찾고 싶은 옷');
 fireEvent.click(screen.getAllByRole('button',{name:'이 상품으로 선택 마치기 →'})[0]);
 await screen.findByRole('heading',{name:/선택을 마쳤어요/});
 expect(document.querySelector('.customer-steps [aria-current=step]')?.textContent).toBe('3완료');
 expect(screen.getByRole('heading',{name:'첫 상품'})).toBeTruthy();
 expect(screen.queryByRole('heading',{name:'두 번째 상품'})).toBeNull();
 expect(screen.getByText(/구매나 주문이 완료된 것은 아니에요/)).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'상품 찾기로 돌아가기'}));
 await screen.findByLabelText('찾고 싶은 옷');
 expect(document.querySelector('.customer-steps [aria-current=step]')?.textContent).toBe('2상품 찾기');
 expect(screen.getByRole('heading',{name:'첫 상품'})).toBeTruthy();
});
