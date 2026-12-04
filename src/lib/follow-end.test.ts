import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { followEnd } from "./follow-end";

let height = 800;
let heightDescriptor: PropertyDescriptor | undefined;
let resizeCallback: ResizeObserverCallback | undefined;
let observe = vi.fn<(target: Element) => void>();
let disconnect = vi.fn<() => void>();

function resize() {
  if (!resizeCallback) throw new Error("ResizeObserver was not created");
  resizeCallback([], {} as ResizeObserver);
}

describe("followEnd", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    height = 800;
    resizeCallback = undefined;
    observe = vi.fn();
    disconnect = vi.fn();
    heightDescriptor = Object.getOwnPropertyDescriptor(document.documentElement, "scrollHeight");
    Object.defineProperty(document.documentElement, "scrollHeight", { configurable: true, get: () => height });
    vi.stubGlobal("ResizeObserver", class {
      constructor(callback: ResizeObserverCallback) { resizeCallback = callback; }
      observe(target: Element) { observe(target); }
      disconnect() { disconnect(); }
    });
  });

  afterEach(() => {
    if (heightDescriptor) Object.defineProperty(document.documentElement, "scrollHeight", heightDescriptor);
    else Reflect.deleteProperty(document.documentElement, "scrollHeight");
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("re-lands each time the page grows", () => {
    const onGrow = vi.fn();
    const stop = followEnd(onGrow, { timeoutMs: 3000 });
    expect(observe).toHaveBeenCalledWith(document.body);
    resize();
    expect(onGrow).not.toHaveBeenCalled();
    height = 1000;
    resize();
    height = 1200;
    resize();
    expect(onGrow).toHaveBeenCalledTimes(2);
    stop();
  });

  it.each(["wheel", "touchstart", "keydown", "pointerdown"])("stops following on the first %s", (event) => {
    const onGrow = vi.fn();
    const stop = followEnd(onGrow, { timeoutMs: 3000 });
    window.dispatchEvent(new Event(event));
    expect(disconnect).toHaveBeenCalledTimes(1);
    height = 1000;
    resize();
    expect(onGrow).not.toHaveBeenCalled();
    stop();
    expect(disconnect).toHaveBeenCalledTimes(1);
  });

  it("stops following after 3000ms", () => {
    const onGrow = vi.fn();
    followEnd(onGrow, { timeoutMs: 3000 });
    vi.advanceTimersByTime(2999);
    expect(disconnect).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(disconnect).toHaveBeenCalledTimes(1);
    height = 1000;
    resize();
    expect(onGrow).not.toHaveBeenCalled();
  });
});
