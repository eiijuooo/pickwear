export interface StyleContext {
  preference_mode: 'style_v2'; style_ids: string[]; target_audience: 'men'|'women'|'unisex'|null;
  feature_version: number; policy_version: string; label_version: string; catalog_version: string;
  label_source?: string; label_sha256?: string; policy_sha256?: string; publication_approved?: boolean;
  label_scope: string; labeled_items: number; catalog_items: number; bonus: number;
  style_support?:Record<string,number>;
  selection_version?:string; effective_style_ids?:string[]; inactive_style_ids?:string[];
}
export interface StyleOption {key:string; name:string; description:string;supported_items?:number;available?:boolean;selectable?:boolean}
export interface StyleCoverage {candidate_count:number;direct_match_count:number;states:Record<string,number>;selected_style_ids:string[];scope:string}
export interface StyleEvidence {support:number;status:string;matched_styles:string[];scope?:string;human_status?:string;evidence?:Record<string,unknown>}
