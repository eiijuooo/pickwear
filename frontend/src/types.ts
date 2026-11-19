export type Audience = "all" | "men" | "women";
export type Slot = "top" | "bottom" | "outer";
export interface Trace {
  stage?: string;
  step?: string;
  name?: string;
  in?: number;
  out?: number;
  ms?: number;
  source?: string;
  status?: string;
  [key: string]: unknown;
}
export interface Meta {
  request_id: string;
  catalog_version: string;
  trace: Trace[];
  degraded?: string[];
  ai?: { provider_calls?: number; [key: string]: unknown };
  parsed_query?: Record<string, unknown>;
}
export interface Item {
  item_id: string;
  name: string;
  brand: string;
  price: number;
  price_checked_at?: string;
  product_url?: string;
  image_url?: string;
  slot?: Slot;
  locked?: boolean;
  score?: number;
  item_score?: number;
  set_score?: number;
  item_mean_score?: number;
  compatibility_score?: number;
  query_match_score?: number;
  budget_fit_score?: number;
  set_total_price?: number;
  delta_price?: number;
  score_components?: Record<string, number>;
  rerank_components?: Record<string, number>;
  personal_components?: Record<string, number>;
  combined_components?: Record<string, number>;
  reason?: string;
  candidate_reason?: string;
  [key: string]: unknown;
}
export interface SearchResponse extends Meta {
  similarity_results?: Item[];
  personalized_results?: Item[];
  recommendations?: Item[];
  applied_weights?: Record<string, number>;
  search_mode?: string;
  persona_source?: string;
}
export interface OutfitResponse extends Meta {
  sets: Item[][];
  budget: number;
  set_count: number;
  budget_shortfall?: { anchor_price: number; min_required: number };
}
export interface SwapResponse extends Meta {
  swap_slot: Slot;
  alternatives: Item[];
  empty_reason: string | null;
}
export interface Persona {
  color?: string;
  key: string;
  name: string;
  description: string;
  profile: Record<string, number>;
}
export interface PersonaResponse extends Meta {
  personas: Persona[];
  default_scores: Record<string, number>;
}
export interface OnboardingRequest {
  user_id: string;
  target_audience: Audience;
  fit_pref: string;
  color_pref: string;
  price_pref: string;
  newness_pref: string;
  description: string;
}
export interface OnboardingResponse extends Meta {
  persona_scores: Record<string, number>;
  source: string;
  stored: boolean;
}
export interface SelectResponse extends Meta {
  stored: boolean;
  persona_scores: Record<string, number>;
}
export interface Controls {
  query: string;
  image?: string;
  imageName?: string;
  target_audience: Audience;
  fit_pref: string;
  color_pref: string;
  price_pref: string;
  newness_pref: string;
  description: string;
  top: number;
  personalization: number;
  weights: Record<string, number>;
  budget: number;
  set_count: number;
  season: string;
  include_outer: string;
}
