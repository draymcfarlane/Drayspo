import { describe, expect, it } from "vitest";
import type { Band } from "./category-pull";
import { gooStrip } from "./goo-strip";

const band = (top: number, bottom: number): Band => ({ top, bottom, dir: 1, drops: 0, textOpacity: 0, textScale: 1 });

describe("gooStrip", () => {
  it("limits the filter to a menu-style band's visible edge and overlaps the solid inside", () => {
    const result = gooStrip(band(400, 844 + 200), 390, 844);
    expect(result.filter).toEqual({ x: -40, y: 290, width: 470, height: 220 });
    expect(result.inside[0]).toEqual({ x: -100, y: -1000, width: 590, height: 1330 });
    expect(result.inside[1]).toEqual({ x: -100, y: 470, width: 590, height: 1374 });
  });

  it("uses no filter and covers everything when neither edge is on screen", () => {
    const result = gooStrip(band(-400, 844 + 400), 390, 844);
    expect(result.filter.height).toBe(0);
    expect(result.inside[0]).toMatchObject({ y: -1000, height: 2844 });
  });

  it("includes both visible edges in the filtered strip", () => {
    const result = gooStrip(band(100, 700), 390, 844);
    expect(result.filter.y).toBe(-10);
    expect(result.filter.height).toBe(820);
  });
});
