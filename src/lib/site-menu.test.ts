import { describe, expect, it } from "vitest";
import { MENU_COVERED_TOP, gradientLine, menuBand, menuRestTop } from "./site-menu";

describe("site menu liquid", () => {
  it("rises from below the screen to full cover with droplets that fade out", () => {
    const h = 844;
    const start = menuBand(menuRestTop(h), MENU_COVERED_TOP, 0, h), end = menuBand(menuRestTop(h), MENU_COVERED_TOP, 1, h);
    expect(start.top).toBeGreaterThan(h);
    expect(start.drops).toBe(1);
    expect(end.top).toBe(MENU_COVERED_TOP);
    expect(end.drops).toBe(0);
  });

  it("drains off the bottom without droplets or a label", () => {
    const h = 844;
    const end = menuBand(MENU_COVERED_TOP, menuRestTop(h), 1, h);
    expect(end.top).toBe(menuRestTop(h));
    expect(end.drops).toBe(0);
    expect(end.textOpacity).toBe(0);
  });

  it("matches the CSS gradient line for a straight-down angle", () => {
    const line = gradientLine(390, 844, 180);
    expect(line.x1).toBeCloseTo(195); expect(line.y1).toBeCloseTo(0);
    expect(line.x2).toBeCloseTo(195); expect(line.y2).toBeCloseTo(844);
  });
});
