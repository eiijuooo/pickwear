import { API_BASE, MAX_UPLOAD_BYTES } from "./config";
import { photoFailureMessage } from './searchGuidance';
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
  invalid_request: "입력 내용을 확인해 주세요.",
  preference_not_saved: "취향을 저장하지 못했습니다. 다시 시도해 주세요.",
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
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_BASE + path, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? {} : { "Content-Type": "application/json",
        ...(path === '/api/outfit/swap' ? { [CATALOG_GUARD_HEADER]: CATALOG_GUARD_VERSION } : {}) },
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
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}
export const api = {
  personas: (s?: AbortSignal) =>
    request<PersonaResponse>("/api/personas", undefined, s),
  recommend: (p: Record<string, string | number>, s?: AbortSignal) =>
    request<SearchResponse>(
      "/api/recommend?" +
        new URLSearchParams(Object.entries(p).map(([k, v]) => [k, String(v)])),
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
