import {useEffect} from 'react';
import {Icon} from './Illustrations';
import {HomeSteps} from './EntryExample';
import './entry.css';

type Props = {begin:()=>void;openWishlist:()=>void;openCloset:()=>void};

export function MemberHome({begin,openWishlist,openCloset}:Props) {
  useEffect(()=>{window.scrollTo({top:0,behavior:'instant'});},[]);
  return <div className="member-home">
    <div className="home-intro"><section className="home-explore" aria-labelledby="home-title">
      <h1 id="home-title">어떤 옷을 찾고 있나요?</h1>
      <p>사진이나 문장으로 원하는 옷을 찾고,<br/>함께 입을 코디까지 완성해 보세요.</p>
      <button className="primary" onClick={begin}>탐색 시작 <Icon name="arrow"/></button>
      <span className="home-next">쇼핑 대상과 스타일 확인부터 시작해요.</span>
    </section><HomeSteps/></div>
    <section className="home-library" aria-labelledby="home-library-title">
      <h2 id="home-library-title">이어서 보기</h2>
      <div className="home-shortcuts">
        <button className="home-shortcut" onClick={openWishlist} aria-labelledby="home-products-title">
          <span className="home-shortcut-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z"/></svg></span>
          <span className="home-shortcut-copy"><strong id="home-products-title">저장한 상품</strong><span>하트로 보관한 상품을 다시 비교해요.</span></span><Icon name="arrow"/>
        </button>
        <button className="home-shortcut" onClick={openCloset} aria-labelledby="home-closet-title">
          <span className="home-shortcut-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M6 3h12v18l-6-4-6 4V3Z"/></svg></span>
          <span className="home-shortcut-copy"><strong id="home-closet-title">내 코디</strong><span>저장한 조합을 확인하고 이어서 편집해요.</span></span><Icon name="arrow"/>
        </button>
      </div>
    </section>
  </div>;
}
