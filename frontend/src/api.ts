import { API_BASE, MAX_UPLOAD_BYTES } from "./config";
import { photoFailureMessage } from './searchGuidance';
import {MEMBER_ERRORS,memberEpoch,memberHeaders,expireSession} from './memberSession';
import type {
  Meta,
  PersonaResponse,
  SearchResponse,
  OutfitResponse,
  SwapResponse,
  SelectResponse,
  OnboardingResponse,
  OnboardingRequest,
} from "./types";
const CATALOG_GUARD_HEADER = 'X-Catalog-Guard';
const CATALOG_GUARD_VERSION = '1';
const errors: Record<string, string> = {
  ...MEMBER_ERRORS,
  invalid_request: "입력 내용을 확인해 주세요.",
  style_context_changed: '설정이 다른 탭에서 바뀌었어요. 최신 설정을 확인하고 다시 시도해 주세요.',
  style_audience_conflict: '검색어의 쇼핑 대상과 저장된 대상이 달라요. 설정이나 검색어를 바꿔 주세요.',
  style_client_refresh_required: '스타일 설정을 사용하려면 새 화면으로 새로고침해 주세요.',
  style_mode_unavailable: '이 환경에서는 새 스타일 설정을 아직 사용할 수 없어요.',
  style_profile_unavailable: '저장된 설정을 확인하지 못했어요. 잠시 후 다시 불러와 주세요.',
  style_outfit_context_required: '이전 코디 상태를 확인할 수 없어요. 고른 옷으로 새 코디를 받아 주세요.',
  style_outfit_context_expired: '코디의 기준 정보가 만료되거나 바뀌었어요. 같은 고정 상품으로 새 코디를 받아 주세요.',
  anchor_swap_forbidden: '고정한 옷은 교체할 수 없어요. 다른 슬롯을 선택해 주세요.',
  invalid_anchor_item: '현재 조건에서는 이 상품을 고정할 수 없어요. 다른 상품을 골라 주세요.',
  catalog_item_ineligible: '코디용 상품 기준에서 제외되었거나 확인 중인 옷이 있어요. 상품 찾기에서 다른 옷을 선택해 주세요.',
  preference_not_saved: "취향을 저장하지 못했습니다. 다시 시도해 주세요.",
  wishlist_item_unavailable: '현재 추천 대상에서 제외됐거나 사용할 수 없는 상품이에요. 다른 상품을 골라 주세요.',
  wishlist_item_not_found: '이 계정의 찜 목록에 없는 상품이에요.',
  wishlist_limit: '찜은 최대 200개까지 보관할 수 있어요. 보지 않을 상품을 먼저 해제해 주세요.',
  event_not_confirmed_saved: "활동 기록을 저장하지 못했습니다.",
  image_unavailable: "사진 저장소에 연결할 수 없습니다.",
  search_unavailable: "검색 서비스에 연결할 수 없습니다.",
};
export class ApiError extends Error {
  constructor(
    public status: number,
    public body: Partial<Meta> & Record<string, unknown>,
  ) {
    super(
      (body.error === 'image_embedding_unavailable' ? photoFailureMessage(body) : errors[String(body.error)]) ||
        String(body.error || body.detail || `요청 실패 (${status})`),
    );
  }
}
export async function request<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
  method?: 'DELETE',
): Promise<T> {
  const epoch=memberEpoch();
  let response: Response;
  try {
    response = await fetch(API_BASE + path, {
      method: method || (body === undefined ? "GET" : "POST"),
      credentials:'same-origin',
      headers: { ...memberHeaders(), ...(body === undefined ? {} : { "Content-Type": "application/json",
        ...(path === '/api/outfit/swap' ? { [CATALOG_GUARD_HEADER]: CATALOG_GUARD_VERSION } : {}) }) },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error("서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.");
  }
  const data = await response.json().catch(() => {
    throw new Error("서버 응답을 읽을 수 없습니다.");
  });
  if(epoch!==memberEpoch())throw new DOMException('이전 계정 응답','AbortError');
  if(data.error==='session_expired'||data.error==='account_changed')expireSession();
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}
export const api = {
  personas: (s?: AbortSignal) =>
    request<PersonaResponse>("/api/personas", undefined, s),
  recommend: (p: Record<string, string | number | undefined>, s?: AbortSignal) =>
    request<SearchResponse>(
      "/api/recommend?" +
        new URLSearchParams(Object.entries(p).filter(([,v])=>v!==undefined).map(([k, v]) => [k, String(v)])),
      undefined,
      s,
    ),
  search: (p: unknown, s?: AbortSignal) =>
    request<SearchResponse>("/api/personalized-search", p, s),
  outfit: (p: unknown, s?: AbortSignal) =>
    request<OutfitResponse>("/api/budget-set", p, s),
  swap: (p: unknown, s?: AbortSignal) =>
    request<SwapResponse>("/api/outfit/swap", p, s),
  onboarding: (p: OnboardingRequest, s?: AbortSignal) =>
    request<OnboardingResponse>("/api/onboarding", p, s),
  select: (p: unknown) => request<SelectResponse>("/api/onboarding/select", p),
  event: (p: unknown) => request<Meta & { stored: boolean }>("/api/events", p),
  explain: (p: unknown) =>
    request<Meta & { reasons: string[]; reason_source: string; reason_basis?: string[] }>(
      "/api/explain-results",
      p,
    ),
  features: (id: string) =>
    request<
      Meta & { features: Record<string, unknown>; persona_source: string }
    >("/api/features/" + encodeURIComponent(id)),
};
export const imageUrl = (id: string) =>
  `${API_BASE}/api/images/${encodeURIComponent(id)}?size=thumb`;
export async function readImage(file: File): Promise<string> {
  if (file.size > MAX_UPLOAD_BYTES)
    throw new Error("사진은 5MB 이하로 올려 주세요.");
  if (!["image/jpeg", "image/png"].includes(file.type))
    throw new Error("JPG 또는 PNG 사진만 사용할 수 있습니다.");
  const result = await new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = () => reject(new Error("파일 읽기 실패"));
    r.readAsDataURL(file);
  });
  await new Promise<void>((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve();
    image.onerror = () => reject(new Error("열 수 없는 사진입니다."));
    image.src = result;
  });
  return result.split(",")[1];
}
