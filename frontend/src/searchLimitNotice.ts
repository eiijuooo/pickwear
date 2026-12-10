import type {Meta} from './types';

type Limit = {limit_scope?: string; reset_at?: string | null; limit_blockers?: {scope: string; reset_at?: string | null}[]};
const object=(v:unknown):Record<string,unknown>=>v&&typeof v==='object'?v as Record<string,unknown>:{};
export function limitNotice(meta?:Partial<Meta>, input='image') {
  const q4=meta?.trace?.find(t=>t.stage==='Q4');
  const limit=object(object(q4?.input_limits)[input]) as Limit;
  const scopes=limit.limit_blockers?.map(x=>x.scope)||[limit.limit_scope||'unknown'];
  const cumulative=scopes.some(s=>s==='run_embedding'||s==='run_generation');
  let reason=cumulative?'서비스의 누적 AI 사용 한도에 도달했어요. 운영 한도를 확인해야 다시 분석할 수 있어요.'
    :scopes.includes('configuration')?'사진 분석 한도 설정을 확인해야 해요.'
    :scopes.includes('photo_member_daily')?'오늘 계정의 신규 사진 분석 한도에 도달했어요.'
    :scopes.some(s=>s==='photo_service_daily'||s==='service_daily')?'오늘 서비스의 AI 분석 한도에 도달했어요.'
    :scopes.includes('request')?'한 번의 검색에서 허용된 분석 횟수를 모두 사용했어요.'
    :'사진 검색 이용 한도에 도달했어요. 다시 이용 가능한 시점은 아직 확인되지 않았어요.';
  if(cumulative&&scopes.some(s=>s.endsWith('_daily')))reason+=' 일일 한도도 함께 도달해 누적 한도 조정과 일일 초기화가 모두 필요해요.';
  if(!cumulative&&scopes.includes('photo_member_daily')&&scopes.some(s=>s==='photo_service_daily'||s==='service_daily'))reason+=' 서비스 전체의 일일 한도도 도달했어요.';
  if(!cumulative&&limit.reset_at&&scopes.every(s=>s.endsWith('_daily'))) {
    const date=new Date(limit.reset_at);
    if(Number.isFinite(date.getTime())) reason+=` ${new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',month:'long',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}).format(date)}(한국 시각)에 일일 한도가 바뀌어요.`;
  }
  return reason+(input==='image'?' 입력은 유지돼요. 사진을 빼고 검색어로 계속 찾을 수 있어요.':' 입력은 유지되며 확인된 문장 조건만 적용해요.');
}

export function unconfirmedMessage(expression:string) {
  const tail=expression.trim().slice(-1);
  const code=tail.charCodeAt(0);
  if(code>=0xAC00&&code<=0xD7A3) {
    const particle=(code-0xAC00)%28===0?'는':'은';
    return `‘${expression}’${particle} 별도 조건으로 확인하지 못했어요. 결과에서 직접 확인해 주세요.`;
  }
  return `별도 조건으로 확인하지 못한 표현: ‘${expression}’. 결과에서 직접 확인해 주세요.`;
}
