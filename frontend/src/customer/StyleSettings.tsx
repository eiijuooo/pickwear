import {DevInfo} from '../DevInfo';
import {useState} from 'react';
import type {useApp} from '../useApp';
import './settings.css';
import './style-guidance.css';
import {InactiveStyles} from './InactiveStyles';
import {MEMBER_MODE,currentMember} from '../memberSession';

export function StyleSettings({app,proceed}:{app:ReturnType<typeof useApp>&{retryRestore?:()=>Promise<void>};proceed:()=>void}) {
  const {s}=app;const [id,setId]=useState(''),[error,setError]=useState(''),[copied,setCopied]=useState('');
  const copyId=async()=>{try{await navigator.clipboard.writeText(s.user);setCopied('ID를 복사했어요.');}catch{setCopied('복사하지 못했어요. 위 ID를 선택해 복사해 주세요.');}};
  const pending=s.saveStatus==='저장 중…';
  const toggle=(key:string)=>{
    const ids=s.styleDraft||[];const next=ids.includes(key)?ids.filter(x=>x!==key):[...ids,key];
    if(next.length>2)return;
    app.patch({styleDraft:next,saveStatus:'변경 사항 저장 대기',preferenceRevision:s.preferenceRevision+1});
  };
  const switchId=(value:string)=>{
    if(!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)){setError('올바른 사용자 ID를 입력해 주세요.');return;}
    localStorage.setItem('customer_user_id',value);window.dispatchEvent(new Event('customer-id-changed'));
  };
  return <section className="settings-card surface" aria-label="사용자 설정">
    <header className="section-heading"><h1>사용자 설정</h1></header><p>쇼핑 대상과 먼저 볼 스타일을 확인해 주세요.</p>
    {s.error&&<div className="error" role="alert"><p>{s.error}</p>{s.errorCode==='preference_not_saved'?<button disabled={pending} onClick={()=>void app.save()}>다시 저장</button>:<button onClick={()=>void app.retryRestore?.()}>서버 설정 다시 불러오기</button>}</div>}
    <fieldset className="settings-fields" disabled={!s.preferencesReady||pending}>
      {MEMBER_MODE?<div className="settings-row"><strong className="settings-row-label">01 내 계정</strong><div className="settings-row-options"><b>{currentMember()?.username}</b><small>이 계정에 설정과 저장 코디를 보관해요.</small></div></div>:<div className="settings-row"><strong className="settings-row-label">01 내 사용자 ID</strong><div className="settings-row-options">
        <code style={{overflowWrap:'anywhere'}}>{s.user}</code><button onClick={()=>void copyId()}>ID 복사</button><span role="status">{copied}</span>
        <small>공유 로그인과 별개인 프로필 식별값이에요. ID 입력은 본인 인증이 아니에요.</small>
        <details><summary>다른 사용자로 바꾸기</summary><input aria-label="사용자 ID" value={id} onChange={e=>setId(e.target.value)}/><button onClick={()=>switchId(id.trim())}>ID 전환</button><button onClick={()=>switchId(crypto.randomUUID())}>새 ID 만들기</button>{error&&<p role="alert">{error}</p>}</details>
      </div></div>}
      <div className="settings-row"><strong className="settings-row-label">02 쇼핑 대상</strong><div className="settings-row-options"><div className="choices">
        {([['men','남성'],['women','여성'],['unisex','공용']] as const).map(([key,label])=><button key={key} aria-pressed={s.controls.target_audience===key} onClick={()=>app.preferences({target_audience:key})}>{s.controls.target_audience===key?'✓ ':''}{label}</button>)}
      </div><small>남성·여성에는 공용 상품도 포함해요. 공용은 공용으로 등록된 상품만 찾아요.</small></div></div>
      <div className="settings-row"><strong className="settings-row-label">03 스타일</strong><div className="settings-row-options"><div className="choices"><button aria-pressed={!s.styleDraft?.length} onClick={()=>app.patch({styleDraft:[],saveStatus:'변경 사항 저장 대기',preferenceRevision:s.preferenceRevision+1})}>지정 안 함</button></div>
        <div className="style-options">{s.styleOptions?.filter(option=>option.selectable!==false).map(option=><button key={option.key} aria-pressed={s.styleDraft?.includes(option.key)} disabled={!s.styleDraft?.includes(option.key)&&(option.available===false||(s.styleDraft?.length||0)>=2)} onClick={()=>toggle(option.key)}><strong>{s.styleDraft?.includes(option.key)?'✓ ':''}{option.name}</strong><small>{option.available===false?'지원 준비 중 · 현재 선택할 수 없어요':option.description}</small></button>)}</div>
        <InactiveStyles ids={s.styleDraft||[]} options={s.styleOptions} remove={toggle}/>
        <small>최대 2개 · 둘 중 하나에 맞는 상품을 우대해요.</small>
      </div></div>
      <details><summary>적용 범위와 이전 설정</summary><p>두 스타일 선택은 혼합 코디나 균등한 노출을 뜻하지 않아요.</p><p>핏·색·상품 가격 상한은 상품 찾기의 검색어로 지정해 주세요. 코디 전체 예산은 코디 보드에서 정해요.</p><p>예전 유형 비율·관심도·가중치는 보존되며 이 모드에는 적용하지 않아요.</p><DevInfo><p>현재는 {s.style?.labeled_items}개 상품의 {s.style?.label_scope==='test_fixture_not_ai_quality'?'기능 검수용 고정 라벨':s.style?.label_scope==='ai_review_candidate_not_published'?'AI 관찰 후보 (발행·사람 검수 전)':'부분 발행 라벨'}만 연결돼요. 나머지는 아직 분류하지 않았거나 보류 중이며 일반 후보로 사용할 수 있어요. 이번 신규 선택은 6개 스타일이에요. 미니멀의 이전 설정·저장 코디는 보존하지만 현재 우대에는 적용하지 않아요.</p></DevInfo><p>미분류 상품은 스타일이 없다는 뜻이 아니에요. 미니멀의 이전 설정·저장 코디는 보존하지만 현재 우대에는 적용하지 않아요.</p></details>
    </fieldset>
    <footer className="settings-footer"><div role="status">{s.saveStatus}</div><button className="primary" disabled={!s.preferencesReady||pending} onClick={async()=>{await app.save();proceed();}}>저장하고 상품 찾기 →</button></footer>
  </section>;
}
