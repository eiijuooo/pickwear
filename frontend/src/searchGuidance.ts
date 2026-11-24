import type { Meta, SearchResponse } from './types';

const WORDS: Record<string, string> = {
  top: '상의', pants: '바지', outer: '아우터', men: '남성·공용', women: '여성·공용', unisex: '공용',
  black: '검정', white: '흰색', gray: '회색', beige: '베이지', brown: '갈색', navy: '네이비',
  blue: '파랑', green: '초록', khaki: '카키', red: '빨강', pink: '분홍', yellow: '노랑',
  purple: '보라', orange: '주황', multi: '여러 색', slim: '슬림핏', regular: '레귤러핏', over: '오버핏',
  spring: '봄', summer: '여름', fall: '가을', winter: '겨울', gender: '대상', season: '계절',
};
const object = (v: unknown): Record<string, unknown> => v && typeof v === 'object' && !Array.isArray(v) ? v as Record<string, unknown> : {};
export function conditionWords(value: unknown): string {
  if (Array.isArray(value)) return value.map(conditionWords).filter(Boolean).join('·');
  return typeof value === 'string' ? WORDS[value] || value : '';
}
export function conditionList(value: unknown) {
  return Object.entries(object(value)).flatMap(([key, val]) => {
    if ((key === 'price_min' || key === 'price_max') && typeof val === 'number')
      return [`${val.toLocaleString('ko-KR')}원 ${key === 'price_min' ? '이상' : '이하'}`];
    const words = conditionWords(val);
    return words ? [words] : [];
  });
}
export function photoFailureReason(meta?: Partial<Meta>) {
  const stage = meta?.trace?.find(t => t.stage === 'Q4' && t.status === 'fallback');
  return String(stage?.failure_reason || stage?.note || '');
}
export function photoFailureMessage(meta?: Partial<Meta>) {
  const reason = photoFailureReason(meta);
  if (reason === 'ai_call_limit') return '사진 검색 이용 한도에 도달했어요. 사진을 빼고 검색어로 계속 찾을 수 있어요.';
  if (reason === 'provider_transport_or_server')
    return '사진 분석 서비스 연결이 불안정해요. 사진을 빼고 검색어로 계속 찾을 수 있어요.';
  if (['permission', 'key_authentication', 'ai_not_configured'].includes(reason))
    return '사진 분석 서비스 연결을 확인해야 해요. 사진을 빼고 검색어로 계속 찾을 수 있어요.';
  if (['timeout', 'deadline_exhausted'].includes(reason))
    return '사진 분석 응답이 늦어 검색을 마치지 못했어요. 사진을 빼고 검색어로 계속 찾을 수 있어요.';
  if (reason === 'ai_disabled') return '현재 사진 분석이 꺼져 있어요. 사진을 빼고 검색어로 계속 찾을 수 있어요.';
  return '지금 사진을 분석할 수 없어요. 사진을 빼고 검색어로 계속 찾을 수 있어요.';
}
export function searchGuidance(result: SearchResponse) {
  const q6 = result.trace.find(t => t.stage === 'Q6');
  const conditions = object(q6?.conditions), parsed = result.parsed_query || {};
  const q3 = result.trace.find(t => t.stage === 'Q3');
  const q4 = result.trace.find(t => t.stage === 'Q4');
  const q5 = result.trace.find(t => t.stage === 'Q5');
  const vectorInputs = Array.isArray(q4?.vector_inputs) && q5?.source === 'index' ? q4.vector_inputs : [];
  const a4 = Array.isArray(result.ai?.records) ? result.ai.records.map(object).filter(r => r.point === 'A4') : [];
  const timeout = a4.some(r => r.failure_category === 'timeout') || q3?.note === 'deadline_exhausted';
  const fallback = q3?.status === 'fallback';
  const unresolved = fallback || q3?.status === 'skipped' || !Object.values(object(parsed.sources)).some(s => s === 'llm');
  return {
    known: !!q6?.conditions,
    filters: conditionList(conditions.filters), ranking: conditionList(conditions.ranking),
    ignored: conditionList(conditions.ignored), relaxed: conditionWords(q6?.relaxed),
    preferred: conditionWords(parsed.preferred_terms), avoid: conditionWords(parsed.avoid_terms),
    residual: unresolved && typeof parsed.residual === 'string' ? parsed.residual.trim() : '',
    textVectorUsed: vectorInputs.includes('text'),
    photoOmitted: result.search_mode === 'keyword' &&
      (Array.isArray(q4?.input_types) ? q4.input_types.includes('image') : q4?.in === 2 && q4.status === 'fallback'),
    fallback: fallback ? timeout ? '검색어 해석이 늦어, 확인된 조건으로 결과를 찾았어요.' : '검색어의 추가 해석 없이 확인된 조건으로 결과를 찾았어요.' : '',
  };
}
