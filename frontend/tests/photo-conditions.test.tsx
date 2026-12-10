import {render,cleanup} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {PhotoConditions} from '../src/PhotoConditions';
import type {SearchResponse} from '../src/types';
afterEach(cleanup);
const base:SearchResponse={request_id:'fixture',catalog_version:'fixture',trace:[]};
const photo:NonNullable<SearchResponse['photo_conditions']>={
  policy_version:'fixture',policy_sha256:'fixture',family_label:'그린 계열',status:'estimated',
  ranking_status:'applied',applied:true,category:{value:null,status:'not_observed'},matched_candidates:3,
  color_filter_applied:false,category_filter_applied:false,bonus:.02,
};
it('old and off responses add no photo claims',()=>{
  const view=render(<PhotoConditions result={base}/>);
  expect(view.container.textContent).toBe('');
});
it('distinguishes estimated color from missing product category',()=>{
  const view=render(<PhotoConditions result={{...base,photo_conditions:photo}}/>);
  expect(view.getByText('색 · 그린 계열 추정')).toBeTruthy();
  expect(view.getByText('품목 · 별도 판별 안 함')).toBeTruthy();
  expect(view.getByText(/가산점만/)).toBeTruthy();
});
it.each([
  ['explicit_text_color_priority','문장에 적은 조건'],
  ['no_matching_candidate','가산점을 받은 상품이 없어요'],
  ['photo_vector_not_used','색 보정도 적용하지 않았어요'],
  ['photo_color_uncertain','확실히 구분하기 어려워'],
])('does not claim applied color for %s',(ranking_status,message)=>{
  const view=render(<PhotoConditions result={{...base,photo_conditions:{...photo,ranking_status,applied:false}}}/>);
  expect(view.getByText(new RegExp(message))).toBeTruthy();
  expect(view.queryByText(/가산점만 더했어요/)).toBeNull();
});
it('shows observed category but explicitly keeps the text category in charge',()=>{
  const view=render(<PhotoConditions result={{...base,photo_conditions:{...photo,
    category:{value:'니트/스웨터',status:'observed'},category_source:'text',text_categories:['가디건'],
    primary_color_label:'네이비',neckline:{value:'henley',label:'헨리넥',status:'observed'}}}}/>);
  expect(view.getByText('품목 · 니트/스웨터 추정')).toBeTruthy();
  expect(view.getByText(/검색 품목은 문장에 적은 가디건/)).toBeTruthy();
  expect(view.getByText('목 형태 · 헨리넥 추정')).toBeTruthy();
});
it('separates analysis failure from visual uncertainty',()=>{
  const view=render(<PhotoConditions result={{...base,photo_conditions:{...photo,applied:false,
    ranking_status:'photo_color_uncertain',reason:'photo_analysis_unavailable'}}}/>);
  expect(view.getByText(/성공한 사진 검색 결과와 문장 조건은 유지/)).toBeTruthy();
  expect(view.queryByText(/주된 색을 확실히 구분하기 어려워/)).toBeNull();
});
