import {act,cleanup,renderHook,waitFor} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {useStyleApp} from '../src/useStyleApp';
import {api,request} from '../src/api';
import {queryPayload,recommendPayload,outfitPayload} from '../src/state';
vi.mock('../src/api',()=>({ApiError:class extends Error{},request:vi.fn(),api:{features:vi.fn(),event:vi.fn(),search:vi.fn(),recommend:vi.fn()}}));
const context={preference_mode:'style_v2' as const,style_ids:[],target_audience:null,feature_version:0,policy_version:'p',label_version:'l',catalog_version:'v',styles:[{key:'casual',name:'캐주얼',description:'근거'}],label_scope:'test_fixture_not_ai_quality',labeled_items:12,catalog_items:100,bonus:.02};
const meta={request_id:'r',trace:[],catalog_version:'v',persona_source:'saved'};
beforeEach(()=>{vi.clearAllMocks();localStorage.clear();vi.mocked(request).mockResolvedValue({...meta,...context});vi.mocked(api.features).mockResolvedValue({...meta,features:{feature_version:99,style_version:4,persona_scores:{legacy:100},session_interest:{top:9},preferences:{target_audience:'women',preferred_fit:'over'}}});});
afterEach(cleanup);
it('clears a failed restore only after a successful explicit retry',async()=>{
 const {result}=renderHook(()=>useStyleApp({enabled:false}));
 await waitFor(()=>expect(result.current.s.preferencesReady).toBe(true));
 vi.mocked(api.features).mockRejectedValueOnce(new Error('restore failed'));
 await act(()=>result.current.retryRestore());
 await waitFor(()=>expect(result.current.s.error).toBe('restore failed'));
 expect(result.current.s.preferencesReady).toBe(false);
 await act(()=>result.current.retryRestore());
 expect(result.current.s.preferencesReady).toBe(true);expect(result.current.s.error).toBe('');
 expect(result.current.s.errorCode).toBeUndefined();
});
it('does not migrate legacy ratios, audience or weights into an unconfirmed style profile',async()=>{
 const {result}=renderHook(()=>useStyleApp({enabled:false}));await waitFor(()=>expect(result.current.s.preferencesReady).toBe(true));
 expect(result.current.s.saved).toBe(false);expect(result.current.s.ratios).toEqual({});expect(result.current.s.controls.weights).toEqual({});expect(result.current.s.style?.feature_version).toBe(4);
 expect(queryPayload(result.current.s)).not.toHaveProperty('personalization_weight');expect(recommendPayload(result.current.s)).not.toHaveProperty('preferred_fit');
 expect(outfitPayload(result.current.s)).toHaveProperty('policy_version','p');
});
it('deduplicates a pending save and uses only the server-confirmed style context',async()=>{
 const {result}=renderHook(()=>useStyleApp({enabled:false}));await waitFor(()=>expect(result.current.s.preferencesReady).toBe(true));
 act(()=>result.current.patch({styleDraft:['casual']}));let finish!:(v:any)=>void;
 vi.mocked(request).mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;}));
 let a!:Promise<void>,b!:Promise<void>;act(()=>{a=result.current.save();b=result.current.save();});expect(a).toBe(b);
 await act(async()=>{finish({...meta,stored:true,applied_style:{...context,style_ids:['casual'],target_audience:'men',feature_version:5}});await a;});
 expect(request).toHaveBeenCalledTimes(2);expect(result.current.s.style?.style_ids).toEqual(['casual']);expect(result.current.s.confirmedRevision).toBe(5);
});
it('keeps input after a save failure and allows an explicit retry',async()=>{
 const {result}=renderHook(()=>useStyleApp({enabled:false}));await waitFor(()=>expect(result.current.s.preferencesReady).toBe(true));act(()=>result.current.patch({styleDraft:['casual']}));
 vi.mocked(request).mockRejectedValueOnce(new Error('isolated failure'));await act(()=>result.current.save());
 expect(result.current.s.styleDraft).toEqual(['casual']);expect(result.current.s.saved).toBe(false);
 vi.mocked(request).mockResolvedValueOnce({...meta,stored:true,applied_style:{...context,style_ids:['casual'],feature_version:5,target_audience:'men'}});
 await act(()=>result.current.save());expect(result.current.s.saveStatus).toBe('저장 완료');
});
it('reads the confirmed profile after another tab changes it',async()=>{
 const {result}=renderHook(()=>useStyleApp({enabled:false}));await waitFor(()=>expect(result.current.s.preferencesReady).toBe(true));
 vi.mocked(api.features).mockResolvedValueOnce({...meta,features:{feature_version:8,preferences:{preference_mode:'style_v2',style_ids:['classic'],target_audience:'women'}}});
 act(()=>window.dispatchEvent(new StorageEvent('storage',{key:'style_profile_updated',newValue:result.current.s.user+':changed'})));
 await waitFor(()=>expect(result.current.s.style?.style_ids).toEqual(['classic']));expect(result.current.s.controls.target_audience).toBe('women');expect(result.current.s.confirmedRevision).toBe(8);
});

it('does not apply a delayed successful save over a newer confirmed cross-tab profile',async()=>{
 const {result}=renderHook(()=>useStyleApp({enabled:false}));await waitFor(()=>expect(result.current.s.preferencesReady).toBe(true));
 act(()=>result.current.patch({styleDraft:['casual']}));let finish!:(v:any)=>void;
 vi.mocked(request).mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;}));
 let saving!:Promise<void>;act(()=>{saving=result.current.save();});
 vi.mocked(api.features).mockResolvedValueOnce({...meta,features:{feature_version:6,preferences:{preference_mode:'style_v2',style_ids:['classic'],target_audience:'women'}}});
 act(()=>window.dispatchEvent(new StorageEvent('storage',{key:'style_profile_updated',newValue:result.current.s.user+':newer'})));
 await waitFor(()=>expect(result.current.s.style?.feature_version).toBe(6));
 await act(async()=>{finish({...meta,stored:true,applied_style:{...context,style_ids:['casual'],feature_version:5,target_audience:'men'}});await saving;});
 expect(result.current.s.style?.feature_version).toBe(6);expect(result.current.s.styleDraft).toEqual(['classic']);
 expect(result.current.s.controls.target_audience).toBe('women');
});
