import { describe, it, expect, vi, afterEach } from "vitest";
import {
  adjustRatios,
  initialState,
  reducer,
  Latest,
  queryPayload,
  recommendPayload,
  outfitPayload,
  visibleItems,
} from "../src/state";
import { request, ApiError, readImage } from "../src/api";
import type { Item, OutfitResponse, SwapResponse } from "../src/types";
const meta = { request_id: "request-1", catalog_version: "v-test", trace: [] };
const item = (id: string, slot: "top" | "bottom" = "top"): Item => ({
  item_id: id,
  name: id,
  brand: "test",
  price: 10,
  slot,
});
afterEach(() => vi.unstubAllGlobals());
describe("state and exact API contracts", () => {
  it("normalizes ratios independently without fixed persona names", () => {
    expect(adjustRatios({ a: 50, b: 30, c: 20 }, "a", 60)).toEqual({
      a: 60,
      b: 24,
      c: 16,
    });
  });
  it("handles one persona and zero other ratios", () => {
    expect(adjustRatios({ a: 100 }, "a", 10)).toEqual({ a: 100 });
    expect(adjustRatios({ a: 100, b: 0, c: 0 }, "a", 50)).toEqual({
      a: 50,
      b: 25,
      c: 25,
    });
  });
  it("keeps top_k / top_n and zero weight meanings distinct", () => {
    const s = initialState("u");
    s.controls.top = 17;
    s.controls.personalization = 0;
    s.controls.weights = { price: 0, personalization: 5 };
    expect(queryPayload(s)).toMatchObject({
      top_k: 17,
      personalization_weight: 0,
    });
    expect(recommendPayload(s)).toMatchObject({
      top_n: 17,
      price_weight: 0,
      personalization_weight: 5,
    });
    expect(recommendPayload(s)).not.toHaveProperty("top_k");
  });
  it("omits any fit and sends null whole season with string anchor", () => {
    const s = initialState("u");
    s.anchor = "000123";
    expect(recommendPayload(s)).not.toHaveProperty("preferred_fit");
    expect(outfitPayload(s)).toMatchObject({
      season: null,
      anchor_item_id: "000123",
    });
  });
  it("switches lists without changing their records", () => {
    let s = initialState("u");
    s.results = {
      ...meta,
      similarity_results: [item("a")],
      personalized_results: [item("b")],
    };
    expect(visibleItems(s)[0].item_id).toBe("b");
    s = reducer(s, { type: "patch", value: { order: "similarity" } });
    expect(visibleItems(s)[0].item_id).toBe("a");
  });
  it("stale request cannot replace latest even after abort ignored", () => {
    const gate = new Latest(),
      a = gate.start(),
      b = gate.start();
    expect(a.signal.aborted).toBe(true);
    expect(a.current()).toBe(false);
    expect(b.current()).toBe(true);
    gate.cancel();
    expect(b.current()).toBe(false);
  });
  it("keeps seen alternatives per set and slot, resets on a new board", () => {
    let s = initialState("u");
    const r: SwapResponse = {
      ...meta,
      swap_slot: "bottom",
      alternatives: [item("x")],
      empty_reason: null,
    };
    s = reducer(s, { type: "swap", value: r, key: "0:bottom" });
    s = reducer(s, {
      type: "swap",
      value: { ...r, alternatives: [item("y")] },
      key: "1:bottom",
    });
    expect(s.seen).toEqual({ "0:bottom": ["x"], "1:bottom": ["y"] });
    s = reducer(s, {
      type: "board",
      value: { ...meta, sets: [], budget: 100, set_count: 0 },
    });
    expect(s.seen).toEqual({});
  });
  it("uses swap totals and components, never recalculates scores", () => {
    let s = initialState("u");
    s.board = {
      ...meta,
      sets: [[item("a"), item("b", "bottom")]],
      budget: 100,
      set_count: 1,
    };
    s = reducer(s, {
      type: "replace",
      slot: "bottom",
      item: {
        ...item("c", "bottom"),
        set_total_price: 72,
        set_score: 0.378,
        item_mean_score: 0.8,
      },
    });
    expect(s.board!.sets[0].map((i) => i.item_id)).toEqual(["a", "c"]);
    expect(s.board!.sets[0][0].set_total_price).toBe(72);
    expect(s.board!.sets[0][0].set_score).toBe(0.378);
  });
  it("refuses anchor replacement", () => {
    let s = initialState("u");
    s.anchor = "a";
    const b: OutfitResponse = {
      ...meta,
      sets: [[item("a"), item("b", "bottom")]],
      budget: 100,
      set_count: 1,
    };
    s.board = b;
    s = reducer(s, { type: "replace", slot: "top", item: item("c") });
    expect(s.board).toBe(b);
  });
  it("preserves API JSON errors instead of claiming empty successful results", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(
            JSON.stringify({ ...meta, error: "image_embedding_unavailable" }),
            { status: 503 },
          ),
        ),
    );
    await expect(request("/api/search", {})).rejects.toBeInstanceOf(ApiError);
  });
  it("distinguishes bad JSON and network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>")));
    await expect(request("/api/search")).rejects.toThrow("응답");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError()));
    await expect(request("/api/search")).rejects.toThrow("연결");
  });
  it("validates image type and size before read or HTTP", async () => {
    await expect(
      readImage(new File(["test"], "x.gif", { type: "image/gif" })),
    ).rejects.toThrow("JPG");
    await expect(
      readImage(
        new File([new Uint8Array(5 * 1024 * 1024 + 1)], "x.png", {
          type: "image/png",
        }),
      ),
    ).rejects.toThrow("5MB");
  });
});
