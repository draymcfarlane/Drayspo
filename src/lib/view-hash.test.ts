import { describe, expect, it } from "vitest";
import json from "@/config/default.json";
import { DEFAULT_CATEGORIES, configSchema, resolveCategories } from "@/config/schema";
import { resolveHash } from "./view-hash";

describe("The URL hash picks the category view", () => {
  it("opens a category by its id", () => {
    expect(resolveHash("#work", DEFAULT_CATEGORIES)).toEqual({ categoryId: "work", sectionId: null, postId: null });
  });

  it("opens the category containing a section and targets that section", () => {
    expect(resolveHash("#experience", DEFAULT_CATEGORIES)).toEqual({ categoryId: "home", sectionId: "experience", postId: null });
    expect(resolveHash("#tools", DEFAULT_CATEGORIES)).toEqual({ categoryId: "work", sectionId: "tools", postId: null });
  });

  it("opens the Thoughts category and the post for a thought link", () => {
    expect(resolveHash("#thoughts/deep-work", DEFAULT_CATEGORIES)).toEqual({ categoryId: "personal", sectionId: "thoughts", postId: "deep-work" });
  });

  it("opens the first category for an unknown or empty hash", () => {
    expect(resolveHash("#nope", DEFAULT_CATEGORIES)).toEqual({ categoryId: "home", sectionId: null, postId: null });
    expect(resolveHash("", DEFAULT_CATEGORIES)).toEqual({ categoryId: "home", sectionId: null, postId: null });
  });

  it("opens the first category for a hash naming a hidden category", () => {
    const hidden = DEFAULT_CATEGORIES.map((c) => (c.id === "work" ? { ...c, hidden: true } : c));
    const shown = resolveCategories(configSchema.parse({ ...json, layout: { ...json.layout, categories: hidden } }));
    expect(resolveHash("#work", shown)).toEqual({ categoryId: "home", sectionId: null, postId: null });
    expect(resolveHash("#projects", shown)).toEqual({ categoryId: "home", sectionId: null, postId: null });
    expect(resolveHash("#experience", shown)).toEqual({ categoryId: "home", sectionId: "experience", postId: null });
  });
});
