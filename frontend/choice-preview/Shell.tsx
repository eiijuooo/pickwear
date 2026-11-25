import {useEffect,useState} from 'react';
import {record,download} from './types';
export function Shell({variant,children}:{variant:string;children:React.ReactNode}) {
  const [help,setHelp]=useState(false),[before,setBefore]=useState('미응답'),[after,setAfter]=useState('미응답');
  const [savedNotice,setSavedNotice]=useState('미응답'),[blocked,setBlocked]=useState('');
  useEffect(()=>{
    const handler=(e:MouseEvent)=>{const t=(e.target as Element).closest('button,a,summary,input');
      if(e.isTrusted&&t&&!t.closest('.review-tools'))record(variant,'click',{label:t.getAttribute('aria-label')||t.textContent?.trim().slice(0,70)});};
    document.addEventListener('click',handler);return()=>document.removeEventListener('click',handler);
  },[variant]);
  return <><div className="review-tools"><strong>응답 재생 미리보기</strong><span>API 연결 없음 · 저장은 이 브라우저만</span>
    <nav><a href="/current.html">현재 화면</a><a href="/?variant=a">A 상품 비교</a><a href="/?variant=b">B 다음 행동</a><a href="/mobile.html">390px 비교</a><a href="/review.html">코디·사진 평가표</a></nav>
    <details><summary>첫 사용 과제·기록</summary>
      <p>이 사진과 비슷한 옷을 골라 코디를 만들고, 상의만 바꿔 보세요.</p>
      <p>추가 과제: 본인 기준에 맞게 취향을 바꾸고, 저장이 끝났는지 확인해 보세요.</p>
      <small>조건 의미·버튼 위치는 시작할 때 설명하지 않습니다. 아래 기록은 직접 답한 뒤 내보내세요. 자동 클릭 기록은 사람 평가 결과가 아닙니다.</small>
      <label>도움 전 완료 <select value={before} onChange={e=>setBefore(e.target.value)}>{['미응답','완료','일부 완료','못함'].map(x=><option key={x}>{x}</option>)}</select></label>
      <button onClick={()=>{setHelp(true);record(variant,'help_requested',{blocked});}}>막혔어요 · 안내 요청</button>
      {help&&<p>취향 바꾸기에서 기준을 고르고 저장 표시를 확인합니다. 원하는 카드에서 코디를 만들고, 상의 아래 교체 버튼으로 다른 옷을 고릅니다. 사진 실패 시 사진을 빼고 검색어로 이어갈 수 있습니다.</p>}
      <label>막힌 단계·헷갈린 문구 <input value={blocked} onChange={e=>setBlocked(e.target.value)} /></label>
      <label>저장 완료 인지 <select value={savedNotice} onChange={e=>setSavedNotice(e.target.value)}>{['미응답','혼자 알아챔','도움 뒤 알아챔','모르겠음'].map(x=><option key={x}>{x}</option>)}</select></label>
      <label>도움 후 완료 <select value={after} onChange={e=>setAfter(e.target.value)}>{['미응답','완료','일부 완료','못함','도움 없음'].map(x=><option key={x}>{x}</option>)}</select></label>
      <button onClick={()=>download('첫사용-'+variant+'.json',{variant,before,after,help,blocked,savedNotice,events:JSON.parse(localStorage.getItem('choice-events:'+variant)||'[]')})}>기록 내려받기</button>
      <p><a href="/original.png" download="테스트 바지.png">비교 원본 사진</a> · 제공된 사진/검색어만 재생합니다. 상품·점수는 실제 기록 또는 동일 운영 함수의 오프라인 계산입니다.</p>
    </details></div>{children}</>;
}
