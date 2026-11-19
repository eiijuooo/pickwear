"""Apply only the M4 policy clarifications authorized in this task, with before/after audit."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
path=ROOT/'SPEC.md'
text=path.read_text(encoding='utf-8')
changes=[]


def replace(chapter,before,after,reason):
    global text
    if text.count(before)!=1:raise ValueError('Expected one unchanged clause: '+chapter)
    text=text.replace(before,after)
    changes.append({'chapter':chapter,'before':before,'after':after,'reason':reason})


replace('2', '- 호출할 때마다 Redis `metrics:ai_calls:{A3|A4|A5}`를 1 올리고, 성공·실패·캐시 적중을 `metrics:ai_result:{지점}:{ok|fail|cache}`에 센다.',
'''- 실제 공급자 시도마다(실패·재시도 포함) Redis `metrics:ai_calls:{A3|A4|A5}`를 1 올리고, 성공·실패·캐시 적중을 `metrics:ai_result:{지점}:{ok|fail|cache}`에 센다. 캐시 적중과 `AI_DISABLED=1`은 공급자 호출 0회다.
- 검색 요청의 실제 공급자 호출 상한은 내부 재시도를 합해 2회다. A3를 우선 실행하며 텍스트·이미지 두 임베딩에 예산을 쓰면 Q3/A4는 생략한다. SDK 자체 재시도는 끈다. 요청별 허용 지점·상한·마감 시각을 분리하며 코디에는 허용 지점 없음/상한 0을 지정할 수 있다.
- 요청별 상한과 `AI_DAILY_LIMIT`을 Redis에서 원자적으로 확인한다. Redis 장애로 공통 한도를 확인하지 못하면 실제 AI 호출을 생략한다. 캐시 키에는 모델·차원·입력 규약·입력 해시·출력 스키마를 포함한다.
- A5는 `/api/explain-results`에서만 호출하고 추천 API에서는 호출하지 않는다. 원천의 `model_and_version_verified=false`는 보존하며, 현재 질의 API 연동 검증과 과거 생성 모델 버전 검증을 구분한다.''',
'사용자가 승인한 공급자 호출 예산·캐시 계측·fail-closed 정책을 명시한다.')
replace('5.1','| Q9 | 응답 조립 | 결과, `parsed_query`, `trace`, `request_id`, `catalog_version` | — | gateway |',
'| Q9 | 응답 조립 | 결과, `parsed_query`, `trace`, `request_id`, `catalog_version` | — | gateway |\n\n내부 실행 순서는 Q1 → Q2 → Q4 → Q3 → Q5 → Q6 → Q7이다. Q3는 규칙의 빈 필드만 채우며 A3 이후 남은 호출·시간 예산에서만 실행한다. 단계 번호는 기존 계약을 유지한다.',
'A3 우선 정책에 따라 실제 trace 순서를 명시한다.')
replace('9.1','| search-engine | 8002 | 검색어 해석(규칙), 벡터·키워드 검색, 교차 유사도 | A3 (ai\\_gateway 경유) |',
'| search-engine | 8002 | 검색어 해석(규칙), 벡터·키워드 검색, 교차 유사도 | A3, A4(Q3) (ai\\_gateway 경유) |',
'기존 Q3 호출 경계를 컨테이너 표에 반영한다.')
replace('9.4','- 내부 호출 제한 시간: 검색 3초, 추천 2초, AI 호출은 2장의 값(벡터 변환 3초, 해석 5초). 재시도는 1회.',
'''- 내부 호출 제한 시간: 검색 3초, 추천 2초는 각각 재시도 1회를 포함하는 공유 시간 예산이다. 검색의 개별 AI 상한(벡터 변환 3초, 해석 5초)보다 남은 요청 시간이 짧으면 남은 시간만 기다린다. 검색은 대체 검색·응답 반환을 위해 0.6초를 예약한다. 게이트웨이의 검색 재시도는 같은 요청 ID·마감 시각을 전달하고 추가 AI 호출을 허용하지 않는다.''',
'개별 타임아웃과 전체 요청 예산의 충돌을 해소한다.')
replace('10.3','클릭 수가 캐시 키에 들어가므로 클릭 직후 추천을 다시 부르면 바뀐 결과가 나온다. 시연에서 "행동이 추천을 바꾼다"를 보여 주는 지점이다.',
'''click·cart·purchase·outfit_pick·취향 확정 시 `user:{id}:feature_version`을 증가시킨다. 추천 캐시 키는 catalog_version·feature_version·가중치·대상·핏·top_n 및 실제 추천 입력을 포함한다. 이전 버전의 캐시는 즉시 사용 대상에서 제외하고 TTL로 만료한다. 기본 취향을 사용하는 것만으로 취향을 확정 저장하지 않는다.
누적 보상은 view 0.05, click 1.0, cart 2.0, purchase 4.0, outfit_pick 2.0이며 노출·클릭 수와 별도 reward 필드에 누적한다. 이벤트의 request_id는 참조한 결과 요청이며 현재 HTTP request_id와 구분한다. 선택적 event_id는 사용자별 24시간 중복 처리를 막는다.
외부 추천·개인화 검색의 노출 기록 주체는 게이트웨이다. 내부 추천 요청은 record_impressions=false로 보내며, 최종 응답의 고유 ID를 현재 HTTP 요청 ID 기준으로 한 번 기록한다. 캐시 미스·히트 모두 기록하되 내부 재시도는 기록하지 않는다. 캐시 응답에는 새 request_id와 실제 캐시 trace를 만들고 과거 R1~R5 실행 trace를 재사용하지 않는다.''',
'클릭 외 피처 변경에서도 캐시를 갱신하고 노출·보상·이벤트 참조를 분리한다.')
replace('10.4','| `cache:recommend:{id}:{top_n}:{click_count}:{params}` | string | 5분 | 추천 응답 |',
'''| `cache:recommend:{id}:{hash}` | string | 5분 | 버전·피처 버전·정규화된 입력·속성 모드의 해시. 요청 메타데이터 제외 |
| `user:{id}:feature_version` | string | 없음 | 피처 변경마다 증가하는 캐시 세대 |
| `user:{id}:preferences` | string | 30일 | 확정한 대상·선호 핏 |
| `event:dedup:{user}:{event_id}` | string | 24시간 | 이벤트 중복 처리 방지 |
| `impression:request:{request_id}` | string | 24시간 | 응답 노출 중복 처리 방지 |
| `ai:request:{request_id}:calls` | string | 2일 | 내부 재시도를 포함한 공급자 시도 수 |
| `ai:daily:{UTC_YYYYMMDD}` | string | 2일 | 공통 일일 공급자 시도 수 |''',
'새 캐시 식별 및 원자적 요청·일일 한도 계약을 명시한다.')
replace('3.2','- 프론트는 무신사 이미지 주소를 직접 부르지 않는다. 게이트웨이 `GET /api/images/{item_id}?size=thumb`(또는 `original`)이 객체 저장소에서 읽어 전달하고 `Cache-Control: max-age=86400`을 붙인다.',
'''- 프론트는 무신사 이미지 주소를 직접 부르지 않는다. 게이트웨이 `GET /api/images/{item_id}?size=thumb`(또는 `original`)이 객체 저장소에서 읽어 전달하고 `Cache-Control: max-age=86400`을 붙인다. 바이너리 응답의 메타데이터는 X-Request-ID, X-Catalog-Version, X-Trace 헤더로 전달한다. X-Trace는 UTF-8 JSON 배열의 URL-safe Base64이며 오류는 JSON 계약을 유지한다. uploads/의 7일 삭제 수명 규칙은 상품 이미지와 runs/에 적용하지 않는다.''',
'바이너리 메타데이터 인코딩과 업로드 수명 범위를 명시한다.')
replace('9.2','LLM_PROVIDER=gemini',
'GENERATION_MODEL=gemini-3.1-flash-lite  # A4/A5: 공식 지원 구조화 출력 모델. 기존 설정은 임의 교체하지 않는다.\nLLM_PROVIDER=gemini',
'공식 문서로 확인한 생성 모델을 명시한다. 실제 연결 검증은 키가 있어야 수행한다.')
path.write_text(text,encoding='utf-8')
(ROOT/'evaluation/reports/m4_spec_changes.json').write_text(json.dumps(changes,ensure_ascii=False,indent=2),encoding='utf-8')
print('Updated',len(changes),'authorized clauses')
