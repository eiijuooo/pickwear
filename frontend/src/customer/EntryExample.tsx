import outerOne from '../assets/entry-v3/7400057.webp';
import outerTwo from '../assets/entry-v3/5953433.webp';
import outerThree from '../assets/entry-v3/4306468.webp';
import outerFixed from '../assets/entry-v3/6202761.webp';
import top from '../assets/entry-v3/1751580.webp';
import bottom from '../assets/entry-v3/2103617.webp';
import topAlternative from '../assets/entry-v3/2314616.webp';

// Static service example; no live search, prices, scores, or member data.
const results=[outerOne,outerTwo,outerThree,outerFixed];
const outfit=[{label:'상의',image:top},{label:'바지',image:bottom},{label:'아우터 · 고정',image:outerFixed}];

function ExamplePhoto({image,fixed=false,badge=false}:{image:string;fixed?:boolean;badge?:boolean}){
  return <div className={`entry-photo${fixed?' entry-photo-fixed':''}`}><img src={image} alt="" width="250" height="300"/>{badge&&<span className="entry-pin">고정</span>}</div>;
}

export function EntryExample(){
  return <aside className="entry-example" aria-label="서비스 사용 예시">
    <div className="example-heading"><strong>이렇게 찾고 맞춰요</strong><small>예시 화면</small></div>
    <p className="example-step-label">1 · 찾기</p>
    <div className="example-search"><div className="example-search-text"><span aria-hidden="true">⌕</span>비 오는 날 입을 아우터</div><span className="example-search-action">찾기<span className="example-search-arrow"> →</span></span></div>
    <div className="example-results">{results.map(image=><ExamplePhoto key={image} image={image} fixed={image===outerFixed} badge={image===outerFixed}/>)}</div>
    <p className="example-pick"><b>2 · 선택</b> 마음에 드는 옷 하나를 골라 고정해요.</p>
    <div className="example-flow">
      <div className="example-outfit"><p className="example-step-label">3 · 코디 — 스타일과 예산에 맞는 조합 추천</p>
        <div className="example-box"><div className="example-chips"><span>스타일 · 캐주얼</span><span>예산 · 20만 원</span></div>
          <div className="example-trio">{outfit.map(item=><figure key={item.label}><ExamplePhoto image={item.image} fixed={item.image===outerFixed}/><figcaption>{item.label}</figcaption></figure>)}</div>
        </div>
      </div>
      <div className="example-comparison"><p className="example-step-label">아쉬운 옷은 비교해서 바꿔요</p>
        <div className="example-box"><div className="example-chips"><span>상의만 바꿔 보기</span></div>
          <div className="example-swap"><ExamplePhoto image={top}/><span aria-hidden="true">→</span><ExamplePhoto image={topAlternative}/></div>
          <p className="example-swap-caption">상의만 다른 옷과 비교 · 나머지는 그대로</p>
        </div>
      </div>
    </div>
  </aside>;
}

export function HomeSteps(){
  return <section className="home-steps" aria-label="이용 방법 예시">
    <article><b>1 · 찾기</b><div className="home-step-image home-step-search">{results.map(image=><ExamplePhoto key={image} image={image}/>)}<span className="home-search-chip">⌕ 비 오는 날 아우터</span></div><h2>사진·문장으로 찾기</h2><p>옷 이름을 몰라도 돼요</p></article>
    <article><b>2 · 선택</b><div className="home-step-image home-step-selected"><ExamplePhoto image={outerFixed} fixed badge/></div><h2>마음에 드는 옷 고르기</h2><p>고른 옷은 그대로 두고 맞춰요</p></article>
    <article><b>3 · 코디</b><div className="home-step-image home-step-outfit">{outfit.map(item=><ExamplePhoto key={item.label} image={item.image}/>)}</div><h2>스타일·예산에 맞는 조합</h2><p>아쉬운 옷만 비교해 바꿔요</p></article>
  </section>;
}
