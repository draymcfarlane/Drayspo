import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import type { Category } from "@/config/schema";
import { NextCategoryLink } from "./NextCategoryLink";

const CATEGORIES: Category[] = [
  { id: "home", label: "Home", sections: ["hero"] },
  { id: "work", label: "Work", sections: ["projects"] },
  { id: "personal", label: "Personal", sections: ["music"] },
];

it("shows the next category's label and links to it", () => {
  render(<NextCategoryLink categories={CATEGORIES} currentId="work" />);
  const link = screen.getByRole("link");
  expect(link.textContent).toBe("Next: Personal");
  expect(link.getAttribute("href")).toBe("#personal");
});

it("is absent on the last category", () => {
  const { container } = render(<NextCategoryLink categories={CATEGORIES} currentId="personal" />);
  expect(container.innerHTML).toBe("");
});
