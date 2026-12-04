import { useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import { ArrowDown, ArrowUp } from "lucide-react";
import type { Category } from "@/config/schema";
import {
  bandPath, coverBand, createPull, dropAt, edgesAt, floodFrame, keyDelta, labelY,
  neighbour, pullBand, pullFrame, pullInput, resetPull, startFlood, syncEdges, type Band, type Flood, type PullDir,
} from "@/lib/category-pull";
import { keyBelongsToControl, pauseScroll } from "@/lib/scroll-pause";
import { perfMode, setCovered } from "@/lib/perf";
import { gooStrip, setRect } from "@/lib/goo-strip";

// Lets the page play the flood around a category swap and land the new view before it is revealed.
// `covered` starts the flood with the screen already hidden (the phone menu is the same liquid);
// `onTakeover` runs once the flood has drawn its first frame, so whatever hid the screen can leave.
export type FloodOptions = { covered?: boolean; onTakeover?: () => void };
export type CategoryPullHandle = { flood: (dir: PullDir, label: string, swap: () => void, land: () => void, options?: FloodOptions) => void };
// What the label currently reads and which arrow it carries.
type Caption = { text: string; arrow: "up" | "down" | "none" };

const DROPS = [0, 1, 2, 3, 4, 5, 6];
// A triggered pull waits this long for its flood before giving up.
const PENDING_MS = 600;

// True when an inner scroller under the pointer can still move in that direction.
function innerCanScroll(target: EventTarget | null, dir: PullDir) {
  for (let n = target instanceof Element ? target : null; n && n !== document.body && n !== document.documentElement; n = n.parentElement) {
    if (n.scrollHeight <= n.clientHeight + 1) continue;
    const overflow = getComputedStyle(n).overflowY;
    if (overflow !== "auto" && overflow !== "scroll") continue;
    if (dir > 0 ? n.scrollTop + n.clientHeight < n.scrollHeight - 1 : n.scrollTop > 0) return true;
  }
  return false;
}

/** Liquid overlay that pulls in the neighbouring category and floods the screen while views swap. */
export function CategoryPull({ ref, categories, currentId, enabled, motion, onPull }: {
  ref?: Ref<CategoryPullHandle>; categories: readonly Category[]; currentId: string | null; enabled: boolean; motion: boolean;
  onPull: (dir: PullDir, target: Category) => void;
}) {
  const [active, setActive] = useState(false);
  const [lite, setLite] = useState(false);
  const props = useRef({ categories, currentId, enabled, motion, onPull });
  props.current = { categories, currentId, enabled, motion, onPull };
  const state = useRef(createPull());
  const band = useRef<Band>(pullBand(0, 1, 0));
  const flood = useRef<Flood | null>(null);
  const pending = useRef(0);
  // Releases the scroll pause held while a flood covers the page.
  const release = useRef<(() => void) | null>(null);
  const resumeScroll = () => { release.current?.(); release.current = null; setCovered("pull", false); };
  // Runs once the flood that started covered is on screen.
  const takeover = useRef<(() => void) | null>(null);
  const raf = useRef(0);
  const caption = useRef<Caption>({ text: "", arrow: "none" });
  const drawn = useRef<Caption>({ text: "", arrow: "none" });
  const pathRef = useRef<SVGPathElement>(null);
  const insideRef = useRef<SVGPathElement>(null);
  const filterRef = useRef<SVGFilterElement>(null);
  const clipRef = useRef<SVGClipPathElement>(null);
  const dropsRef = useRef<SVGGElement>(null);
  const barRef = useRef<HTMLDivElement>(null);
  const labelRef = useRef<HTMLDivElement>(null);
  const textRef = useRef<HTMLSpanElement>(null);

  const syncPage = (now: number) => syncEdges(state.current, edgesAt(window.scrollY, window.innerHeight, document.documentElement.scrollHeight), now);

  // Writes the current band, droplets and label straight to the DOM.
  const draw = (now: number, w: number, h: number) => {
    const b = band.current, t = now / 1000;
    const d = bandPath(b, w, h, t);
    pathRef.current?.setAttribute("d", d);
    if (insideRef.current) {
      insideRef.current.setAttribute("d", d);
      const strip = gooStrip(b, w, h);
      setRect(filterRef.current, strip.filter);
      const [a, z] = clipRef.current?.children ?? [];
      setRect(a, strip.inside[0]); setRect(z, strip.inside[1]);
    }
    dropsRef.current?.querySelectorAll("circle").forEach((circle, i) => {
      const drop = dropAt(b, i, DROPS.length, w, t);
      circle.setAttribute("cx", drop.cx.toFixed(1)); circle.setAttribute("cy", drop.cy.toFixed(1)); circle.setAttribute("r", drop.r.toFixed(1));
    });
    const bar = barRef.current;
    if (bar) {
      const top = Math.max(0, b.top), bottom = Math.min(h, b.bottom);
      bar.style.top = `${top}px`;
      bar.style.height = `${Math.max(0, bottom - top)}px`;
    }
    const label = labelRef.current;
    if (!label) return;
    label.style.top = `${labelY(b, h) - 18}px`;
    label.style.opacity = String(b.textOpacity);
    label.style.transform = `scale(${b.textScale})`;
    const c = caption.current;
    if (drawn.current.text !== c.text || drawn.current.arrow !== c.arrow || label.dataset["arrow"] !== c.arrow) {
      drawn.current = { ...c };
      label.dataset["arrow"] = c.arrow;
      if (textRef.current) textRef.current.textContent = c.text;
    }
  };

  // One animation frame; the loop only exists while a pull or flood is showing.
  const tick = (now: number) => {
    raf.current = 0;
    const h = window.innerHeight, s = state.current, f = flood.current;
    let alive = true;
    if (f) {
      const was = f.phase;
      const frame = floodFrame(f, now, h);
      band.current = frame.band;
      if (was === "cover" && f.phase === "hold") caption.current = { text: caption.current.text, arrow: "none" };
      if (frame.done) { flood.current = null; syncPage(now); resetPull(s, now); alive = false; }
    } else if (pending.current) {
      // The pull has triggered; hold the liquid still until the flood takes over.
      if (now - pending.current > PENDING_MS) { pending.current = 0; resetPull(s, now); alive = false; }
    } else {
      const eased = props.current.motion;
      alive = pullFrame(s, now, eased);
      const b = pullBand(s.shown, s.dir, h);
      // Without motion the bar simply grows from the edge with the pull.
      band.current = eased ? b : s.dir > 0 ? { ...b, top: h - s.shown * 1.1 } : { ...b, bottom: s.shown * 1.1 };
    }
    if (!alive) { setActive(false); return; }
    draw(now, window.innerWidth, h);
    if (takeover.current && (pathRef.current || barRef.current)) { const done = takeover.current; takeover.current = null; done(); }
    raf.current = requestAnimationFrame(tick);
  };
  const tickRef = useRef(tick);
  tickRef.current = tick;
  const start = () => {
    setLite(perfMode() === "lite");
    setActive(true);
    if (!raf.current) raf.current = requestAnimationFrame((now) => tickRef.current(now));
  };

  useImperativeHandle(ref, () => ({
    flood(dir, label, swap, land, options) {
      const h = window.innerHeight;
      const covered = options?.covered === true;
      const showing = raf.current !== 0 && band.current.dir === dir;
      // A switch that arrives mid-flood starts from a covered screen instead of exposing the page.
      const from = flood.current || covered ? coverBand(pullBand(0, dir, h), dir, h, 1) : showing ? band.current : pullBand(0, dir, h);
      caption.current = { text: label, arrow: dir > 0 ? "down" : "up" };
      pending.current = 0;
      flood.current = startFlood(dir, from, performance.now(), {
        pause: () => { release.current ??= pauseScroll(); setCovered("pull", true); }, swap, land, resume: resumeScroll,
      }, covered);
      takeover.current = options?.onTakeover ?? null;
      start();
    },
  }));

  // A new view starts with no pull and a fresh rest timer.
  useEffect(() => {
    const now = performance.now();
    syncPage(now);
    if (flood.current) return;
    pending.current = 0;
    resetPull(state.current, now);
  }, [currentId, enabled]);

  useEffect(() => {
    if (!enabled) return;
    const s = state.current;
    const blocked = () => flood.current !== null || pending.current !== 0
      || document.querySelector(".thought-modal, [role='dialog']") !== null
      || document.querySelector(".site-menu[data-open='true']") !== null;
    const feed = (delta: number, target: EventTarget | null, touch = false) => {
      if (!delta || blocked()) return;
      const dir: PullDir = delta > 0 ? 1 : -1;
      if (innerCanScroll(target, dir)) return;
      const now = performance.now();
      syncPage(now);
      const { categories: list, currentId: id, onPull: pulled } = props.current;
      const next = neighbour(list, id, 1), prev = neighbour(list, id, -1);
      const fired = pullInput(s, delta, { now, viewportHeight: window.innerHeight, hasNext: next !== null, hasPrev: prev !== null, touch });
      const goal = s.dir > 0 ? next : prev;
      if (s.pull <= 0 || !goal) return;
      caption.current = { text: goal.label, arrow: s.dir > 0 ? "down" : "up" };
      start();
      if (fired) { pending.current = now; pulled(fired, goal); }
    };
    const onScroll = () => syncPage(performance.now());
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey) return;
      feed(e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? window.innerHeight : 1), e.target);
    };
    let touchY: number | null = null;
    const onTouchStart = (e: TouchEvent) => { touchY = e.touches.length === 1 ? (e.touches[0]?.clientY ?? null) : null; };
    const onTouchMove = (e: TouchEvent) => {
      const y = e.touches[0]?.clientY;
      if (touchY === null || y === undefined || e.touches.length !== 1) return;
      const delta = touchY - y;
      touchY = y;
      feed(delta, e.target, true);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || keyBelongsToControl(e)) return;
      feed(keyDelta(e.key, e.shiftKey), null);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    window.addEventListener("wheel", onWheel, { passive: true });
    window.addEventListener("touchstart", onTouchStart, { passive: true });
    window.addEventListener("touchmove", onTouchMove, { passive: true });
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      window.removeEventListener("wheel", onWheel);
      window.removeEventListener("touchstart", onTouchStart);
      window.removeEventListener("touchmove", onTouchMove);
      window.removeEventListener("keydown", onKey);
    };
  }, [enabled]);

  useEffect(() => () => { cancelAnimationFrame(raf.current); raf.current = 0; resumeScroll(); }, []);

  if (!active) return null;
  return (
    <div className="category-pull" aria-hidden="true">
      {motion ? (
        <svg className="category-pull-liquid" focusable="false">
          <defs>
            <linearGradient id="category-pull-fill" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#6D28D9" />
              <stop offset="0.5" stopColor="#9333EA" />
              <stop offset="1" stopColor="#EC4899" />
            </linearGradient>
            <filter ref={filterRef} id="category-pull-goo" filterUnits="userSpaceOnUse" x="0" y="0" width="0" height="0">
              <feGaussianBlur stdDeviation="12" />
              <feColorMatrix values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 26 -11" />
            </filter>
            <clipPath ref={clipRef} id="category-pull-inside"><rect /><rect /></clipPath>
          </defs>
          {!lite && <path ref={insideRef} fill="url(#category-pull-fill)" clipPath="url(#category-pull-inside)" />}
          {/* Lite mode keeps the wave band but drops the goo filter and the droplets. */}
          <g {...(lite ? {} : { filter: "url(#category-pull-goo)" })}>
            <path ref={pathRef} fill="url(#category-pull-fill)" />
            {!lite && <g ref={dropsRef} fill="url(#category-pull-fill)">{DROPS.map((i) => <circle key={i} r="0" />)}</g>}
          </g>
        </svg>
      ) : (
        <div ref={barRef} className="category-pull-bar" />
      )}
      <div ref={labelRef} className="category-pull-label" data-arrow="none" style={{ opacity: 0 }}>
        <ArrowUp className="category-pull-up" size={26} strokeWidth={2.6} aria-hidden="true" />
        <span ref={textRef} />
        <ArrowDown className="category-pull-down" size={26} strokeWidth={2.6} aria-hidden="true" />
      </div>
    </div>
  );
}
