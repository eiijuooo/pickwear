import {useEffect,useRef,useState} from 'react';
import type {ReactNode} from 'react';
import {request} from '../api';
import {APP_NAME} from '../config';
import {announceSession,Member,setMember,currentMember,MEMBER_ERRORS} from '../memberSession';
import './member.css';
import {EntryIntroduction} from './EntryIntroduction';
import './entry.css';
import {AccountHeaderContext,Wordmark,CustomerFooter} from './MemberHeader';
import {EntryExample} from './EntryExample';

export function MemberGate({children}:{children:ReactNode}) {
  const [member,update]=useState<Member>(),[loading,setLoading]=useState(true),[notice,setNotice]=useState('');
  const [mode,setMode]=useState<'login'|'register'>('login'),[username,setUsername]=useState(''),[password,setPassword]=useState('');
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const revision=useRef(0);
  const invalidInput=[MEMBER_ERRORS.invalid_credentials,MEMBER_ERRORS.invalid_credentials_format,MEMBER_ERRORS.username_unavailable].includes(error);
  useEffect(()=>{document.title=APP_NAME+' · 맞춤 의류 탐색';},[]);
  const accept=(value?:Member)=>{setMember(value);update(value);setLoading(false);setBusy(false);setPassword('');setMode('login');};
  const restore=async()=>{const id=++revision.current;setLoading(true);try{const r=await request<{member:Member|null}>('/api/account/me');if(id===revision.current)accept(r.member||undefined);}catch(e){if(id===revision.current){accept();setError(e instanceof Error?e.message:'로그인 상태를 확인하지 못했어요.');}}};
  useEffect(()=>{
    void restore();
    const expired=()=>{revision.current++;accept();setNotice('로그인이 만료됐어요. 다시 로그인하면 저장한 코디를 볼 수 있어요.');};
    const switched=(e:StorageEvent)=>{if(e.key==='member_session_changed'){setMember();update(undefined);setNotice('다른 탭에서 로그인 상태가 바뀌었어요.');void restore();}};
    window.addEventListener('member-session-expired',expired);window.addEventListener('storage',switched);
    return()=>{revision.current++;window.removeEventListener('member-session-expired',expired);window.removeEventListener('storage',switched);};
  },[]);
  const authenticate=async()=>{if(busy)return;setBusy(true);setError('');const id=++revision.current;try{
    const r=await request<{member:Member}>(`/api/account/${mode}`,{username,password});
    if(id===revision.current){accept(r.member);setNotice('');announceSession();}
  }catch(e){if(id===revision.current)setError(e instanceof Error?e.message:'로그인하지 못했어요.');}finally{if(id===revision.current)setBusy(false);}};
  const logout=async()=>{if(busy)return;setBusy(true);setError('');try{await request('/api/account/logout',{});revision.current++;accept();announceSession();setNotice('로그아웃했어요. 저장한 코디는 계정에 보관돼요.');}catch(e){setError(e instanceof Error?e.message:'로그아웃하지 못했어요.');}finally{setBusy(false);}};
  if(loading)return <div className="pickwear member-entry"><p role="status">로그인 상태를 확인하고 있어요…</p></div>;
  if(member)return <AccountHeaderContext.Provider value={{member,busy,error,logout}}><div key={member.id}>{children}</div></AccountHeaderContext.Provider>;
  return <div className="pickwear member-entry"><header className="entry-header"><div className="wordmark"><Wordmark/></div><a className="member-help" href="#member-help">ⓘ 회원 안내</a></header><main className="entry-layout"><EntryIntroduction/><section className="surface member-form" aria-labelledby="member-form-title">
    <h2 id="member-form-title">{mode==='login'?'로그인하고 시작해요':'내 계정 만들기'}</h2>
    <p>내 설정과 저장한 상품·코디를 이어서 확인하세요.</p>
    {notice&&<p role="status" className="notice">{notice}</p>}{error&&<p id="member-form-error" role="alert" className="error">{error}</p>}
    <form onSubmit={e=>{e.preventDefault();void authenticate();}}>
      <label>아이디<input aria-label="아이디" aria-invalid={invalidInput||undefined} aria-describedby={error?'member-form-error':undefined} autoComplete="username" required minLength={3} maxLength={32} value={username} onChange={e=>setUsername(e.target.value)} placeholder="영문·숫자 3~32자"/></label>
      <label>회원 비밀번호<small id="member-password-help">12~128자로 입력해 주세요.</small><input aria-label="비밀번호" aria-invalid={invalidInput||undefined} aria-describedby={`member-password-help${error?' member-form-error':''}`} type="password" autoComplete={mode==='login'?'current-password':'new-password'} required minLength={12} maxLength={128} value={password} onChange={e=>setPassword(e.target.value)}/></label>
      <button className="primary" disabled={busy} aria-busy={busy} type="submit">{busy?'확인 중…':mode==='login'?'로그인':'가입하고 시작하기'}</button>
    </form><button className="text-button" disabled={busy} onClick={()=>{setMode(mode==='login'?'register':'login');setError('');setPassword('');}}>{mode==='login'?'처음이라면 계정 만들기':'이미 계정이 있어요 · 로그인'}</button>
    <p className="entry-storage-note"><strong>저장은 계정에 보관돼요.</strong>{' '}<span className="entry-desktop-copy">하트로 찜한 상품과 저장한 코디는 다음에 로그인해도 그대로 볼 수 있어요.</span><span className="entry-mobile-copy">찜한 상품과 저장한 코디는 다음에도 그대로 볼 수 있어요.</span></p>
    <details id="member-help"><summary>회원 계정과 저장 안내</summary><p>회원 계정은 개인 설정과 저장한 코디를 보관해요. 다른 브라우저에서도 같은 계정으로 로그인해 확인할 수 있어요.</p><p>기존 사용자 ID의 설정은 그대로 보관되며, 새 회원 계정으로 자동 이전되지는 않아요.</p><p>비밀번호 재설정은 아직 제공하지 않아요. 안전하게 보관해 주세요.</p></details>
  </section><EntryExample/></main><CustomerFooter/></div>;
}
export function MemberName(){return <span>{currentMember()?.username}</span>;}
