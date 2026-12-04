import {useEffect,useReducer,useRef} from 'react';
import {api,ApiError,request} from './api';
import {initialState,reducer,Latest,requestIdentity,queryPayload,recommendPayload} from './state';
import type {useApp} from './useApp';
import type {Controls,Item,Slot,Meta} from './types';
import type {StyleContext,StyleOption} from './styleTypes';
import {readOrCreateCustomerId} from './customer/identity';

export function useStyleApp(options:{enabled?:boolean;initial?:{controls:Controls;order:'personal'|'similarity'}}={}):ReturnType<typeof useApp>&{retryRestore:()=>Promise<void>} {
  const [s,dispatch]=useReducer(reducer,undefined,()=>{
    const user=readOrCreateCustomerId();
    return {...initialState(user),...options.initial,controls:{...initialState(user).controls,...options.initial?.controls,
      target_audience:'men' as const,fit_pref:'any',color_pref:'any',price_pref:'any',weights:{},description:''}};
  });
  const current=useRef(s);current.current=s;
  const latest=useRef(new Latest()),profileJob=useRef(new Latest()),savePromise=useRef<Promise<void>|undefined>(undefined);
  const live=useRef(true);
  const patch=(value:Partial<typeof s>)=>dispatch({type:'patch',value});
  const fail=(error:unknown)=>{
    if(error instanceof DOMException&&error.name==='AbortError')return;
    patch({busy:false,error:error instanceof Error?error.message:'처리 실패',
      errorCode:error instanceof ApiError?String(error.body.error):undefined});
  };
  const restore=async()=>{
    const job=profileJob.current.start();latest.current.cancel();
    patch({preferencesReady:false,busy:false,results:undefined,trace:undefined});
    try {
      const registry=await request<Meta&StyleContext&{styles:StyleOption[]}>('/api/styles',undefined,job.signal);
      const f=await api.features(current.current.user);
      if(!job.current()||!live.current)return;
      const prefs=f.features.preferences as {preference_mode?:string;style_ids?:string[];target_audience?:'men'|'women'|'unisex'};
      const isStyle=prefs?.preference_mode==='style_v2';
      const profile={...registry,style_ids:isStyle?prefs.style_ids||[]:[],
        effective_style_ids:(isStyle?prefs.style_ids||[]:[]).filter(id=>registry.styles.find(o=>o.key===id)?.selectable!==false),
        inactive_style_ids:(isStyle?prefs.style_ids||[]:[]).filter(id=>registry.styles.find(o=>o.key===id)?.selectable===false),
        target_audience:isStyle?prefs.target_audience||null:null,feature_version:Number(isStyle?f.features.feature_version||0:f.features.style_version||0)};
      patch({style:profile,styleOptions:registry.styles,styleDraft:profile.style_ids,
        controls:{...current.current.controls,target_audience:profile.target_audience||'men',weights:{},fit_pref:'any',color_pref:'any',price_pref:'any',description:''},
        saved:isStyle,saveStatus:isStyle?'저장된 스타일':'설정을 확인해 주세요',
        confirmedRevision:profile.feature_version,preferenceRevision:profile.feature_version,
        ratios:{},confirmedRatios:{},defaultRatios:{},personaSource:'style_v2',preferencesReady:true,error:'',errorCode:undefined});
      patch({saveStatus:isStyle?'저장된 스타일':'설정을 확인해 주세요'});
    }catch(error){if(job.current()&&live.current){fail(error);patch({saveStatus:'취향 복원 확인 실패'});}}
  };
  useEffect(()=>{
    live.current=true;void restore();
    const changed=(e:StorageEvent)=>{if(e.key==='style_profile_updated'&&e.newValue?.startsWith(current.current.user+':'))void restore();};
    window.addEventListener('storage',changed);
    return()=>{live.current=false;latest.current.cancel();profileJob.current.cancel();window.removeEventListener('storage',changed);};
  },[]);
  const key=requestIdentity(s);
  useEffect(()=>{
    if(!s.preferencesReady||!s.saved||options.enabled===false||!s.style)return;
    const job=latest.current.start();patch({busy:true,error:'',errorCode:undefined,results:undefined,trace:undefined});
    void(async()=>{
      try {
        const state=current.current;
        const response=state.controls.query||state.controls.image
          ?await api.search(queryPayload(state),job.signal):await api.recommend(recommendPayload(state),job.signal);
        if(job.current()&&live.current){
          if(response.applied_style)patch({style:response.applied_style});
          dispatch({type:'results',value:response,ratios:{},saved:true,preferenceRevision:state.confirmedRevision});
        }
      }catch(error){if(job.current()&&live.current){fail(error);
        if(error instanceof ApiError&&error.status===409){patch({notice:'다른 탭이나 정책에서 설정이 바뀌어 다시 확인합니다.'});void restore();}
      }}
    })();return()=>latest.current.cancel();
  },[key,s.refresh,s.preferencesReady,s.saved,options.enabled]);
  const save=():Promise<void>=>{
    if(savePromise.current)return savePromise.current;
    const state=current.current;const confirmed=state.style;if(!confirmed)return Promise.resolve();
    latest.current.cancel();patch({saveStatus:'저장 중…',error:'',errorCode:undefined});
    const action=(async()=>{
      try {
        const response=await request<Meta&{stored:boolean;applied_style:StyleContext}>('/api/style-profile',{
          user_id:state.user,target_audience:state.controls.target_audience,style_ids:state.styleDraft||[],
          expected_feature_version:confirmed.feature_version,policy_version:confirmed.policy_version,label_version:confirmed.label_version});
        if(!live.current||current.current.user!==state.user)return;
        const applied=response.applied_style;
        const newer=current.current.style;
        // A completed write can arrive after another tab has already confirmed
        // a newer version. Keep that server-confirmed profile and its audience.
        if(newer&&(newer.feature_version>applied.feature_version||newer.policy_version!==applied.policy_version||newer.label_version!==applied.label_version))return;
        patch({style:applied,styleDraft:applied.style_ids,saved:true,saveStatus:'저장 완료',
          preferenceRevision:applied.feature_version,confirmedRevision:applied.feature_version,refresh:current.current.refresh+1});
        localStorage.setItem('style_profile_updated',state.user+':'+crypto.randomUUID());
      }catch(error){if(live.current){fail(error);patch({saveStatus:'저장 실패 · 다시 저장해 주세요',errorCode:'preference_not_saved'});}}
      finally{savePromise.current=undefined;}
    })();savePromise.current=action;return action;
  };
  const preferences=(value:Partial<Controls>)=>{latest.current.cancel();dispatch({type:'controls',value});patch({saveStatus:'변경 사항 저장 대기',preferenceRevision:s.preferenceRevision+1});};
  const event=async(type:string,item:Item,reference?:string)=>{
    await api.event({user_id:s.user,event_type:type,item_id:item.item_id,request_id:reference,event_id:crypto.randomUUID()});
  };
  return {s,dispatch,patch,preferences,ratios:()=>{},save,event,pick:async()=>{},swap:async(_slot:Slot)=>{},fail,retryRestore:restore};
}
