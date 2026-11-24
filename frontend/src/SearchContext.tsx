import type { SearchResponse } from './types';
import type { State } from './state';
import { searchGuidance } from './searchGuidance';

export function SearchGuidance({ result }: { result: SearchResponse }) {
  if (!result.parsed_query) return null;
  const g = searchGuidance(result);
  return <section className="search-guidance" aria-label="이번 검색에 사용한 조건">
    <strong>이번 검색에 사용한 조건</strong>
    <p>{g.fallback} {result.search_mode === 'keyword' ? '검색어로 후보를 찾았어요.' : '입력의 유사도로 후보를 찾았어요.'}</p>
    {result.search_mode === 'keyword' && result.trace.some(t => t.stage === 'Q4' && t.in === 2 && t.status === 'fallback') && <p>사진은 이번 결과에 반영되지 않았어요. 검색어 조건으로만 비교해 주세요.</p>}
    {g.known ? <div className="condition-lines">
      <p><b>필수 조건</b> {g.filters.join(' · ') || '추가 조건 없음'}</p>
      <p><b>순위에 반영</b> {g.ranking.join(' · ') || '별도 속성 가산 없음'}</p>
    </div> : <p>이 응답에는 필터·순위 구분 정보가 없어요. 상세 처리 기록을 확인해 주세요.</p>}
    {(g.preferred || g.avoid) && <p>개인화순에 반영: {g.preferred && `선호 ${g.preferred}`} {g.avoid && `회피 ${g.avoid}`}</p>}
    {g.residual && <p>별도 조건으로 해석하지 못한 표현: “{g.residual}”{result.search_mode !== 'keyword' && ' · 문장 전체는 유사도 검색에 사용했어요.'}</p>}
    {g.relaxed && <p>결과가 부족해 완화한 조건: {g.relaxed}</p>}
    {g.ignored.length > 0 && <p>꺼져 있는 조건: {g.ignored.join(' · ')}</p>}
  </section>;
}

export function ResultPreferences({ state: s, open }: { state: State; open: () => void }) {
  const applied = s.results ? s.resultRatios : s.ratios;
  const summary = applied ? s.personas.filter(p => (applied[p.key] || 0) > 0)
    .sort((a, b) => applied[b.key] - applied[a.key])
    .map(p => `${p.name} ${Number(applied[p.key].toFixed(1))}%`).join(' · ') : '';
  const waiting = !!s.results && Object.keys({...applied,...s.ratios}).some(k => applied?.[k] !== s.ratios[k]);
  return <section className="result-preferences" aria-label="결과에 반영된 취향">
    <div><strong>{!s.results ? '선택한 취향' : s.order === 'similarity' && s.results?.similarity_results ? '개인화순에 사용할 취향' : '현재 결과에 적용된 취향'}</strong>
      <p>{summary || '취향을 불러오는 중이에요.'}</p>
      <small>{s.results?.similarity_results ? s.order === 'similarity'
        ? '유사도순은 검색 점수 기준이에요. 정렬을 바꿔도 저장된 취향은 유지돼요.'
        : '개인화순은 같은 검색 후보에 취향을 더해 정렬해요. 카드에서 가격·취향 점수를 비교해 보세요.'
        : '취향 비율에 따라 추천 순위가 달라져요.'}</small>
      <p role="status" className="save-status">{s.saveStatus}{waiting && ' · 이전 결과 표시 중'}{s.busy && ' · 결과 갱신 중'}</p>
    </div>
    <button onClick={open}>취향 바꾸기</button>
  </section>;
}
