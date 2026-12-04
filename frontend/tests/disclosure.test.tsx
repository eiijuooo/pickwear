import {cleanup,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {Product} from '../src/customer/Product';
import {Conditions} from '../src/customer/Conditions';
import {StyleResult} from '../src/customer/StyleResult';
import {OutfitStyleSummary} from '../src/customer/OutfitStyleSummary';
import {SeasonNotice} from '../src/customer/SeasonNotice';
import {SavedConditions} from '../src/customer/SavedConditions';

afterEach(cleanup);
const style={style_ids:['classic'],labeled_items:8306,catalog_items:9680,feature_version:2} as any;
const item={item_id:'5678982',name:'실제 응답 형태의 바지',price:58900,style_evidence:{status:'held',matched_styles:[],support:0},score:.72,price_checked_at:'2026-11-25'} as any;
const app={s:{styleOptions:[{key:'classic',name:'클래식'}]},event:vi.fn(),fail:vi.fn()} as any;
const closedAncestor=(node:HTMLElement)=>node.closest('details:not([open])');

it('keeps product actions visible and moves classification, date and scores into native disclosures',()=>{
 render(<Product item={item} app={app} onPick={vi.fn()}/>);
 expect(closedAncestor(screen.getByRole('button',{name:'이 옷으로 코디 →'}))).toBeNull();
 expect(closedAncestor(screen.getByText(/판정 보류 · 선택 스타일/))).not.toBeNull();
 expect(closedAncestor(screen.getByText(/가격 확인/))).not.toBeNull();
 expect(closedAncestor(screen.getByText('API 점수 0.72'))).not.toBeNull();
 expect(document.querySelectorAll('.product-info>.style-status')).toHaveLength(0);
 expect(screen.getByText('상품 정보').tagName).toBe('SUMMARY');
 expect(screen.getByText('추천 이유').tagName).toBe('SUMMARY');
});
it('keeps missing image and seasonal conflict evidence outside product details',()=>{
 render(<Product item={{...item,image_observation:{garment_visible:false},season_suitability:{season:'winter',status:'conflict',evidence:{sleeve:'short',thickness:'thin'}}}} app={app}/>);
 expect(closedAncestor(screen.getByText(/포장·상품 정보 사진/))).toBeNull();
 expect(screen.getAllByText(/계절과 다른 대안/).some(e=>!closedAncestor(e))).toBe(true);
});
it('keeps real unapplied conditions visible, but moves ordinary scope and successful interpretation detail inside',()=>{
 const result={request_id:'r',catalog_version:'v',parsed_query:{},trace:[
  {stage:'Q3',unresolved:['통이 넉넉하게']},
  {stage:'Q4',input_types:['image','text'],vector_inputs:['text']},{stage:'Q5',source:'index'},
  {stage:'Q6',conditions:{filters:{colors:['black'],price_max:60000},color_basis:'registered_main_and_reviewed_item_family',ai_applied:{filters:{fit:'over'}},unsupported:[{reason:'color_scope_unresolved',expression:'검정 아닌 듯'}]}}
 ]} as any;
 render(<Conditions result={result}/>);
 for(const text of [/사진은 이번 결과에 반영되지/,/일부 표현은 별도 조건/,/색 조건은 확실하지/])expect(closedAncestor(screen.getByText(text))).toBeNull();
 expect(closedAncestor(screen.getByText(/색 조건은 등록 색상과/))).not.toBeNull();
 expect(closedAncestor(screen.getByText(/추가 해석을 반영했어요/))).not.toBeNull();
 expect(screen.getByText(/적용 조건 · 필수 60,000|적용 조건 · 필수 검정/).tagName).toBe('SUMMARY');
});
it('uses confirmed styles; no evidence remains a warning instead of a false applied claim',()=>{
 const result={applied_style:style,style_coverage:{candidate_count:12,direct_match_count:0}} as any;
 render(<StyleResult style={{...style,style_ids:['street']}} result={result} order="personal" options={app.s.styleOptions} open={vi.fn()}/>);
 expect(screen.getByText('요청 스타일: 클래식')).toBeTruthy();
 expect(closedAncestor(screen.getByText(/스타일 가산이 없어요/))).toBeNull();
 expect(closedAncestor(screen.getByText(/8306\/9680/))).not.toBeNull();
});
it('does not turn anchor-only evidence into a whole-outfit guarantee and retains changed-settings notice',()=>{
 render(<OutfitStyleSummary style={style} rows={[{...item,slot:'bottom',locked:true,style_evidence:{support:1}},{...item,item_id:'top',slot:'top'}]} changed options={app.s.styleOptions}/>);
 expect(closedAncestor(screen.getByText(/현재 설정과 다름/))).toBeNull();
 expect(closedAncestor(screen.getByText('직접 근거: 고정 바지'))).not.toBeNull();
 expect(screen.getByText(/세트 전체의 스타일·착용 적합성을 검증한 결과는 아니/)).toBeTruthy();
});
it('does not leave a blank normal-season notice but still shows a conflict',()=>{
 const info={season:'winter',anchor_conflict:false} as any;
 const v=render(<SeasonNotice info={info} rows={[{...item,slot:'top',season_suitability:{status:'preferred'}}]} showBasis={false}/>);
 expect(v.container.innerHTML).toBe('');
 v.rerender(<SeasonNotice info={info} rows={[{...item,slot:'top',season_suitability:{status:'conflict'}}]} showBasis={false}/>);
 expect(closedAncestor(screen.getByText(/현재 상의는 겨울/))).toBeNull();
});
it('retains save and current editing distinctions inside existing saved-condition sections',()=>{
 render(<SavedConditions record={{snapshot:{params:{target_audience:'women',budget:200000},applied_style:style}} as any} options={app.s.styleOptions}/>);
 expect(screen.getByText(/현재 계정의 쇼핑 대상·스타일과 최신 상품 가격/)).toBeTruthy();
 expect(closedAncestor(screen.getByText(/옵션·사이즈는 판매처/))).not.toBeNull();
 expect(document.querySelectorAll('details')).toHaveLength(2);
});
