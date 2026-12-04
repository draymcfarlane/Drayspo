import { describe, expect, it, vi } from "vitest";
import { SCROLL_PAUSE_EVENT, SCROLL_RESUME_EVENT, pauseScroll } from "./scroll-pause";

// Dispatches a cancelable event and reports whether scrolling was allowed.
const allowed = (event: Event) => window.dispatchEvent(event);
const wheel = () => new WheelEvent("wheel", { deltaY: 120, cancelable: true, bubbles: true });
const key = (k: string) => new KeyboardEvent("keydown", { key: k, cancelable: true, bubbles: true });

describe("scroll pause", () => {
  it("blocks wheel, touch and scrolling keys until released", () => {
    const release = pauseScroll();
    expect(allowed(wheel())).toBe(false);
    expect(allowed(new Event("touchmove", { cancelable: true, bubbles: true }))).toBe(false);
    expect(allowed(key("PageDown"))).toBe(false);
    expect(allowed(key("End"))).toBe(false);
    expect(allowed(key("Tab"))).toBe(true);
    release();
    expect(allowed(wheel())).toBe(true);
    expect(allowed(key("PageDown"))).toBe(true);
  });

  it("tells the smooth-scroll controller to stop and start once each", () => {
    const paused = vi.fn(), resumed = vi.fn();
    window.addEventListener(SCROLL_PAUSE_EVENT, paused);
    window.addEventListener(SCROLL_RESUME_EVENT, resumed);
    const release = pauseScroll();
    expect([paused.mock.calls.length, resumed.mock.calls.length]).toEqual([1, 0]);
    release();
    release();
    expect([paused.mock.calls.length, resumed.mock.calls.length]).toEqual([1, 1]);
    window.removeEventListener(SCROLL_PAUSE_EVENT, paused);
    window.removeEventListener(SCROLL_RESUME_EVENT, resumed);
  });
});

describe("overlapping pauses", () => {
  it("resume the smooth-scroll controller only when the last hold is released", () => {
    const paused = vi.fn(), resumed = vi.fn();
    window.addEventListener(SCROLL_PAUSE_EVENT, paused);
    window.addEventListener(SCROLL_RESUME_EVENT, resumed);
    const menu = pauseScroll(), flood = pauseScroll();
    menu();
    expect(resumed).not.toHaveBeenCalled();
    flood();
    expect(paused).toHaveBeenCalledTimes(1);
    expect(resumed).toHaveBeenCalledTimes(1);
    window.removeEventListener(SCROLL_PAUSE_EVENT, paused);
    window.removeEventListener(SCROLL_RESUME_EVENT, resumed);
  });

  it("lets the allowed element keep scrolling inside itself", () => {
    const panel = document.createElement("div");
    document.body.append(panel);
    const release = pauseScroll(panel);
    expect(panel.dispatchEvent(new WheelEvent("wheel", { deltaY: 120, cancelable: true, bubbles: true }))).toBe(true);
    expect(allowed(wheel())).toBe(false);
    release();
    panel.remove();
  });
});
