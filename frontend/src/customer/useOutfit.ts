import {useEffect, useReducer, useRef} from 'react';
import {api, ApiError} from '../api';
import {initialState, Latest, outfitContext, outfitPayload, reducer, styleGuard, type Action, type State} from '../state';
import type {Controls, Item, Slot, TopRequirement} from '../types';
import type {useApp} from '../useApp';
import type {EditOutfit} from './closetApi';
const SWAP_LIMIT = 6;
const RETAIN_BOARD_ERRORS = new Set(['style_outfit_context_expired','style_outfit_context_required','style_profile_unavailable','style_context_changed']);
export type SwapFeedback = {before: Item; after: Item; slot: Slot; context: string};

// The board has a committed input snapshot. Editing search/settings never replaces
// a chosen outfit; only generate() commits a new board request.
export function useOutfit(app: ReturnType<typeof useApp>) {
  const [s, rawDispatch] = useReducer(reducer, app.s.user, user => ({...initialState(user), screen: 'board' as const}));
  const current = useRef(s), latest = useRef(new Latest()), feedback = useRef<SwapFeedback | undefined>(undefined);
  current.current = s;
  const dispatch = (action: Action) => {current.current = reducer(current.current, action); rawDispatch(action);};
  const patch = (value: Partial<State>) => dispatch({type: 'patch', value});
  const preferenceKey = app.s.style?JSON.stringify(app.s.style):JSON.stringify(Object.entries(app.s.confirmedRatios).filter(([,v])=>v>0).sort());
  const preferencesChanged = app.s.style?!!s.board&&JSON.stringify(s.board.applied_style)!==preferenceKey:!!s.board?.applied_persona_scores &&
    JSON.stringify(Object.entries(s.board.applied_persona_scores).filter(([,v])=>v>0).sort()) !== preferenceKey;
  const fail = (error: unknown) => {feedback.current=undefined;patch({busy:false,swap:undefined,swapContext:undefined,errorCode:undefined, error:error instanceof Error ? error.message : '코디를 불러오지 못했어요.',
    ...(error instanceof ApiError ? {trace: error.body as State['trace'], errorCode:String(error.body.error || '')} : {}),
    ...(error instanceof ApiError && error.status === 409 && !RETAIN_BOARD_ERRORS.has(String(error.body.error)) ? {board:undefined, notice:'상품 정보가 바뀌었어요. 새 코디를 요청해 주세요.'} : {})});};
  const recoveryRequired=!!s.board&&RETAIN_BOARD_ERRORS.has(s.errorCode||'');
  const generate = async (anchor?: string, controls: Controls = app.s.controls) => {
    const job = latest.current.start(); feedback.current = undefined;
    patch({user:app.s.user,style:app.s.style,anchor, controls:{...controls}, preferenceRevision:app.s.confirmedRevision, board:undefined, swap:undefined,
      seen:{}, activeSet:0, trace:undefined, error:'',errorCode:undefined, notice:'', busy:true});
    try {
      const response = await api.outfit(outfitPayload(current.current), job.signal);
      if(job.current()) dispatch({type:'board', value:response});
    } catch(error) {if(job.current()) fail(error);}
  };
  const pick = async (item: Item, reference?: string) => {
    // A failed event must not prevent an explicit outfit request.
    void app.event('outfit_pick', item, reference).catch(() => patch({notice:'선택 기록 저장에 실패했어요. 코디는 계속 만들 수 있어요.'}));
    await generate(item.item_id);
  };
  const selectSet = (index: number) => {latest.current.cancel(); feedback.current=undefined; patch({activeSet:index,busy:false,swap:undefined});};
  const swap = async (slot: Slot) => {
    if (preferencesChanged || !app.s.preferencesReady || RETAIN_BOARD_ERRORS.has(current.current.errorCode||'')) return;
    const state=current.current, rows=state.board?.sets[state.activeSet];
    if(!rows || rows.find(i=>i.slot===slot)?.item_id===state.anchor || rows.find(i=>i.slot===slot)?.locked)return;
    const job=latest.current.start(), context=outfitContext(state), key=`${state.activeSet}:${slot}${state.controls.top_requirement?':'+state.controls.top_requirement:''}`;
    feedback.current=undefined;patch({busy:true,error:'',errorCode:undefined,swap:undefined,swapContext:undefined});
    try {
      const response=await api.swap({user_id:state.user,...styleGuard(state),budget:state.board!.budget,item_ids:rows.map(i=>i.item_id),
        ...(state.style?{outfit_request_id:state.board!.request_id}:{}),
        swap_slot:slot,exclude_item_ids:state.seen[key]||[],limit:SWAP_LIMIT,target_audience:state.controls.target_audience,
        season:state.controls.season||null,...(state.controls.top_requirement?{top_requirement:state.controls.top_requirement}:{})},job.signal);
      if(job.current() && context===outfitContext(current.current)) {
        dispatch({type:'swap',value:response,key,context});
        if(!current.current.board)patch({notice:'상품 정보가 바뀌었어요. 새 코디를 요청해 주세요.'});
      }
    }catch(error){if(job.current())fail(error);}
  };
  const replace = (item: Item) => {
    if (preferencesChanged || !app.s.preferencesReady || RETAIN_BOARD_ERRORS.has(current.current.errorCode||'')) return;
    const state=current.current, slot=state.swap?.swap_slot;
    if(!slot || state.swapContext!==outfitContext(state) || !state.swap?.alternatives.some(i=>i.item_id===item.item_id))return;
    const before=state.board?.sets[state.activeSet].find(i=>i.slot===slot); if(!before||before.item_id===item.item_id)return;
    dispatch({type:'replace',item,slot,context:state.swapContext});
    feedback.current={before,after:item,slot,context:outfitContext(current.current)};
  };
  const invalidateAlternatives = () => {latest.current.cancel();feedback.current=undefined;patch({busy:false,swap:undefined,swapContext:undefined});};
  const setTopRequirement=(value?:TopRequirement)=>{
    invalidateAlternatives();dispatch({type:'controls',value:{top_requirement:value}});
    patch({seen:{},error:'',errorCode:undefined});
  };
  const restoreSaved=(response:EditOutfit)=>{
    latest.current.cancel();feedback.current=undefined;
    const controls={...app.s.controls,...response.edit_params,season:response.edit_params.season||''};
    app.dispatch({type:'controls',value:{budget:controls.budget,season:controls.season,
      include_outer:controls.include_outer,top_requirement:controls.top_requirement}});
    patch({user:app.s.user,style:response.applied_style,anchor:response.edit_params.anchor_item_id,
      controls,preferenceRevision:app.s.confirmedRevision,board:undefined,swap:undefined,swapContext:undefined,
      seen:{},activeSet:0,busy:false,error:'',errorCode:undefined,notice:'저장한 구성을 현재 가격으로 열었어요. 원래 저장 코디는 그대로예요.'});
    // Changing request identity deliberately clears the previous board. Commit
    // the freshly validated response only after that context transition.
    dispatch({type:'board',value:response});
  };
  // Server-confirmed values can change in another tab without a local edit revision.
  // Keep the chosen board, but never apply an alternative from the previous taste.
  useEffect(()=>{invalidateAlternatives();},[preferenceKey,app.s.preferencesReady]);
  useEffect(()=>()=>latest.current.cancel(),[]);
  return {s,generate,pick,swap,replace,selectSet,invalidateAlternatives,setTopRequirement,restoreSaved,preferencesChanged,recoveryRequired,
    feedback:feedback.current?.context===outfitContext(s)?feedback.current:undefined};
}
