export const MEMBER_MODE = import.meta.env.VITE_ACCOUNT_AUTH === '1';
export type Member = {id:string;username:string;csrf:string;expires_at:number};
let member:Member|undefined;
let epoch=0;
export const memberEpoch=()=>epoch;
export const currentMember=()=>member;
export function setMember(value?:Member) {
  epoch++; member=value;
  if(value)sessionStorage.setItem('member_user_id',value.id);
  else sessionStorage.removeItem('member_user_id');
}
export function announceSession() {
  localStorage.setItem('member_session_changed',crypto.randomUUID());
}
export function expireSession() {
  setMember();window.dispatchEvent(new Event('member-session-expired'));
}
export function memberHeaders():Record<string,string> {return member?{'X-CSRF-Token':member.csrf}:{};}

export const MEMBER_ERRORS:Record<string,string>={
  invalid_credentials_format:'아이디는 영문·숫자와 . _ -로 3~32자, 비밀번호는 12~128자로 입력해 주세요.',
  username_unavailable:'이미 사용 중인 아이디예요. 다른 아이디를 골라 주세요.',
  invalid_credentials:'아이디 또는 비밀번호를 확인해 주세요.',
  account_rate_limited:'시도가 많았어요. 15분 뒤 다시 시도해 주세요.',
  account_busy:'인증 요청이 많아요. 잠시 후 다시 시도해 주세요.',
  account_storage_unavailable:'계정 저장소에 연결하지 못했어요. 입력을 유지하고 다시 시도해 주세요.',
  session_expired:'로그인이 만료됐어요. 다시 로그인해 주세요.',
  account_changed:'다른 계정으로 변경됐어요. 새로 로그인해 주세요.',
  account_csrf_rejected:'인증 상태가 바뀌었어요. 새로고침 후 다시 시도해 주세요.',
  account_origin_rejected:'허용된 고객 주소에서 다시 열어 주세요.',
  account_proxy_rejected:'로그인 연결을 확인하지 못했어요. 고객 주소에서 다시 열어 주세요.',
  account_client_unavailable:'접속 정보를 확인하지 못했어요. 잠시 후 다시 시도해 주세요.',
  account_client_refresh_required:'로그인 준비 정보가 만료됐어요. 새로고침 후 다시 시도해 주세요.',
  outfit_save_context_expired:'교체 기준이 만료됐어요. 현재 구성을 저장하지 못했어요. 코디를 다시 요청해 주세요.',
  outfit_save_context_unavailable:'코디 기준을 확인하지 못했어요. 현재 선택은 유지되니 다시 저장해 주세요.',
  saved_context_changed:'설정이나 상품 기준이 바뀌었어요. 현재 코디를 다시 확인한 뒤 저장해 주세요.',
  style_profile_required:'사용자 설정에서 쇼핑 대상과 스타일을 먼저 확인해 주세요. 저장한 코디는 그대로예요.',
  saved_top_condition_mismatch:'현재 상의는 선택한 얇은 긴팔 조건과 달라요. 조건에 맞는 상의로 교체하거나 조건을 해제해 주세요.',
  saved_budget_exceeded:'현재 가격이 저장 예산을 넘어요. 저장 당시 구성은 유지했어요.',
  saved_items_ineligible:'현재 대상·상품 조건과 맞지 않아 편집할 수 없어요. 저장 당시 구성은 유지했어요.',
  saved_target_mismatch:'현재 쇼핑 대상과 맞지 않는 상품이 있어요. 사용자 설정의 대상을 확인해 주세요. 저장한 코디는 그대로예요.',
  saved_layer_required:'별도 이너가 필요한 상품이 있어 이 구성은 다시 편집할 수 없어요. 상품 찾기에서 새 코디를 만들어 주세요.',
  saved_purchase_unit_ineligible:'묶음 판매 등 현재 코디에 넣을 수 없는 상품이 있어요. 저장한 코디는 그대로 두고 새 코디를 만들어 주세요.',
  saved_items_unavailable:'현재 카탈로그에 없는 상품이 있어 편집할 수 없어요.',
  saved_items_removed_from_outfit_catalog:'코디용 상품 기준에서 제외되었거나 확인 중인 옷이 있어요. 저장본은 유지되며, 상품 찾기에서 다른 옷을 골라 주세요.',
  saved_outfit_not_found:'코디를 찾을 수 없어요. 내 코디 목록을 다시 확인해 주세요.',
  closet_full:'저장 코디가 200개예요. 사용하지 않는 코디를 지운 뒤 다시 저장해 주세요.',
  save_key_conflict:'저장 요청 내용이 바뀌었어요. 현재 코디를 다시 확인해 주세요.',
};
