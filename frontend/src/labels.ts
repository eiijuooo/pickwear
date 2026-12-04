// Presentation only. Raw codes remain in the detailed response view.
const LABELS:Record<string,string>={
 base:'기본 검색 점수',category:'분류 가산',color:'색상 가산',fit:'핏 가산',season:'계절 가산',
 fallback_persona:'취향 기반 대체 추천',persona_fit:'취향 적합도',
 session_interest_match:'관심 종류와 일치',mab_exploration:'새로운 발견',
 bandit_reward_exploration:'반응 기록을 반영한 탐색',
 query_intent_match:'검색 의도와 일치',recent_click_similarity:'최근 본 옷과 비슷',
 ranking_score:'추천 점수 기준',
 executed:'실행 완료',skipped:'건너뜀',failed:'실패',fallback:'대체 처리',
 hit:'캐시 적중',miss:'캐시 없음',recorded:'기록 완료',deduplicated:'중복 기록 제외',
 candidate_norm:'후보 점수 정규화',persona_norm:'취향 점수 정규화',
 interest_norm:'관심사 점수 정규화',vector_norm:'벡터 점수 정규화',
 popularity_norm:'인기도 정규화',
 weighted_base:'가중 기본 점수',preferred_bonus:'선호 조건 가산',avoid_penalty:'회피 조건 감점',
 ai_interpretation_timeout:'보조 해석 시간 초과',
 rec:'추천 서비스',search:'검색 서비스',redis:'사용자 상태 저장소',minio:'이미지 저장소',
};
export function displayLabel(code:string){return LABELS[code]||code;}
