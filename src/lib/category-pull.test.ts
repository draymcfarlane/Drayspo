import { describe, expect, it } from "vitest";
import { FLOOD_COVER_MS, FLOOD_DRAIN_MS, FLOOD_HOLD_MS, PULL_GAIN, createPull, floodFrame, startFlood, keyDelta, neighbour, pullBand, pullFrame, pullInput, pullThreshold, syncEdges, travelDir } from "./category-pull";

const H = 900;
const both = { viewportHeight: H, hasNext: true, hasPrev: true };
const atBottom = { top: false, bottom: true };
const atTop = { top: true, bottom: false };

describe("category pull", () => {
  it("ignores input within 150ms of arriving at an edge", () => {
    const s = createPull();
    syncEdges(s, atBottom, 1000);
    expect(pullInput(s, 400, { ...both, now: 1149 })).toBe(0);
    expect(s.pull).toBe(0);
    expect(pullInput(s, 100, { ...both, now: 1150 })).toBe(0);
    expect(s.pull).toBeCloseTo(100 * PULL_GAIN);
  });

  it("ignores input when the page is not at that edge", () => {
    const s = createPull();
    syncEdges(s, atTop, 0);
    expect(pullInput(s, 5000, { ...both, now: 1000 })).toBe(0);
    expect(s.pull).toBe(0);
  });

  it("restarts the rest timer when the page leaves and returns to an edge", () => {
    const s = createPull();
    syncEdges(s, atBottom, 0);
    syncEdges(s, { top: false, bottom: false }, 500);
    syncEdges(s, atBottom, 600);
    expect(pullInput(s, 100, { ...both, now: 700 })).toBe(0);
    expect(s.pull).toBe(0);
  });

  it("triggers downwards once the pull reaches the clamped threshold", () => {
    const s = createPull();
    syncEdges(s, atBottom, 0);
    const need = pullThreshold(H) / PULL_GAIN;
    expect(pullThreshold(H)).toBeCloseTo(270);
    expect(pullInput(s, need - 10, { ...both, now: 1000 })).toBe(0);
    expect(pullInput(s, 10, { ...both, now: 1016 })).toBe(1);
  });

  it("clamps the threshold at 260 and 340 pixels", () => {
    expect(pullThreshold(768)).toBe(260);
    expect(pullThreshold(1000)).toBe(300);
    expect(pullThreshold(1300)).toBe(340);
  });

  it("switches on a finger drag of a third of the viewport", () => {
    for (const height of [844, H]) {
      const s = createPull();
      syncEdges(s, atBottom, 0);
      const ctx = { viewportHeight: height, hasNext: true, hasPrev: true, touch: true };
      expect(pullInput(s, pullThreshold(height) - 2, { ...ctx, now: 1000 })).toBe(0);
      expect(pullInput(s, 2, { ...ctx, now: 1016 })).toBe(1);
      const third = createPull();
      syncEdges(third, atBottom, 0);
      expect(pullInput(third, 0.33 * height, { ...ctx, now: 1000 })).toBe(1);
    }
  });

  it("keeps the wheel gain for the same distance of wheel input", () => {
    const s = createPull();
    syncEdges(s, atBottom, 0);
    expect(pullInput(s, 0.33 * 844, { ...both, viewportHeight: 844, now: 1000 })).toBe(0);
  });

  it("triggers upwards from the top edge", () => {
    const s = createPull();
    syncEdges(s, atTop, 0);
    expect(pullInput(s, -pullThreshold(H) / PULL_GAIN, { ...both, now: 1000 })).toBe(-1);
  });

  it("drains gently to zero after 700ms without input", () => {
    const s = createPull();
    syncEdges(s, atBottom, 0);
    pullInput(s, 300, { ...both, now: 1000 });
    const before = s.pull;
    pullFrame(s, 1700);
    expect(s.pull).toBe(before);
    pullFrame(s, 1701);
    expect(s.pull).toBe(before - 6);
    let active = true;
    for (let i = 0; i < 200 && active; i++) active = pullFrame(s, 1717 + i * 16);
    expect(s.pull).toBe(0);
    expect(s.shown).toBe(0);
    expect(active).toBe(false);
  });

  it("keeps flick progress through a 450ms pause", () => {
    for (const height of [768, 1300]) {
      const s = createPull();
      syncEdges(s, atBottom, 0);
      const ctx = { ...both, viewportHeight: height };
      expect(pullInput(s, 3 * 100, { ...ctx, now: 1000 })).toBe(0);
      const before = s.pull;
      for (let now = 1016; now <= 1450; now += 16) pullFrame(s, now);
      expect(s.pull).toBe(before);
      expect(pullInput(s, 3 * 100, { ...ctx, now: 1450 })).toBe(1);
    }
  });

  it("counts wheel and key input at 0.75 while a single two-notch flick stays below threshold", () => {
    expect(PULL_GAIN).toBe(0.75);
    for (const height of [768, 1300]) {
      const s = createPull();
      syncEdges(s, atBottom, 0);
      expect(pullInput(s, 2 * 120, { ...both, viewportHeight: height, now: 1000 })).toBe(0);
      expect(s.pull).toBe(180);
    }
  });

  it("builds no pull when there is no neighbour", () => {
    const s = createPull();
    syncEdges(s, { top: true, bottom: true }, 0);
    expect(pullInput(s, 5000, { now: 1000, viewportHeight: H, hasNext: false, hasPrev: true })).toBe(0);
    expect(pullInput(s, -5000, { now: 1016, viewportHeight: H, hasNext: true, hasPrev: false })).toBe(0);
    expect(s.pull).toBe(0);
  });

  it("resets the pull when the direction switches", () => {
    const s = createPull();
    syncEdges(s, { top: true, bottom: true }, 0);
    pullInput(s, 300, { ...both, now: 1000 });
    expect(s.pull).toBeCloseTo(225);
    pullInput(s, -100, { ...both, now: 1016 });
    expect(s.dir).toBe(-1);
    expect(s.pull).toBeCloseTo(75);
  });

  it("maps scrolling keys to pull input", () => {
    expect([keyDelta("PageDown"), keyDelta(" "), keyDelta("ArrowDown")]).toEqual([120, 120, 120]);
    expect([keyDelta("PageUp"), keyDelta("ArrowUp")]).toEqual([-120, -120]);
    expect(keyDelta("a")).toBe(0);
  });

  it("finds neighbours and the direction of travel in nav order", () => {
    const cats = [{ id: "home" }, { id: "work" }, { id: "contact" }];
    expect(neighbour(cats, "work", 1)?.id).toBe("contact");
    expect(neighbour(cats, "work", -1)?.id).toBe("home");
    expect(neighbour(cats, "contact", 1)).toBeNull();
    expect(neighbour(cats, "home", -1)).toBeNull();
    expect(travelDir(cats, "home", "contact")).toBe(1);
    expect(travelDir(cats, "contact", "work")).toBe(-1);
  });

  it("pauses scrolling from cover start and lands then releases at drain start", () => {
    const calls: string[] = [];
    const hooks = { pause: () => calls.push("pause"), swap: () => calls.push("swap"), land: () => calls.push("land"), resume: () => calls.push("resume") };
    const f = startFlood(1, pullBand(0, 1, H), 0, hooks);
    expect(calls).toEqual(["pause"]);
    floodFrame(f, FLOOD_COVER_MS - 1, H);
    expect(calls).toEqual(["pause"]);
    floodFrame(f, FLOOD_COVER_MS, H);
    expect(f.phase).toBe("hold");
    expect(calls).toEqual(["pause", "swap"]);
    floodFrame(f, FLOOD_COVER_MS + FLOOD_HOLD_MS - 1, H);
    expect(calls).toEqual(["pause", "swap"]);
    floodFrame(f, FLOOD_COVER_MS + FLOOD_HOLD_MS, H);
    expect(f.phase).toBe("drain");
    expect(calls).toEqual(["pause", "swap", "land", "resume"]);
    expect(floodFrame(f, FLOOD_COVER_MS + FLOOD_HOLD_MS + FLOOD_DRAIN_MS - 1, H).done).toBe(false);
    expect(floodFrame(f, FLOOD_COVER_MS + FLOOD_HOLD_MS + FLOOD_DRAIN_MS, H).done).toBe(true);
    expect(calls).toEqual(["pause", "swap", "land", "resume"]);
  });

  it("rests the band fully off screen at zero pull", () => {
    expect(pullBand(0, 1, H).top).toBe(H + 40);
    expect(pullBand(0, -1, H).bottom).toBe(-40);
  });
});

describe("a flood that starts covered", () => {
  it("pauses and swaps at once, skips the cover, then lands and resumes at the drain", async () => {
    const { startFlood, floodFrame, pullBand, FLOOD_HOLD_MS } = await import("./category-pull");
    const calls: string[] = [];
    const hooks = { pause: () => calls.push("pause"), swap: () => calls.push("swap"), land: () => calls.push("land"), resume: () => calls.push("resume") };
    const flood = startFlood(1, pullBand(0, 1, 800), 0, hooks, true);
    expect(calls).toEqual(["pause", "swap"]);
    expect(flood.phase).toBe("hold");
    // The screen is covered from the very first frame.
    expect(floodFrame(flood, 0, 800).band.top).toBeLessThan(0);
    floodFrame(flood, FLOOD_HOLD_MS, 800);
    expect(flood.phase).toBe("drain");
    expect(calls).toEqual(["pause", "swap", "land", "resume"]);
  });
});
