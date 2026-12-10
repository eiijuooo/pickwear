import type {StyleContext,StyleOption} from './styleTypes';
import type {
  Controls,
  Item,
  Meta,
  OutfitResponse,
  Persona,
  SearchResponse,
  Slot,
  SwapResponse,
} from "./types";
import { RANK_MS } from "./config";
export const initialControls: Controls = {
  query: "",
  target_audience: "all",
  fit_pref: "any",
  color_pref: "any",
  price_pref: "any",
  description: "",
  top: 12,
  personalization: 0.7,
  weights: {},
  budget: 200000,
  set_count: 3,
  season: "",
  include_outer: "auto",
};
export interface State {
  style?: StyleContext;
  styleDraft?: string[];
  styleOptions?: StyleOption[];
  user: string;
  screen: "find" | "board";
  drawer: boolean;
  controls: Controls;
  personas: Persona[];
  ratios: Record<string, number>;
  confirmedRatios: Record<string, number>;
  defaultRatios: Record<string, number>;
  preferencesReady: boolean;
  preferenceRevision: number;
  confirmedRevision: number;
  personaSource: string;
  saved: boolean;
  saveStatus: string;
  results?: SearchResponse;
  resultRatios?: Record<string, number>;
  resultSaved?: boolean;
  resultPreferenceRevision?: number;
  previous: string[];
  rankUntil: number;
  order: "personal" | "similarity";
  board?: OutfitResponse;
  anchor?: string;
  activeSet: number;
  seen: Record<string, string[]>;
  swap?: SwapResponse;
  swapKey?: string;
  swapContext?: string;
  trace?: Meta;
  busy: boolean;
  error: string;
  errorCode?: string;
  notice: string;
  refresh: number;
}
export function initialState(user: string): State {
  return {
    user,
    screen: "find",
    drawer: false,
    controls: { ...initialControls },
    personas: [],
    ratios: {},
    confirmedRatios: {},
    defaultRatios: {},
    preferencesReady: false,
    preferenceRevision: 0,
    confirmedRevision: 0,
    personaSource: "default",
    saved: false,
    saveStatus: "취향 미설정",
    previous: [],
    rankUntil: 0,
    order: "personal",
    activeSet: 0,
    seen: {},
    busy: false,
    error: "",
    notice: "",
    refresh: 0,
  };
}
export type Action =
  | { type: "patch"; value: Partial<State> }
  | { type: "controls"; value: Partial<Controls> }
  | { type: "results"; value: SearchResponse; ratios?: Record<string, number>; saved?: boolean; preferenceRevision?: number }
  | { type: "board"; value: OutfitResponse }
  | { type: "swap"; value: SwapResponse; key: string; context?: string }
  | { type: "replace"; item: Item; slot: Slot; context?: string };
export function reducer(state: State, action: Action): State {
  if (action.type === "patch" || action.type === "controls") {
    const next = action.type === "patch"
      ? { ...state, ...action.value }
      : { ...state, controls: { ...state.controls, ...action.value } };
    // A result belongs to the input that produced it, including during debounce.
    if (requestIdentity(state) !== requestIdentity(next)) {
      return { ...next, results: undefined, board: undefined, trace: undefined,
        previous: [], rankUntil: 0, seen: {}, swap: undefined, swapKey: undefined,
        swapContext: undefined, busy: false,
        ...(!(next.errorCode === 'preference_not_saved' ||
          next.errorCode === 'image_embedding_unavailable' && next.controls.image === state.controls.image)
          ? {error: '', errorCode: undefined} : {}) };
    }
    if (outfitContext(state) !== outfitContext(next))
      return {...next, swap: undefined, swapKey: undefined, swapContext: undefined};
    return next;
  }
  if (action.type === "results")
    return {
      ...state,
      results: action.value,
      resultRatios: { ...(action.ratios || state.ratios) },
      resultSaved: action.saved ?? state.saved,
      resultPreferenceRevision: action.preferenceRevision ?? state.confirmedRevision,
      previous: visibleItems(state).map((i) => i.item_id),
      rankUntil: Date.now() + RANK_MS,
      trace: action.value,
      busy: false,
    };
  if (action.type === "board")
    return {
      ...state,
      board: action.value,
      activeSet: 0,
      seen: {},
      swap: undefined,
      swapKey: undefined,
      swapContext: undefined,
      trace: action.value,
      busy: false,
    };
  if (action.type === "swap") {
    if (action.context && action.context !== outfitContext(state)) return state;
    if (state.board?.catalog_version && action.value.catalog_version &&
        state.board.catalog_version !== action.value.catalog_version) {
      // A retained/locked item also needs its new price. Never merge a new
      // catalog's totals into the old board, even if all product IDs match.
      return { ...state, board: undefined, results: undefined, seen: {}, swap: undefined,
        swapKey: undefined, swapContext: undefined, trace: action.value, busy: false,
        refresh: state.refresh + 1, notice: "상품 정보가 갱신되어 코디를 다시 불러옵니다." };
    }
    return {
      ...state,
      swap: action.value,
      swapKey: action.key,
      swapContext: action.context,
      seen: {
        ...state.seen,
        [action.key]: [
          ...new Set([
            ...(state.seen[action.key] || []),
            ...action.value.alternatives.map((i) => i.item_id),
          ]),
        ],
      },
      trace: action.value,
      busy: false,
    };
  }
  if (!state.board) return state;
  if (action.context && (action.context !== state.swapContext || action.context !== outfitContext(state))) return state;
  const current = state.board.sets[state.activeSet];
  if (current.find((i) => i.slot === action.slot)?.item_id === state.anchor)
    return state;
  const fields = [
    "set_score",
    "item_mean_score",
    "compatibility_score",
    "query_match_score",
    "budget_fit_score",
    "set_total_price",
  ] as const;
  const parts = Object.fromEntries(fields.map((k) => [k, action.item[k]]));
  const rows = current.map((i) => ({
    ...i,
    ...parts,
    ...(i.slot === action.slot ? action.item : {}),
  }));
  return {
    ...state,
    board: {
      ...state.board,
      // Redis outfit snapshots are keyed by the original budget-set request.
      // The new swap request is trace metadata, not a replacement snapshot ID.
      last_swap_request_id: state.swap?.request_id,
      sets: state.board.sets.map((s, n) => (n === state.activeSet ? rows : s)),
    },
    swap: undefined,
    swapContext: undefined,
  };
}
export function visibleItems(s: State): Item[] {
  return (
    s.results?.recommendations ||
    (s.order === "similarity"
      ? s.results?.similarity_results
      : s.results?.personalized_results) ||
    []
  );
}
export function adjustRatios(
  values: Record<string, number>,
  key: string,
  value: number,
) {
  const keys = Object.keys(values),
    others = keys.filter((k) => k !== key),
    total = others.reduce((a, k) => a + values[k], 0);
  if (!others.length) return { [key]: 100 };
  const next: Record<string, number> = {
    [key]: Math.min(100, Math.max(0, value)),
  };
  others.forEach(
    (k) =>
      (next[k] =
        (100 - next[key]) * (total ? values[k] / total : 1 / others.length)),
  );
  return next;
}
export class Latest {
  private revision = 0;
  private controller?: AbortController;
  start() {
    this.controller?.abort();
    const revision = ++this.revision;
    this.controller = new AbortController();
    return {
      signal: this.controller.signal,
      current: () => revision === this.revision,
    };
  }
  cancel() {
    this.revision++;
    this.controller?.abort();
  }
}
export function queryPayload(s: State) {
  const c = s.controls;
  return {
    user_id: s.user,
    ...styleGuard(s),
    query: c.query,
    ...(c.image ? { image_base64: c.image } : {}),
    top_k: c.top,
    target_audience: c.target_audience,
    ...(!s.style?{personalization_weight: c.personalization}:{}),
  };
}
export function recommendPayload(s: State) {
  const c = s.controls;
  return {
    user_id: s.user,
    ...styleGuard(s),
    top_n: c.top,
    target_audience: c.target_audience,
    ...(!s.style && c.fit_pref !== "any" ? { preferred_fit: c.fit_pref } : {}),
    ...Object.fromEntries(
      Object.entries(s.style?{}:c.weights).map(([k, v]) => [k + "_weight", v]),
    ),
  };
}
export function outfitPayload(s: State) {
  const c = s.controls;
  return {
    user_id: s.user,
    ...styleGuard(s),
    budget: c.budget,
    set_count: c.set_count,
    query: c.query,
    target_audience: c.target_audience,
    season: c.season || null,
    include_outer: c.include_outer,
    ...(c.top_requirement?{top_requirement:c.top_requirement}:{}),
    ...(s.anchor ? { anchor_item_id: s.anchor } : {}),
  };
}
export function requestIdentity(s: State) {
  // Changing the next-top condition keeps the chosen board. outfitContext below
  // still includes it, so old alternatives and late responses cannot apply.
  const {top_requirement: _nextTop, ...boardRequest}=outfitPayload(s);
  return JSON.stringify([s.screen, s.screen === 'board' ? boardRequest
    : s.controls.query || s.controls.image ? queryPayload(s) : recommendPayload(s)]);
}
export function outfitContext(s: State) {
  return JSON.stringify([s.board?.request_id, s.board?.catalog_version, s.board?.swap_policy_version, s.activeSet, outfitPayload(s),
    s.preferenceRevision, s.board?.sets[s.activeSet]?.map(i => i.item_id)]);
}

export function styleGuard(s:State) {
  return s.style?{preference_mode:'style_v2',policy_version:s.style.policy_version,label_version:s.style.label_version,
    expected_feature_version:s.style.feature_version,expected_catalog_version:s.style.catalog_version}:{};
}
