import {developerInfoEnabled} from './DevInfo';
import { displayLabel } from "./labels";
import type { Meta } from "./types";
import { Breakdown } from "./Card";
const sources: Record<string, string> = {
  rule: "규칙",
  llm: "AI",
  cache: "캐시",
  index: "벡터 색인",
  store: "저장소",
  fallback: "대체",
  skipped: "건너뜀",
};
export function TracePanel({ meta }: { meta?: Meta }) {
  if(!developerInfoEnabled())return <ServiceNotice meta={meta}/>;
  return (
    <aside className="trace-panel">
      <details open>
        <summary>
          어떻게 찾았나 <span>↗</span>
        </summary>
        {!meta ? (
          <p>결과가 도착하면 실제 처리 과정을 보여 드려요.</p>
        ) : (
          <>
            {meta.degraded?.some(code => !['ai_interpretation','ai_embedding'].includes(code)) &&
              <p className="notice">일부 연결이 불안정해 대체 동작을 사용하고 있어요. 상세 기록에서 확인할 수 있어요.</p>}
            <p className="trace-lead">실제 처리 기록</p><p className="muted">AI 공급자 호출 {typeof meta.ai?.provider_calls === "number" ? `${meta.ai.provider_calls}회` : "정보 미제공"}</p>
            <ol className="trace-steps">{meta.trace?.map((t,n)=><li key={n}><div><strong>{t.stage||t.step} · {t.name||"처리 단계"}</strong><span>{sources[t.source||""]||t.source||"출처 미제공"}</span></div><p>{t.in??"—"} → {t.out??"—"}<small>{typeof t.ms === "number" ? `${t.ms.toFixed(2)}ms` : "시간 미제공"} · {displayLabel(t.status||"상태 미제공")}</small></p></li>)}</ol>
            <small>
              요청 {meta.request_id}
              <br />
              카탈로그 {meta.catalog_version}
            </small>
            {meta.parsed_query && (
              <details>
                <summary>읽은 조건 · 출처</summary>
                <Breakdown value={meta.parsed_query} />
              </details>
            )}
            <details><summary>전체 단계 표</summary><div className="trace-scroll">
              <table>
                <thead>
                  <tr>
                    <th>단계 / 이름</th>
                    <th>입력 → 출력</th>
                    <th>ms / 출처</th>
                  </tr>
                </thead>
                <tbody>
                  {meta.trace?.map((t, n) => (
                    <tr key={n}>
                      <td>
                        {t.stage || t.step}
                        <br />
                        {t.name}
                      </td>
                      <td>
                        {t.in ?? "—"} → {t.out ?? "—"}
                      </td>
                      <td>
                        {t.ms ?? "—"}
                        <br />
                        {sources[t.source || ""] || t.source}
                        <br />
                        {t.status}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div></details>
            <details>
              <summary>AI 호출 기록</summary>
              <Breakdown value={meta.ai ?? "이 응답에 호출 정보가 없습니다."} />
            </details>
            {!!meta.degraded?.length && <details><summary>대체 동작 상세</summary><Breakdown value={meta.degraded} /></details>}
            <details><summary>원시 처리 기록</summary><Breakdown value={meta.trace} /></details>
            <p className="muted">중첩·병렬 단계 시간은 합산하지 않습니다.</p>
          </>
        )}
      </details>
    </aside>
  );
}
export function ServiceNotice({meta}:{meta?:Meta}) {
  return meta?.degraded?.some(code=>!['ai_interpretation','ai_embedding'].includes(code))
    ?<p className="notice" role="status">일부 연결이 불안정해 가능한 정보로 결과를 표시했어요.</p>:null;
}
