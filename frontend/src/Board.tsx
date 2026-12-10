import {DevInfo} from './DevInfo';
import { BudgetSummary } from "./BudgetSummary";
import { Card, money } from "./Card";
import type { useApp } from "./useApp";
const slots = { top: "상의", bottom: "바지", outer: "아우터" };
const parts = {
  item_mean_score: "상품 점수 평균",
  compatibility_score: "서로 어울림",
  query_match_score: "검색어 일치",
  budget_fit_score: "예산 적합도",
} as const;
export function Board({ app, aside }: { app: ReturnType<typeof useApp>; aside?: React.ReactNode }) {
  const { s, patch, dispatch } = app,
    board = s.board,
    rows = board?.sets[s.activeSet] || [],
    info = rows[0];
  return (
    <section>
      <div className="section-title">
        <div>
          <h1>{s.anchor ? "고른 옷으로 만든 코디" : "예산에 맞춰 만든 코디"}</h1><p className="subtitle">{s.anchor ? "고른 옷은 고정돼 있어요. 다른 칸의 옷은 눌러서 바꿀 수 있어요." : "마음에 드는 조합을 고르고 한 벌씩 바꿔 보세요."}</p>
        </div>
        {s.anchor && (
          <button onClick={() => patch({ anchor: undefined })}>
            고정 해제
          </button>
        )}
      </div>
      <div className="board-controls">
        <label>
          계절
          <select
            value={s.controls.season}
            onChange={(e) =>
              dispatch({ type: "controls", value: { season: e.target.value } })
            }
          >
            {[
              ["", "전체"],
              ["spring", "봄"],
              ["summer", "여름"],
              ["fall", "가을"],
              ["winter", "겨울"],
            ].map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label>
          아우터
          <select
            value={s.controls.include_outer}
            onChange={(e) =>
              dispatch({
                type: "controls",
                value: { include_outer: e.target.value },
              })
            }
          >
            <option value="auto">자동</option>
            <option value="yes">포함</option>
            <option value="no">제외</option>
          </select>
        </label>
        <label>
          세트 수
          <input
            type="number"
            min="1"
            max="5"
            value={s.controls.set_count}
            onChange={(e) =>
              dispatch({
                type: "controls",
                value: {
                  set_count: Math.min(5, Math.max(1, Number(e.target.value))),
                },
              })
            }
          />
        </label>
      </div>
      {board?.budget_shortfall && (
        <div className="notice">
          이 옷으로 코디하려면 최소 {money(board.budget_shortfall.min_required)}
          이 필요합니다.
          <button
            onClick={() =>
              dispatch({
                type: "controls",
                value: { budget: board.budget_shortfall!.min_required },
              })
            }
          >
            최소 예산으로 올리기
          </button>
        </div>
      )}
      {board && !rows.length && !board.budget_shortfall && (
        <p className="empty">
          조건에 맞는 코디가 없어요. 예산이나 조건을 바꿔 주세요.
        </p>
      )}
      {info && <BudgetSummary rows={rows} budget={board!.budget} />}
      <div className="chips set-tabs">
        {board?.sets.map((set, n) => (
          <button
            key={n}
            disabled={s.busy}
            aria-pressed={s.activeSet === n}
            onClick={() => patch({ activeSet: n, swap: undefined })}
          >
            <strong>{n + 1}안</strong><span> · {typeof set[0]?.set_total_price === "number" ? money(set[0].set_total_price) : "합계 미제공"}<DevInfo> · {set[0]?.set_score?.toFixed(3) ?? "점수 미제공"}</DevInfo></span>
          </button>
        ))}
      </div>
      <div className="board-columns"><div>
      {info && (
        <>
          <div className="outfit-grid">
            {rows.map((item) => (
              <div key={item.item_id}>
                <h3>{item.slot && slots[item.slot]}</h3>
                <Card
                  item={item}
                  reference={board!.request_id}
                  user={s.user}
                  event={app.event}
                  onError={app.fail}
                >
                  {!item.locked && item.item_id !== s.anchor && (
                    <button
                      disabled={s.busy}
                      onClick={() => void app.swap(item.slot!)}
                    >
                      다른 옷으로
                    </button>
                  )}
                </Card>
              </div>
            ))}
          </div>

        </>
      )}
      {s.swap && (
        <section className="alternatives">
          <h2>다른 {slots[s.swap.swap_slot]} 찾기</h2>
          {!s.swap.alternatives.length && (
            <p>
              대안이 없습니다:{" "}
              {s.swap.empty_reason === "budget"
                ? "남은 예산이 부족해요."
                : "조건에 맞는 대안을 모두 보았어요."}
            </p>
          )}
          <div className="alternative-grid">
            {s.swap.alternatives.map((item) => (
              <Card
                key={item.item_id}
                item={item}
                reference={s.swap!.request_id}
                user={s.user}
                event={app.event}
                onError={app.fail}
              >
                <p>
                  합계 {money(item.set_total_price!)} · 변화{" "}
                  {money(item.delta_price!)}
                  <br />
                  <DevInfo>세트 점수 {item.set_score?.toFixed(3)}</DevInfo>
                </p>
                <button
                  disabled={s.busy}
                  onClick={() =>
                    dispatch({ type: "replace", item, slot: s.swap!.swap_slot, context: s.swapContext })
                  }
                >
                  이 옷으로 교체
                </button>
              </Card>
            ))}
          </div>
          <button
            disabled={s.busy || !s.swap.alternatives.length}
            onClick={() => void app.swap(s.swap!.swap_slot)}
          >
            더 보기
          </button>
        </section>
      )}
      </div><aside className="board-aside"><DevInfo>{info && <section className="set-score"><h2>세트 점수</h2><strong className="score-total">{info.set_score?.toFixed(3) ?? "API 미제공"}</strong>          <div className="set-parts">
            {Object.entries(parts).map(([k, label]) => (
              <label key={k}>
                {label} ·{" "}
                {typeof info[k] === "number"
                  ? (info[k] as number).toFixed(3)
                  : "API 미제공"}
                {typeof info[k] === "number" && <progress
                  max="1"
                  value={info[k] as number}
                />}
                <small>서버가 계산한 값</small>
              </label>
            ))}
          </div></section>}</DevInfo>{aside}</aside></div>
    </section>
  );
}
