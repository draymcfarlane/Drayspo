// Holds the page still while a transition covers it, whichever scroll engine is running.
import { keyDelta } from "./category-pull";

// Window events the smooth-scroll controller listens for.
export const SCROLL_PAUSE_EVENT = "app:scroll-pause";
export const SCROLL_RESUME_EVENT = "app:scroll-resume";

// True when a key press belongs to the focused control rather than to page scrolling.
export function keyBelongsToControl(e: KeyboardEvent) {
  const el = e.target instanceof HTMLElement ? e.target : null;
  if (!el) return false;
  if (el.isContentEditable || el.closest("input, textarea, select, [role='textbox'], [role='slider']")) return true;
  return e.key === " " && !!el.closest("button, a, summary, [role='button']");
}

// True for a key that would move the page.
function scrollsPage(e: KeyboardEvent) {
  if (e.ctrlKey || e.metaKey || e.altKey || keyBelongsToControl(e)) return false;
  return keyDelta(e.key) !== 0 || e.key === "Home" || e.key === "End";
}

// Number of holds in force; the smooth-scroll controller hears only the first pause and the last release.
let holds = 0;

// Stops wheel, touch and key scrolling until the returned release is called; `allow` may keep scrolling inside itself.
export function pauseScroll(allow?: Element | null) {
  const inside = (e: Event) => !!allow && e.target instanceof Node && allow.contains(e.target);
  const blockWheel = (e: WheelEvent) => { if (!e.ctrlKey && e.cancelable && !inside(e)) e.preventDefault(); };
  const blockTouch = (e: TouchEvent) => { if (e.cancelable && !inside(e)) e.preventDefault(); };
  const blockKey = (e: KeyboardEvent) => { if (scrollsPage(e)) e.preventDefault(); };
  const options = { passive: false, capture: true } as const;
  window.addEventListener("wheel", blockWheel, options);
  window.addEventListener("touchmove", blockTouch, options);
  window.addEventListener("keydown", blockKey, true);
  // The smooth-scroll controller drops its own momentum when it hears this.
  if (holds++ === 0) window.dispatchEvent(new Event(SCROLL_PAUSE_EVENT));
  let released = false;
  return () => {
    if (released) return;
    released = true;
    window.removeEventListener("wheel", blockWheel, options);
    window.removeEventListener("touchmove", blockTouch, options);
    window.removeEventListener("keydown", blockKey, true);
    if (--holds === 0) window.dispatchEvent(new Event(SCROLL_RESUME_EVENT));
  };
}
