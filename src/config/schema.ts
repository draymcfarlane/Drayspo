import { z } from "zod";

// Validates three or six digit hex colors.
const hex = z.string().regex(/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/);
// Every section the page knows how to render.
export const SECTION_IDS = [
  "hero",
  "about",
  "experience",
  "projects",
  "github",
  "tools",
  "music",
  "thoughts",
  "skills",
  "contact",
] as const;
const section = z.enum(SECTION_IDS);
// Section id type shared by the schema and its helpers.
export type SectionId = (typeof SECTION_IDS)[number];
// A named group of sections shown together as one view.
export type Category = { id: string; label: string; sections: SectionId[]; hidden?: boolean };
// Grouping used when a config does not define its own categories.
export const DEFAULT_CATEGORIES: Category[] = [
  { id: "home", label: "Home", sections: ["hero", "about", "experience", "skills"] },
  { id: "work", label: "Work", sections: ["projects", "github", "tools"] },
  { id: "personal", label: "Personal", sections: ["music", "thoughts"] },
  { id: "contact", label: "Contact", sections: ["contact"] },
];

// Schema for the site config; optional fields keep older configs valid.
export const configSchema = z.object({
  version: z.number(),
  theme: z.object({
    colors: z.object({ primary: hex, secondary: hex, accent: hex, background: hex, text: hex }),
    fonts: z.object({ heading: z.string().min(1), body: z.string().min(1) }),
    mode: z.enum(["dark", "light"]),
  }),
  animation: z.object({
    intensity: z.number().min(0).max(1),
    blobSpeed: z.number().min(0).max(5),
    blobCount: z.number().int().min(1).max(8),
    enableCursorEffects: z.boolean(),
    enableParallax: z.boolean(),
  }),
  layout: z.object({
    sectionOrder: z.array(section),
    hiddenSections: z.array(section),
    categories: z
      .array(z.object({ id: z.string(), label: z.string(), sections: z.array(section), hidden: z.boolean().optional() }))
      .default(DEFAULT_CATEGORIES),
  }),
  content: z.object({
    name: z.string(),
    title: z.string(),
    tagline: z.string(),
    brand: z.object({ strong: z.string(), tail: z.string() }).optional(),
    holo: z
      .object({
        photoUrl: z.string().default("/dray-profile.png"),
        cutout: z.boolean().default(false),
        label: z.string().default("Drayspo · ID"),
        stamp: z.string().default("KY · 2025"),
        credential: z.string().default("BSc CS · CAPM"),
      })
      .default({
        photoUrl: "/dray-profile.png",
        cutout: false,
        label: "Drayspo · ID",
        stamp: "KY · 2025",
        credential: "BSc CS · CAPM",
      }),
    music: z
      .object({
        playlistUrl: z.string().default(""),
        playlistName: z.string().default(""),
        nowPlayingUrl: z.string().default(""),
        nowPlaying: z
          .object({
            isPlaying: z.boolean(),
            title: z.string(),
            artist: z.string(),
            album: z.string().optional(),
            artworkUrl: z.string().optional(),
            url: z.string().optional(),
            updatedAt: z.string().optional(),
          })
          .nullable()
          .default(null),
      })
      .default({ playlistUrl: "", playlistName: "", nowPlayingUrl: "", nowPlaying: null }),
    thoughts: z
      .array(
        z.object({
          id: z.string(),
          title: z.string(),
          date: z.string(),
          excerpt: z.string(),
          body: z.string(),
          tags: z.array(z.string()).optional(),
          readMinutes: z.number().positive().optional(),
        }),
      )
      .default([]),
    tools: z
      .array(
        z.object({
          name: z.string(),
          url: z.string(),
          icon: z.string().optional(),
          note: z.string().optional(),
          group: z.string().optional(),
        }),
      )
      .default([]),
    toolGroups: z.array(z.object({ id: z.string(), label: z.string() })).default([]),
    location: z.string(),
    email: z.string(),
    links: z.array(z.object({ label: z.string(), url: z.string() })),
    resumeFileName: z.string().optional(),
    about: z.string(),
    experience: z.array(
      z.object({
        company: z.string(),
        role: z.string(),
        start: z.string(),
        end: z.string(),
        highlights: z.array(z.string()),
      }),
    ),
    projects: z.array(
      z.object({
        name: z.string(),
        description: z.string(),
        tech: z.array(z.string()),
        url: z.string(),
        repo: z.string(),
      }),
    ),
    skills: z.array(z.object({ category: z.string(), items: z.array(z.string()) })),
  }),
  polling: z.object({ intervalSeconds: z.number().min(5).max(3600) }),
  release: z
    .object({ version: z.string(), date: z.string(), notes: z.string().optional() })
    .optional(),
});

// Parsed site config type.
export type SiteConfig = z.infer<typeof configSchema>;

// Resolves the ordered list of enabled sections.
export function visibleSections(c: SiteConfig): SectionId[] {
  const seen = new Set<SectionId>();
  return c.layout.sectionOrder.filter((s) => {
    if (seen.has(s) || c.layout.hiddenSections.includes(s)) return false;
    seen.add(s);
    return true;
  });
}

// Groups the visible sections into the shown categories; hidden categories and uncategorised sections are left out.
export function resolveCategories(c: SiteConfig): Category[] {
  const visible = visibleSections(c);
  const placed = new Set<SectionId>();
  const groups: Category[] = [];
  for (const category of c.layout.categories) {
    // A hidden category takes its sections off the page without claiming them.
    if (category.hidden) continue;
    const sections = category.sections.filter((s) => {
      if (placed.has(s) || !visible.includes(s)) return false;
      placed.add(s);
      return true;
    });
    if (sections.length > 0) groups.push({ id: category.id, label: category.label, sections });
  }
  return groups;
}

// Finds the resume link among the configured contact links.
export function findResumeLink(c: SiteConfig) {
  return c.content.links.find((l) => /resume|cv|pdf/i.test(l.label) || /\.pdf($|\?)/i.test(l.url));
}
