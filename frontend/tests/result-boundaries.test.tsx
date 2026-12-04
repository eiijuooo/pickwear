import {act,cleanup,renderHook,waitFor} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {useApp} from '../src/useApp';
import {api} from '../src/api';
import {initialState,reducer} from '../src/state';
vi.mock('../src/api',()=>({ApiError:class extends Error{},api:{personas:vi.fn(),features:vi.fn(),recommend:vi.fn(),search:vi.fn(),outfit:vi.fn(),swap:vi.fn(),select:vi.fn()}}));
const meta={request_id:'baseline',catalog_version:'v',trace:[]};
const row=(item_id:string,slot:'top'|'bottom')=>({item_id,slot,name:item_id,brand:'b',price:10});
const board={...meta,budget:200000,set_count:2,sets:[[row('top-a','top'),row('anchor','bottom')],[row('top-b','top'),row('anchor','bottom')]]};
const swap={...meta,request_id:'swap-a',swap_slot:'top' as const,alternatives:[row('replacement','top')],empty_reason:null};
beforeEach(()=>{
 vi.resetAllMocks();localStorage.clear();
 vi.mocked(api.personas).mockResolvedValue({...meta,personas:[],default_scores:{a:100}});
 vi.mocked(api.features).mockResolvedValue({...meta,features:{},persona_source:'default'});
 vi.mocked(api.recommend).mockResolvedValue({...meta,recommendations:[row('recommended','top')]});
 vi.mocked(api.search).mockResolvedValue({...meta,similarity_results:[row('old-search','top')],personalized_results:[row('old-search','top')]});
 vi.mocked(api.outfit).mockResolvedValue(board);vi.mocked(api.swap).mockResolvedValue(swap);
});
afterEach(cleanup);

it('removes previous cards and conditions immediately when the query changes',async()=>{
 const {result}=renderHook(()=>useApp());
 await waitFor(()=>expect(result.current.s.results).toBeTruthy());
 act(()=>result.current.dispatch({type:'controls',value:{query:'바지'}}));
 await waitFor(()=>expect(result.current.s.results?.similarity_results).toBeTruthy());
 vi.mocked(api.search).mockImplementationOnce(()=>new Promise(()=>{}));
 act(()=>result.current.dispatch({type:'controls',value:{query:'바지 1원 이하'}}));
 expect(result.current.s.results).toBeUndefined();
 expect(result.current.s.trace).toBeUndefined();
});

it('budget edits immediately discard old board replacement actions',async()=>{
 const {result}=renderHook(()=>useApp());
 act(()=>result.current.patch({screen:'board',anchor:'anchor'}));
 await waitFor(()=>expect(result.current.s.board).toBeTruthy());
 await act(async()=>result.current.swap('top'));
 expect(result.current.s.swap?.alternatives).toHaveLength(1);
 act(()=>result.current.dispatch({type:'controls',value:{budget:100000}}));
 expect(result.current.s.swap).toBeUndefined();
 expect(result.current.s.board).toBeUndefined();
});

it('ignores a completed swap from a different selected set',async()=>{
 let finish!:(value:typeof swap)=>void;
 vi.mocked(api.swap).mockImplementationOnce(()=>new Promise(r=>finish=r));
 const {result}=renderHook(()=>useApp());
 act(()=>result.current.patch({screen:'board',anchor:'anchor'}));
 await waitFor(()=>expect(result.current.s.board).toBeTruthy());
 let task!:Promise<void>;act(()=>{task=result.current.swap('top');});
 act(()=>result.current.patch({activeSet:1,swap:undefined}));
 await act(async()=>{finish(swap);await task;});
 expect(result.current.s.swap).toBeUndefined();
 expect(result.current.s.board?.sets[1][0].item_id).toBe('top-b');
 expect(result.current.s.busy).toBe(false);
});

it('same input sort and find-screen budget edits retain identical result records',async()=>{
 const {result}=renderHook(()=>useApp());
 act(()=>result.current.dispatch({type:'controls',value:{query:'바지'}}));
 await waitFor(()=>expect(result.current.s.results?.similarity_results).toBeTruthy());
 const before=result.current.s.results;
 act(()=>result.current.patch({order:'similarity'}));
 act(()=>result.current.dispatch({type:'controls',value:{budget:300000}}));
 expect(result.current.s.results).toBe(before);
 expect(api.select).not.toHaveBeenCalled();
});

it('keeps the photo recovery action while typing, and clears it when the photo is removed',()=>{
 const s={...initialState('u'),controls:{...initialState('u').controls,image:'existing-photo'},
   error:'사진 한도 안내',errorCode:'image_embedding_unavailable'};
 const typing=reducer(s,{type:'controls',value:{query:'바지'}});
 expect(typing.errorCode).toBe('image_embedding_unavailable');
 const removed=reducer(typing,{type:'controls',value:{image:undefined}});
 expect(removed.controls.query).toBe('바지');
 expect(removed.error).toBe('');
});
