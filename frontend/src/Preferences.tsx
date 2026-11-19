import { useEffect, useRef } from "react";
import { personaSummary } from "./visuals";
import { adjustRatios } from "./state";
import { WEIGHTS, WEIGHT_MAX } from "./config";
import type { useApp } from "./useApp";
type App = ReturnType<typeof useApp>;
const questions = [
  [
    "fit_pref",
    "핏",
    [
      ["any", "상관없음"],
      ["slim", "슬림"],
      ["regular", "레귤러"],
      ["over", "오버"],
    ],
  ],
  [
    "color_pref",
    "색",
    [
      ["any", "상관없음"],
      ["neutral", "무채색 위주"],
      ["colorful", "색 있는 옷도 좋아요"],
    ],
  ],
  [
    "price_pref",
    "가격 성향",
    [
      ["any", "상관없음"],
      ["low", "저렴하게"],
      ["medium", "적당히"],
      ["high", "좋으면 비싸도"],
    ],
  ],
  [
    "newness_pref",
    "고르는 기준",
    [
      ["any", "상관없음"],
      ["new", "새로 나온 옷"],
      ["basic", "오래 입을 기본템"],
    ],
  ],
] as const;
export function Preferences({ app }: { app: App }) {
  const { s, patch, preferences, ratios, dispatch } = app;
  const panel=useRef<HTMLElement>(null);
  useEffect(()=>{
    if(!s.drawer)return;
    const previous=document.activeElement as HTMLElement|null;
    const oldOverflow=document.body.style.overflow;document.body.style.overflow="hidden";
    panel.current?.querySelector<HTMLButtonElement>('button')?.focus();
    const handle=(e:KeyboardEvent)=>{
      if(e.key==="Escape"){patch({drawer:false});return;}
      if(e.key!=="Tab")return;
      const list=Array.from(panel.current?.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled),select,textarea,summary,[tabindex="0"]')||[]).filter(el=>!el.closest('details:not([open])')||el.tagName==='SUMMARY');
      const first=list[0],last=list.at(-1);
      if(e.shiftKey && document.activeElement===first){e.preventDefault();last?.focus();}
      else if(!e.shiftKey && document.activeElement===last){e.preventDefault();first?.focus();}
    };
    document.addEventListener('keydown',handle);
    return()=>{document.body.style.overflow=oldOverflow;document.removeEventListener('keydown',handle);previous?.focus();};
  },[s.drawer]);
  if (!s.drawer) return null;
  return (
    <div className="drawer-backdrop" onClick={() => patch({ drawer: false })}>
      <section
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label="취향 서랍"
        className="drawer"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="section-title">
          <h2>내 취향</h2>
          <button
            onClick={() => patch({ drawer: false })}
            aria-label="취향 서랍 닫기"
          >
            닫기 ×
          </button>
        </div>
        <div className="drawer-content">
        <section className="persona-summary" aria-label="취향 요약"><div className="ratio-strip">{s.personas.map(p=><span key={p.key} title={`${p.name} ${s.ratios[p.key]||0}%`} style={{width:`${s.ratios[p.key]||0}%`,background:p.color||"#29574c"}}/>)}</div><strong>{personaSummary(s.personas,s.ratios)}</strong><p>비율이 높은 유형에 맞는 옷이 위로 올라와요.</p></section>
        <h3>질문에 답하기</h3>
        <label>
          쇼핑 대상
          <select
            value={s.controls.target_audience}
            onChange={(e) =>
              preferences({
                target_audience: e.target
                  .value as typeof s.controls.target_audience,
              })
            }
          >
            <option value="all">전체</option>
            <option value="women">여성 · 공용</option>
            <option value="men">남성 · 공용</option>
          </select>
        </label>
        {questions.map(([key, label, options]) => (
          <fieldset key={key}>
            <legend>{label}</legend>
            <div className="chips">
              {options.map(([value, text]) => (
                <button
                  key={value}
                  aria-pressed={s.controls[key] === value}
                  onClick={() => preferences({ [key]: value })}
                >
                  {text}
                </button>
              ))}
            </div>
          </fieldset>
        ))}
        <details>
          <summary>내 취향을 문장으로 (선택)</summary>
          <textarea
            aria-label="내 취향을 문장으로"
            maxLength={1000}
            value={s.controls.description}
            onChange={(e) => preferences({ description: e.target.value })}
            placeholder="자주 입는 옷이나 피하고 싶은 스타일"
          />
          <p className="muted">
            규칙을 먼저 적용하고 필요한 경우에만 AI가 보조합니다. 실패 시 규칙 결과를 사용합니다.
          </p>
        </details>
        <h3>직접 조절하기</h3>
        {s.personas.map((p) => (
          <label className="persona-range" key={p.key}>
            {p.name} <b>{(s.ratios[p.key] || 0).toFixed(1)}%</b>
            <small>{p.description}</small>
            <input
              type="range"
              min="0"
              max="100"
              step="1"
              value={s.ratios[p.key] || 0}
              onChange={(e) =>
                ratios(adjustRatios(s.ratios, p.key, Number(e.target.value)))
              }
            />
          </label>
        ))}
        <p>
          합계{" "}
          {Object.values(s.ratios)
            .reduce((a, b) => a + b, 0)
            .toFixed(1)}
          % · 분석 출처 {s.personaSource}
        </p>
        <p role="status">{s.saveStatus}</p>
        <details>
          <summary>고급 · 추천 가중치</summary>
          <p className="muted">
            단품 추천에 적용됩니다. 검색의 개인화 강도와 별개입니다.
          </p>
          {Object.entries(WEIGHTS).map(([k, label]) => (
            <label key={k}>
              {label} · {s.controls.weights[k] ?? "페르소나 혼합값"}
              <input
                type="range"
                min="0"
                max={WEIGHT_MAX}
                step="0.1"
                value={
                  s.controls.weights[k] ?? s.results?.applied_weights?.[k] ?? 1
                }
                onChange={(e) =>
                  dispatch({
                    type: "controls",
                    value: {
                      weights: {
                        ...s.controls.weights,
                        [k]: Number(e.target.value),
                      },
                    },
                  })
                }
              />
            </label>
          ))}
          <button
            onClick={() =>
              dispatch({ type: "controls", value: { weights: {} } })
            }
          >
            페르소나 혼합값 사용
          </button>
        </details>
        </div><div className="drawer-footer"><button onClick={()=>patch({drawer:false})}>닫기</button>        <button
          onClick={() => s.saveStatus === "저장 완료" || s.saveStatus === "저장된 취향" ? patch({drawer:false}) : void app.save()}
          disabled={
            ["저장 중…", "변경 사항 저장 대기", "취향 분석 대기", "취향 분석 중…"].includes(s.saveStatus) || !Object.keys(s.ratios).length
          }
        >
          {s.saveStatus === "저장 완료" || s.saveStatus === "저장된 취향" ? "저장됨 · 닫기" : "취향 다시 저장"}
        </button>
</div>
      </section>
    </div>
  );
}
