import {DevInfo,developerInfoEnabled} from './DevInfo';
import { displayLabel } from "./labels";
import { useState } from "react";
import { api, imageUrl } from "./api";
import type { Item } from "./types";
export const money = (n: number) => n.toLocaleString("ko-KR") + "원";
export const discountPercent = (value: number) => new Intl.NumberFormat('ko-KR', {style:'percent',maximumFractionDigits:1}).format(value);
const reasons: Record<string, string> = {
  cold_start_persona: "기본 취향과 어울리는 옷",
  recent_click: "최근 본 옷과 비슷",
  session_interest: "관심 종류와 일치",
  exploration: "새로운 발견",
};
export function Breakdown({ value }: { value: unknown }) {
  return developerInfoEnabled()?<pre className="json">{JSON.stringify(value, null, 2)}</pre>:null;
}
export function ScoreBars({ values }: { values?: Record<string, number> }) {
  if(!developerInfoEnabled())return null;
  return (
    <>
      {Object.entries(values || {}).map(([key, value]) => (
        <label className="score-bar" key={key}>
          {displayLabel(key)} · {value.toFixed(3)}
          <progress max="1" value={Math.max(0, Math.min(1, value))} />
        </label>
      ))}
    </>
  );
}
export function Card({
  item,
  reference,
  user,
  event,
  pick,
  onError,
  rank = 0,
  children,
}: {
  item: Item;
  reference?: string;
  user: string;
  event: (type: string, item: Item, ref?: string) => Promise<void>;
  pick?: (item: Item, ref?: string) => Promise<void>;
  onError: (e: unknown) => void;
  rank?: number;
  children?: React.ReactNode;
}) {
  const [imageFailed, setImageFailed] = useState(false),
    [explanation, setExplanation] = useState(""),
    [pending, setPending] = useState(false);
  const explain = async () => {
    if (pending) return;
    setPending(true);
    try {
      const r = await api.explain({
        user_id: user,
        item_ids: [item.item_id],
        context: "",
        result_request_id: reference,
      });
      setExplanation(
        `${r.reasons[0]} (${r.reason_source === "template" ? "규칙 문장" : r.trace.some(t => t.stage === "A5" && t.source === "cache") ? "AI 문장 · 캐시" : "AI 문장"} · ${r.reason_basis?.[0] === "recommendation_evidence" ? "추천 계산 근거" : "상품 요약"})`,
      );
    } catch (e) {
      onError(e);
    } finally {
      setPending(false);
    }
  };
  return (
    <article className="card">
      <div className="photo">
        {imageFailed ? (
          <div className="placeholder">사진을 불러오지 못했어요</div>
        ) : (
          <img
            src={imageUrl(item.item_id)}
            alt={item.name}
            loading="lazy"
            onError={() => {
              setImageFailed(true);
              void event("image_error", item, reference).catch(onError);
            }}
          />
        )}
        {item.locked && <span className="badge">고정한 옷</span>}
        {rank > 0 && <span className="rank">↑ {rank}</span>}
      </div>
      <div className="card-body">
        <small>{item.brand}</small>
        <h3 title={item.name}>{item.name}</h3>
        <strong>{money(item.price)}</strong>
        <p className="muted">
          가격 확인{" "}
          {item.price_checked_at
            ? new Date(item.price_checked_at).toLocaleDateString("ko-KR")
            : "정보 없음"}
        </p>
        {item.reason && (
          <span className="chip">{reasons[item.reason] || displayLabel(item.reason)}</span>
        )}
        <DevInfo>        {item.personal_components && <div className="personal-evidence">
          {typeof item.discount_rate === 'number' && <p>할인율 {discountPercent(item.discount_rate)} · 가격 확인 시점 기준</p>}
          {typeof item.personal_components.persona_norm === 'number' && <p>후보 내 취향 점수 {item.personal_components.persona_norm.toFixed(3)}</p>}
          <small>서버 계산 · 같은 후보 내 상대값</small>
        </div>}
        <div className="score-preview">{item.score_components ? <ScoreBars values={item.score_components} /> : <small>세부 점수 미제공</small>}</div>
        <details>
          <summary>점수와 이유</summary>
          <p>API 점수 {item.score ?? item.item_score ?? "미제공"}</p>
          <ScoreBars values={item.score_components} />
          <ScoreBars values={item.rerank_components} />
          <Breakdown
            value={{
              score: item.score_components,
              rerank: item.rerank_components,
              personal: item.personal_components,
              combined: item.combined_components,
              reason: item.reason || item.candidate_reason,
            }}
          />
        </details>
</DevInfo>
        <button
          className="text-button"
          disabled={pending}
          onClick={() => void explain()}
        >
          이유 문장 보기
        </button>
        {explanation && <p className="explanation">{explanation}</p>}
        <div className="card-actions">
          {pick && (
            <button onClick={() => void pick(item, reference)}>
              이 옷으로 코디 ↗
            </button>
          )}
          {item.product_url && /^https?:\/\//.test(item.product_url) && (
            <a
              href={item.product_url}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => {
                void event("click", item, reference).catch(onError);
              }}
            >
              상품 보기 ↗
            </a>
          )}
        </div>
        {children}
      </div>
    </article>
  );
}
