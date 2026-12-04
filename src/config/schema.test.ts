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
it("accepts an optional resume download filename and keeps older content valid", () => {
  expect(configSchema.parse({ ...json, content: { ...json.content, resumeFileName: "Dray McFarlane CV" } }).content.resumeFileName).toBe("Dray McFarlane CV");
  expect(configSchema.parse(json).content.resumeFileName).toBeUndefined();
});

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

it("does not show a section that is in no category", () => {
  const result = resolveCategories(layout(["hero", "music", "projects"], [], [
    { id: "a", label: "A", sections: ["hero"] },
    { id: "b", label: "B", sections: ["projects"] },
  ]));
  expect(result).toEqual([
    { id: "a", label: "A", sections: ["hero"] },
    { id: "b", label: "B", sections: ["projects"] },
  ]);
});

it("skips hidden categories and never shows their sections", () => {
  const result = resolveCategories(layout(["hero", "about", "music", "thoughts"], [], [
    { id: "a", label: "A", sections: ["hero", "about"] },
    { id: "b", label: "B", sections: ["music", "thoughts"], hidden: true },
    { id: "c", label: "C", sections: ["thoughts"], hidden: false },
  ]));
  expect(result.map((g) => g.id)).toEqual(["a", "c"]);
  expect(result.flatMap((g) => g.sections)).toEqual(["hero", "about", "thoughts"]);
  expect(result.flatMap((g) => g.sections)).not.toContain("music");
});

it("accepts tool groups, a tool's group and a hidden category", () => {
  const result = configSchema.parse({
    ...json,
    layout: { ...json.layout, categories: [{ id: "home", label: "Home", sections: ["hero"], hidden: true }] },
    content: { ...json.content, toolGroups: [{ id: "design", label: "Design" }], tools: [{ name: "Figma", url: "https://figma.com", group: "design" }] },
  });
  expect(result.content.toolGroups).toEqual([{ id: "design", label: "Design" }]);
  expect(result.content.tools[0]?.group).toBe("design");
  expect(result.layout.categories[0]?.hidden).toBe(true);
});

it("keeps configs without tool groups, groups or hidden flags valid", () => {
  const { toolGroups, ...olderContent } = json.content;
  const result = configSchema.parse({ ...json, content: { ...olderContent, tools: [{ name: "Figma", url: "https://figma.com" }] } });
  expect(result.content.toolGroups).toEqual([]);
  expect(result.content.tools[0]?.group).toBeUndefined();
  expect(result.layout.categories.every((c) => c.hidden === undefined)).toBe(true);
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
