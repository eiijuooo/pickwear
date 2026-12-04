import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {Card} from '../src/Card';
import {api} from '../src/api';
vi.mock('../src/api',()=>({api:{explain:vi.fn()},imageUrl:()=>'/image'}));
afterEach(()=>{cleanup();vi.clearAllMocks();});
const item={item_id:'001',name:'옷',brand:'브랜드',price:10000};
it('sends only result reference and distinguishes cached evidence from summary',async()=>{
 vi.mocked(api.explain).mockResolvedValue({request_id:'new',catalog_version:'v',trace:[{stage:'A5',source:'cache'}],reasons:['관심 종류 신호가 반영됐습니다.'],reason_source:'ai',reason_basis:['recommendation_evidence']});
 render(<Card item={item} user="u" reference="result-old" event={vi.fn()} onError={vi.fn()}/>);
 fireEvent.click(screen.getByText('이유 문장 보기'));
 await waitFor(()=>expect(screen.getByText(/AI 문장 · 캐시 · 추천 계산 근거/)).toBeTruthy());
 expect(api.explain).toHaveBeenCalledWith({user_id:'u',item_ids:['001'],context:'',result_request_id:'result-old'});
});
it('does not label a fallback summary as personalized AI',async()=>{
 vi.mocked(api.explain).mockResolvedValue({request_id:'new',catalog_version:'v',trace:[],reasons:['상품 안내'],reason_source:'template',reason_basis:['product_summary']});
 render(<Card item={item} user="u" event={vi.fn()} onError={vi.fn()}/>);
 fireEvent.click(screen.getByText('이유 문장 보기'));
 await waitFor(()=>expect(screen.getByText(/규칙 문장 · 상품 요약/)).toBeTruthy());
 expect(screen.queryByText(/AI 문장/)).toBeNull();
});
