import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ConfigProvider, useConfig, defaultConfig } from "@/config/ConfigProvider";
import { resolveCategories, type SectionId } from "@/config/schema";
import { SideNav } from "@/components/SideNav";
import { ThemeToggle } from "@/components/ThemeToggle";
import { LiquidBackground } from "@/components/LiquidBackground";
import { About, Contact, DebugPanel, Experience, GitHub, GooeyDefs, Hero, Projects, SiteFooter, Skills } from "@/components/Sections";
import { IntroScreen } from "@/components/IntroScreen";
import { markAppReady, useAppReady } from "@/lib/app-ready";
import { initPerfMode, measurePerf, pauseOffscreen } from "@/lib/perf";
import { resetToHome } from "@/lib/home-start";
import { Music } from "@/components/MusicSection";
import { Thoughts } from "@/components/ThoughtsSection";
import { Tools } from "@/components/ToolsSection";
import { resolveHash } from "@/lib/view-hash";
import { scrollToTarget } from "@/lib/scroll-to";
import { SCROLL_PAUSE_EVENT, SCROLL_RESUME_EVENT } from "@/lib/scroll-pause";
import { CategoryPull, type CategoryPullHandle } from "@/components/CategoryPull";
import { NextCategoryLink } from "@/components/NextCategoryLink";
import { travelDir } from "@/lib/category-pull";
import { followEnd } from "@/lib/follow-end";

// Default copy used for route metadata.
const c = defaultConfig.content;
// Keep this switch for a loader-free presentation.
const INTRO_ENABLED = true;
// Portfolio home route and its page metadata.
export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Drayspo" },
      { name: "description", content: c.tagline },
      { property: "og:title", content: "Drayspo" },
      { property: "og:description", content: c.tagline },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: () => (
    <ConfigProvider>
      <Page />
    </ConfigProvider>
  ),
});

// Maps each configurable section id to its component.
const MAP: Record<SectionId, () => React.JSX.Element> = { hero: Hero, about: About, experience: Experience, projects: Projects, github: GitHub, tools: Tools, music: Music, thoughts: Thoughts, skills: Skills, contact: Contact };

// Renders the active category view and owns the smooth-scroll controller.
function Page() {
  const { config, intensity } = useConfig();
  const ready = useAppReady();
  const categories = useMemo(() => resolveCategories(config), [config]);
  // The hash names the view; the counter makes a repeated hash still count as a navigation.
  const [nav, setNav] = useState({ hash: "", n: 0 });
  // A page load never resumes a previous scroll position.
  useLayoutEffect(() => { resetToHome(); }, []);
  useLayoutEffect(() => {
    const sync = () => setNav((s) => ({ hash: window.location.hash, n: s.n + 1 }));
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  const view = useMemo(() => resolveHash(nav.hash, categories), [nav.hash, categories]);
  const [shownId, setShownId] = useState(view.categoryId);
  // Motion is on only with a non-zero intensity and no reduced-motion preference.
  const [reduced, setReduced] = useState(false);
  const motion = ready && intensity > 0 && !reduced;
  const pull = useRef<CategoryPullHandle>(null);
  // Names the category a pull upwards should open at its end rather than its top.
  const landAtEnd = useRef<string | null>(null);
  // Repeats the landing of the latest switch, for the flood to call just before it reveals the view.
  const reland = useRef<(() => void) | null>(null);
  // Set by the phone menu when a category is picked in it: closes the menu once the flood has taken over.
  const menuHandoff = useRef<(() => void) | null>(null);
  // Swap views instantly without motion, otherwise under the cover of the liquid flood.
  useLayoutEffect(() => {
    if (view.categoryId === shownId) return;
    const next = view.categoryId;
    const overlay = pull.current;
    const handoff = menuHandoff.current;
    menuHandoff.current = null;
    if (!motion || !overlay) { setShownId(next); handoff?.(); return; }
    let live = true;
    const label = categories.find((category) => category.id === next)?.label ?? "";
    overlay.flood(travelDir(categories, shownId, next), label, () => { reland.current = null; if (live) setShownId(next); }, () => reland.current?.(),
      // The open menu is the same liquid, so the flood starts covered and the menu leaves once it shows.
      handoff ? { covered: true, onTakeover: handoff } : undefined);
    return () => { live = false; };
  }, [view.categoryId, shownId, motion]);
  // Position the viewport for each navigation once the right view is mounted.
  const opened = useRef(false);
  const lastShown = useRef(shownId);
  useEffect(() => {
    if (!ready || view.categoryId !== shownId) return;
    const switched = lastShown.current !== shownId;
    lastShown.current = shownId;
    const target = view.sectionId ? document.getElementById(view.sectionId) : null;
    const timers: ReturnType<typeof setTimeout>[] = [];
    let stopFollowing: (() => void) | undefined;
    if (!opened.current) {
      opened.current = true;
      resetToHome();
      if (target && !view.postId) scrollToTarget(target, false);
    } else if (switched && landAtEnd.current === shownId) {
      // Images can still grow the page after mount, so land at the end twice.
      const toEnd = () => scrollToTarget(document.documentElement.scrollHeight, false);
      toEnd();
      timers.push(setTimeout(toEnd, 150));
      stopFollowing = followEnd(toEnd);
      reland.current = toEnd;
    } else if (switched) {
      const toStart = () => scrollToTarget(target ?? 0, false);
      toStart();
      reland.current = toStart;
    }
    else if (!view.postId) scrollToTarget(target ?? 0, intensity > 0);
    landAtEnd.current = null;
    if (!switched) return;
    // New sections change the page height, so scroll-driven effects need fresh measurements.
    const refresh = () => {
      window.dispatchEvent(new Event("app:view-changed"));
      void import("gsap/ScrollTrigger").then(({ ScrollTrigger }) => ScrollTrigger.refresh());
    };
    timers.push(setTimeout(refresh, 400));
    return () => { stopFollowing?.(); timers.forEach(clearTimeout); };
  }, [ready, shownId, nav.n]);
  useLayoutEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => { setReduced(mq.matches); document.documentElement.classList.toggle("lq-motion", intensity > 0 && !mq.matches); };
    sync(); mq.addEventListener("change", sync);
    return () => { mq.removeEventListener("change", sync); document.documentElement.classList.remove("lq-motion"); };
  }, [intensity]);
  useEffect(() => { if (!INTRO_ENABLED) markAppReady(); }, []);
  // Keep every browser smooth: remembered lite mode first, then pause off-screen loops
  // and measure real frame times once the entrance has played.
  useLayoutEffect(() => { initPerfMode(); }, []);
  useEffect(() => { if (ready) measurePerf(); }, [ready]);
  useEffect(() => (ready ? pauseOffscreen() : undefined), [ready, shownId]);
  const smooth = intensity > 0 && config.animation.enableParallax;
  useEffect(() => {
    // Lenis smooths wheels; touch screens scroll natively, so it would only add a loop every frame.
    if (!smooth || window.matchMedia("(pointer: coarse)").matches) return;
    let lenis: { raf: (t: number) => void; destroy: () => void } | undefined;
    let raf = 0;
    (async () => {
      const Lenis = (await import("lenis")).default;
      const { ScrollTrigger } = await import("gsap/ScrollTrigger");
      const l = new Lenis({ lerp: 0.1 });
      const scrollToSection = (event: Event) => {
        if (!(event instanceof CustomEvent)) return;
        const detail = event.detail as { target?: HTMLElement | number; immediate?: boolean } | null;
        if (!detail || (typeof detail.target !== "number" && !(detail.target instanceof HTMLElement))) return;
        // Line measurement and loaded images can grow the page after setup.
        l.resize();
        l.scrollTo(detail.target, detail.immediate ? { immediate: true, force: true } : { duration: typeof detail.target === "number" ? 1.1 : 1.6 });
      };
      const viewChanged = () => l.resize();
      // A flood holds the page still while it covers the swap.
      const pause = () => l.stop();
      const resume = () => l.start();
      window.addEventListener(SCROLL_PAUSE_EVENT, pause);
      window.addEventListener(SCROLL_RESUME_EVENT, resume);
      window.addEventListener("app:scroll-to-section", scrollToSection);
      window.addEventListener("app:view-changed", viewChanged);
      const destroy = l.destroy.bind(l);
      l.destroy = () => { window.removeEventListener("app:scroll-to-section", scrollToSection); window.removeEventListener("app:view-changed", viewChanged); window.removeEventListener(SCROLL_PAUSE_EVENT, pause); window.removeEventListener(SCROLL_RESUME_EVENT, resume); destroy(); };
      l.on("scroll", ScrollTrigger.update);
      lenis = l;
      const loop = (t: number) => { l.raf(t); raf = requestAnimationFrame(loop); };
      raf = requestAnimationFrame(loop);
    })();
    return () => { cancelAnimationFrame(raf); lenis?.destroy(); };
  }, [smooth]);

  const shown = categories.find((category) => category.id === shownId);
  return (
    <>
      {INTRO_ENABLED && <IntroScreen />}
      <GooeyDefs />
      <LiquidBackground />
      <a href="#main" className="skip-link">Skip to content</a>
      <main id="main" className="category-stage relative z-10 mx-auto max-w-6xl px-5 md:px-10 overflow-x-clip">
        <div key={shownId ?? "none"} className="category-view">
          {shown?.sections.map((s) => { const C = MAP[s]; return <C key={s} />; })}
          <NextCategoryLink categories={categories} currentId={shownId} />
        </div>
      </main>
      <SiteFooter />
      <ThemeToggle />
      <SideNav categories={categories} activeId={view.categoryId} shownId={shownId} menuHandoff={menuHandoff} />
      <CategoryPull
        ref={pull} categories={categories} currentId={shownId} enabled={ready} motion={motion}
        onPull={(dir, target) => { landAtEnd.current = dir < 0 ? target.id : null; window.location.hash = target.id; }}
      />
      <DebugPanel />
    </>
  );
}
