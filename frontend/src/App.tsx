import { useEffect, useRef, useState } from "react";
import { APP_NAME, BUDGETS, RANK_MS } from "./config";
import { readImage } from "./api";
import { Latest, visibleItems } from "./state";
import { useApp } from "./useApp";
import { Card, money } from "./Card";
import { Board } from "./Board";
import { Preferences } from "./Preferences";
import { Icon, personaSummary } from "./visuals";
import { TracePanel } from "./TracePanel";
import { SearchGuidance, ResultPreferences } from './SearchContext';
export default function App() {
  const app = useApp(),
    { s, patch, dispatch } = app;
  const [rankVisible, setRankVisible] = useState(false);
  const upload = useRef(new Latest());
  const searchInput = useRef<HTMLInputElement>(null);
  const removePhoto = () => {
    upload.current.cancel();
    dispatch({type:'controls',value:{image:undefined,imageName:undefined}});
    patch({error:'',screen:'find'});
    searchInput.current?.focus();
  };
  useEffect(() => {
    document.title = APP_NAME;
  }, []);
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [s.screen]);
  useEffect(() => {
    setRankVisible(true);
    const timer = setTimeout(() => setRankVisible(false), RANK_MS);
    return () => clearTimeout(timer);
  }, [s.rankUntil]);
  const items = visibleItems(s);
  return (
    <>
      <header className="site-header"><div className="header-inner">
        <div className="topline">
          <a className="brand" href="/">{APP_NAME}</a>
          <div className="searchbox" role="search">
            <Icon name="search" />
            <input ref={searchInput} aria-label="찾고 싶은 옷" placeholder="어떤 옷을 찾고 있나요?" maxLength={200} value={s.controls.query}
              onChange={e=>{dispatch({type:"controls",value:{query:e.target.value}});patch({screen:"find"});}} />
            <button className="icon-button" aria-label="검색어 지우기" onClick={()=>dispatch({type:"controls",value:{query:""}})}>×</button>
            <label className="upload" title="사진으로 찾기"><Icon name="image" /><input aria-label="사진 올리기" type="file" accept="image/jpeg,image/png"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                const input = e.target;
                input.value = "";
                const job = upload.current.start();
                try {
                  const image = await readImage(file);
                  if (!job.current()) return;
                  dispatch({
                    type: "controls",
                    value: { image, imageName: file.name },
                  });
                  patch({ screen: "find", error: "" });
                } catch (error) {
                  if (job.current()) app.fail(error);
                }
              }}
            /></label>
            <button className="primary" onClick={()=>patch({screen:"find"})}>검색</button>
          </div>
          <button className="taste" onClick={()=>patch({drawer:true})}><Icon name="sliders" />{s.saved ? personaSummary(s.personas,s.ratios) || "내 취향 조절" : "취향 미설정 · 설정하기"}</button>
        </div>
        {s.controls.image && <div className="notice">선택 사진: {s.controls.imageName} · JPG/PNG, 5MB 이하
          <button onClick={()=>{upload.current.cancel();dispatch({type:"controls",value:{image:undefined,imageName:undefined}});}}>사진 제거</button></div>}
        <div className="budgetbar"><span>코디 예산</span>
          {BUDGETS.map(n=><button key={n} aria-pressed={s.controls.budget===n} onClick={()=>dispatch({type:"controls",value:{budget:n}})}>{n/10000}만</button>)}
          <label>직접 입력 <input aria-label="예산 원" type="number" min="1" step="1000" value={s.controls.budget} onChange={e=>dispatch({type:"controls",value:{budget:Math.max(1,Number(e.target.value))}})}/>원</label>
          <button className="start-outfit" onClick={()=>patch({screen:"board",anchor:undefined,refresh:s.refresh+1})}>옷을 고르지 않고 코디 추천받기 →</button>
        </div>
      </div></header>
      <main>
        <nav className="screen-nav" aria-label="화면">
          <button aria-current={s.screen==="find"?"page":undefined} onClick={()=>patch({screen:"find"})}><strong>① 옷 찾기</strong><small>마음에 드는 옷 고르기</small></button>
          <button aria-current={s.screen==="board"?"page":undefined} onClick={()=>patch({screen:"board"})}><strong>② 코디 보드</strong><small>예산 안에서 코디 완성</small></button>
        </nav>
        {s.notice && <div role="status" className="error">{s.notice}</div>}
        {s.error && (
          <div role="alert" className="error">
            {s.error}
            {s.controls.image && s.errorCode === 'image_embedding_unavailable' ? <button onClick={removePhoto}>사진 빼고 검색어 입력</button>
            : s.errorCode === 'preference_not_saved' ? <button onClick={()=>void app.save()}>취향 다시 저장</button> : <button
              onClick={() => patch({ refresh: s.refresh + 1, error: "" })}
            >
              다시 시도
            </button>}
          </div>
        )}
        {s.busy && (
          <div role="status" className="loading">
            조건에 맞는 옷을 찾고 있어요…
          </div>
        )}
        {s.screen === "find" && <>
                <div className="section-title">
                  <div>
                    <h1>{s.controls.query ? `“${s.controls.query}” 검색 결과` : s.controls.image ? "사진 검색 결과" : "나를 위한 옷"} <span className="result-count">{s.results ? `${items.length}개` : s.error ? "검색 중단" : "조회 중"}</span></h1>
                    <p className="subtitle">옷 하나를 고르면 {money(s.controls.budget)} 안에서 코디를 이어 드려요.</p>
                  </div>
                                    {s.results?.similarity_results && (
                    <div className="chips sort-switch">
                      <button
                        aria-pressed={s.order === "similarity"}
                        onClick={() => patch({ order: "similarity" })}
                      >
                        유사도순
                      </button>
                      <button
                        aria-pressed={s.order === "personal"}
                        onClick={() => patch({ order: "personal" })}
                      >
                        개인화순
                      </button>
                    </div>
                  )}
                </div>
          <ResultPreferences state={s} open={()=>patch({drawer:true})}/>
          {s.results && <SearchGuidance result={s.results}/>}
        </>}
        <div className={s.screen === "board" ? "board-page" : "layout"}>
          <div>
            {s.screen === "board" ? (
              <Board app={app} aside={<TracePanel meta={s.trace} />} />
            ) : (
              <section>
                <details className="result-settings"><summary>결과 보기 · 개인화 조절</summary><div className="result-controls">
                  <label>
                    결과 개수
                    <input
                      type="number"
                      min="1"
                      max="50"
                      value={s.controls.top}
                      onChange={(e) =>
                        dispatch({
                          type: "controls",
                          value: {
                            top: Math.min(
                              50,
                              Math.max(1, Number(e.target.value)),
                            ),
                          },
                        })
                      }
                    />
                  </label>
                  <label>
                    검색 개인화 {Math.round(s.controls.personalization * 100)}%
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.01"
                      value={s.controls.personalization}
                      onChange={(e) =>
                        dispatch({
                          type: "controls",
                          value: { personalization: Number(e.target.value) },
                        })
                      }
                    />
                  </label>

                </div>
                </details>
                {s.results && !items.length && !s.busy && (
                  <p className="empty">
                    일치하는 옷을 찾지 못했어요. 검색어나 조건을 바꿔 보세요.
                  </p>
                )}
                <div className="product-grid">
                  {items.map((item, index) => (
                    <Card
                      key={item.item_id}
                      item={item}
                      reference={s.results?.request_id}
                      user={s.user}
                      event={app.event}
                      pick={app.pick}
                      onError={app.fail}
                      rank={
                        rankVisible && s.previous.indexOf(item.item_id) >= 0
                          ? Math.max(
                              0,
                              s.previous.indexOf(item.item_id) - index,
                            )
                          : 0
                      }
                    />
                  ))}
                </div>
              </section>
            )}
          </div>
          {s.screen === "find" && <div className="find-aside"><TracePanel meta={s.trace} /><p className="muted">가격은 확인 시점의 값이에요. 구매 전 판매처에서 최종 가격을 확인해 주세요.</p></div>}
        </div>
      </main>
      <footer>
        {APP_NAME} · 가격은{" "}
        {s.screen === "board" ? money(s.controls.budget) + " 예산과 " : ""}각
        상품의 확인 시점을 기준으로 안내합니다.
      </footer>
      <Preferences app={app} />
    </>
  );
}
