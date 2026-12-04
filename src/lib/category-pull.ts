// Pull-to-next-category rules and band geometry, kept free of the DOM so they can be tested.

// How long the page must rest at an edge before input counts.
export const PULL_REST_MS = 150;
// How long without input before the pull starts to drain.
export const PULL_IDLE_MS = 700;
// Pixels the pull loses per frame while draining.
export const PULL_DECAY = 6;
// Fraction of the remaining distance the displayed reach closes each frame.
export const PULL_LERP = 0.16;
// Share of each wheel or key delta that becomes pull.
export const PULL_GAIN = 0.75;
// Share of each finger-drag delta that becomes pull, so the drag distance is the pull distance.
export const PULL_TOUCH_GAIN = 1;
// Share of the viewport height the pull must reach to switch category.
export const PULL_THRESHOLD = 0.3;
// Pull input credited to one scrolling key press.
export const PULL_KEY_STEP = 120;
// Flood timings: cover the screen, hold while the view swaps, then drain away.
export const FLOOD_COVER_MS = 460;
export const FLOOD_HOLD_MS = 260;
export const FLOOD_DRAIN_MS = 520;

// 1 pulls towards the next category (down), -1 towards the previous one (up).
export type PullDir = 1 | -1;
// Mutable pull state advanced by input and by each animation frame.
export type PullState = { pull: number; shown: number; dir: PullDir; topSince: number | null; bottomSince: number | null; lastInput: number };
// What one input needs to know about the page.
export type PullContext = { now: number; viewportHeight: number; hasNext: boolean; hasPrev: boolean; touch?: boolean };
// Liquid band between two viewport y positions, with its label and droplet strength.
export type Band = { top: number; bottom: number; dir: PullDir; drops: number; textOpacity: number; textScale: number };

// Fresh pull state with no edge reached yet.
export function createPull(): PullState {
  return { pull: 0, shown: 0, dir: 1, topSince: null, bottomSince: null, lastInput: 0 };
}

// Accumulated pull needed to switch category.
export function pullThreshold(viewportHeight: number) {
  return Math.min(340, Math.max(260, PULL_THRESHOLD * viewportHeight));
}

// Whether the scroll position sits at the very top or the very bottom of the page.
export function edgesAt(scrollY: number, viewportHeight: number, scrollHeight: number) {
  return { top: scrollY <= 1, bottom: scrollY + viewportHeight >= scrollHeight - 2 };
}

// Records when the page arrived at each edge, and forgets an edge it has left.
export function syncEdges(state: PullState, edges: { top: boolean; bottom: boolean }, now: number) {
  state.topSince = edges.top ? (state.topSince ?? now) : null;
  state.bottomSince = edges.bottom ? (state.bottomSince ?? now) : null;
}

// Feeds one input delta into the pull and returns the direction to switch in, or 0.
export function pullInput(state: PullState, delta: number, ctx: PullContext): PullDir | 0 {
  if (!delta) return 0;
  const dir: PullDir = delta > 0 ? 1 : -1;
  // Reversing abandons whatever was pulled the other way.
  if (dir !== state.dir) { state.pull = 0; state.dir = dir; }
  if (!(dir > 0 ? ctx.hasNext : ctx.hasPrev)) { state.pull = 0; return 0; }
  const since = dir > 0 ? state.bottomSince : state.topSince;
  // Momentum that carried the page into the edge must not start a pull.
  if (since === null || ctx.now - since < PULL_REST_MS) return 0;
  state.pull += Math.abs(delta) * (ctx.touch ? PULL_TOUCH_GAIN : PULL_GAIN);
  state.lastInput = ctx.now;
  return state.pull >= pullThreshold(ctx.viewportHeight) ? dir : 0;
}

// Advances one frame: drains an idle pull and eases the displayed reach; false once nothing is left to draw.
export function pullFrame(state: PullState, now: number, eased = true) {
  if (now - state.lastInput > PULL_IDLE_MS) state.pull = eased ? Math.max(0, state.pull - PULL_DECAY) : 0;
  state.shown = eased ? state.shown + (state.pull - state.shown) * PULL_LERP : state.pull;
  if (state.pull === 0 && state.shown < 0.5) state.shown = 0;
  return state.pull > 0 || state.shown > 0;
}

// Clears the pull and restarts the rest timer at whichever edge the page is on.
export function resetPull(state: PullState, now: number) {
  state.pull = 0;
  state.shown = 0;
  if (state.topSince !== null) state.topSince = now;
  if (state.bottomSince !== null) state.bottomSince = now;
}

// Pull input for a scrolling key, or 0 for any other key.
export function keyDelta(key: string, shift = false) {
  if (key === " " || key === "Spacebar") return shift ? -PULL_KEY_STEP : PULL_KEY_STEP;
  if (key === "PageDown" || key === "ArrowDown") return PULL_KEY_STEP;
  if (key === "PageUp" || key === "ArrowUp") return -PULL_KEY_STEP;
  return 0;
}

// The category a pull in the given direction leads to, if there is one.
export function neighbour<T extends { id: string }>(categories: readonly T[], currentId: string | null, dir: PullDir): T | null {
  const index = categories.findIndex((c) => c.id === currentId);
  return index < 0 ? null : (categories[index + dir] ?? null);
}

// Direction of travel between two categories in nav order.
export function travelDir(categories: readonly { id: string }[], fromId: string | null, toId: string | null): PullDir {
  const index = (id: string | null) => categories.findIndex((c) => c.id === id);
  return index(toId) < index(fromId) ? -1 : 1;
}

// Symmetric cubic ease used by the flood.
export function easeInOutCubic(t: number) {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

const clamp01 = (n: number) => Math.min(1, Math.max(0, n));

// Band for a pull in progress; at zero reach it rests fully off screen.
export function pullBand(shown: number, dir: PullDir, viewportHeight: number): Band {
  const reach = shown * 0.95;
  const p = Math.min(1, shown / pullThreshold(viewportHeight));
  const look = { dir, drops: clamp01((shown - 20) / 60), textOpacity: clamp01((shown - 40) / 60), textScale: 0.9 + 0.1 * p };
  return dir > 0
    ? { top: viewportHeight + 40 - reach * 1.15, bottom: viewportHeight + 200, ...look }
    : { top: -200, bottom: -40 + reach * 1.15, ...look };
}

// Band while the leading edge sweeps across the screen, starting from wherever the liquid was.
export function coverBand(from: Band, dir: PullDir, viewportHeight: number, k: number): Band {
  const look = { dir, drops: 1 - k, textOpacity: 1, textScale: 1 + 0.5 * k };
  if (dir > 0) {
    const start = Math.min(from.top, viewportHeight);
    return { top: start + (-260 - start) * k, bottom: viewportHeight + 200, ...look };
  }
  const start = Math.max(from.bottom, 0);
  return { top: -200, bottom: start + (viewportHeight + 260 - start) * k, ...look };
}

// Band while the liquid leaves in the direction of travel.
export function drainBand(dir: PullDir, viewportHeight: number, k: number): Band {
  const look = { dir, drops: 0, textOpacity: 1 - k, textScale: 1.5 };
  return dir > 0
    ? { top: -260, bottom: viewportHeight + 200 + (-260 - (viewportHeight + 200)) * k, ...look }
    : { top: -200 + (viewportHeight + 460) * k, bottom: viewportHeight + 260, ...look };
}

// What a flood asks of the page: hold scrolling, swap the view, land the viewport, release scrolling.
export type FloodHooks = { pause: () => void; swap: () => void; land: () => void; resume: () => void };
// A flood in progress: cover the screen, hold while the view swaps, then drain.
export type Flood = { dir: PullDir; phase: "cover" | "hold" | "drain"; start: number; from: Band; hooks: FloodHooks };

// Begins a flood and holds page scrolling from its first moment. A flood that starts covered
// (something else already hides the page) swaps at once and skips the cover.
export function startFlood(dir: PullDir, from: Band, now: number, hooks: FloodHooks, covered = false): Flood {
  hooks.pause();
  if (covered) { hooks.swap(); return { dir, phase: "hold", start: now, from, hooks }; }
  return { dir, phase: "cover", start: now, from, hooks };
}

// Advances a flood one frame and returns the band to draw; done once the liquid has left.
export function floodFrame(flood: Flood, now: number, viewportHeight: number): { band: Band; done: boolean } {
  const elapsed = now - flood.start;
  if (flood.phase === "cover") {
    const k = clamp01(elapsed / FLOOD_COVER_MS);
    if (k >= 1) { flood.phase = "hold"; flood.start = now; flood.hooks.swap(); }
    return { band: coverBand(flood.from, flood.dir, viewportHeight, easeInOutCubic(k)), done: false };
  }
  if (flood.phase === "hold") {
    // Input during the cover must not leave the new view scrolled, so land again before revealing it.
    if (elapsed >= FLOOD_HOLD_MS) { flood.phase = "drain"; flood.start = now; flood.hooks.land(); flood.hooks.resume(); }
    return { band: coverBand(flood.from, flood.dir, viewportHeight, 1), done: false };
  }
  const k = clamp01(elapsed / FLOOD_DRAIN_MS);
  return { band: drainBand(flood.dir, viewportHeight, easeInOutCubic(k)), done: k >= 1 };
}

// One point of a wavy edge.
export function edgeY(y: number, x: number, t: number, phase: number) {
  return y + 14 * Math.sin(x / 120 + t * 2.1 + phase) + 9 * Math.sin(x / 47 - t * 3.3 + phase * 2);
}

// SVG path of the band; an edge far off screen is drawn flat.
export function bandPath(band: Band, width: number, viewportHeight: number, t: number) {
  const step = 16;
  let d = "";
  for (let x = -20; x <= width + 20; x += step) d += `${x === -20 ? "M" : "L"}${x},${(band.top < -150 ? -400 : edgeY(band.top, x, t, 0)).toFixed(1)}`;
  for (let x = width + 20; x >= -20; x -= step) d += `L${x},${(band.bottom > viewportHeight + 150 ? viewportHeight + 400 : edgeY(band.bottom, x, t, 1.7)).toFixed(1)}`;
  return `${d}Z`;
}

// Vertical centre of the label, kept close to the leading edge.
export function labelY(band: Band, viewportHeight: number) {
  const top = Math.max(band.top, 0), bottom = Math.min(band.bottom, viewportHeight);
  const inset = Math.min(110, (bottom - top) / 2);
  return band.dir > 0 ? top + inset : bottom - inset;
}

// Position and radius of one of the droplets riding the leading edge.
export function dropAt(band: Band, index: number, count: number, width: number, t: number) {
  const lead = band.dir > 0 ? band.top : band.bottom;
  const bob = (Math.sin(t * 2.4 + index * 1.9) * 0.5 + 0.5) * 20 * band.drops;
  return { cx: ((index + 0.5) / count) * width + 30 * Math.sin(t * 0.9 + index), cy: lead - band.dir * (8 + bob), r: Math.max(0, (12 + (index % 3) * 7) * band.drops) };
}
