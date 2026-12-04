import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";
import type { Category } from "@/config/schema";
import { markAppReady } from "@/lib/app-ready";
import { SideNav } from "./SideNav";

vi.mock("@/components/GooIndicator", () => ({ GooIndicator: () => null }));

const CATEGORIES: Category[] = [
  { id: "home", label: "Home", sections: ["hero", "about", "skills"] },
  { id: "work", label: "Work", sections: ["projects"] },
  { id: "contact", label: "Contact", sections: ["contact"] },
];
const PHONE = "(max-width: 47.999rem)", REDUCED = "(prefers-reduced-motion: reduce)";

// Answers media queries from the given set of matching ones.
function media(...matching: string[]) {
  window.matchMedia = ((query: string) => ({
    matches: matching.includes(query), media: query, onchange: null,
    addListener: () => {}, removeListener: () => {}, addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => false,
  })) as typeof window.matchMedia;
}
const renderNav = () => render(<><main id="main">Page</main><SideNav categories={CATEGORIES} activeId="home" shownId="home" /></>);
const burger = () => screen.getByRole("button", { name: /section menu/ });

beforeAll(() => {
  vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} });
  // The intro is over, so only the reduced-motion preference decides whether the menu animates.
  markAppReady();
});
beforeEach(() => { window.location.hash = ""; });
afterEach(() => { media(); });

it("opens from the burger on phones, listing every category and the current one's sections", () => {
  media(PHONE, REDUCED);
  renderNav();
  expect(document.getElementById("site-menu")).not.toBeVisible();
  fireEvent.click(burger());
  const menu = screen.getByRole("navigation", { name: "Site menu" });
  expect(burger().getAttribute("aria-expanded")).toBe("true");
  expect(burger().getAttribute("aria-controls")).toBe(menu.id);
  expect(within(menu).getAllByRole("link").filter((a) => a.classList.contains("site-menu-category")).map((a) => a.textContent)).toEqual(["Home", "Work", "Contact"]);
  const current = within(menu).getByRole("link", { name: "Home", current: "page" });
  expect(document.activeElement).toBe(current);
  const sections = within(within(menu).getByRole("list", { name: "Home sections" })).getAllByRole("link");
  expect(sections.map((a) => a.textContent)).toEqual(["Home", "About", "Skills"]);
  expect(sections.map((a) => a.getAttribute("aria-current"))).toEqual(["location", null, null]);
  // The page behind cannot be reached while the menu is open.
  expect(document.getElementById("main")?.hasAttribute("inert")).toBe(true);
});

it("closes on Escape and returns focus to the burger", () => {
  media(PHONE, REDUCED);
  renderNav();
  fireEvent.click(burger());
  fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });
  expect(document.getElementById("site-menu")).not.toBeVisible();
  expect(burger().getAttribute("aria-expanded")).toBe("false");
  expect(document.activeElement).toBe(burger());
  expect(document.getElementById("main")?.hasAttribute("inert")).toBe(false);
});

it("keeps Tab inside the menu", () => {
  media(PHONE, REDUCED);
  renderNav();
  fireEvent.click(burger());
  const menu = screen.getByRole("navigation", { name: "Site menu" });
  burger().focus();
  fireEvent.keyDown(burger(), { key: "Tab" });
  expect(document.activeElement).toBe(within(menu).getAllByRole("link")[0]);
  fireEvent.keyDown(document.activeElement ?? document.body, { key: "Tab", shiftKey: true });
  expect(document.activeElement).toBe(burger());
});

it("changes the hash and closes when another category is tapped", () => {
  media(PHONE, REDUCED);
  renderNav();
  fireEvent.click(burger());
  fireEvent.click(within(screen.getByRole("navigation", { name: "Site menu" })).getByRole("link", { name: "Work" }));
  expect(window.location.hash).toBe("#work");
  expect(document.getElementById("site-menu")).not.toBeVisible();
});

it("is not rendered from 48rem up, where the side nav stays as it was", () => {
  media();
  const { container } = renderNav();
  expect(container.querySelector(".site-menu")).toBeNull();
  const nav = screen.getByRole("navigation", { name: "Quick links" });
  expect(nav.hasAttribute("inert")).toBe(false);
  expect(within(nav).getAllByRole("link").filter((a) => a.classList.contains("nav-bubble")).map((a) => a.textContent)).toEqual(["Home", "Work", "Contact"]);
  expect(nav.querySelector(".nav-sections")).not.toBeNull();
});

it("opens and closes at once, with no liquid, when motion is reduced", () => {
  media(PHONE, REDUCED);
  const { container } = renderNav();
  fireEvent.click(burger());
  const menu = screen.getByRole("navigation", { name: "Site menu" });
  expect(menu.dataset["phase"]).toBe("open");
  expect(menu.dataset["motion"]).toBe("false");
  expect(container.querySelector(".site-menu-liquid")).toBeNull();
  fireEvent.click(burger());
  expect(menu.dataset["phase"]).toBe("closed");
  expect(menu).not.toBeVisible();
});

it("pours the liquid in first and drains it on close when motion is on", () => {
  vi.useFakeTimers();
  media(PHONE);
  const { container } = renderNav();
  fireEvent.click(burger());
  const menu = screen.getByRole("navigation", { name: "Site menu" });
  expect(menu.dataset["phase"]).toBe("opening");
  expect(container.querySelector(".site-menu-liquid path")?.getAttribute("d")).toMatch(/^M/);
  act(() => { vi.advanceTimersByTime(600); });
  expect(menu.dataset["phase"]).toBe("open");
  fireEvent.click(burger());
  expect(menu.dataset["phase"]).toBe("closing");
  expect(menu).toBeVisible();
  act(() => { vi.advanceTimersByTime(800); });
  expect(menu.dataset["phase"]).toBe("closed");
  expect(menu).not.toBeVisible();
  vi.useRealTimers();
});
