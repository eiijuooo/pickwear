import {limitNotice} from './searchLimitNotice';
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
export function conditionList(value: unknown, reviewedColors=false) {
  return Object.entries(object(value)).flatMap(([key, val]) => {
    if ((key === 'price_min' || key === 'price_max') && typeof val === 'number')
      return [`${val.toLocaleString('ko-KR')}원 ${key === 'price_min' ? '이상' : '이하'}`];
    const words = conditionWords(val);
    if (key === 'excluded_colors') return words ? [`${words} 제외 (${reviewedColors?'등록 색상·확인된 색상계열':'등록된 주 색상'})`] : [];
    return words ? [words] : [];
  });
}
export function photoFailureReason(meta?: Partial<Meta>) {
  const stage = meta?.trace?.find(t => t.stage === 'Q4' && t.status === 'fallback');
  return String(stage?.failure_reason || stage?.note || '');
}
export function photoFailureMessage(meta?: Partial<Meta>) {
  const reason = photoFailureReason(meta);
  if (reason === 'ai_call_limit' || reason === 'ai_limit_configuration_invalid') return limitNotice(meta);
  if (reason === 'quota') return '사진 분석 공급자의 사용 제한에 걸렸어요. 다시 이용 가능한 시점은 아직 확인되지 않았어요. 입력은 유지돼요.';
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
  const coverage = object(q6?.customer_guidance);
  const coverageKnown = coverage.version === 'query-coverage-v1';
  const strings=(v:unknown)=>Array.isArray(v)?v.filter((s):s is string=>typeof s==='string'&&!!s.trim()):[];
  const unconfirmed=strings(coverage.unconfirmed_phrases);
  const semantic=strings(coverage.semantic_phrases);
  const q3 = result.trace.find(t => t.stage === 'Q3');
  const q4 = result.trace.find(t => t.stage === 'Q4');
  const q5 = result.trace.find(t => t.stage === 'Q5');
  const vectorInputs = Array.isArray(q4?.vector_inputs) && q5?.source === 'index' ? q4.vector_inputs : [];
  const a4 = Array.isArray(result.ai?.records) ? result.ai.records.map(object).filter(r => r.point === 'A4') : [];
  const timeout = a4.some(r => r.failure_category === 'timeout') || q3?.note === 'deadline_exhausted';
  const fallback = q3?.status === 'fallback';
  const unresolved = fallback || q3?.status === 'skipped' || !Object.values(object(parsed.sources)).some(s => s === 'llm');
  const unsupported = Array.isArray(conditions.unsupported) ? conditions.unsupported.map(object)
    .filter(v => typeof v.expression === 'string').flatMap(v => {
      if(v.reason==='color_optional')return [`“${v.expression}”는 허용 표현으로 읽어 해당 색을 필수·제외 조건으로 사용하지 않았어요.`];
      if(v.reason==='color_scope_unresolved')return [`“${v.expression}”의 색 조건은 확실하지 않아 적용하지 않았어요. 원하는 색이나 제외할 색을 직접 적어 주세요.`];
      return v.reason==='color_exclusion_not_supported'?[`색 제외 조건은 적용되지 않았어요: “${v.expression}”. 원하는 색을 직접 적어 주세요.`]:[];
    }) : [];
  if(Array.isArray(conditions.conflicts))conditions.conflicts.map(object).forEach(c=>{
    if(c.reason==='color_inclusion_exclusion_conflict')unsupported.push(`${conditionWords(c.colors)} 포함과 제외가 겹쳐 결과를 보여줄 수 없어요. 색 조건을 하나로 정해 주세요.`);
  });
  if(coverageKnown&&Array.isArray(coverage.unsupported_requirements)) coverage.unsupported_requirements.map(object).forEach(row=>{
    if(typeof row.expression==='string')unsupported.push(`‘${row.expression}’ 중 ${strings(row.requirements).join('·')}은 확인하지 못했어요. 판매처에서 직접 확인해 주세요.`);
  });
  const aiApplied = object(conditions.ai_applied);
  const reviewedColors=conditions.color_basis==='registered_main_and_reviewed_item_family';
  const scopeNotes=reviewedColors&&(object(conditions.filters).colors||object(conditions.filters).excluded_colors)
    ? ['색 조건은 등록 색상과 일부 상품에서 확인한 색상계열로 판단해요. 사진의 모든 배색을 뜻하지 않아요.'] : [];
  const interpretedFilters = conditionList(aiApplied.filters), interpretedRanking = conditionList(aiApplied.ranking);
  const remainingExpressions = Array.isArray(q3?.unresolved) ? q3.unresolved.filter((v): v is string => typeof v === 'string' && !!v.trim()) : null;
  const legacyExpressions=remainingExpressions||(unresolved&&typeof parsed.residual==='string'?[parsed.residual.trim()]:[]);
  const safeLegacy=legacyExpressions.filter(v=>typeof parsed.raw!=='string'||parsed.raw.includes(v));
  const inputLimits=object(q4?.input_limits);
  const inputLimitNotes=Object.entries(inputLimits).filter(([key])=>!vectorInputs.includes(key)).map(([key])=>limitNotice(result,key));
  return {
    known: !!q6?.conditions,
    filters: conditionList(conditions.filters,reviewedColors), ranking: conditionList(conditions.ranking,reviewedColors),
    ignored: conditionList(conditions.ignored), relaxed: conditionWords(q6?.relaxed),
    unsupported, scopeNotes, inputLimitNotes,
    preferred: conditionWords(parsed.preferred_terms), avoid: conditionWords(parsed.avoid_terms),
    coverageKnown, semantic, unconfirmed,
    residual: coverageKnown ? unconfirmed.join(' / ') : safeLegacy.join(' / '),
    interpretedFilters, interpretedRanking,
    interpretationApplied: [...interpretedFilters.map(x=>`${x} (필수 조건)`), ...interpretedRanking.map(x=>`${x} (순위 반영)`)].join(' · '),
    textVectorUsed: vectorInputs.includes('text'),
    photoOmitted: Array.isArray(q4?.input_types) && q4.input_types.includes('image')
      ? !vectorInputs.includes('image') : result.search_mode === 'keyword' && q4?.in === 2 && q4.status === 'fallback',
    partialInput: vectorInputs.includes('image') && Array.isArray(q4?.input_types) && q4.input_types.includes('text') && !vectorInputs.includes('text')
      ? '사진과 확인된 문장 조건으로 찾았어요. 문장 전체의 의미 비교는 적용하지 못했어요.' : '',
    fallback: coverageKnown ? '' : fallback ? timeout ? '검색어 해석이 늦어, 확인된 조건으로 결과를 찾았어요.' : '검색어의 추가 해석 없이 확인된 조건으로 결과를 찾았어요.' : '',
  };
}
