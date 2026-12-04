import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useConfig } from "@/config/ConfigProvider";
import type { Category } from "@/config/schema";
import { THEME_OPTIONS } from "@/components/ThemeToggle";
import { bandPath, dropAt } from "@/lib/category-pull";
import { perfMode, setCovered } from "@/lib/perf";
import { gooStrip, setRect } from "@/lib/goo-strip";
import { MENU_COVERED_TOP, MENU_COVER_MS, MENU_DRAIN_MS, MENU_FADE_MS, gradientLine, menuBand, menuRestTop } from "@/lib/site-menu";

// Id the burger's aria-controls points at.
export const SITE_MENU_ID = "site-menu";
// closed → opening (liquid rises) → open → closing (content fades, liquid drains) → closed.
type Phase = "closed" | "opening" | "open" | "closing";
const DROPS = [0, 1, 2, 3, 4, 5, 6];
// Angle of the panel gradient, shared by the CSS fill and the liquid's SVG fill.
const FILL_ANGLE = 160;

type Props = {
  open: boolean;
  /** Close at once, because the category flood has taken over the screen. */
  instant: boolean;
  motion: boolean;
  categories: readonly Category[];
  activeId: string;
  /** Sections of the active category and the one the scroll spy marks, as the desktop list uses. */
  links: readonly string[];
  spy: string;
  labels: Record<string, string>;
  onCategory: (id: string) => (e: React.MouseEvent) => void;
  onSection: (id: string) => (e: React.MouseEvent) => void;
};

/** Full-screen liquid menu for phones: categories, the current category's sections and the theme switch. */
export function MobileMenu({ open, instant, motion, categories, activeId, links, spy, labels, onCategory, onSection }: Props) {
  const { config, pref, setPref } = useConfig();
  const [phase, setPhaseState] = useState<Phase>("closed");
  const phaseRef = useRef<Phase>("closed");
  const [lite, setLite] = useState(false);
  // Where the liquid's top edge currently is, so a reversed open or close continues from there.
  const top = useRef<number | null>(null);
  const navRef = useRef<HTMLElement>(null);
  const pathRef = useRef<SVGPathElement>(null);
  const insideRef = useRef<SVGPathElement>(null);
  const filterRef = useRef<SVGFilterElement>(null);
  const clipRef = useRef<SVGClipPathElement>(null);
  const dropsRef = useRef<SVGGElement>(null);
  const fillRef = useRef<SVGLinearGradientElement>(null);

  // What to show this render; the effect below moves `phase` on as each animation ends.
  const shown: Phase = open
    ? (!motion || phase === "open" ? "open" : "opening")
    : (!motion || instant || phase === "closed" ? "closed" : "closing");

  useLayoutEffect(() => {
    const setPhase = (next: Phase) => { phaseRef.current = next; setPhaseState(next); setCovered("menu", next === "opening" || next === "open"); };
    const draw = (now: number, from: number, to: number, k: number) => {
      const w = window.innerWidth, h = window.innerHeight, t = now / 1000;
      const band = menuBand(from, to, k, h);
      top.current = band.top;
      const d = bandPath(band, w, h, t);
      pathRef.current?.setAttribute("d", d);
      if (insideRef.current) {
        insideRef.current.setAttribute("d", d);
        const strip = gooStrip(band, w, h);
        setRect(filterRef.current, strip.filter);
        const [a, z] = clipRef.current?.children ?? [];
        setRect(a, strip.inside[0]); setRect(z, strip.inside[1]);
      }
      dropsRef.current?.querySelectorAll("circle").forEach((circle, i) => {
        const drop = dropAt(band, i, DROPS.length, w, t);
        circle.setAttribute("cx", drop.cx.toFixed(1)); circle.setAttribute("cy", drop.cy.toFixed(1)); circle.setAttribute("r", drop.r.toFixed(1));
      });
      const line = gradientLine(w, h, FILL_ANGLE);
      for (const [name, value] of Object.entries(line)) fillRef.current?.setAttribute(name, value.toFixed(1));
    };
    // Runs the liquid between two heights after an optional wait, then settles on the given phase.
    const run = (to: number, wait: number, duration: number, end: Phase) => {
      const from = top.current ?? (to === MENU_COVERED_TOP ? menuRestTop(window.innerHeight) : MENU_COVERED_TOP);
      const start = performance.now();
      let raf = 0;
      const tick = (now: number) => {
        const k = Math.min(1, Math.max(0, (now - start - wait) / duration));
        draw(now, from, to, k);
        if (k >= 1) { top.current = end === "closed" ? null : to; setPhase(end); return; }
        raf = requestAnimationFrame(tick);
      };
      draw(start, from, to, 0);
      raf = requestAnimationFrame(tick);
      return () => cancelAnimationFrame(raf);
    };
    if (open) {
      if (!motion) { top.current = MENU_COVERED_TOP; setPhase("open"); return; }
      if (phaseRef.current === "open") return;
      setLite(perfMode() === "lite");
      setPhase("opening");
      return run(MENU_COVERED_TOP, 0, MENU_COVER_MS, "open");
    }
    if (!motion || instant || phaseRef.current === "closed") { top.current = null; setPhase("closed"); return; }
    setPhase("closing");
    return run(menuRestTop(window.innerHeight), MENU_FADE_MS, MENU_DRAIN_MS, "closed");
  }, [open, motion, instant]);

  // Release the page's paused animations if the menu unmounts while it covers the screen.
  useEffect(() => () => setCovered("menu", false), []);

  // Opening moves focus to the current category.
  useEffect(() => {
    if (open) navRef.current?.querySelector<HTMLElement>("[aria-current='page']")?.focus({ preventScroll: true });
  }, [open]);

  const visible = shown !== "closed";
  const showSections = links.length > 1;
  const step = (i: number) => ({ ["--i" as string]: i });
  return (
    <nav
      id={SITE_MENU_ID} ref={navRef} className="site-menu" aria-label="Site menu" hidden={!visible} inert={!open}
      data-open={open} data-phase={shown} data-motion={motion}
    >
      {visible && (
        <>
          {motion && (
            <svg className="site-menu-liquid" aria-hidden="true" focusable="false">
              <defs>
                <linearGradient ref={fillRef} id="site-menu-fill" gradientUnits="userSpaceOnUse">
                  <stop offset="0" stopColor="var(--menu-from)" />
                  <stop offset="0.52" stopColor="var(--menu-via)" />
                  <stop offset="1" stopColor="var(--menu-to)" />
                </linearGradient>
                <filter ref={filterRef} id="site-menu-goo" filterUnits="userSpaceOnUse" x="0" y="0" width="0" height="0">
                  <feGaussianBlur stdDeviation="12" />
                  <feColorMatrix values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 26 -11" />
                </filter>
                <clipPath ref={clipRef} id="site-menu-inside"><rect /><rect /></clipPath>
              </defs>
              {!lite && <path ref={insideRef} fill="url(#site-menu-fill)" clipPath="url(#site-menu-inside)" />}
              {/* Lite mode keeps the wave but drops the goo filter and the droplets, as the pull does. */}
              <g {...(lite ? {} : { filter: "url(#site-menu-goo)" })}>
                <path ref={pathRef} fill="url(#site-menu-fill)" />
                {!lite && <g ref={dropsRef} fill="url(#site-menu-fill)">{DROPS.map((i) => <circle key={i} r="0" />)}</g>}
              </g>
            </svg>
          )}
          <div className="site-menu-glow" aria-hidden="true" />
          <div className="site-menu-body" data-lenis-prevent>
            <p className="site-menu-owner site-menu-item" style={step(0)}>{config.content.name}</p>
            <ul className="site-menu-categories">
              {categories.map((category, i) => {
                const active = category.id === activeId;
                return (
                  <li key={category.id}>
                    <a
                      href={`#${category.id}`} onClick={onCategory(category.id)} className="site-menu-category site-menu-item" style={step(i + 1)}
                      aria-current={active ? "page" : undefined}
                    >
                      {category.label}
                      {active && <span className="site-menu-mark" aria-hidden="true" />}
                    </a>
                    {/* A lone section would only repeat its category's name. */}
                    {active && showSections && (
                      <ul className="site-menu-sections" aria-label={`${category.label} sections`} style={{ ["--spy-index" as string]: Math.max(0, links.indexOf(spy)) }}>
                        {links.map((id, j) => (
                          <li key={id}>
                            <a
                              href={`#${id}`} onClick={onSection(id)} className="site-menu-section site-menu-item" style={step(categories.length + 1 + j)}
                              aria-current={spy === id ? "location" : undefined}
                            >
                              {labels[id] ?? id}
                            </a>
                          </li>
                        ))}
                        {/* The track beside the links; its dot marks the current section. */}
                        <li className="site-menu-rail site-menu-item" style={step(categories.length + 1)} role="presentation" aria-hidden="true" />
                      </ul>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
          <div className="site-menu-bar site-menu-item" style={step(categories.length + 1 + (showSections ? links.length : 0))}>
            <div className="site-menu-theme" role="radiogroup" aria-label="Color theme">
              {THEME_OPTIONS.map((o) => (
                <button key={o.v} type="button" role="radio" aria-checked={pref === o.v} aria-label={o.label} title={o.label} onClick={() => setPref(o.v)}>
                  <o.Icon aria-hidden="true" />
                </button>
              ))}
            </div>
          </div>
        </>
      )}
    </nav>
  );
}
