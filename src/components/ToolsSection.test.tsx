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

it("prefers the note over the host and uses the icon when given", () => {
  const { container } = render(<ToolsGrid tools={[{ name: "Figma", url: "https://figma.com", icon: "/figma.png", note: "Design" }]} />);
  expect(screen.getByText("Design")).toBeDefined();
  expect(container.querySelector("img")?.getAttribute("loading")).toBe("lazy");
  expect(screen.queryByTestId("tool-tile")).toBeNull();
});
