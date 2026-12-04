import { afterEach, describe, expect, it } from "vitest";
import { pageCovered, setCovered } from "./perf";

afterEach(() => {
  setCovered("menu", false);
  setCovered("pull", false);
});

describe("page coverage", () => {
  it("keeps the page covered until both owners release it", () => {
    setCovered("menu", true);
    setCovered("pull", true);
    expect(document.documentElement).toHaveAttribute("data-covered", "true");
    setCovered("menu", false);
    expect(document.documentElement).toHaveAttribute("data-covered", "true");
    setCovered("pull", false);
    expect(document.documentElement).not.toHaveAttribute("data-covered");
  });

  it("reports whether any owner covers the page", () => {
    expect(pageCovered()).toBe(false);
    setCovered("menu", true);
    expect(pageCovered()).toBe(true);
    setCovered("menu", false);
    expect(pageCovered()).toBe(false);
  });
});
