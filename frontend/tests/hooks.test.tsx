import {
  act,
  renderHook,
  waitFor,
  render,
  fireEvent,
  cleanup,
} from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useApp } from "../src/useApp";
import { Card } from "../src/Card";
import { api } from "../src/api";
vi.mock("../src/api", () => ({
  ApiError: class extends Error {},
  imageUrl: (id: string) => "/api/images/" + id,
  api: {
    personas: vi.fn(),
    features: vi.fn(),
    recommend: vi.fn(),
    search: vi.fn(),
    outfit: vi.fn(),
    select: vi.fn(),
    event: vi.fn(),
    onboarding: vi.fn(),
    explain: vi.fn(),
    swap: vi.fn(),
  },
}));
const meta = { request_id: "r1", catalog_version: "v", trace: [] };
beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  vi.mocked(api.personas).mockResolvedValue({
    ...meta,
    personas: [],
    default_scores: { a: 100 },
  });
  vi.mocked(api.features).mockResolvedValue({
    ...meta,
    features: {},
    persona_source: "default",
  });
  vi.mocked(api.recommend).mockResolvedValue({ ...meta, recommendations: [] });
  vi.mocked(api.select).mockResolvedValue({
    ...meta,
    stored: true,
    persona_scores: { a: 100 },
  });
  vi.mocked(api.event).mockResolvedValue({ ...meta, stored: true });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});
describe("interaction boundaries", () => {
  it('uses the server result ratios after another tab saves', async () => {
    vi.mocked(api.features).mockResolvedValueOnce({...meta,persona_source:'stored',features:{persona_scores:{a:100}}});
    vi.mocked(api.recommend).mockResolvedValueOnce({...meta,persona_source:'stored',applied_persona_scores:{b:100},recommendations:[]});
    const {result}=renderHook(()=>useApp());
    await waitFor(()=>expect(result.current.s.results).toBeTruthy());
    expect(result.current.s.resultRatios).toEqual({b:100});
    expect(result.current.s.confirmedRatios).toEqual({b:100});
    expect(result.current.s.ratios).toEqual({b:100});
  });
  it("retains late restored server ratios without replacing a pending failed edit", async () => {
    let restore!: (value: Awaited<ReturnType<typeof api.features>>) => void;
    vi.mocked(api.features).mockImplementationOnce(()=>new Promise(resolve=>{restore=resolve;}));
    vi.mocked(api.select).mockRejectedValueOnce(new Error('storage unavailable'));
    const {result}=renderHook(()=>useApp());
    await waitFor(()=>expect(result.current.s.ratios).toEqual({a:100}));
    act(()=>result.current.ratios({c:100}));
    await waitFor(()=>expect(result.current.s.saveStatus).toContain('실패'));
    await act(async()=>restore({...meta,persona_source:'stored',features:{persona_scores:{b:100}}}));
    await waitFor(()=>expect(result.current.s.results).toBeTruthy());
    expect(result.current.s.ratios).toEqual({c:100});
    expect(result.current.s.resultRatios).toEqual({b:100});
    expect(result.current.s.saveStatus).toContain('실패');
  });
  it("uses response-declared defaults when stored preferences could not be read", async () => {
    vi.mocked(api.features).mockResolvedValueOnce({...meta,persona_source:'stored',features:{persona_scores:{b:100}}});
    vi.mocked(api.recommend).mockResolvedValueOnce({...meta,persona_source:'default',degraded:['redis'],recommendations:[]});
    const {result}=renderHook(()=>useApp());
    await waitFor(()=>expect(result.current.s.results).toBeTruthy());
    expect(result.current.s.ratios).toEqual({b:100});
    expect(result.current.s.resultRatios).toEqual({a:100});
    expect(result.current.s.resultSaved).toBe(false);
  });
  it("displays server-confirmed rounded ratios after save instead of unsaved fractions", async () => {
    vi.mocked(api.select).mockResolvedValueOnce({...meta,stored:true,persona_scores:{a:100,b:0}});
    const {result}=renderHook(()=>useApp());
    await waitFor(()=>expect(api.recommend).toHaveBeenCalledTimes(1));
    act(()=>result.current.ratios({a:99.6,b:.4}));
    await waitFor(()=>expect(result.current.s.saveStatus).toBe('저장 완료'));
    expect(result.current.s.ratios).toEqual({a:100,b:0});
    expect(result.current.s.confirmedRatios).toEqual({a:100,b:0});
  });
  it("waits for restored preferences before taking the first result snapshot", async () => {
    let restore!: (value: Awaited<ReturnType<typeof api.features>>) => void;
    vi.mocked(api.features).mockImplementationOnce(() => new Promise(resolve => { restore = resolve; }));
    const {result}=renderHook(()=>useApp());
    await new Promise(r=>setTimeout(r,550));
    expect(api.recommend).not.toHaveBeenCalled();
    await act(async()=>restore({...meta,persona_source:'stored',features:{persona_scores:{b:100},preferences:{}}}));
    await waitFor(()=>expect(api.recommend).toHaveBeenCalledTimes(1));
    expect(result.current.s.resultRatios).toEqual({b:100});
  });
  it("keeps confirmed ratios on results requested after a failed save", async () => {
    vi.mocked(api.select).mockRejectedValueOnce(new Error('isolated storage failure'));
    vi.mocked(api.search).mockResolvedValue({...meta,similarity_results:[],personalized_results:[]});
    const {result}=renderHook(()=>useApp());
    await waitFor(()=>expect(api.recommend).toHaveBeenCalledTimes(1));
    act(()=>result.current.ratios({b:100}));
    await waitFor(()=>expect(result.current.s.saveStatus).toContain('실패'));
    act(()=>result.current.dispatch({type:'controls',value:{query:'바지'}}));
    await waitFor(()=>expect(api.search).toHaveBeenCalledTimes(1));
    expect(result.current.s.resultRatios).toEqual({a:100});
    expect(result.current.s.saveStatus).toContain('실패');
  });
  it("uses the restored board after same-user budget shortfall, never the old slot pool", async () => {
    const row=(id:string,slot:"top"|"bottom")=>({item_id:id,name:id,brand:"b",price:100,slot});
    vi.mocked(api.outfit)
      .mockResolvedValueOnce({...meta,sets:[[row("anchor","top"),row("old","bottom")]],set_count:1,budget:200000})
      .mockResolvedValueOnce({...meta,sets:[],set_count:0,budget:1})
      .mockResolvedValueOnce({...meta,sets:[[row("anchor","top"),row("restored","bottom")]],set_count:1,budget:200000});
    vi.mocked(api.swap).mockResolvedValue({...meta,alternatives:[],swap_slot:"bottom",empty_reason:"no_candidates"});
    const {result}=renderHook(()=>useApp());
    act(()=>result.current.patch({screen:"board",anchor:"anchor"}));
    await waitFor(()=>expect(result.current.s.board?.sets[0]?.[1].item_id).toBe("old"));
    act(()=>result.current.dispatch({type:"controls",value:{budget:1}}));
    await waitFor(()=>expect(result.current.s.board?.sets).toEqual([]));
    act(()=>result.current.dispatch({type:"controls",value:{budget:200000}}));
    await waitFor(()=>expect(result.current.s.board?.sets[0]?.[1].item_id).toBe("restored"));
    await act(async()=>result.current.swap("bottom"));
    expect(vi.mocked(api.swap).mock.calls[0][0]).toMatchObject({item_ids:["anchor","restored"],budget:200000});
  });
  it("continues fixed outfits after recording failure and reuses the retry event id", async () => {
    vi.mocked(api.event).mockRejectedValueOnce(new Error("record unavailable"));
    vi.mocked(api.outfit).mockResolvedValue({...meta, sets: [], set_count: 0, budget: 200000});
    const {result}=renderHook(()=>useApp());
    const item={item_id:"0007",name:"anchor",brand:"b",price:100};
    await act(async()=>result.current.pick(item,"result-reference"));
    expect(result.current.s.anchor).toBe("0007");
    expect(result.current.s.notice).toContain("저장하지 못");
    await waitFor(()=>expect(api.outfit).toHaveBeenCalledTimes(1));
    expect(result.current.s.notice).toContain("저장하지 못");
    await act(async()=>result.current.pick(item,"result-reference"));
    const calls=vi.mocked(api.event).mock.calls.map(([body])=>body as {event_id:string});
    expect(calls[1].event_id).toBe(calls[0].event_id);
  });
  it("waits for onboarding and select before fetching changed-fit results", async () => {
    vi.mocked(api.onboarding).mockResolvedValue({...meta,persona_scores:{a:100},source:"rule",stored:true});
    const {result}=renderHook(()=>useApp());
    await waitFor(()=>expect(api.recommend).toHaveBeenCalledTimes(1));
    act(()=>result.current.preferences({fit_pref:"over"}));
    await waitFor(()=>expect(api.onboarding).toHaveBeenCalledTimes(1));
    expect(api.recommend).toHaveBeenCalledTimes(1);
    await waitFor(()=>expect(api.recommend).toHaveBeenCalledTimes(2),{timeout:2000});
    expect(api.select).toHaveBeenCalledTimes(1);
  });
  it("does not let late onboarding overwrite a newer manual ratio", async () => {
    let finish: (value: unknown) => void = () => {};
    vi.mocked(api.onboarding).mockImplementationOnce(() => new Promise(resolve => { finish = resolve as typeof finish; }));
    const { result } = renderHook(() => useApp());
    act(() => result.current.preferences({fit_pref: "over"}));
    await waitFor(() => expect(api.onboarding).toHaveBeenCalledTimes(1));
    act(() => result.current.ratios({a: 20, b: 80}));
    await act(async () => finish({...meta, persona_scores: {a: 100}, source: "rule", stored: true}));
    expect(result.current.s.ratios).toEqual({a: 20, b: 80});
  });
  it("restores confirmed target and fit without saving defaults", async () => {
    vi.mocked(api.features).mockResolvedValue({
      ...meta,
      persona_source: "confirmed",
      features: {
        persona_scores: { a: 100 },
        preferences: { target_audience: "women", preferred_fit: "over" },
      },
    });
    const { result } = renderHook(() => useApp());
    await waitFor(() =>
      expect(result.current.s.controls.target_audience).toBe("women"),
    );
    expect(result.current.s.controls.fit_pref).toBe("over");
    expect(api.select).not.toHaveBeenCalled();
  });
  it("does not refetch recommendations for a budget-only change", async () => {
    const { result } = renderHook(() => useApp());
    await waitFor(() => expect(api.recommend).toHaveBeenCalledTimes(1));
    act(() =>
      result.current.dispatch({ type: "controls", value: { budget: 300000 } }),
    );
    await new Promise((r) => setTimeout(r, 450));
    expect(api.recommend).toHaveBeenCalledTimes(1);
  });
  it("coalesces ratio saves and refreshes only after storage succeeds", async () => {
    const { result } = renderHook(() => useApp());
    await waitFor(() => expect(result.current.s.ratios).toEqual({ a: 100 }));
    act(() => {
      result.current.ratios({ a: 80, b: 20 });
      result.current.ratios({ a: 70, b: 30 });
    });
    await waitFor(() => expect(api.select).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.select).mock.calls[0][0]).toMatchObject({
      persona_scores: { a: 70, b: 30 },
    });
    expect(result.current.s.saved).toBe(true);
  });
  it("refreshes a board with the same string anchor after saving", async () => {
    vi.mocked(api.outfit).mockResolvedValue({
      ...meta,
      sets: [],
      set_count: 0,
      budget: 200000,
    });
    const { result } = renderHook(() => useApp());
    act(() => result.current.patch({ screen: "board", anchor: "0007" }));
    await waitFor(() => expect(api.outfit).toHaveBeenCalledTimes(1));
    await act(async () => result.current.save());
    await waitFor(() => expect(api.outfit).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.outfit).mock.calls[1][0]).toMatchObject({
      anchor_item_id: "0007",
    });
  });
  it("clears old results when a new search fails", async () => {
    vi.mocked(api.recommend).mockResolvedValue({
      ...meta,
      recommendations: [{ item_id: "old", name: "old", brand: "b", price: 1 }],
    });
    vi.mocked(api.search).mockRejectedValue(new Error("image unavailable"));
    const { result } = renderHook(() => useApp());
    await waitFor(() =>
      expect(result.current.s.results?.recommendations).toHaveLength(1),
    );
    act(() =>
      result.current.dispatch({ type: "controls", value: { image: "image" } }),
    );
    await waitFor(() =>
      expect(result.current.s.error).toBe("image unavailable"),
    );
    expect(result.current.s.results).toBeUndefined();
  });
  it("does not submit concurrent duplicate outfit pick events", async () => {
    let finish: () => void = () => {};
    vi.mocked(api.event).mockImplementation(
      () =>
        new Promise((r) => {
          finish = () => r({ ...meta, stored: true });
        }),
    );
    const { result } = renderHook(() => useApp());
    const item = { item_id: "x", name: "x", brand: "b", price: 1 };
    let first: Promise<void>;
    act(() => {
      first = result.current.pick(item, "r");
      void result.current.pick(item, "r");
    });
    expect(api.event).toHaveBeenCalledTimes(1);
    await act(async () => {
      finish();
      await first;
    });
  });
  it("starts with recommendation and persists generated user id", async () => {
    const { result } = renderHook(() => useApp());
    await waitFor(() => expect(api.recommend).toHaveBeenCalledTimes(1));
    expect(localStorage.getItem("customer_user_id")).toBe(
      result.current.s.user,
    );
    expect(api.select).not.toHaveBeenCalled();
  });
  it("coalesces rapid changes and ignores old responses", async () => {
    let finish: (v: unknown) => void = () => {};
    vi.mocked(api.search)
      .mockImplementationOnce(
        () =>
          new Promise((r) => {
            finish = r as typeof finish;
          }),
      )
      .mockResolvedValue({
        ...meta,
        request_id: "new",
        personalized_results: [],
      });
    const { result } = renderHook(() => useApp());
    act(() =>
      result.current.dispatch({ type: "controls", value: { query: "old" } }),
    );
    await waitFor(() => expect(api.search).toHaveBeenCalledTimes(1));
    act(() => {
      result.current.dispatch({ type: "controls", value: { query: "n" } });
      result.current.dispatch({ type: "controls", value: { query: "new" } });
    });
    await waitFor(() => expect(api.search).toHaveBeenCalledTimes(2));
    await act(async () =>
      finish({ ...meta, request_id: "old", personalized_results: [] }),
    );
    expect(result.current.s.results?.request_id).toBe("new");
  });
  it("deduplicates image events and retains referenced request id", async () => {
    const { result } = renderHook(() => useApp());
    const i = { item_id: "001", name: "one", brand: "b", price: 5 };
    await act(async () => {
      await result.current.event("image_error", i, "result-id");
      await result.current.event("image_error", i, "result-id");
    });
    expect(api.event).toHaveBeenCalledTimes(1);
    expect(vi.mocked(api.event).mock.calls[0][0]).toMatchObject({
      request_id: "result-id",
      item_id: "001",
    });
  });
  it("never labels failed preference storage as saved", async () => {
    vi.mocked(api.select).mockRejectedValue(new Error("offline"));
    const { result } = renderHook(() => useApp());
    await waitFor(() => expect(result.current.s.ratios).toEqual({ a: 100 }));
    await act(async () => result.current.save());
    expect(result.current.s.saved).toBe(false);
    expect(result.current.s.saveStatus).toContain("실패");
  });
  it("only explains on explicit button and image failure emits once per rendered image", async () => {
    const event = vi.fn().mockResolvedValue(undefined);
    vi.mocked(api.explain).mockResolvedValue({
      ...meta,
      reasons: ["상품 정보"],
      reason_source: "template",
    });
    const ui = render(
      <Card
        item={{ item_id: "x", name: "옷", brand: "b", price: 1 }}
        user="u"
        reference="r"
        event={event}
        onError={() => {}}
      />,
    );
    expect(api.explain).not.toHaveBeenCalled();
    fireEvent.error(ui.getByRole("img"));
    expect(event).toHaveBeenCalledTimes(1);
    fireEvent.click(ui.getByText("이유 문장 보기"));
    await waitFor(() =>
      expect(ui.getByText(/규칙 문장 · 상품 요약/)).toBeTruthy(),
    );
    expect(api.explain).toHaveBeenCalledTimes(1);
  });
});
