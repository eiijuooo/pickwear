import type { SearchResponse } from './types';
import type { State } from './state';
import { searchGuidance } from './searchGuidance';
import {PhotoConditions} from './PhotoConditions';

export function SearchGuidance({ result }: { result: SearchResponse }) {
  if (!result.parsed_query) return null;
  const g = searchGuidance(result);
  return <section className="search-guidance" aria-label="이번 검색에 사용한 조건">
    <strong>이번 검색에 사용한 조건</strong>
    <PhotoConditions result={result}/>
    {g.unsupported.map(text => <p key={text}>{text}</p>)}
    {g.scopeNotes.map(text => <p key={text}>{text}</p>)}
    {g.fallback && <p>{g.fallback}</p>}
    {g.interpretationApplied && <p>추가 해석을 반영했어요: {g.interpretationApplied}</p>}
    {g.partialInput && <p className="fallback-line">{g.partialInput}</p>}
    {g.photoOmitted && <p>사진은 이번 결과에 반영되지 않았어요. 검색어로만 찾았어요.</p>}
    {g.known ? <div className="condition-lines">
      <p><b>필수 조건</b> {g.filters.join(' · ') || '추가 조건 없음'}</p>
      <p><b>순위에 반영</b> {g.ranking.join(' · ') || '별도 속성 가산 없음'}</p>
    </div> : <p>필터·순위 구분 정보 없음 · 상세 처리 기록을 확인해 주세요.</p>}
    {(g.preferred || g.avoid) && <p>개인화순에 반영: {g.preferred && `선호 ${g.preferred}`} {g.avoid && `회피 ${g.avoid}`}</p>}
    {g.residual && <p>별도 조건으로 확인하지 못한 표현: “{g.residual}”</p>}
    {g.textVectorUsed && <details><summary>검색에 사용한 입력</summary><p>문장 전체를 유사도 검색에 사용했어요.</p></details>}
    {g.relaxed && <p>결과가 부족해 완화한 조건: {g.relaxed}</p>}
    {g.ignored.length > 0 && <p>꺼져 있는 조건: {g.ignored.join(' · ')}</p>}
  </section>;
}

export function ResultPreferences({ state: s, open, compact = false }: { state: State; open: () => void; compact?: boolean }) {
  const applied = s.results ? s.results.applied_persona_scores : s.confirmedRatios;
  const saved = s.results ? s.resultSaved : s.saved;
  const summary = applied ? s.personas.filter(p => (applied[p.key] || 0) > 0)
    .sort((a, b) => applied[b.key] - applied[a.key])
    .map(p => `${p.name} ${Number(applied[p.key].toFixed(1))}%`).join(' · ') : '';
  const defaultResult = s.results?.persona_source === 'default';
  const featureReadFailed = defaultResult && s.results?.trace.some(t =>
    t.stage === 'features' && t.source === 'fallback' && t.status === 'fallback');
  const waiting = !!s.results && (s.resultPreferenceRevision !== s.preferenceRevision ||
    (!!applied && !defaultResult && Object.keys({...applied,...s.ratios}).some(k => (applied?.[k] || 0) !== (s.ratios[k] || 0))));
  const refreshing = !!s.results && s.resultPreferenceRevision !== s.confirmedRevision;
  const status = featureReadFailed ? '취향 조회 실패 · 기본 취향으로 임시 표시' :
    defaultResult && !waiting && !refreshing ? '취향 미설정' : s.saveStatus;
  if (compact) {
    const confirmed = s.personas.filter(p => (s.confirmedRatios[p.key] || 0) > 0)
      .sort((a,b) => s.confirmedRatios[b.key] - s.confirmedRatios[a.key])
      .map(p => `${p.name} ${Number(s.confirmedRatios[p.key].toFixed(1))}%`).join(' · ');
    const similarity = s.order === 'similarity' && !!s.results?.similarity_results;
    return <section className="result-preferences compact-preferences" aria-label="저장된 취향과 결과 상태">
      <div><strong>{s.saved ? '저장된 취향' : '기본 취향 · 미저장'}</strong>
        <details><summary>비율 보기</summary><p className="applied-ratios">{confirmed || '취향 정보를 확인하는 중이에요.'}</p></details>
        {(status !== '취향 미설정' || s.busy || refreshing) && <p role="status" className="save-status">{status}{(s.busy || refreshing) && ' · 결과 갱신 중'}</p>}
        {(waiting || refreshing) && <p className="previous-result">{similarity ? '취향 변경은 개인화순에 적용돼요. 현재 유사도순은 유지돼요.' : '아직 이전 취향으로 계산한 결과예요.'}</p>}
        {!similarity && s.results && <details><summary>현재 결과의 취향 기준</summary><p>{summary || '구분 정보 없음'}{!saved && ' · 기본값(미저장)'}</p></details>}
      </div><button onClick={open}>취향 바꾸기</button>
    </section>;
  }
  return <section className="result-preferences" aria-label="결과에 반영된 취향">
    <div><strong>{!s.results ? '현재 취향' : s.order === 'similarity' && s.results?.similarity_results ? '개인화순에 사용할 취향' : '현재 결과에 적용된 취향'}{summary && !saved && (featureReadFailed ? ' · 기본값(임시 적용)' : ' · 기본값(미저장)')}</strong>
      <p className="applied-ratios">{summary || (s.preferencesReady ? '적용된 취향 정보 없음' : '취향을 불러오는 중이에요.')}</p>
      <small>{s.results?.similarity_results ? s.order === 'similarity'
        ? '유사도순 · 정렬만 바뀌며 취향은 유지돼요.'
        : '개인화순 · 같은 후보에 취향을 반영해요.'
        : '취향 비율을 추천에 반영해요.'}</small>
      <p role="status" className="save-status">{status}{waiting && ' · 이전 결과 표시 중'}{(s.busy || refreshing) && ' · 결과 갱신 중'}</p>
    </div>
    <button onClick={open}>취향 바꾸기</button>
  </section>;
}
