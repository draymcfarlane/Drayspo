# Drayspo v1.0: tool groups, Add many, icons, shortcuts, new sidebar, clearer categories

Date: 2026-12-03 · Status: design approved in chat (mockups), waiting for approval of this write-up
Mockups: https://claude.ai/artifact/S6mwH36mY1spZvvxCNiVWt (pages "Tools & nav options" and "Studio sidebar & Tools tab")
Builds on: `2026-12-02-categories-tools-versioning-design.md`

## Why
Dray is filling the Tools section with ~35 tools. With that many, the section needs groups, Studio needs a way to add them all at once, and icons have to work. While using Studio 1.1.0 he also found three problems: copy and paste don't work, some icons don't show, and the Categories tab doesn't make clear how to add, hide or remove sections. He also wants the Studio sidebar redesigned and release numbers like v1.0 instead of v1.1.0.

Goals: everything below works in Studio and on drayspo.com, and the first real releases are Studio v1.0 and site v1.0.
Non-goals: custom sections built from blocks. That's v2.0, captured in the Project as `ideas/v2.0-section-builder.md`.
Anti-goals: anything that loses content. Taking a section off the site or deleting a group never deletes what Dray wrote.

## Decisions already made (Dray, in chat)
- Tools on the site: **B, note cards**, with a heading per group.
- Site navigation: **Nav A**. Category pills stay in place; the active category's sections are listed beside its pill, joined by a line with a dot on the current one.
- Studio Tools tab and Add many: as mocked up. A grouped list, a Group picker, an icon preview with Refresh and Choose file, and an "Add many…" dialog with a preview.
- Studio sidebar: **B's folding categories without icons, plus A's Settings block** (pinned at the bottom, icons on the three rows, version card).
- Categories tab: as mocked up (columns, Shown/Hidden, Not on the site, + Add section, site menu preview).
- Groups are Dray's own: create, rename, reorder, delete.
- Releases use two numbers: v1.0, v1.1, v2.0.

## Calls I made (Dray can still change them)
1. **"Other" group:** tools with no group are listed last under "Other", but only when at least one group exists. With no groups, the site shows one grid as today.
2. **Studio restarts at v1.0.** Installed Studio 1.1.0 only understands three-number versions, so it will never see v1.0. Dray reinstalls once with `install-studio.bat`, and auto-updates work from then on. New Studio and the installer ignore the old `studio-v1.0.0` and `studio-v1.1.0` releases. Dray can delete those on GitHub whenever he likes.
3. **Publish suggests the next minor number** (v1.0 → v1.1). Dray types v2.0 for a big change. The reason line still says whether the site's code changed or only content.
4. **Icon fallback order:** icons named on the page (largest PNG or apple-touch first, then SVG, then ICO), then `/favicon.ico`, then Google's favicon service (`https://www.google.com/s2/favicons?domain=<host>&sz=128`). Studio identifies itself as a normal browser.
5. **Icons are saved as PNG:** ICO, JPG, WebP and GIF become PNG. ICO keeps its largest image; anything over 256×256 is scaled down; transparency is kept. SVG is kept as SVG. Pillow becomes a runtime dependency.
6. **Ctrl+S saves the draft to GitHub.** Fields get a right-click menu with Cut, Copy, Paste and Select all.
7. **Bulk icon downloads don't block Studio.** They run one at a time in their own job, with progress in Activity. Save draft and Publish wait for them to finish; the button says "Waiting for icons…".

## Approaches considered
- **Groups:** (a) groups as a separate ordered list, `toolGroups [{id,label}]`, with each tool naming a group id, **chosen** because renaming a group touches nothing else and the order is explicit; (b) each tool carries a group label and the order comes from first appearance, which makes renames and reordering clumsy.
- **Add many separators:** one per line, `Name = Link = Description = Group`, where `|` or a tab can replace `=`, **chosen**; CSV was rejected because descriptions contain commas.
- **Copy and paste fix:** (a) fix the cause and also bind the keys by key code, **chosen**; (b) only add new bindings, which would leave the list stealing the selection.
- **Sidebar drawing:** custom drawn on a Tk Canvas row by row, **chosen** for rounded highlights and the guide line; plain `tk.Button` rows can't draw either.
- **Off-site sections:** (a) sections in no category, kept in `hiddenSections`, **chosen** because the site already ignores them and Studio won't mistake them for new sections; (b) a new `removedSections` list, which needs a site change for no gain.

## 1. Versions: two numbers
- `versioning.py`: versions are `X.Y`, with an optional leading `v`. `parse` and `fmt` handle two parts; `bump(v,"minor")` gives `X.(Y+1)` and `bump(v,"major")` gives `(X+1).0`. `latest()` ignores tags that aren't two-part. `suggest_site_version(None, …)` returns `"1.0"`, and after that the next minor. `validate_new` explains "Use a version like 1.2". CHANGELOG headings become `## v1.0`.
- `tools/studio/VERSION` = `1.0`. CHANGELOG gets one `## v1.0 — 2026-12-03` entry covering everything; the 1.0.0 and 1.1.0 entries go.
- `updater`: only two-part `studio-v` releases count. `install-studio.ps1` does the same: it only considers tags matching `^studio-v\d+\.\d+$`.
- `release-studio.yml`: reads a two-part VERSION, tags `studio-vX.Y`, and publishes the asset `DrayspoStudio-X.Y-win64.zip`.
- `publish.yml`: the Test step stays before "Apply published content" (the fix made earlier today). The version check becomes `^[0-9]+\.[0-9]+$`, and the release tag is `site-vX.Y`. Dray saves this file by hand, because it's in `.github/workflows`.

## 2. Tool groups
- **Schema** (site `schema.ts`; Studio keeps the same shape):
  - `content.toolGroups: [{ id: string, label: string }]`, default `[]`.
  - `content.tools[].group?: string`, a group id.
  - A tool whose group id isn't in `toolGroups` counts as ungrouped.
- **Site:**
  - With no groups in use, one grid as today.
  - Otherwise, a small heading per group (in `toolGroups` order, skipping empty groups), each with its own grid. Ungrouped tools go last under "Other".
  - Cards are design B: icon 56px, a site-name chip with an arrow, the name, and the full note (clamped at three lines).
  - The section's heading "Tools I use" is unchanged.
- **Studio Tools tab:**
  - The list shows tools under folding group headers, each with a count and a ⋯ menu: Rename, Move up, Move down, Delete group. Deleting a group leaves its tools ungrouped; nothing is deleted.
  - Under the list: **+ New group**, Delete, ↑, ↓. ↑ and ↓ move a tool within its group. The blank "Add" button goes, which fixes empty tools being published.
  - The form gets a **Group** picker listing the groups, "No group" and "New group…".
  - Group ids are slugs of the label and are never reused.

## 3. Add many
- An **"Add many…"** button next to + Add tool opens the dialog.
- **Input:** one tool per line, in the order Name, Link, Description, Group. The separator is detected per line, in this order of preference: tab, `|`, then ` = ` or `=`. Only the name and link are needed. A line that is only a link is fine too: the name then comes from the page title, as with + Add tool.
- **Links:**
  - A link is `http(s)://…` or a bare domain such as `docker.com/…`.
  - With ` = ` (spaces around it), links containing `=` work. With a bare `=`, the link ends at the next `=`.
- **Preview** lists every line as one of:
  - ✓ to add, marked NEW when its group will be created;
  - "Already in your list", which is skipped (same host and path, ignoring http/https, `www.` and a trailing `/`, against your list and earlier lines);
  - "Line N: no link found", which is left out.
  - A footer counts each kind, and the button reads "Add N tools".
- **Groups** are matched by label, ignoring case. Unknown labels are created in the order they first appear.
- **On add:** tools are appended at the end of their group, then icons are fetched (call 7).

## 4. Icons
- `tool_icons.fetch_icon` follows call 4. Each candidate must decode as an image (`sniff` plus Pillow). If the best result is smaller than 48px, Studio also tries the Google 128px icon and keeps the bigger one.
- `store_icon` stores PNG (call 5). The returned URL is `/media/tools/<slug>.png?v=<hash8>`.
- The Studio preview draws any raster icon through Pillow at 64×64, so icons already stored as ICO show too. An SVG shows a tile with "SVG", and the info line says it shows on the site. The info line reads, for example, "64×64 PNG · 6 KB".
- Refresh icon re-fetches the icon and replaces the old file.

## 5. Shortcuts
- **Cause:** every key release in a ListEditor field rewrites that row in the left list and reselects it. The list exports its selection, which clears the field's selection. So Ctrl+A selects all and releasing A wipes it, and Ctrl+C then copies nothing.
- **Fix:**
  - Every Listbox gets `exportselection=False`.
  - `_changed` ignores keys that change no text (modifiers, arrows, Ctrl combos without text change), and only rewrites the list row when its label actually changed.
- **Class-level bindings** for Entry, TEntry, Text, TCombobox and TSpinbox. They match on Windows key codes with Control held, so they work with any keyboard layout or Caps Lock:
  - Ctrl+A selects all.
  - Ctrl+C, X and V copy, cut and paste.
  - Ctrl+Z undoes (Text, plus a simple per-field undo for entries).
  - Ctrl+Y redoes in Text.
- A right-click menu on those fields offers Cut, Copy, Paste and Select all.
- Ctrl+S anywhere triggers Save draft to GitHub. If Studio is busy, it shows the usual "Still working" message.

## 6. Sidebar (Studio)
- **Drawn on a Canvas** in a scrollable frame (the mouse wheel works), 240px wide.
- **Category rows:** a chevron, the label and a section count. A click folds or unfolds the category. A category folds only when you click it. The fold state is saved in `state.json`.
- **Section rows:**
  - Indented, with a 1px guide line.
  - The current tab gets a rounded purple highlight (`rgba(124,58,237,.22)` on `#16131F`), white semibold text, and a glowing dot on the guide line.
  - GitHub carries an AUTO chip. Tools shows its count.
  - Hidden sections are dimmed, with "hidden" after the name.
  - A hidden category is dimmed with a "hidden" tag.
- **"Not on the site"** is a folding group, collapsed by default, shown only when a section is off the site.
- **Settings block** pinned at the bottom: a divider, a SETTINGS label, then Categories, Resume and Advanced with icons from the Windows icon font (Segoe Fluent Icons, else Segoe MDL2 Assets, else no icon). Below it, the version card: a status dot, "Studio v1.0 · up to date" and "Check". The update card still appears above it when an update is available.

## 7. Categories (Studio and site)
- **Data:**
  - `layout.categories[].hidden?: boolean`.
  - A section that is in no category is **off the site**. Studio keeps it in `hiddenSections`, so it is never mistaken for a new section.
  - `normalize` no longer pushes loose sections into the first category. Loose known sections become off the site, and are added to `hiddenSections`.
  - `sectionOrder` is the flattened categories, as today.
- **Studio Categories tab** (mockup):
  - A "Site menu" preview of the shown, non-empty categories.
  - One column per category: label, `drayspo.com/#id`, a HIDDEN tag when hidden, and a ⋯ menu with Rename, Hide/Show, Move left, Move right and Delete…
  - Section rows: a Shown/Hidden switch, plus a ⋯ menu with Move up, Move down, Move to ▸ and Take off the site.
  - **+ Add section** lists off-site sections ("Add here") and sections from other categories ("Move here").
  - A "Not on the site" column. **+ New category**.
  - **Delete…** asks where the category's sections go: any other category, or Not on the site.
  - The last shown category can't be hidden or deleted.
- **Site:** `resolveCategories` leaves out hidden categories and never shows their sections; unassigned sections are not pushed into the first category any more. A hash naming a hidden category falls back to the first category. Categories with no visible sections are dropped (as today).

## 8. Site navigation (Nav A)
- Category pills have equal width (104px), 13px text, the active one filled with the goo indicator as today. The pills never move when the category changes.
- The active category's sections show as a right-aligned list to the left of its pill, vertically centred on it, at 13px. The list is joined to the pill by a short line and a 2px track, with the goo-coloured dot beside the current section. It only shows when the category has more than one section, as today.
- From the `md` breakpoint (768px) up, page content keeps a right gutter wide enough that the list never covers it.
- On phones, the burger menu is unchanged: pills, with the active category's sections listed under its pill.

## 8b. Installer (Dray chose A: one setup file with everything inside)
- `release-studio.yml` also builds `DrayspoStudio-X.Y-setup.exe` with Inno Setup 6 (`iscc`, installed with Chocolatey if the runner lacks it) from `tools/studio/installer/studio.iss`. It's attached to the release next to the zip and the zip's `.sha256`. The zip stays, because Studio's own updater uses it.
- Per-user install, so Windows asks for no admin permission (`PrivilegesRequired=lowest`), into `{localappdata}\Programs\Drayspo Studio`, the folder Studio's updater already uses. Pages: Welcome, then Tasks, then Install, then Finish.
- Tasks, all ticked by default:
  - Desktop shortcut.
  - "Also install Git and Bun so Preview draft works". For each tool not found on PATH or in its usual folder, this runs `winget install --id Git.Git` or `--id Oven-sh.Bun` with `-e --silent --accept-package-agreements --accept-source-agreements --scope user`, showing its progress on the Installing page. A failure shows a note on the Finish page and doesn't stop Studio's install.
- Start menu shortcut, Apps & Features entry, an uninstaller that removes the install folder but never touches `%USERPROFILE%\.drayspo-studio` (your settings and drafts), and a Finish page checkbox "Launch Drayspo Studio".
- Setup refuses to run while DrayspoStudio.exe is open (`AppMutex` is set by Studio at start-up: `DrayspoStudioRunning`). An install over an existing one replaces Studio's files and keeps `_previous` and settings.
- `install-studio.bat` and `install-studio.ps1` are removed. The README says to download the setup file from the latest Studio release.
- Not code-signed: Windows SmartScreen shows "Windows protected your PC" once per downloaded file (More info → Run anyway).

## 9. Testing
- **Studio:** pytest under Xvfb, as now. New and changed tests cover:
  - two-part versioning;
  - Add many parsing (separators, `=` inside links, duplicates, missing link, new groups);
  - group operations;
  - PNG conversion (an ICO with several sizes keeps the largest; transparency kept);
  - the fetch fallback order, with a fake session;
  - shortcuts: the selection survives `_changed`, and keycode bindings fire with Caps Lock;
  - the sidebar model (fold state, off-site group, hidden category);
  - categories `normalize` with off-site and hidden;
  - the workflows (step order, version regex).
- **Site:** schema tests for `toolGroups`, `group` and `hidden`; `resolveCategories` with hidden and unassigned categories; a ToolsSection grouping test.
- **Lovable:** the site changes go to Lovable as one prompt, then get a diff review and `bun run test`.

## Rollout
1. Lovable makes the site changes (schema, Tools B with groups, Nav A, hidden categories).
2. Studio changes are committed on Dray's PC and pushed. Dray saves `publish.yml` and `release-studio.yml` by hand, as before. The installer script isn't a workflow file, so it is pushed normally.
3. `release-studio.yml` builds Studio v1.0 and its setup file. Dray runs `DrayspoStudio-1.0-setup.exe` once.
4. Dray publishes from Studio. The first site release is v1.0.

## Left to the builder
Exact spacing and colours not given here, Canvas drawing details, the wording of small messages, and how the per-field undo is stored.
