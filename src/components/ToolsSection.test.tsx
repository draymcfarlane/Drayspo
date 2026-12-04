import { render, screen } from "@testing-library/react";
import { beforeAll, expect, it, vi } from "vitest";
import { ToolsGrid } from "./ToolsSection";

beforeAll(() => {
  // jsdom has no viewport observers; the entrance primitives only need the constructor.
  vi.stubGlobal("IntersectionObserver", class { observe() {} unobserve() {} disconnect() {} });
});

it("renders nothing when there are no tools", () => {
  const { container } = render(<ToolsGrid tools={[]} />);
  expect(container.innerHTML).toBe("");
});

it("shows a letter tile and the bare host when a tool has no icon or note", () => {
  const { container } = render(<ToolsGrid tools={[{ name: "figma", url: "https://www.figma.com/files" }]} />);
  expect(screen.getByTestId("tool-tile").textContent).toBe("F");
  expect(container.querySelector("img")).toBeNull();
  expect(screen.getByText("figma.com")).toBeDefined();
  const link = container.querySelector("a");
  expect(link?.getAttribute("href")).toBe("https://www.figma.com/files");
  expect(link?.getAttribute("target")).toBe("_blank");
  expect(link?.getAttribute("rel")).toBe("noopener noreferrer");
});

it("shows the whole note with no clamp, the host chip, and the icon when given", () => {
  const note = "Where every layout starts before it reaches code. ".repeat(8).trim();
  const { container } = render(<ToolsGrid tools={[{ name: "Figma", url: "https://www.figma.com/files", icon: "/figma.png", note }]} />);
  const shown = container.querySelector(".tool-note");
  expect(shown?.textContent).toBe(note);
  expect(shown?.className).not.toMatch(/clamp/);
  expect(container.querySelector(".tool-chip")?.textContent).toBe("figma.com");
  expect(container.querySelector("img")?.getAttribute("loading")).toBe("lazy");
  expect(screen.queryByTestId("tool-tile")).toBeNull();
});

it("puts nothing under the name when a tool has no note", () => {
  const { container } = render(<ToolsGrid tools={[{ name: "Figma", url: "https://figma.com" }]} />);
  expect(container.querySelector(".tool-note")).toBeNull();
});

const GROUPS = [{ id: "build", label: "Build" }, { id: "design", label: "Design" }, { id: "empty", label: "Empty" }];

it("renders group headings in group order with Other last", () => {
  const { container } = render(
    <ToolsGrid
      groups={GROUPS}
      tools={[
        { name: "Loose", url: "https://loose.dev" },
        { name: "Figma", url: "https://figma.com", group: "design" },
        { name: "Stray", url: "https://stray.dev", group: "nope" },
        { name: "Vite", url: "https://vite.dev", group: "build" },
      ]}
    />,
  );
  const headings = Array.from(container.querySelectorAll("h3"));
  expect(headings.map((h) => h.textContent)).toEqual(["Build", "Design", "Other"]);
  const names = (h: Element | undefined) => Array.from(h?.parentElement?.querySelectorAll(".tool-name") ?? []).map((n) => n.textContent);
  expect(names(headings[0])).toEqual(["Vite"]);
  expect(names(headings[1])).toEqual(["Figma"]);
  expect(names(headings[2])).toEqual(["Loose", "Stray"]);
});

it("renders one grid with no headings when no tool uses a group", () => {
  const { container } = render(
    <ToolsGrid groups={GROUPS} tools={[{ name: "Figma", url: "https://figma.com" }, { name: "Stray", url: "https://stray.dev", group: "nope" }]} />,
  );
  expect(container.querySelectorAll("h3").length).toBe(0);
  expect(container.querySelectorAll("ul").length).toBe(1);
  expect(container.querySelectorAll(".tool-name").length).toBe(2);
});
