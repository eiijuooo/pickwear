import {createContext, useContext} from 'react';
import type {Member} from '../memberSession';
import {APP_NAME} from '../config';
import './header.css';

type Account = {member:Member; busy:boolean; error:string; logout:()=>Promise<void>};
export const AccountHeaderContext=createContext<Account|undefined>(undefined);
export function Wordmark(){return <>{APP_NAME}<span>.</span></>;}
type Props={home:()=>void; search:()=>void; closet:()=>void; wishlist:()=>void; settings:()=>void;
  current:'home'|'search'|'closet'|'wishlist'|'settings'|'complete'; memberMode:boolean; board:()=>void};
export function MemberHeader(p:Props){
  const account=useContext(AccountHeaderContext);
  return <header className="customer-header">
    <button className="logo" aria-label={`${APP_NAME} 첫 화면`} onClick={p.home}><Wordmark/></button>
    <nav aria-label="주요 메뉴">
      <button aria-current={p.current==='search'?'page':undefined} onClick={p.search}>상품 찾기</button>
      {p.memberMode?<><button aria-current={p.current==='closet'?'page':undefined} onClick={p.closet}>내 코디</button><button aria-current={p.current==='wishlist'?'page':undefined} onClick={p.wishlist}>내 찜 상품</button></>:<button onClick={p.board}>코디 보드</button>}
      <button aria-current={p.current==='settings'?'page':undefined} onClick={p.settings}>사용자 설정</button>
    </nav>
    {account&&<div className="header-account"><span><b>{account.member.username}</b> 님</span><button disabled={account.busy} aria-busy={account.busy} onClick={()=>void account.logout()}>로그아웃</button></div>}
    {account?.error&&<p className="error header-error" role="alert">{account.error}</p>}
  </header>;
}
export function CustomerFooter(){return <footer className="customer-footer"><b className="wordmark"><Wordmark/></b><span>가격은 표시된 확인일 기준입니다. 구매 전 판매처에서 확인해 주세요.</span></footer>;}
