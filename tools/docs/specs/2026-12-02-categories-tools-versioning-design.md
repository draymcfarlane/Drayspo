# Categories, Tools, versioning and the Studio app: design

Date: 2026-12-02 · Owner: Dray McFarlane · Status: draft for approval
Mockups: https://claude.ai/artifact/S6mwH36mY1spZvvxCNiVWt

## Why

- **Nav:** drayspo.com's side nav is 9 flat pills and keeps growing. Dray wants it small, with sections grouped into categories he can create himself, and each category showing only its own sections on the page.
- **Studio's sidebar:** it should be organized by those same categories, so Studio matches the site.
- **Tools:** a place on the site for the tools Dray uses. He adds a link in Studio, the tool's own icon becomes the card's logo, and clicking the card opens the link.
- **Versions:** neither the site nor Studio has version numbers today (the repo has no tags or releases). Dray wants numbered releases for both.
- **Studio as an app:** Studio should be a proper `.exe` with an animated splash screen while it loads. It should update itself from GitHub with a launcher-style "A new version is ready" screen, modelled on the WipEout Omega Collection launcher he showed.
- **Cleanup:** tidy the nav and Studio's layout, and remove leftover setup files from `tools/studio`.

## Goals

1. **Category nav on the site.** The nav shows only categories. Picking one swaps the page to that category's sections, and the active category lists its sections under it.
2. **Dynamic categories.** In Studio, Dray creates, renames, reorders and deletes categories, and chooses which sections fall under each. Every current section can be placed: Hero, About, Experience, Projects, GitHub, Tools, Music, Thoughts, Skills and Contact. The site nav and Studio's sidebar both follow those categories.
3. **Tools section.** Tools are managed in a Studio tab. Studio fetches each icon once and publishes it with the content.
4. **Site releases.** Every Publish has a version (`site-v1.3.0`). Studio suggests the next number, and Dray can change it. A GitHub Release is created after a successful deploy, and the version shows in the site footer.
5. **Studio releases.**
   - Studio is a Windows app, `DrayspoStudio.exe`, built by GitHub for every Studio version (`studio-v1.1.0`).
   - It opens with an animated splash while it loads.
   - It shows a launcher-style update dialog.
   - **UPDATE NOW** downloads the new build with real progress, swaps it in and restarts.

## Non-goals

- Redesigning the Hero, Music, Thoughts or other existing sections.
- Moving the hero photo or resume to a different publishing path.
- Updating automatically without asking. Studio only says an update is available.
- Code signing. The exe is unsigned, so Windows SmartScreen may warn if the zip is downloaded through a browser. Studio's own updates are downloaded by Studio and don't trigger that warning.
- macOS or Linux builds. Running from source keeps working there.
- Creating brand-new kinds of sections from Studio. Categories arrange the existing sections; a new kind of section is still a Lovable change.

## Anti-goals (a failure even if it works)

- An update that loses the local draft or settings, or leaves Studio unable to start with no way back.
- Shared links that break: `#thoughts/<id>` must still open that post.
- A release or tag created for a deploy that failed. A Studio release with no build attached being offered as an update.
- Visitors' browsers calling a third party (such as Google's favicon service) to load tool icons.
- Content from before this change failing validation or rendering blank.
- A splash screen that hangs. If GitHub is unreachable, Studio still opens, in offline mode.

## Constraints (from the current setup)

- **Site code is owned by Lovable.** *Sync from upstream* wipes every top-level path in the repo except `.git`, `.github`, `tools`, `node_modules`, `dist` and `bun.lock`, then copies in Lovable's code. So site changes must be made in Lovable. `vite.config.ts`, `README.md` and `src/lib/report-error.ts` come from `tools/upstream-sync/overlay/`. The sync runs tests and the build, and only commits if both pass.
- **Hosting is static GitHub Pages.** Only `/` is prerendered (`crawlLinks: false`), and `404.html` is a copy of `index.html`.
- **`publish.yml` validates `content/live.json`** against the site's zod schema, then copies it to `src/config/default.json`. New fields must be optional with defaults, so older content stays valid.
- **Studio's GitHub token** has Contents and Actions read/write, but cannot change workflow files. Workflow edits are pushed from the PC with Dray's own git credentials.
- **The Studio on the PC (Nov 8) is newer than GitHub's (Nov 3).** The Activity panel, iTunes support, Sync from dev and the Thoughts fix were never pushed. They must be pushed before the first build, or the exe would be built from old code.
- **Studio is Python 3.12 and Tk.** It depends on `requests`, `keyring`, `pypdf`, `winrt-*` (Apple Music) and `pywin32` (iTunes). All of these must be bundled.
- **Preview still needs git and Bun on the PC.** It runs the site from `~/.drayspo-studio/site`, which the exe doesn't change.
- **Studio's data lives in `%USERPROFILE%\.drayspo-studio`** (draft, settings, media), and its token lives in Windows Credential Manager. The exe uses the same places, so nothing needs migrating.

## Approaches considered

**Site nav**
- *Labeled groups, always open:* rejected. Dray wants each category to show only its own sections.
- *Real pages (`/work`):* rejected. It needs per-route prerendering and more moving parts on a static host.
- **Chosen: one page, swap views (`/#work`).** *(Dray's pick.)*

**Studio's sidebar**
- *Flat list:* rejected.
- *Studio's own groups, separate from the site's:* rejected.
- **Chosen: mirror the site's categories, plus a fixed Settings group.** *(Dray's pick.)*

**Versions**
- **Chosen: both the site and Studio.** *(Dray's pick.)*
- **Chosen: Studio suggests the number at Publish, and it's editable.** *(Dray's pick.)*

**Tool icons**
- *Loaded live from a favicon service:* rejected.
- **Chosen: fetched by Studio and published with the content.** *(Dray's pick.)*

**The .exe**
- *Small launcher exe:* a splash that starts `studio.py`, with Python still required and updates still done by `git pull`. Simpler, but it's a wrapper.
- **Chosen: full app in its own folder.** A PyInstaller onedir build: Python and every package inside, so no Python install is needed. It's built by GitHub Actions on Windows for each Studio release, and updates download that build. *(Dray's pick.)*
- *Onefile build:* rejected. It unpacks itself on every launch, which makes start-up slower, and antivirus tools flag it more often.

**Swapping in an update (my call)**
- **Chosen: a small script that copies the new build over the folder once Studio has exited, keeping the previous build in `_previous` for rollback.** Nothing extra to build or maintain.
- *A separate updater exe, or versioned `app-x.y.z` folders behind a stub launcher:* rejected. Either one is a second binary to build and keep working.

**Where releases are created (my call)**
- **Chosen: in workflows.** The site release is created after its deploy succeeds. The Studio release is created after its exe has been built and attached.
- *Studio creating releases through the API:* rejected.

## Design

### 1. Site (built in Lovable)

**Config schema** (all additions optional, with defaults):

- `layout.categories: { id: string; label: string; sections: SectionId[] }[]`. The default is:
  - `home` "Home": hero, about, experience, skills
  - `work` "Work": projects, github, tools
  - `personal` "Personal": music, thoughts
  - `contact` "Contact": contact

  `id` is a slug that's unique among categories and isn't a section id. Rules:
  - A visible section that isn't in any category falls into the first category, so it never silently disappears.
  - A section listed in two categories renders only in the first.
  - A category whose sections are all hidden doesn't appear in the nav.
  - Sections render in the order their category lists them. `sectionOrder` stays for compatibility, but categories decide order.
- `"tools"` is added to `SECTION_IDS`.
- `content.tools: { name: string; url: string; icon?: string; note?: string }[]`, default `[]`.
- Top-level `release?: { version: string; date: string; notes?: string }`. Studio writes it at Publish.

**Views and URLs:**
- The page renders only the active category's visible sections.
- The hash names the category (`#work`). On load and on `hashchange`, the view resolves in this order:
  - a category id opens that category;
  - a section id opens its category and scrolls to the section;
  - `#thoughts/<id>` opens the category containing Thoughts and opens the post;
  - anything else opens the first category.
- `resetToHome()` follows these rules instead of dropping the hash.
- Switching category scrolls to the top with a short liquid transition. With intensity 0 or reduced motion, the switch is instant.
- Entrance animations and ScrollTrigger refresh for the newly shown sections.
- The intro plays once per page load.

**Nav (`SideNav`):**
- One pill per category, with the goo indicator on the active category.
- The active category lists its visible sections under it as smaller links. Scroll-spy highlights the current one, and clicking scrolls to it.
- The mobile burger menu shows the same structure.

**Tools section:**
- Heading "Tools I use". A responsive grid of glass cards, each showing the icon (about 48 px), the name, and the domain (or `note`, if set).
- The whole card is a link: `target="_blank" rel="noopener noreferrer"`.
- A missing or broken icon falls back to a letter tile in the theme color.
- An empty list renders nothing.

**Footer:**
- One site-wide footer on every view: `© Dray McFarlane · v1.3.0`.
- The version is omitted when there's no `release`.
- The footer moves out of Contact.

**Tests (run by the sync):**
- The schema accepts old content.
- Category resolution rules.
- Hash resolution, including `#thoughts/<id>`.
- Unassigned sections fall into the first category.

### 2. Studio v1.1.0 (`tools/studio`)

**Version and changelog:**
- `tools/studio/VERSION` holds `1.1.0`, and `tools/studio/CHANGELOG.md` has a section per version.
- The installed version shows in the title bar, the sidebar and the splash.
- Today's PC version is pushed first as `1.0.0`, from source. It never gets an exe.

**Layout** (see the mockups):
- The tabs live in a left sidebar instead of across the top. Activity and Errors stay on the right.
- The bottom bar holds the status line and the update status ("Version 1.2.0 is available." / "Studio is up to date.") with **Check for updates**.

**Sidebar grouped by your categories** (Dray's pick):

```
  HOME            ← your site categories, in your order
    Profile
    Hero card
    Experience
    Skills
  WORK
    Projects
    GitHub · automatic
    Tools
  PERSONAL
    Thoughts
    Music
  CONTACT
    Contact
  ─────────
  SETTINGS        ← fixed, always last
    Categories
    Resume
    Advanced
  ┌ update card ┐
  v1.1.0
```

- **Each tab belongs to the section it edits:**
  - Profile → about. It also holds name, title and tagline, which show in the hero.
  - Hero card → hero; Experience → experience; Skills → skills; Projects → projects; Tools → tools; Thoughts → thoughts; Music → music.
  - **Contact → contact.** This is a new tab: the email, location and links fields move out of Profile into it.
- A tab sits under whichever category holds its section, in the category's order.
- Sections with nothing to edit (GitHub, which reads your GitHub link) show as a dim "automatic" row, so the sidebar mirrors the site exactly.
- A hidden section's tab stays editable, marked "hidden".
- An empty category shows its header with "No sections yet".
- The sidebar rebuilds as soon as categories change. Your selected tab stays selected.

**Categories tab** (under Settings; replaces the Sections tab):
- Each category is a card with:
  - its label (editable);
  - its sections, each with a show/hide tick, ↑ ↓ to reorder, and a **Move to…** menu (or drag between cards);
  - **↑ ↓** to reorder the category itself.
- **+ New category** asks for a name, makes the id from it, and adds an empty card.
- **Delete category** moves its sections to the first category, after confirming.
- Every current section appears in exactly one category, so there's no "unassigned" state in Studio.
- When the site's code gains a section, the existing new-section prompt asks which category to put it in, and whether to show it.
- **Migration:** a draft without `layout.categories` gets the defaults through Studio's existing `merge_missing`. Current hidden sections are kept, and Tools arrives hidden with the usual prompt.

**Toolbar:**
- Main buttons: Publish, Preview draft, View live site, Save draft.
- A **Sync ▾** menu holds Pull latest content and Sync from dev.

**Splash screen:**
- **The window:** a borderless window (about 560×340), centered, on Studio's dark background. It holds animated liquid blobs in the site's purple and pink, the "Drayspo Studio" wordmark, the version, a status line and a thin progress bar.
- **The animation:** a short loop of frames pre-rendered at build time (a gooey blob morph), played on a Tk canvas. Tk can't do the goo effect live.
- **While it shows:** Studio does its start-up work in the background, showing each step in the status line:
  1. Loading your settings and draft
  2. Connecting to GitHub
  3. Getting the latest content
  4. Checking for updates
  5. Building the editor
- **Timing:** it stays up for at least 1.5 s so it never just flashes. If start-up is done, it fades out after 8 s at most; if GitHub hasn't answered by then, Studio opens in offline mode with a banner.
- **After it:** the splash fades out and the main window fades in. If an update was found, the update dialog opens on top.
- **Errors:** a start-up crash closes the splash and shows the error (today's `studio-error.log` behavior).

**Update dialog** (modelled on the launcher; see the mockup):
- It reads: "A new version is ready", then "Version 1.2.0 is out. You have version 1.1.0."
- **What's new** shows the release notes of every newer version, newest first, with older ones prefixed "From v1.1.1:". It scrolls.
- A progress bar with a status line, **Release page**, **UPDATE NOW** and **Later**.
- **Checking:** at start-up (during the splash) and every 6 hours, Studio asks the GitHub API for releases. Only a `studio-v*` release newer than the installed version that has a `DrayspoStudio-<ver>-win64.zip` asset counts.
- **Check for updates** runs the same check on demand.
- **Later** closes the dialog until the next launch or a newer version. The sidebar card and bottom bar keep showing the update.
- **UPDATE NOW** greys out the button and fills the bar in the dialog and the sidebar card:
  1. **Saving your draft:** saves the draft, stops Preview, and sends "not listening" if music sync is on.
  2. **Downloading… NN%:** downloads the zip with a real byte count, into `<install>\_update\`.
  3. **Checking the download:** compares it with the release's `.sha256` asset. A mismatch stops the update and deletes the download.
  4. **Unpacking:** unzips to `<install>\_update\<ver>\`.
  5. **"Installing… Studio opens again in a few seconds.":** Studio starts a hidden `finish-update.cmd` and exits. The script:
     - waits for Studio's process to end;
     - mirrors the current build into `_previous\`;
     - mirrors the new build over the install folder (`_update`, `_previous` and `install.json` are left alone);
     - deletes `_update`;
     - starts `DrayspoStudio.exe`.
- **When the update fails:**
  - **Before the swap:** the bar turns red, the dialog shows the error and a plain-English fix, and Studio keeps running the installed version.
  - **During the swap:** if the copy fails, the script puts `_previous` back and starts the old version, which then reports "The update couldn't be installed."
- **Rollback:** under **Settings › Advanced**, "Roll back to v1.1.0" appears when `_previous` exists.

**Versioned Publish:**
- The yes/no dialog is replaced by a dialog with:
  - **Version**, prefilled with a suggestion;
  - **What changed** (optional, used as the release notes);
  - a line explaining why that number was suggested.
- Suggestion rules:
  - Find the highest `site-v*` tag. If there isn't one, suggest `1.0.0`.
  - Otherwise compare that tag with `main`. If any changed file is outside `tools/`, `public/resume.pdf` or `public/media/`, the site's code changed, so bump the minor version. Otherwise bump the patch version.
  - Major bumps are typed by hand.
- The number must be valid `x.y.z` and greater than the last release.
- Studio writes `release` into both draft and live, publishes as today, and follows the run through to "Released v1.3.0".

**Tools tab:**
- Fields: URL (required); Name (filled from `og:site_name` or `<title>` if left blank); Note (optional); icon preview with **Refresh icon** and **Choose icon file…**.
- Icon fetch:
  1. GET the page (10 s timeout).
  2. Collect `<link rel>` icons and prefer, in order: the largest PNG, then SVG, then any other.
  3. Fall back to `/favicon.ico`.
  4. Accept only real PNG, ICO, SVG, JPG, WebP or GIF data, up to 512 KB.
- Icons are saved to `~/.drayspo-studio/media/tools/<slug>.<ext>`. The content stores `icon: "/media/tools/<slug>.<ext>?v=<hash>"`.
- Preview copies the icons into the preview site. Save draft and Publish upload them to the content branch at `content/media/tools/`.

**Packaging and install:**
- **The spec:** `tools/studio/build/studio.spec` (PyInstaller, onedir, windowed, `studio.ico`, Windows version info from `VERSION`). It bundles `studio.ico`, `studio.png`, the splash frames and `resume_pdf.py`, plus hidden imports for the `winrt` Media.Control modules and `win32com`.
- **Finding bundled files:** Studio finds them through `sys._MEIPASS` when frozen, and next to `studio.py` when run from source.
- **Install folder:** `%LOCALAPPDATA%\Programs\Drayspo Studio\`, a per-user folder that needs no admin rights. It holds `DrayspoStudio.exe`, `_internal\`, and `install.json` (the installed version and the folder's path).
- **`tools/studio/install-studio.ps1`:** downloads the latest release zip, checks its SHA-256, unpacks it into the install folder, and points the Desktop and Start menu shortcuts at `DrayspoStudio.exe` (replacing the `.bat` shortcuts).
- **Running from source still works.** `start-studio.bat` → `studio.py` is kept for development, and it skips the self-update. In that mode, Check for updates says to use `git pull`.

**Cleanup:**
- Remove the leftover setup files from `tools/studio`: the four `*-report.txt` files, `commit-and-push.bat`, `commit-msg.txt` and the stray `Drayspo Studio.lnk`.
- Rewrite the README around the exe: install, everyday use, updates, running from source.

### 3. Workflows (pushed from the PC)

**`publish.yml`:**
- Copies `_content/content/media/` into `public/media/` before the build.
- Adds a `release` job after `deploy`, with `contents: write`:
  - It tags the `main` commit that was built (the build job passes the commit along) as `site-v<release.version>`, and creates a GitHub Release.
  - The release notes are the `release.notes` text plus the commits on `main` since the previous `site-v*` tag.
  - It skips with a notice if the tag already exists or there's no `release`.

**New `release-studio.yml`:**
- **Trigger:** a push to `main` that changes `tools/studio/VERSION`, or a manual run.
- **Runs on:** `windows-latest`.
- **Skips** if the `studio-v<version>` tag already exists.
- **Steps:**
  1. Set up Python 3.12.
  2. `pip install -r requirements.txt pyinstaller`.
  3. Run a smoke test: `python studio.py --self-test`, which imports every module and builds the window hidden, then exits.
  4. Build with the spec, and smoke-test the built exe with `--self-test`.
  5. Zip it as `DrayspoStudio-<ver>-win64.zip` and write a `.sha256`.
  6. Create tag `studio-v<ver>` and a release with both files. The notes are that version's CHANGELOG section.
- If any step fails, no tag or release is made.

## Order of work

1. **Push today's Studio** as v1.0.0 from source, with the VERSION file, CHANGELOG and cleanup. This happens only after Dray OKs the push.
2. **Lovable:** schema, views and hash rules, the category nav, the Tools section and the footer, with tests. Then confirm *Sync from upstream* passes and `main` builds.
3. **Studio v1.1.0:**
   - the sidebar grouped by categories, the Contact tab and the Categories tab;
   - the Tools tab;
   - versioned Publish;
   - the splash;
   - the update dialog, card and bottom bar;
   - the toolbar.

   It's tested with the existing headless Tk harness against a fake GitHub, and the update swap is tested on a scratch folder.
4. **Packaging and workflows:** the PyInstaller spec, `install-studio.ps1`, `publish.yml` changes and `release-studio.yml`.
5. **Push** v1.1.0 and the workflows from the PC. GitHub builds `studio-v1.1.0`, and Studio is installed from it with the new shortcuts. Then the first versioned Publish, as `site-v1.0.0`.

From then on, a Studio change is a push that bumps `VERSION`. GitHub builds it, and it reaches the PC through **UPDATE NOW**.

## Settled by the builder (my calls)

- **Contact gets its own tab.** Email, location and links move out of Profile, so every category has a matching tab.
- **The splash animation is pre-rendered frames.** Tk can't do the goo effect live.
- **Studio is installed per user** in `%LOCALAPPDATA%\Programs`, so no admin rights are needed.
- **Every build is smoke-tested.** A `--self-test` switch runs in CI so a broken build never becomes a release.
- **The release job tags the commit that was actually built,** so a sync landing mid-publish can't shift the tag.
- **The spec is stored in `tools/docs/specs/`,** because the upstream sync deletes other top-level folders.

## Left to the builder

- Visual details: the category pills and sub-links, the view transition, Tools cards, the splash animation, and Studio's widget layout.
- Release-notes formatting.
