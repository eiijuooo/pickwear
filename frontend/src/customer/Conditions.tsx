import {searchGuidance} from '../searchGuidance';
import type {SearchResponse} from '../types';
export function Conditions({result}:{result:SearchResponse}){
  const g=searchGuidance(result);
  const residualWords=g.residual.split(' / ').filter(Boolean);
  const residualText=residualWords.map(word=>`‘${word}’`).join(', ');
  return <section className="compact-conditions" aria-label="이번 검색에 사용한 조건">
    {g.unsupported.map(text=><p key={text} className="fallback-line">{text}</p>)}
    {g.partialInput && <p className="fallback-line">{g.partialInput}</p>}
    {g.photoOmitted&&<p className="fallback-line">사진은 이번 결과에 반영되지 않았어요. 검색어로만 찾았어요.</p>}
    {g.fallback&&!g.partialInput&&<p className="fallback-line">{g.fallback}</p>}
    {g.residual&&<p className="fallback-line">{residualText}{residualWords.length>1?'은':'는'} 필터 조건으로 적용하지 못했어요. 결과에서 직접 확인해 주세요.</p>}
    {g.relaxed&&<p className="fallback-line">결과가 부족해 완화한 조건: {g.relaxed}</p>}
    {g.ignored.length>0&&<p className="fallback-line">꺼져 있는 조건: {g.ignored.join(' · ')}</p>}
    <details className="conditions"><summary>적용 조건 {g.known&&g.filters.length>0?`· 필수 ${g.filters.join(' · ')}`:'확인'}</summary>
      {g.known?<><p><b>필수 조건</b> {g.filters.join(' · ')||'추가 조건 없음'}</p><p><b>순위에 반영</b> {g.ranking.join(' · ')||'별도 속성 가산 없음'}</p></>:<p>필터·순위 구분 정보 없음 · 상세 처리 기록을 확인해 주세요.</p>}
      {g.scopeNotes.map(text=><p key={text}>{text}</p>)}
      {g.interpretationApplied&&<p>추가 해석을 반영했어요: {g.interpretationApplied}</p>}
      {(g.preferred||g.avoid)&&<p>개인화순에 반영: {g.preferred&&`선호 ${g.preferred}`} {g.avoid&&`회피 ${g.avoid}`}</p>}
      {g.residual&&<p>별도 조건으로 확인하지 못한 표현: “{g.residual}”</p>}
      {g.textVectorUsed&&<p>문장 전체를 유사도 검색에 사용했어요.</p>}
      {result.trace.some(t=>t.stage==='Q5'&&t.source==='index')&&result.trace.some(t=>t.stage==='Q4'&&Array.isArray(t.vector_inputs)&&t.vector_inputs.includes('image'))&&<p>사진을 유사도 검색에 사용했어요. 포켓·기장은 별도 필터로 확인하지 않아요.</p>}
    </details>
  </section>;
}
