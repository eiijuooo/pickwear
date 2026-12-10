import type {StyleContext,StyleEvidence,StyleCoverage} from './styleTypes';
export type Audience = "all" | "men" | "women" | "unisex";
export type Slot = "top" | "bottom" | "outer";
export type TopRequirement = 'thin_long_sleeve';
export interface TopRequirementContext {
  requested:TopRequirement;policy_version:string;status:string;candidate_count:number;
  catalog_match_count:number;top_budget_limit:number;minimum_budget:number|null;conditions_relaxed:false;
}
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
  swap_policy_version?:string;
  style_coverage?: StyleCoverage;
  applied_style?: StyleContext;
  applied_persona_scores?: Record<string, number>;
  feature_version?: number;
  persona_source?: string;
  request_id: string;
  catalog_version: string;
  trace: Trace[];
  degraded?: string[];
  ai?: { provider_calls?: number; [key: string]: unknown };
  parsed_query?: Record<string, unknown>;
}
export interface Item {
  season_registration?: {requested:string;registered:string[];status:'listed'|'not_listed'|'unknown';sleeve?:string;thickness?:string;scope:string};
  outfit_visual_context?: {whole_garment_visible:boolean;reason:string;observation_version:string;image_sha256:string;outfit_excluded:boolean;next_action:string};
  outfit_eligibility?: {eligible: boolean; reason: string; scope: 'outfit_and_swap_only'};
  purchase_unit?: {kind: 'multipack'; count: number; price_scope: 'whole_purchase'; outfit_eligible: boolean};
  image_observation?: {role: string; garment_visible: boolean; same_option_alternative_verified: boolean};
  style_evidence?:StyleEvidence;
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
  season_suitability?: {season: string; priority: number; status: string; evidence: {season: string[]; sleeve?: string; thickness?: string; category_l2?: string}};
  [key: string]: unknown;
}
export interface SearchResponse extends Meta {
  photo_conditions?: {
    policy_version:string;policy_sha256:string;family_label:string|null;
    status:'estimated'|'uncertain';ranking_status:string;applied:boolean;
    category:{value:string|null;status:string};matched_candidates:number;
    category_source?:'text'|'photo'|'absent';text_categories?:string[];
    neckline?:{value:string|null;label?:string|null;status:string};
    primary_color_label?:string|null;reason?:string|null;
    color_filter_applied:false;category_filter_applied:boolean;bonus:number;
  };
  similarity_results?: Item[];
  personalized_results?: Item[];
  recommendations?: Item[];
  applied_weights?: Record<string, number>;
  search_mode?: string;
  persona_source?: string;
}
export interface OutfitResponse extends Meta {
  top_requirement_context?:TopRequirementContext;
  last_swap_request_id?:string;
  outfit_context?: {policy_version:string;status:string;anchor_name?:string|null;anchor_requires_inner:boolean;can_omit_outer:boolean;
    external_owned_clothes_assumed:boolean;wearing_suitability_verified:boolean;selection:{outer_omitted?:boolean}};
  sets: Item[][];
  budget: number;
  set_count: number;
  budget_shortfall?: { anchor_price: number; min_required: number };
  season_context?: OutfitSeasonContext;
}
export interface OutfitSeasonContext {
  policy_version: string;
  season: string;
  top_budget_limit: number;
  suitable_top_count: number;
  minimum_budget: number | null;
  anchor_conflict: boolean;
  fallback_sets: number;
  missing_top_sets: number;
}
export interface SwapResponse extends Meta {
  style_selection?:{policy:string;reason:string;direct_count:number;candidate_count:number;applied:boolean};
  top_requirement_context?:TopRequirementContext;
  top_requirement?:TopRequirement|null;
  outfit_policy_revision?:string;
  swap_slot: Slot;
  alternatives: Item[];
  empty_reason: string | null;
  season_context?: OutfitSeasonContext;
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
  top_requirement?:TopRequirement;
  query: string;
  image?: string;
  imageName?: string;
  target_audience: Audience;
  fit_pref: string;
  color_pref: string;
  price_pref: string;
  description: string;
  top: number;
  personalization: number;
  weights: Record<string, number>;
  budget: number;
  set_count: number;
  season: string;
  include_outer: string;
}
