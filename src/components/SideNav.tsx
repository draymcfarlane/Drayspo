import { useEffect, useRef, useState, type RefObject } from "react";
import { useConfig } from "@/config/ConfigProvider";
import type { Category } from "@/config/schema";
import { GooIndicator } from "@/components/GooIndicator";
import { useAppReady } from "@/lib/app-ready";
import { scrollToTarget } from "@/lib/scroll-to";
import { pauseScroll } from "@/lib/scroll-pause";
import { MobileMenu, SITE_MENU_ID } from "@/components/MobileMenu";
import { ChevronDown, Menu, X } from "lucide-react";

// Display labels for each section id.
const LABELS: Record<string, string> = { hero: "Home", about: "About", experience: "Experience", projects: "Projects", github: "GitHub", tools: "Tools", music: "Music", thoughts: "Thoughts", skills: "Skills", contact: "Contact" };

// The burger and its full-screen menu only exist on phones (< 48rem); tablet and above always show the nav.
const PHONE = "(max-width: 47.999rem)";
// A category picked in the menu waits this long for the flood to take over before closing by itself.
const HANDOFF_MS = 700;

// Follows a media query; false until the browser has been asked.
function useMedia(query: string) {
  const [matches, setMatches] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const sync = () => setMatches(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, [query]);
  return matches;
}

// Category navigation with section links, scroll spy, a wave idle motion and a full-screen menu on phones.
// `menuHandoff` lets the page close the phone menu once its category flood has taken over the screen.
export function SideNav({ categories, activeId, shownId, menuHandoff }: {
  categories: readonly Category[]; activeId: string | null; shownId: string | null; menuHandoff?: RefObject<(() => void) | null>;
}) {
  const ready = useAppReady();
  const { config, intensity } = useConfig();
  const activeIndex = Math.max(0, categories.findIndex((c) => c.id === activeId));
  // An empty Tools list renders no section, so it gets no link either.
  const hasTools = config.content.tools.length > 0;
  const links = (categories[activeIndex]?.sections ?? []).filter((id) => id !== "tools" || hasTools);
  const linkKey = links.join();
  const [spy, setSpy] = useState<string>(links[0] ?? "");
  const [pill, setPill] = useState({ top: 0, h: 0, o: 0 });
  const drag = useRef<{ y: number; s: number } | null>(null);
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    const update = () => {
      const d = document.documentElement;
      const vh = window.innerHeight, total = d.scrollHeight;
      const h = Math.max(40, (vh / total) * vh);
      const max = total - vh;
      // Fade the pill out as it nears either end of its travel, so it never
      // quite reaches the top or bottom of the screen.
      const ratio = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
      const edge = Math.min(ratio, 1 - ratio);
      const o = Math.min(1, edge / 0.2);
      setPill({ h, top: max > 0 ? (window.scrollY / max) * (vh - h) : 0, o });
      // At the very bottom, the last section wins even if it's too short to reach the spy line.
      const last = links.at(-1);
      if (max > 0 && window.scrollY + vh >= total - 8 && last && document.getElementById(last)) setSpy(last);
    };
    let queued = 0;
    const onScroll = () => { if (!queued) queued = requestAnimationFrame(() => { queued = 0; update(); }); };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", update);
    return () => { window.removeEventListener("scroll", onScroll); cancelAnimationFrame(queued); window.removeEventListener("resize", update); };
  }, [linkKey, shownId]);

  // Scroll spy: the section crossing a line ~40% down the viewport is current.
  useEffect(() => {
    setSpy(links[0] ?? "");
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) setSpy(e.target.id);
    }, { rootMargin: "-40% 0px -59% 0px" });
    links.forEach((id) => { const el = document.getElementById(id); if (el) io.observe(el); });
    return () => io.disconnect();
  }, [linkKey, shownId]);

  const navRef = useRef<HTMLElement>(null);
  const isMobile = useMedia(PHONE);
  const reduced = useMedia("(prefers-reduced-motion: reduce)");
  const menuMotion = ready && intensity > 0 && !reduced;
  const [menu, setMenu] = useState({ open: false, instant: false });
  const open = isMobile && menu.open;
  const burgerRef = useRef<HTMLButtonElement>(null);
  const releaseScroll = useRef<(() => void) | null>(null);
  const handoffTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  // Scrolling is released first, so a jump requested with the close is not swallowed.
  const closeMenu = (instant = false) => {
    releaseScroll.current?.();
    releaseScroll.current = null;
    setMenu({ open: false, instant });
  };
  // While the menu is open the page is held still and inert, and the keyboard stays inside the menu.
  useEffect(() => {
    if (!open) return;
    const nav = document.getElementById(SITE_MENU_ID), burger = burgerRef.current;
    releaseScroll.current = pauseScroll(nav);
    const inerted: Element[] = [];
    for (const el of Array.from(nav?.parentElement?.children ?? [])) {
      if (el === nav || el === burger || el.hasAttribute("inert")) continue;
      el.setAttribute("inert", "");
      inerted.push(el);
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); closeMenu(); return; }
      if (e.key !== "Tab" || !nav || !burger) return;
      const stops = [...Array.from(nav.querySelectorAll<HTMLElement>("a[href], button:not([disabled])")), burger];
      const first = stops[0], last = stops.at(-1), at = stops.indexOf(document.activeElement as HTMLElement);
      if (e.shiftKey && at <= 0) { e.preventDefault(); last?.focus(); }
      else if (!e.shiftKey && (at < 0 || at === stops.length - 1)) { e.preventDefault(); first?.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      clearTimeout(handoffTimer.current);
      releaseScroll.current?.();
      releaseScroll.current = null;
      inerted.forEach((el) => el.removeAttribute("inert"));
      burger?.focus({ preventScroll: true });
    };
  }, [open]);
  const [atTop, setAtTop] = useState(true);
  useEffect(() => {
    const on = () => setAtTop(window.scrollY < 40);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, [shownId]);

  // A category pill changes the URL hash; the page listens and swaps the view.
  const openCategory = (id: string) => (e: React.MouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    if (window.location.hash === `#${id}`) scrollToTarget(0, intensity > 0);
    else window.location.hash = id;
  };
  // A section link scrolls within the current view.
  const go = (id: string) => (e: React.MouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    const el = document.getElementById(id);
    if (el) scrollToTarget(el, intensity > 0);
    else window.location.hash = id;
  };
  // In the phone menu the current category closes the menu and returns to its top; another one
  // changes the hash and leaves the menu up until the flood, which is the same liquid, has taken over.
  const menuCategory = (id: string) => (e: React.MouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    if (id === categories[activeIndex]?.id) { closeMenu(); scrollToTarget(0, intensity > 0); return; }
    if (menuMotion && menuHandoff) {
      const done = () => closeMenu(true);
      menuHandoff.current = done;
      handoffTimer.current = setTimeout(() => { if (menuHandoff.current === done) menuHandoff.current = null; done(); }, HANDOFF_MS);
    } else closeMenu(true);
    window.location.hash = id;
  };
  const menuSection = (id: string) => (e: React.MouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    closeMenu();
    go(id)(e);
  };

  return (
    <>
      {isMobile && (
        <MobileMenu
          open={open} instant={menu.instant} motion={menuMotion} categories={categories} activeId={categories[activeIndex]?.id ?? ""}
          links={links} spy={spy} labels={LABELS} onCategory={menuCategory} onSection={menuSection}
        />
      )}
      <button
        ref={burgerRef} type="button" className="nav-burger" aria-expanded={open} aria-controls={SITE_MENU_ID}
        aria-label={open ? "Close section menu" : "Open section menu"} onClick={() => { if (open) closeMenu(); else if (ready) setMenu({ open: true, instant: false }); }}
      >
        <span className="nav-burger-icon" data-shown={!open}><Menu aria-hidden="true" /></span>
        <span className="nav-burger-icon" data-shown={open}><X aria-hidden="true" /></span>
      </button>
      <div className="scroll-cue md:hidden" data-hidden={!atTop || open} aria-hidden="true">
        <ChevronDown aria-hidden="true" />
      </div>
      <nav id="quick-links" ref={navRef} className="side-nav" aria-label="Quick links" data-motion={ready && intensity > 0} inert={isMobile}>
        <GooIndicator container={navRef} activeKey={categories[activeIndex]?.id ?? ""} motion={ready && intensity > 0} bobDelay={`${-activeIndex * 0.35}s`} />
        {categories.map((category, i) => {
          const active = i === activeIndex;
          return (
            <div className="nav-item" key={category.id} style={{ ["--bob-delay" as string]: `${-i * 0.35}s` }}>
              <a
                data-goo-key={category.id} href={`#${category.id}`} onClick={openCategory(category.id)} className="nav-bubble" data-active={active}
                aria-current={active ? "page" : undefined}
              >
                {category.label}
              </a>
              {/* A lone section would only repeat its category's name. */}
              {active && links.length > 1 && (
                <ul className="nav-sections" aria-label={`${category.label} sections`} style={{ ["--spy-index" as string]: Math.max(0, links.indexOf(spy as (typeof links)[number])) }}>
                  {links.map((id) => (
                    <li key={id}>
                      <a href={`#${id}`} onClick={go(id)} className="nav-section-link" data-active={spy === id} aria-current={spy === id ? "location" : undefined}>
                        {LABELS[id] ?? id}
                      </a>
                    </li>
                  ))}
                  {/* Marks the current section on the track beside the links. */}
                  <li className="nav-dot" role="presentation" aria-hidden="true" />
                </ul>
              )}
            </div>
          );
        })}
      </nav>
      <div
        className="scroll-pill" aria-hidden="true" data-drag={dragging} data-hidden={dragging ? "false" : pill.o <= 0.01}
        style={{ height: pill.h, transform: `translateY(${pill.top}px)`, opacity: pill.o }}
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); drag.current = { y: e.clientY, s: window.scrollY }; setDragging(true); }}
        onPointerMove={(e) => {
          if (!drag.current) return;
          const d = document.documentElement, vh = window.innerHeight;
          const ratio = (d.scrollHeight - vh) / Math.max(1, vh - pill.h);
          window.scrollTo(0, drag.current.s + (e.clientY - drag.current.y) * ratio);
        }}
        onPointerUp={() => { drag.current = null; setDragging(false); }}
      />
    </>
  );
}
