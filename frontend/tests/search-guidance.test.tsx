import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { ApiError } from '../src/api';
import { discountPercent } from '../src/Card';
import { SearchGuidance, ResultPreferences } from '../src/SearchContext';
import { initialState, reducer } from '../src/state';
import type { SearchResponse } from '../src/types';
const result: SearchResponse = {request_id:'r',catalog_version:'v',search_mode:'hybrid',
  parsed_query:{raw:'카키 바지 주말 산책',category_l1:'pants',colors:['khaki'],residual:'주말 산책',sources:{colors:'rule'}},
  ai:{records:[{point:'A4',failure_category:'timeout',status:'fail'}]},
  trace:[{stage:'Q3',status:'fallback'},{stage:'Q6',conditions:{filters:{},ranking:{category_l1:'pants',colors:['khaki']},ignored:{}}}]};
afterEach(cleanup);
it.each([false,true])('healthy default profile is not a read failure, prior save=%s',(saved)=>{
  const state=initialState('new-or-expired');state.saved=saved;state.saveStatus='취향 미설정';
  state.results={...result,persona_source:'default',degraded:['redis'],
    trace:[{stage:'features',source:'store',status:'executed'},{stage:'cache',source:'cache',status:'fallback'}]};
  state.resultRatios={a:100};state.confirmedRatios={a:100};state.ratios={a:100};
  state.resultPreferenceRevision=0;state.personas=[{key:'a',name:'유형',description:'',profile:{}}];
  const ui=render(<ResultPreferences state={state} open={()=>{}}/>);
  expect(ui.getByText(/기본값\(미저장\)/)).toBeTruthy();
  expect(ui.queryByText(/조회 실패/)).toBeNull();
});
it('new user gets a read warning only when the feature-read trace confirms failure',()=>{
  const state=initialState('new');state.results={...result,persona_source:'default',degraded:['redis'],
    trace:[{stage:'features',source:'fallback',status:'fallback'}]};state.resultRatios={a:100};
  state.personas=[{key:'a',name:'유형',description:'',profile:{}}];
  const ui=render(<ResultPreferences state={state} open={()=>{}}/>);
  expect(ui.getByRole('status').textContent).toContain('취향 조회 실패');
  expect(ui.getByText(/기본값\(임시 적용\)/)).toBeTruthy();
});
it('formats API discount fractions as percentages without inventing a score',()=>{
  expect(discountPercent(.30000000000000004)).toBe('30%');
  expect(discountPercent(.45110220440881765)).toBe('45.1%');
});
it('distinguishes rank-only color/category from hard filters and preserves residual',()=>{
  const ui=render(<SearchGuidance result={result}/>);
  expect(ui.getByText('필수 조건').parentElement?.textContent).toContain('추가 조건 없음');
  expect(ui.getByText('순위에 반영').parentElement?.textContent).toContain('바지 · 카키');
  expect(ui.getByText(/별도 해석 안 됨/).textContent).toContain('주말 산책');
  expect(ui.getByText(/검색어 해석이 늦어/)).toBeTruthy();
});
it('does not invent conditions for historical responses without Q6 metadata',()=>{
  const ui=render(<SearchGuidance result={{...result,trace:[]}}/>);
  expect(ui.getByText(/필터·순위 구분 정보 없음/)).toBeTruthy();
  expect(ui.queryByText('필수 조건')).toBeNull();
  expect(ui.queryByText(/문장 전체/)).toBeNull();
});
it('only claims text vector use when both Q4 inputs and actual Q5 index use confirm it',()=>{
  const trace=[...result.trace,{stage:'Q4',vector_inputs:['text','image']},{stage:'Q5',source:'index'}];
  const ui=render(<SearchGuidance result={{...result,trace}}/>);
  expect(ui.getByText(/문장 전체를 유사도/)).toBeTruthy();
  ui.rerender(<SearchGuidance result={{...result,trace:trace.map(t=>t.stage==='Q5'?{stage:'Q5',source:'fallback'}:t)}}/>);
  expect(ui.queryByText(/문장 전체/)).toBeNull();
});
it('does not claim a failed combined-input vector was used in keyword results',()=>{
  const ui=render(<SearchGuidance result={{...result,search_mode:'keyword',trace:[...result.trace,{stage:'Q4',in:2,status:'fallback'}]}}/>);
  expect(ui.getByText(/사진은 이번 결과에 반영되지/)).toBeTruthy();
});
it('shows relaxation without presenting the relaxed condition as a current filter',()=>{
  const ui=render(<SearchGuidance result={{...result,trace:[{stage:'Q6',relaxed:['gender','season'],conditions:{filters:{price_max:60000},ranking:{},ignored:{fit:'over'}}}]}}/>);
  expect(ui.getByText('필수 조건').parentElement?.textContent).toContain('60,000원 이하');
  expect(ui.getByText(/완화한 조건/).textContent).toContain('대상·계절');
  expect(ui.getByText(/꺼져 있는 조건/).textContent).toContain('오버핏');
});
it.each([['ai_call_limit','한도'],['permission','연결'],['timeout','늦어'],['ai_disabled','꺼져'],['unknown','분석할 수 없어요']])('photo error %s gives an evidence-based next action',(reason,word)=>{
  const error=new ApiError(503,{error:'image_embedding_unavailable',trace:[{stage:'Q4',status:'fallback',failure_reason:reason}]});
  expect(error.message).toContain(word);expect(error.message).toContain('사진을 빼고');
  if(reason!=='ai_disabled')expect(error.message).not.toContain('꺼져');
});
it('applied taste remains tied to old results while new preferences save',()=>{
  let state=initialState('user');state.ratios={first:100,second:0};
  state=reducer(state,{type:'results',value:result,ratios:{...state.ratios}});
  state=reducer(state,{type:'patch',value:{ratios:{first:0,second:100},saveStatus:'저장 중…'}});
  state.personas=[{key:'first',name:'유형 1',description:'',profile:{}},{key:'second',name:'유형 2',description:'',profile:{}}];
  const ui=render(<ResultPreferences state={state} open={()=>{}}/>);
  expect(ui.getByText('유형 1 100%')).toBeTruthy();
  expect(ui.getByRole('status').textContent).toContain('이전 결과 표시 중');
  state=reducer(state,{type:'results',value:result,ratios:{...state.ratios}});
  ui.rerender(<ResultPreferences state={state} open={()=>{}}/>);
  expect(ui.getByText('유형 2 100%')).toBeTruthy();
});
