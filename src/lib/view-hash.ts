import type { Category, SectionId } from "@/config/schema";

// Where a URL hash points: a category view, optionally a section and a post inside it.
export type ViewTarget = { categoryId: string | null; sectionId: SectionId | null; postId: string | null };

// Resolves a URL hash to the category view it opens, falling back to the first category.
export function resolveHash(hash: string, categories: readonly Category[]): ViewTarget {
  const fallback: ViewTarget = { categoryId: categories[0]?.id ?? null, sectionId: null, postId: null };
  let raw = hash.replace(/^#/, "");
  try {
    raw = decodeURIComponent(raw);
  } catch {
    return fallback;
  }
  if (!raw) return fallback;
  if (raw.startsWith("thoughts/")) {
    const home = categories.find((c) => c.sections.includes("thoughts"));
    return home ? { categoryId: home.id, sectionId: "thoughts", postId: raw.slice("thoughts/".length) || null } : fallback;
  }
  const category = categories.find((c) => c.id === raw);
  if (category) return { categoryId: category.id, sectionId: null, postId: null };
  const owner = categories.find((c) => (c.sections as string[]).includes(raw));
  if (owner) return { categoryId: owner.id, sectionId: raw as SectionId, postId: null };
  return fallback;
}
