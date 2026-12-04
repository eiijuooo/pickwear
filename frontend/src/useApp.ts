import { useEffect, useReducer, useRef } from "react";
import { api, ApiError } from "./api";
import { DEBOUNCE_MS } from "./config";
import {rememberChoices, restoredChoices} from './preferenceChoices';
import {
  initialState,
  Latest,
  outfitPayload,
  outfitContext,
  queryPayload,
  recommendPayload,
  reducer,
  requestIdentity,
} from "./state";
import type { Controls, Item, Slot } from "./types";
function userId() {
  let id = localStorage.getItem("customer_user_id");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("customer_user_id", id);
  }
  return id;
}
export function useApp(options: {enabled?: boolean; initial?: {controls: Controls; order: 'personal' | 'similarity'}} = {}) {
  const [s, dispatch] = useReducer(reducer, undefined, () =>
    ({...initialState(userId()), ...options.initial}),
  );
  const current = useRef(s);
  current.current = s;
  const latest = useRef(new Latest());
  const analyzing = useRef(new Latest());
  const events = useRef(new Set<string>());
  const eventIds = useRef(new Map<string, string>());
  const saving = useRef(false);
  const inFlightRevision = useRef(-1);
  const pending = useRef(false);
  const saveRevision = useRef(0);
  const preferenceEdited = useRef(false);
  const preferencePending = useRef(false);
  const patch = (value: Partial<typeof s>) =>
    dispatch({ type: "patch", value });
  const fail = (error: unknown) => {
    if (error instanceof DOMException && error.name === "AbortError") return;
    patch({
      busy: false,
      error: error instanceof Error ? error.message : "처리 실패",
      errorCode: error instanceof ApiError ? String(error.body?.error || '') : undefined,
      ...(error instanceof ApiError
        ? { trace: error.body as typeof s.trace }
        : {}),
    });
  };
  const requestKey = requestIdentity(s);
  useEffect(() => {
    let live = true;
    api
      .personas()
      .then(async (r) => {
        if (!live) return;
        patch({ personas: r.personas, confirmedRatios: r.default_scores, defaultRatios: r.default_scores,
          ...(!preferenceEdited.current ? {ratios: r.default_scores} : {}) });
        try {
          const f = await api.features(s.user);
          // Restoration may finish while an edit is pending/failed. Keep the
          // confirmed server baseline without overwriting that newer edit.
          if (live && current.current.confirmedRevision === 0) {
            patch({confirmedRatios: (f.features.persona_scores as Record<string, number>) || r.default_scores,
              saved: f.persona_source !== 'default'});
          }
          if (
            live &&
            !preferenceEdited.current &&
            f.persona_source !== "default"
          ) {
            const prefs = f.features.preferences as
              | Record<string, string>
              | undefined;
            if (prefs)
              dispatch({
                type: "controls",
                value: {
                  target_audience: (prefs.target_audience ||
                    "all") as typeof s.controls.target_audience,
                  fit_pref: prefs.preferred_fit || "any",
                  ...restoredChoices(s.user, (f.features.persona_scores as Record<string, number>) || r.default_scores,
                    prefs.target_audience || 'all', prefs.preferred_fit || 'any'),
                },
              });
            patch({
              ratios:
                (f.features.persona_scores as Record<string, number>) ||
                r.default_scores,
              saved: true,
              confirmedRatios: (f.features.persona_scores as Record<string, number>) || r.default_scores,
              personaSource: f.persona_source,
              saveStatus: "저장된 취향",
            });
          }
        } catch {
          if (live) patch({saveStatus: "취향 복원 확인 실패", confirmedRatios: {}});
        } finally {
          if (live) patch({preferencesReady: true});
        }
      })
      .catch(fail);
    return () => {
      live = false;
    };
  }, []);
  useEffect(() => {
    if (!s.preferencesReady || options.enabled === false) return;
    const job = latest.current.start();
    const timer = setTimeout(async () => {
      if (preferencePending.current) return;
      patch({ busy: true, ...(current.current.errorCode !== 'preference_not_saved' ? {error: "", errorCode: undefined} : {}) });
      try {
        const state = current.current;
        const response =
          state.screen === "board"
            ? await api.outfit(outfitPayload(state), job.signal)
            : state.controls.query || state.controls.image
              ? await api.search(queryPayload(state), job.signal)
              : await api.recommend(recommendPayload(state), job.signal);
        if (job.current()) {
          const applied = 'applied_persona_scores' in response ? response.applied_persona_scores : undefined;
          // A different tab may have saved while this tab was open. Use the
          // response's actual input, but never replace a newer local draft.
          if (applied && response.persona_source === 'stored' &&
              state.preferenceRevision === state.confirmedRevision &&
              current.current.preferenceRevision === state.preferenceRevision && !preferencePending.current) {
            patch({ratios: applied, confirmedRatios: applied, saved: true});
          }
          dispatch({
            type: state.screen === "board" ? "board" : "results",
            value: response,
            ratios: { ...(applied || ('persona_source' in response && response.persona_source === 'default' ? state.defaultRatios : state.confirmedRatios)) },
            saved: response.persona_source ? response.persona_source === 'stored' : state.saved,
            preferenceRevision: state.confirmedRevision,
          } as Parameters<typeof reducer>[1]);
        }
      } catch (e) {
        if (job.current()) {
          patch({ results: undefined, board: undefined });
          fail(e);
        }
      }
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      latest.current.cancel();
    };
  }, [requestKey, s.screen, s.refresh, s.preferencesReady, options.enabled]);
  const save = async () => {
    if (saving.current) {
      if (saveRevision.current !== inFlightRevision.current) pending.current = true;
      return;
    }
    saving.current = true;
    const revision = saveRevision.current;
    inFlightRevision.current = revision;
    const state = current.current;
    patch({ saveStatus: "저장 중…" });
    try {
      const r = await api.select({
        user_id: state.user,
        persona_scores: state.ratios,
      });
      if (!r.stored) throw new Error("취향을 저장하지 못했습니다.");
      if (revision === saveRevision.current) {
        preferencePending.current = false;
        rememberChoices(state.user, state.controls, r.persona_scores);
        patch({
          saved: true,
          ratios: r.persona_scores,
          confirmedRatios: r.persona_scores,
          confirmedRevision: state.preferenceRevision,
          error: "",
          errorCode: undefined,
          saveStatus: "저장 완료",
          refresh: current.current.refresh + 1,
        });
      }
    } catch (e) {
      if (revision === saveRevision.current) {
        preferencePending.current = false;
        fail(e);
        patch({ saveStatus: "저장 실패 · 다시 저장해 주세요", errorCode: 'preference_not_saved' });
      }
    } finally {
      saving.current = false;
      if (pending.current) {
        pending.current = false;
        void save();
      }
    }
  };
  const saveTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  const ratios = (value: Record<string, number>) => {
    preferencePending.current = true;
    latest.current.cancel();
    analyzing.current.cancel();
    clearTimeout(analyzeTimer.current);
    preferenceEdited.current = true;
    saveRevision.current++;
    patch({ ratios: value, saveStatus: "변경 사항 저장 대기", busy: false,
      preferenceRevision: current.current.preferenceRevision + 1 });
    clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => void save(), DEBOUNCE_MS);
  };
  const analyzeTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  const preferences = (value: Partial<typeof s.controls>) => {
    preferencePending.current = true;
    latest.current.cancel();
    patch({busy: false, saveStatus: "취향 분석 대기", preferenceRevision: current.current.preferenceRevision + 1});
    preferenceEdited.current = true;
    dispatch({ type: "controls", value });
    clearTimeout(analyzeTimer.current);
    const job = analyzing.current.start();
    clearTimeout(saveTimer.current);
    saveRevision.current++;
    analyzeTimer.current = setTimeout(async () => {
      const { controls: c, user } = current.current;
      patch({ saveStatus: "취향 분석 중…" });
      try {
        const r = await api.onboarding(
          {
            user_id: user,
            target_audience: c.target_audience,
            fit_pref: c.fit_pref,
            color_pref: c.color_pref,
            price_pref: c.price_pref,
            description: c.description,
          },
          job.signal,
        );
        if (job.current()) {
          patch({ personaSource: r.source });
          ratios(r.persona_scores);
        }
      } catch (e) {
        if (job.current()) {
          preferencePending.current = false;
          patch({ saveStatus: "분석 실패" });
          fail(e);
        }
      }
    }, DEBOUNCE_MS);
  };
  useEffect(
    () => () => {
      clearTimeout(saveTimer.current);
      clearTimeout(analyzeTimer.current);
      analyzing.current.cancel();
    },
    [],
  );
  const event = async (type: string, item: Item, reference?: string) => {
    const key = `${type}:${reference}:${item.item_id}`;
    if (events.current.has(key)) return;
    events.current.add(key);
    if (!eventIds.current.has(key)) eventIds.current.set(key, crypto.randomUUID());
    try {
      const r = await api.event({
        user_id: s.user,
        event_type: type,
        item_id: item.item_id,
        request_id: reference,
        event_id: eventIds.current.get(key),
      });
      if (!r.stored) throw new Error("이벤트 저장 실패");
    } catch (e) {
      events.current.delete(key);
      throw e;
    }
  };
  const picking = useRef(false);
  const pick = async (item: Item, reference?: string) => {
    if (picking.current) return;
    picking.current = true;
    try {
      await event("outfit_pick", item, reference);
      patch({notice: ""});
    } catch {
      patch({notice: "선택 기록을 저장하지 못했습니다. 고정 코디는 계속 만들며, 저장 성공으로 처리하지 않습니다."});
    } finally {
      patch({screen: "board", anchor: item.item_id, refresh: current.current.refresh + 1});
      picking.current = false;
    }
  };
  const swap = async (slot: Slot) => {
    const state = current.current;
    const rows = state.board?.sets[state.activeSet];
    if (!rows || rows.find((i) => i.slot === slot)?.item_id === state.anchor)
      return;
    const context = outfitContext(state);
    const key = `${state.activeSet}:${slot}`,
      job = latest.current.start();
    patch({ busy: true, error: "" });
    try {
      const r = await api.swap(
        {
          user_id: state.user,
          budget: state.controls.budget,
          item_ids: rows.map((i) => i.item_id),
          swap_slot: slot,
          exclude_item_ids: state.seen[key] || [],
          limit: 6,
          target_audience: state.controls.target_audience,
          season: state.controls.season || null,
        },
        job.signal,
      );
      if (job.current()) {
        if (context === outfitContext(current.current)) dispatch({ type: "swap", value: r, key, context });
        else patch({busy: false});
      }
    } catch (e) {
      if (job.current()) fail(e);
    }
  };
  return {
    s,
    dispatch,
    patch,
    preferences,
    ratios,
    save,
    event,
    pick,
    swap,
    fail,
  };
}
