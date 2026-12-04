// Design comparison only: same successful API response as the live candidate capture.
import {createRoot} from 'react-dom/client';
import {Board} from '../src/Board';
import {initialState,reducer,outfitContext} from '../src/state';
import type {useApp} from '../src/useApp';
import type {OutfitResponse,SwapResponse} from '../src/types';
import '../src/styles.css';
import '../src/panels.css';
import '../src/responsive.css';
type Capture={board:OutfitResponse;swap:SwapResponse;source:string;anchor:string};
fetch('/baseline-board.json').then(r=>r.json()).then((capture:Capture)=>{
  let s={...initialState('snapshot-only'),screen:'board' as const,anchor:capture.anchor,board:capture.board};
  s=reducer(s,{type:'swap',key:'0:top',context:outfitContext(s),value:capture.swap}) as typeof s;
  s=reducer(s,{type:'replace',item:capture.swap.alternatives[0],slot:capture.swap.swap_slot,context:s.swapContext}) as typeof s;
  const noop=()=>{},app={s,patch:noop,dispatch:noop,event:async()=>{},fail:noop,swap:async()=>{}} as unknown as ReturnType<typeof useApp>;
  createRoot(document.getElementById('root')!).render(<><div style={{padding:16,background:'#f4eedc'}}>현재 코디 UI 비교 · 11/26 성공 API 응답의 고정 화면 · 조작 없음 · 실제 연결 후보의 교체 후 상품/금액과 동일 <a href="/">실제 연결 후보 열기</a></div><main><fieldset disabled style={{border:0,padding:0}}><Board app={app}/></fieldset></main></>);
});
