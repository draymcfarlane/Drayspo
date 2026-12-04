import { render } from "@testing-library/react";
import { beforeAll, expect, it, vi } from "vitest";
import { SideNav } from "./SideNav";

vi.mock("@/components/GooIndicator", () => ({ GooIndicator: () => null }));

beforeAll(() => {
  vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} });
});

it("assigns the staggered bob delay to each nav item rather than its pill", () => {
  vi.spyOn(document.documentElement, "scrollHeight", "get").mockReturnValue(1800);
  const { container } = render(<SideNav categories={[
    { id: "home", label: "Home", sections: ["hero", "about"] },
    { id: "work", label: "Work", sections: ["projects"] },
    { id: "personal", label: "Personal", sections: ["music"] },
  ]} activeId="home" shownId="home" />);
  const items = Array.from(container.querySelectorAll<HTMLElement>(".nav-item"));
  expect(items.map((item) => item.style.getPropertyValue("--bob-delay"))).toEqual(["0s", "-0.35s", "-0.7s"]);
  for (const item of items) {
    expect(item.querySelector<HTMLElement>(".nav-bubble")?.style.getPropertyValue("--bob-delay")).toBe("");
  }
  expect(container.querySelector(".nav-sections")?.parentElement).toBe(items[0]);
  vi.restoreAllMocks();
});