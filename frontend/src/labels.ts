// Presentation only. Raw codes remain in the detailed response view.
const LABELS:Record<string,string>={
 fallback_persona:'취향 기반 대체 추천',persona_fit:'취향 적합도',
 executed:'실행 완료',skipped:'건너뜀',failed:'실패',fallback:'대체 처리',
 hit:'캐시 적중',miss:'캐시 없음',recorded:'기록 완료',deduplicated:'중복 기록 제외',
 candidate_norm:'후보 점수 정규화',persona_norm:'취향 점수 정규화',
 interest_norm:'관심사 점수 정규화',vector_norm:'벡터 점수 정규화',
 popularity_norm:'인기도 정규화',freshness_norm:'신상품 점수 정규화',
 weighted_base:'가중 기본 점수',preferred_bonus:'선호 조건 가산',avoid_penalty:'회피 조건 감점',
 ai_interpretation_timeout:'보조 해석 시간 초과',
 rec:'추천 서비스',search:'검색 서비스',redis:'사용자 상태 저장소',minio:'이미지 저장소',
};
export function displayLabel(code:string){return LABELS[code]||code;}
