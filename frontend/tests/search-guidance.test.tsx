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
it('uses applied server ratios and does not infer them from a saved browser value',()=>{
  const state={...initialState('same-user'),preferencesReady:true,saved:true,resultSaved:true,ratios:{a:100},confirmedRatios:{a:100},resultRatios:{a:100},
    personas:[{key:'a',name:'이전 유형',description:'',profile:{}},{key:'b',name:'서버 유형',description:'',profile:{}}],
    results:{...result,persona_source:'stored',applied_persona_scores:{b:100}}};
  const ui=render(<ResultPreferences state={state} open={()=>{}} compact/>);
  expect(ui.getByText('서버 유형 100%')).toBeTruthy();
  ui.unmount();state.results={...result,persona_source:'stored'} as typeof state.results;
  const legacy=render(<ResultPreferences state={state} open={()=>{}} compact/>);
  expect(legacy.getByText(/구분 정보 없음/)).toBeTruthy();
});
it.each([false,true])('healthy default profile is not a read failure, prior save=%s',(saved)=>{
  const state=initialState('new-or-expired');state.saved=saved;state.saveStatus='취향 미설정';
  state.results={...result,persona_source:'default',applied_persona_scores:{a:100},degraded:['redis'],
    trace:[{stage:'features',source:'store',status:'executed'},{stage:'cache',source:'cache',status:'fallback'}]};
  state.resultRatios={a:100};state.confirmedRatios={a:100};state.ratios={a:100};
  state.resultPreferenceRevision=0;state.personas=[{key:'a',name:'유형',description:'',profile:{}}];
  const ui=render(<ResultPreferences state={state} open={()=>{}}/>);
  expect(ui.getByText(/기본값\(미저장\)/)).toBeTruthy();
  expect(ui.queryByText(/조회 실패/)).toBeNull();
});
it('new user gets a read warning only when the feature-read trace confirms failure',()=>{
  const state=initialState('new');state.results={...result,persona_source:'default',applied_persona_scores:{a:100},degraded:['redis'],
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
  expect(ui.getByText(/별도 조건으로 확인하지 못한 표현/).textContent).toContain('주말 산책');
  expect(ui.getByText(/검색어 해석이 늦어/)).toBeTruthy();
});
it('shows applied AI rank signal and keeps relative-photo expression unresolved',()=>{
  const ui=render(<SearchGuidance result={{...result,parsed_query:{...result.parsed_query,raw:'사진보다 기장이 짧게',fit:'over',sources:{fit:'llm'}},
    trace:[{stage:'Q3',status:'executed',unresolved:['사진보다 기장이 짧게']},
      {stage:'Q6',conditions:{filters:{price_max:100000},ranking:{fit:'over'},ignored:{},
        ai_applied:{filters:{},ranking:{fit:'over'}}}}]}}/>);
  expect(ui.getByText(/추가 해석을 반영했어요/).textContent).toContain('오버핏 (순위 반영)');
  expect(ui.getByText(/별도 조건으로 확인하지 못한 표현/).textContent).toContain('사진보다 기장이 짧게');
  expect(ui.queryByText(/해석이 늦어/)).toBeNull();
});
it('does not claim disabled AI-derived fit was applied',()=>{
  const ui=render(<SearchGuidance result={{...result,trace:[{stage:'Q3',status:'executed',unresolved:[]},
    {stage:'Q6',conditions:{filters:{},ranking:{},ignored:{fit:'over'},ai_applied:{filters:{},ranking:{}}}}]}}/>);
  expect(ui.queryByText(/추가 해석을 반영했어요/)).toBeNull();
  expect(ui.getByText(/꺼져 있는 조건/).textContent).toContain('오버핏');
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
it('warns about unsupported color exclusion while retaining the actual positive rank signal',()=>{
  const ui=render(<SearchGuidance result={{...result,trace:[{stage:'Q6',conditions:{filters:{},ranking:{colors:['khaki']},ignored:{},
    unsupported:[{reason:'color_exclusion_not_supported',expression:'카키는 빼고',color:'khaki'}]}}]}}/>);
  expect(ui.getByText(/색 제외 조건은 적용되지 않았어요/).textContent).toContain('카키는 빼고');
  expect(ui.getByText('순위에 반영').parentElement?.textContent).toContain('카키');
  expect(ui.getByText('필수 조건').parentElement?.textContent).toContain('추가 조건 없음');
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
  state=reducer(state,{type:'results',value:{...result,applied_persona_scores:{...state.ratios}},ratios:{...state.ratios}});
  state=reducer(state,{type:'patch',value:{ratios:{first:0,second:100},saveStatus:'저장 중…'}});
  state.personas=[{key:'first',name:'유형 1',description:'',profile:{}},{key:'second',name:'유형 2',description:'',profile:{}}];
  const ui=render(<ResultPreferences state={state} open={()=>{}}/>);
  expect(ui.getByText('유형 1 100%')).toBeTruthy();
  expect(ui.getByRole('status').textContent).toContain('이전 결과 표시 중');
  state=reducer(state,{type:'results',value:{...result,applied_persona_scores:{...state.ratios}},ratios:{...state.ratios}});
  ui.rerender(<ResultPreferences state={state} open={()=>{}}/>);
  expect(ui.getByText('유형 2 100%')).toBeTruthy();
});

it('keeps a cached photo distinct from failed text meaning and never claims both vectors',()=>{
 const ui=render(<SearchGuidance result={{...result,trace:[...result.trace,
  {stage:'Q4',status:'fallback',input_types:['text','image'],vector_inputs:['image'],input_failures:{text:'ai_call_limit'}},
  {stage:'Q5',source:'index'}]}}/>);
 expect(ui.getByText(/사진과 확인된 문장 조건으로/)).toBeTruthy();
 expect(ui.queryByText(/사진은 이번 결과에 반영되지/)).toBeNull();
 expect(ui.queryByText(/문장 전체를 유사도/)).toBeNull();
});
it('warns about omitted photo even when text vector search succeeds',()=>{
 const ui=render(<SearchGuidance result={{...result,trace:[...result.trace,
  {stage:'Q4',input_types:['text','image'],vector_inputs:['text']},{stage:'Q5',source:'index'}]}}/>);
 expect(ui.getByText(/사진은 이번 결과에 반영되지/)).toBeTruthy();
});
