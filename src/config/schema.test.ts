import { expect, it } from "vitest";
import json from "./default.json";
import { configSchema, resolveCategories, type Category, type SectionId } from "./schema";

it("keeps older configs valid with empty music and thoughts defaults", () => {
  const { music, thoughts, holo, ...olderContent } = json.content;
  const result = configSchema.parse({ ...json, content: olderContent });
  expect(result.content.music).toEqual({ playlistUrl: "", playlistName: "", nowPlayingUrl: "", nowPlaying: null });
  expect(result.content.thoughts).toEqual([]);
  expect(result.content.holo).toEqual({ photoUrl: "/dray-profile.png", cutout: false, label: "Drayspo · ID", stamp: "KY · 2025", credential: "BSc CS · CAPM" });
});

it("keeps configs without categories, tools or release valid", () => {
  const { categories, ...olderLayout } = json.layout;
  const { tools, ...olderContent } = json.content;
  const result = configSchema.parse({ ...json, layout: olderLayout, content: olderContent });
  expect(result.layout.categories.map((c) => c.id)).toEqual(["home", "work", "personal", "contact"]);
  expect(result.layout.categories[1]?.sections).toEqual(["projects", "github", "tools"]);
  expect(result.content.tools).toEqual([]);
  expect(result.release).toBeUndefined();
});

it("accepts a release with optional notes", () => {
  const result = configSchema.parse({ ...json, release: { version: "1.2.0", date: "2026-12-02" } });
  expect(result.release).toEqual({ version: "1.2.0", date: "2026-12-02" });
});

// Builds a config with the given section order, hidden sections and categories.
function layout(sectionOrder: SectionId[], hiddenSections: SectionId[], categories: Category[]) {
  return configSchema.parse({ ...json, layout: { sectionOrder, hiddenSections, categories } });
}

it("keeps a section listed in two categories only in the first", () => {
  const result = resolveCategories(layout(["hero", "about", "projects"], [], [
    { id: "a", label: "A", sections: ["hero", "about"] },
    { id: "b", label: "B", sections: ["about", "projects"] },
  ]));
  expect(result).toEqual([
    { id: "a", label: "A", sections: ["hero", "about"] },
    { id: "b", label: "B", sections: ["projects"] },
  ]);
});

it("appends a visible section with no category to the first category", () => {
  const result = resolveCategories(layout(["hero", "music", "projects"], [], [
    { id: "a", label: "A", sections: ["hero"] },
    { id: "b", label: "B", sections: ["projects"] },
  ]));
  expect(result[0]?.sections).toEqual(["hero", "music"]);
  expect(result[1]?.sections).toEqual(["projects"]);
});

it("leaves out hidden sections and drops categories left empty", () => {
  const result = resolveCategories(layout(["hero", "about", "music", "thoughts"], ["music", "thoughts"], [
    { id: "a", label: "A", sections: ["hero", "about"] },
    { id: "b", label: "B", sections: ["music", "thoughts"] },
  ]));
  expect(result).toEqual([{ id: "a", label: "A", sections: ["hero", "about"] }]);
});

it("orders sections by each category's own list", () => {
  const result = resolveCategories(layout(["hero", "about", "skills"], [], [
    { id: "a", label: "A", sections: ["skills", "hero", "about"] },
  ]));
  expect(result[0]?.sections).toEqual(["skills", "hero", "about"]);
});
