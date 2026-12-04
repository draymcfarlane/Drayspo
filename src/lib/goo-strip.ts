import type { Band } from "./category-pull";

// The goo filter only matters at the liquid's moving edge: the waves reach ±23px, the droplets
// about 60px and the blur about 36px. So the filter works on a strip around each visible edge,
// and the solid inside of the liquid is drawn once more without the filter.
export const GOO_STRIP = 110;
// The unfiltered inside reaches this far into the strip, so no seam can show.
const OVERLAP = 40;

export type Rect = { x: number; y: number; width: number; height: number };

export function gooStrip(band: Band, width: number, viewportHeight: number): { filter: Rect; inside: [Rect, Rect] } {
  const h = viewportHeight;
  const edges = [band.top, band.bottom].filter((y) => y > -150 && y < h + 150);
  const wide = { x: -100, width: width + 200 };
  if (edges.length === 0) {
    return { filter: { x: 0, y: 0, width: 0, height: 0 }, inside: [{ ...wide, y: -1000, height: h + 2000 }, { ...wide, y: 0, height: 0 }] };
  }
  const y0 = Math.min(...edges) - GOO_STRIP, y1 = Math.max(...edges) + GOO_STRIP;
  const upper = y0 + OVERLAP, lower = y1 - OVERLAP;
  return {
    filter: { x: -40, y: y0, width: width + 80, height: y1 - y0 },
    inside: [{ ...wide, y: -1000, height: Math.max(0, upper + 1000) }, { ...wide, y: lower, height: Math.max(0, h + 1000 - lower) }],
  };
}

const KEYS = ["x", "y", "width", "height"] as const;
export function setRect(el: Element | null | undefined, r: Rect) {
  if (!el) return;
  for (const k of KEYS) el.setAttribute(k, r[k].toFixed(1));
}
