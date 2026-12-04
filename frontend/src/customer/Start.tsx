import {Icon,SearchIllustration,CriteriaIllustration,OutfitIllustration} from './Illustrations';

// The welcome action starts at settings, where the step indicator begins.
export function Start({begin,styleMode=false}:{begin:()=>void;styleMode?:boolean}) {
  return <>
    <section className="hero surface">
      <h1>어떤 옷을 찾고 있나요?</h1>
      <button className="primary" onClick={begin}>시작하기 <Icon name="arrow"/></button>
    </section>
    <section className="story-grid">{[[<SearchIllustration/>, '사진으로 찾기','검색어를 몰라도 비슷한 옷을 찾아요.'],[<CriteriaIllustration styleMode={styleMode}/>,'설정에 맞춰 보기','같은 후보를 취향 기준으로 비교해요.'],[<OutfitIllustration/>,'고른 옷으로 코디','고른 옷은 그대로 두고 나머지만 바꿔요.']].map(([art,title,copy])=><article className="story-card" key={String(title)}>{art}<div className="story-copy"><h2>{title}</h2><p>{copy}</p></div></article>)}</section>
    <div className="landing-bottom"><span>보이는 기준, 설명되는 추천.</span><span>상품만 선택하거나, 고른 옷으로 코디를 완성할 수 있어요.</span></div>
  </>;
}
