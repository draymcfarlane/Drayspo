# Categories, Tools, versioning and the Studio app: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Category-based navigation for drayspo.com and Studio, a Tools section, numbered site and Studio releases, and Studio shipped as a self-updating `DrayspoStudio.exe` with an animated splash screen.

**Architecture:**
- The site changes are made in Lovable, through the Lovable connector, and reach `main` through the existing *Sync from upstream* workflow.
- Studio stays a Python/Tk app in `tools/studio`. New logic goes into small, pure, unit-tested modules (`categories`, `versioning`, `tool_icons`, `updater`, `paths`) and two UI modules (`splash`, `update_ui`). `studio.py` wires them in.
- A Windows GitHub Actions job builds the PyInstaller onedir exe for each Studio version and attaches it to a `studio-v*` release.
- Studio's updater downloads that zip and swaps it in.

**Tech Stack:** Python 3.12, Tk 8.6, requests, keyring, pypdf, Pillow (build-time only), PyInstaller 6, pytest + Xvfb (tests), GitHub Actions (`windows-latest`, `ubuntu-latest`), Lovable (React/TanStack/zod site).

**Spec:** `tools/docs/specs/2026-12-02-categories-tools-versioning-design.md`. Mockups: https://claude.ai/artifact/S6mwH36mY1spZvvxCNiVWt

## Global Constraints

- **Where things live:**
  - Site code changes only through Lovable. Nothing under `src/`, `public/` or `package.json` is edited in this repo.
  - Every new repo file lives under `tools/` or `.github/`. The sync deletes everything else.
- **Studio's runtime:**
  - Studio runs on Windows, Python 3.12, Tk.
  - New runtime dependencies: none. Pillow and PyInstaller are build-only.
- **Studio's data:**
  - Studio's data dir is `%USERPROFILE%\.drayspo-studio`, overridable with env `DRAYSPO_STUDIO_HOME` (for tests).
  - The token stays in keyring service `drayspo-studio`.
- **Tags and versions:**
  - Site tags are `site-v<x.y.z>`. Studio tags are `studio-v<x.y.z>`.
  - The Studio release asset is `DrayspoStudio-<ver>-win64.zip`, plus `DrayspoStudio-<ver>-win64.zip.sha256`.
  - The first versioned Studio is `1.1.0`. Today's code is committed as `1.0.0`, from source only.
  - The first site release suggestion is `1.0.0`.
- **Install folder:**
  - The install dir is `%LOCALAPPDATA%\Programs\Drayspo Studio\`, containing `DrayspoStudio.exe` and `_internal\`.
  - Update scratch goes in `_update\`, and the previous build is kept in `_previous\`.
- **Default categories:**
  - `home` "Home": hero, about, experience, skills
  - `work` "Work": projects, github, tools
  - `personal` "Personal": music, thoughts
  - `contact` "Contact": contact
- **Section ids:** `hero, about, experience, projects, github, tools, music, thoughts, skills, contact`.
- **Version-bump rule:** files that don't count as code changes start with `tools/`, `public/resume.pdf` or `public/media/`.
- **Tool icons:**
  - At most 512 KB. Accepted types: png, ico, svg, jpg, webp, gif.
  - The page fetch times out after 10 s.
  - The icon URL is `/media/tools/<slug>.<ext>?v=<hash8>`.
- **Splash timing:** shown for at least 1.5 s. GitHub steps give up after 8 s, and Studio opens in offline mode.
- **Update check:** at start-up and every 6 hours.
- **Copy:**
  - The update dialog reads "A new version is ready", "Version {new} is out. You have version {installed}.", "What's new", "Release page", "UPDATE NOW", "Later".
  - The final step reads "Installing… Studio opens again in a few seconds."
  - Older release notes are prefixed "From v{ver}: ".
- **Pushing to GitHub:** only from Dray's PC, with his git credentials, and only after he OKs it in chat.

## Review Focus

1. **Studio starts with no network, or with no saved token.** Expected: the splash finishes within ~8 s and the window opens in offline mode with a banner. It never hangs. Test: `tests/test_startup.py::test_startup_offline_finishes` (Task 10).
2. **A draft whose `layout.categories` is broken.** That covers unknown section ids, a section in two categories, a category id that clashes with a section id, or an empty list. Expected: Studio repairs it silently, and no section is lost. Test: `tests/test_categories.py::test_normalize_repairs_broken_layout` (Task 3).
3. **An update download that's interrupted, truncated, or fails its checksum.** Expected: nothing is swapped, the `.part` file is deleted, the dialog shows a red bar, and Studio keeps running. Tests: `tests/test_updater.py::test_download_interrupted_leaves_no_file` and `::test_verify_mismatch_raises` (Task 5).
4. **A tool link that's unreachable, has no icons, or serves an HTML error page as `favicon.ico`.** Expected: a clear error, and the tool keeps a letter tile. Test: `tests/test_tool_icons.py::test_html_masquerading_as_icon_rejected` (Task 4).
5. **Studio run from source (`studio.py`), not as the exe.** Expected: the update check still runs, but UPDATE NOW says to use `git pull` instead of swapping files. Test: `tests/test_update_ui.py::test_source_mode_does_not_swap` (Task 8).

---

## File structure

```
tools/
  docs/specs/2026-12-02-…-design.md        (spec, Task 1)
  docs/plans/2026-12-02-…versioning.md     (this plan, Task 1)
  studio/
    VERSION, CHANGELOG.md                    Task 1 (1.0.0) → Task 11 (1.1.0)
    paths.py        resource/data/install paths, version     Task 2
    versioning.py   semver, suggestions, changelog, notes   Task 2
    categories.py   categories model + sidebar model         Task 3
    tool_icons.py   find/fetch/validate/store tool icons     Task 4
    updater.py      find/download/verify/unpack/swap         Task 5
    splash.py       animated splash window                   Task 10
    update_ui.py    UpdateDialog + UpdateCard widgets        Task 8
    assets/splash/frame-00.png … frame-23.png                Task 10
    build/make_splash_frames.py, build/studio.spec           Tasks 10, 11
    install-studio.ps1                                       Task 11
    studio.py       wiring, layout, tabs, publish, startup   Tasks 6–10
    tests/          pytest suite (conftest makes a temp data dir + fake GitHub)
.github/workflows/publish.yml (Task 12), release-studio.yml (Task 12)
```

Tests run in this workspace with `cd tools/studio && xvfb-run -a python3.12 -m pytest -q`.

---

### Task 1: Baseline Studio v1.0.0 and cleanup (push needs Dray's OK)

**Files:**
- Create: `tools/studio/VERSION` (`1.0.0`), `tools/studio/CHANGELOG.md`, `tools/docs/specs/…-design.md`, `tools/docs/plans/…versioning.md`
- Delete on the PC: `tools/studio/{setup,install,push,shortcut}-report.txt`, `commit-and-push.bat`, `commit-msg.txt`, `Drayspo Studio.lnk`
- Modify: `tools/studio/.gitignore` (add `build/dist/`, `build/work/`, `_update/`, `_previous/`)

- [ ] **Step 1: Write `CHANGELOG.md`.** Each version gets a `## <ver> — <yyyy-mm-dd>` heading followed by plain paragraphs. The 1.0.0 entry lists what's in the PC copy: the Activity panel and Errors, iTunes and browser Apple Music, Sync from dev, and the Thoughts save fix.
- [ ] **Step 2: Copy the files to the PC.** Use `device_commit_files` to copy VERSION, CHANGELOG, `.gitignore` and the docs into `C:\Users\Dray\Documents\Projects\Drayspo\`. The leftover files to delete move into `tools/studio/_to_delete/` (the bridge can't delete), and `.gitignore` lists `_to_delete/`.
- [ ] **Step 3: Ask Dray in chat to OK the push.** Don't continue without a clear yes.
- [ ] **Step 4: Run the push script on the PC.** Through computer use, run `tools/studio/push-baseline.bat`. The script:
  1. `git add tools/studio tools/docs`
  2. commits with "Studio 1.0.0: version file, changelog, design and plan"
  3. `git pull --rebase --autostash origin main`
  4. `git push`
  5. writes `push-report.txt` into `_to_delete/`

  Expected: the report shows `main -> main`. Then `GET api.github.com/repos/draymcfarlane/Drayspo/commits?path=tools/studio/VERSION` returns one commit.

### Task 2: `paths.py` and `versioning.py`

**Files:**
- Create: `tools/studio/paths.py`, `tools/studio/versioning.py`, `tools/studio/tests/conftest.py`, `tools/studio/tests/test_versioning.py`

**Interfaces (produced):**
- `paths.FROZEN: bool` is true when frozen by PyInstaller (`getattr(sys, "frozen", False)`).
- `paths.app_dir() -> Path` is `sys._MEIPASS` when frozen, else the folder of `paths.py`.
- `paths.resource(*parts) -> Path` is `app_dir().joinpath(*parts)`.
- `paths.data_dir() -> Path` is env `DRAYSPO_STUDIO_HOME`, else `~/.drayspo-studio`.
- `paths.install_dir() -> Path | None` is `Path(sys.executable).parent` when frozen, else `None`.
- `paths.read_version() -> str` is `resource("VERSION")`, stripped, or `"0.0.0"` if it's missing.
- `versioning.parse(v: str) -> tuple[int, int, int]` accepts an optional leading `v` and raises `ValueError` on anything but `x.y.z`.
- `versioning.is_newer(a: str, b: str) -> bool`
- `versioning.bump(v: str, part: str) -> str`, where `part` is `"major"`, `"minor"` or `"patch"`.
- `versioning.latest(tags: Iterable[str], prefix: str) -> str | None` returns the highest version among the tags that start with `prefix`, ignoring any that don't parse.
- `versioning.CODE_EXEMPT = ("tools/", "public/resume.pdf", "public/media/")`
- `versioning.suggest_site_version(last: str | None, changed_files: list[str]) -> tuple[str, str]` returns the version and the reason.
- `versioning.validate_new(v: str, last: str | None) -> str | None` returns an error message or `None`.
- `versioning.changelog_sections(md: str) -> dict[str, str]` maps each version to its body.
- `versioning.whats_new(notes: dict[str, str], installed: str) -> str`

- [ ] **Step 1: Write the failing tests in `tests/test_versioning.py`.**
  - `parse("v1.2.3") == (1, 2, 3)`; `parse("1.2")` raises.
  - `is_newer("1.10.0", "1.9.9")`
  - `bump("1.2.3", "minor") == "1.3.0"`
  - `latest(["site-v1.0.0", "site-v1.2.0", "studio-v9.0.0", "site-vX"], "site-v") == "1.2.0"`
  - `suggest_site_version(None, []) == ("1.0.0", "First release")`
  - `suggest_site_version("1.2.3", ["tools/studio/x.py", "public/media/a.png"])[0] == "1.2.4"`
  - `suggest_site_version("1.2.3", ["src/components/SideNav.tsx"]) == ("1.3.0", "The site's code changed since v1.2.3")`, and the patch case's reason is `"Only content changed since v1.2.3"`.
  - `validate_new("1.2.3", "1.2.3")` mentions "greater than"; `validate_new("abc", None)` mentions "x.y.z"; `validate_new("1.0.0", None) is None`.
  - `changelog_sections("## 1.1.0 — 2026-12-02\nA\n\n## 1.0.0 — 2026-11-08\nB\n") == {"1.1.0": "A", "1.0.0": "B"}`
  - `whats_new({"1.2.0": "X", "1.1.1": "Y", "1.0.0": "Z"}, "1.1.0") == "X\n\nFrom v1.1.1: Y"`
- [ ] **Step 2: Run the tests and check they fail.** `python3.12 -m pytest tests/test_versioning.py -q` should fail with an import error.
- [ ] **Step 3: Implement both modules.** `conftest.py` sets `DRAYSPO_STUDIO_HOME` to a temporary folder for every test, and puts `tools/studio` on `sys.path`.
- [ ] **Step 4: Run the tests and check they pass.** Expected: all pass.
- [ ] **Step 5: Commit:** "Studio: paths and versioning helpers".

### Task 3: `categories.py`

**Files:**
- Create: `tools/studio/categories.py`, `tools/studio/tests/test_categories.py`

**Interfaces (produced):**
- `SECTION_IDS: tuple[str, ...]` (Global Constraints order).
- `SECTION_LABELS: dict[str, str]`, which adds `"tools": "Tools"`.
- `DEFAULT_CATEGORIES: list[dict]`
- `TAB_SECTION = {"Profile": "about", "Hero card": "hero", "Experience": "experience", "Skills": "skills", "Projects": "projects", "Tools": "tools", "Thoughts": "thoughts", "Music": "music", "Contact": "contact"}`
- `SETTINGS_TABS = ("Categories", "Resume", "Advanced")`
- `AUTOMATIC = {"github": "GitHub"}`
- `normalize(layout: dict) -> list[dict]` mutates and returns `layout["categories"]`, and sets `layout["sectionOrder"] = flatten(layout)`. The repairs:
  - a missing or empty list → a deep copy of the defaults, with each category keeping only known sections;
  - unknown section ids are dropped;
  - a section that appears twice is kept in its first category only;
  - known sections that are missing go to the end of the first category;
  - ids are re-slugged with `make_id` when empty, duplicated, or equal to a section id.
- `make_id(label: str, taken: set[str]) -> str` slugifies the label. If the result is taken or is a section id, it appends `-2`, `-3` and so on. An empty result becomes `"category"`.
- `add_category(layout, label) -> dict`
- `rename_category(layout, cid, label)`: the id doesn't change.
- `delete_category(layout, cid)`: moves the category's sections to the end of the first remaining category. Raises `ValueError("Keep at least one category")` when it's the last one.
- `move_category(layout, cid, delta: int)`
- `move_section(layout, sid, to_cid, index: int | None = None)`
- `category_of(layout, sid) -> str`
- `flatten(layout) -> list[str]`
- `sidebar_model(layout, hidden: list[str]) -> list[dict]` returns groups `{"label": str, "rows": [{"kind": "tab"|"auto", "tab": str|None, "section": str|None, "label": str, "hidden": bool}]}`:
  - one group per category, with its sections' rows in category order;
  - a section with a tab gives a `tab` row; one in `AUTOMATIC` gives an `auto` row;
  - an empty category gives an empty `rows` list;
  - a final `{"label": "Settings", ...}` group holds the `SETTINGS_TABS` rows (`section: None`).

- [ ] **Step 1: Write the failing tests.**
  - `test_defaults_cover_all_sections`
  - `test_normalize_repairs_broken_layout` (Review Focus #2). Input `{"categories": [{"id": "about", "label": "A", "sections": ["hero", "bogus", "hero"]}, {"id": "", "label": "B", "sections": ["hero", "music"]}]}`. Expected:
    - `hero` appears once, in the first category;
    - no `bogus`;
    - every other section id is present exactly once, in the first category's tail;
    - the ids are `"a"` and `"b"`;
    - `sectionOrder` equals `flatten`.
  - `test_delete_last_category_refused`
  - `test_delete_moves_sections_to_first`
  - `test_move_section_between_categories`
  - `test_sidebar_model_default`. The first group is `Home`, with rows Hero card (hero), Profile (about), Experience, Skills. `Work` has an `auto` row labelled `GitHub` between Projects and Tools. The last group is `Settings`.
  - `test_sidebar_model_marks_hidden`
  - `test_make_id_avoids_section_ids`: `make_id("Tools", set()) == "tools-2"`.
- [ ] **Step 2: Run the tests and check they fail.** Expected: an import error.
- [ ] **Step 3: Implement `categories.py`.** Pure functions over plain dicts. No Tk.
- [ ] **Step 4: Run the tests and check they pass.** Expected: all pass.
- [ ] **Step 5: Commit:** "Studio: categories model".

### Task 4: `tool_icons.py`

**Files:**
- Create: `tools/studio/tool_icons.py`, `tools/studio/tests/test_tool_icons.py`

**Interfaces (produced):**
- `class IconError(Exception)`. Its message is shown to Dray as-is.
- `MAX_ICON = 512 * 1024`
- `parse_page(html: str, base_url: str) -> tuple[str | None, list[dict]]` returns the site name and the candidates:
  - the name comes from `og:site_name`, else `<title>`, trimmed and with any " - …" / " | …" suffix removed;
  - each candidate is `{url, rel, size, type}`, taken from `<link rel>` values containing `icon` or `apple-touch-icon` (not `mask-icon`);
  - `size` is the largest of the `sizes` values (0 when absent; `any` counts as 512 for svg);
  - `url` is made absolute against `base_url`.
- `rank(cands) -> list[dict]` orders the candidates: PNG and apple-touch icons first, largest first; then SVG; then the rest.
- `sniff(data: bytes) -> str | None` returns `png|ico|svg|jpg|webp|gif`. SVG is accepted only if the first 1 KB, after stripping, starts with `<svg` or `<?xml` and contains `<svg`.
- `fetch_icon(url: str, session=None, timeout: float = 10) -> tuple[str | None, bytes, str]` returns the name, the image bytes and the file extension:
  - it tries the ranked candidates, then `<origin>/favicon.ico`;
  - a response is accepted only if it's 200, no larger than `MAX_ICON`, and passes `sniff`;
  - otherwise it raises `IconError("Couldn't find an icon on <host>. Use Choose icon file… instead.")`, or `IconError("Couldn't reach <host>: <reason>")`.
- `slug_for(name: str, url: str) -> str`
- `store_icon(media_dir: Path, slug: str, data: bytes, ext: str) -> str` writes `media_dir/"tools"/f"{slug}.{ext}"`, removes the slug's other extensions, and returns `/media/tools/{slug}.{ext}?v={sha256[:8]}`.
- `local_path(media_dir: Path, icon_url: str) -> Path | None`

- [ ] **Step 1: Write the failing tests.** They use a fake `session` whose `get(url, timeout, headers, stream=False)` returns objects with `status_code`, `content`, `text`, `url`.
  - `test_parse_page_finds_icons_and_name`: HTML with an apple-touch 180, an icon 32, a mask-icon and `<title>GitHub · Build</title>` → name `"GitHub"`, two candidates, both absolute.
  - `test_rank_prefers_large_png`
  - `test_fetch_falls_back_to_favicon`
  - `test_html_masquerading_as_icon_rejected` (Review Focus #4): every URL returns `<!doctype html>` with status 200 → `IconError` saying "Couldn't find an icon".
  - `test_oversize_rejected`
  - `test_store_icon_replaces_other_ext_and_versions_url`
- [ ] **Step 2: Run the tests and check they fail.** Expected: an import error.
- [ ] **Step 3: Implement.** Use stdlib `html.parser` and `urllib.parse`, and a `requests.Session` by default. The User-Agent is `"DrayspoStudio/<version>"`.
- [ ] **Step 4: Run the tests and check they pass.** Expected: all pass.
- [ ] **Step 5: Commit:** "Studio: tool icon fetching".

### Task 5: `updater.py`

**Files:**
- Create: `tools/studio/updater.py`, `tools/studio/tests/test_updater.py`

**Interfaces (produced):**
- `@dataclass Update`: `version: str`, `zip_url: str`, `sha_url: str`, `page_url: str`, `notes: dict[str, str]`.
- `class UpdateError(Exception)`
- `find_update(releases: list[dict], installed: str) -> Update | None`. It considers `studio-v*` releases that aren't drafts or prereleases, have a parseable version newer than `installed`, and carry both assets. It returns the newest; `notes` holds the `body` of every newer release that qualified.
- `fetch_releases(session, owner: str, repo: str) -> list[dict]` (`GET /repos/{o}/{r}/releases?per_page=30`).
- `download(session, url: str, dest: Path, progress: Callable[[int, int], None]) -> Path`:
  - it streams to `dest.with_suffix(dest.suffix + ".part")` and renames on completion;
  - it deletes the `.part` file and raises `UpdateError` on any exception, or when the byte count doesn't match `Content-Length`.
- `verify(zip_path: Path, sha_text: str) -> None` uses the first hex token of `sha_text`.
- `unpack(zip_path: Path, dest: Path) -> Path` returns the folder that contains `DrayspoStudio.exe`. It refuses members whose resolved path escapes `dest`.
- `KEEP = {"_update", "_previous", "install.json"}`
- `swap_in(new_dir: Path, install_dir: Path) -> None`:
  1. clears `_previous`;
  2. moves every install entry not in `KEEP` into `_previous`;
  3. copies `new_dir`'s contents into `install_dir`.

  On any error it restores from `_previous` and raises `UpdateError`.
- `finish_update(new_dir: Path, install_dir: Path, wait_pid: int | None, launch: Callable[[Path], None]) -> None`. It waits for `wait_pid` to exit (polling, 30 s max), runs `swap_in`, then calls `launch(install_dir / "DrayspoStudio.exe")`. On failure it calls `launch` on the old exe with the env var `DRAYSPO_UPDATE_FAILED=1`.
- `start_finish(new_dir: Path, install_dir: Path) -> None` starts `new_dir/DrayspoStudio.exe --finish-update "<install_dir>" --wait-pid <pid>` detached (`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`).
- `cleanup(install_dir: Path) -> None` removes `_update` (called at start-up).
- `can_roll_back(install_dir) -> bool`
- `roll_back(install_dir) -> None`

*Deviation from the spec (my call):* the swap is done by the **new build's own exe**, run with `--finish-update`, instead of a `.cmd` script. The behaviour is the same, it can be tested in Python, and it leaves no script files lying around.

- [ ] **Step 1: Write the failing tests.**
  - `test_find_update_picks_newest_with_assets`: a draft, a release with a missing asset and an older version are all ignored; `notes` has the bodies of 1.2.0 and 1.1.1.
  - `test_download_interrupted_leaves_no_file` (Review Focus #3): the fake stream raises after the first chunk → `UpdateError`, and neither `dest` nor `.part` exists.
  - `test_download_reports_progress`
  - `test_verify_mismatch_raises`
  - `test_unpack_rejects_zip_slip`
  - `test_swap_in_keeps_previous_and_restores_on_failure`: monkeypatch `shutil.copytree` to fail halfway, and the install folder ends up as it was before.
  - `test_finish_update_launches_new_exe` (with a fake `launch`).
- [ ] **Step 2: Run the tests and check they fail.** Expected: an import error.
- [ ] **Step 3: Implement.** `wait_pid` polls with `os.kill(pid, 0)` on POSIX, and with `OpenProcess`/`WaitForSingleObject` through `ctypes` on Windows.
- [ ] **Step 4: Run the tests and check they pass.** Expected: all pass.
- [ ] **Step 5: Commit:** "Studio: updater".

### Task 6: Sidebar layout, Contact tab, Categories tab, toolbar

**Files:**
- Modify: `tools/studio/studio.py` (`_build`, `build_tabs`, `_profile_tab`, `_sections_tab` → `_categories_tab`, `ensure_shape`, `merge_missing`/`pull` new-section prompt, `SECTION_LABELS` → `categories.SECTION_LABELS`, `HOME`-based constants → `paths.data_dir()`)
- Create: `tools/studio/tests/test_ui_layout.py`, `tools/studio/tests/fakes.py` (`FakeGitHub` with the `GitHub` methods Studio calls, backed by dicts)

**Interfaces:**
- Consumes: `categories.*` (Task 3), `paths.*` (Task 2).
- Produces:
  - `Studio.tabs: dict[str, ttk.Frame]`, which now includes `"Contact"`, `"Tools"` and `"Categories"`. `"Sections"` is gone.
  - `Studio.show_tab(name: str) -> None`
  - `Studio.rebuild_sidebar() -> None`
  - `Studio.sidebar_rows() -> list[tuple[str, str]]`, a test hook returning `(group_label, row_label)`.
  - `Studio.update_card`, a frame placeholder that Task 8 fills.
  - `Studio.bottom_update_lbl: ttk.Label`, `Studio.check_btn: ttk.Button`.
  - `Studio(start_connect: bool = True)`. `False` is used by tests and `--self-test`.

- [ ] **Step 1: Write the failing UI tests.** They run under Xvfb, build `Studio(start_connect=False)` with a draft fixture, and `update()`.
  - `test_sidebar_groups_follow_categories`: `sidebar_rows()[0] == ("Home", "Hero card")`; `("Work", "GitHub · automatic")` is present; the last rows are the Settings tabs.
  - `test_profile_has_no_contact_fields_and_contact_tab_does`: Profile has no Email or Location fields; Contact has Email, Location and the links editor (label/url ListEditor on `content.links`).
  - `test_new_category_appears_in_sidebar`: call `categories.add_category` through the Categories tab's handler `Studio.cat_add(label="Extras")` → rows contain `("Extras", "No sections yet")`.
  - `test_move_section_updates_sidebar_and_marks_dirty`
  - `test_draft_without_categories_gets_defaults` (the migration).
- [ ] **Step 2: Run the tests and check they fail.** Expected: failures and attribute errors.
- [ ] **Step 3: Implement.**
  - Hide the Notebook's tab strip with `style.layout("Hidden.TNotebook.Tab", [])`, and select tabs from a left `Sidebar` frame (210 px, `PANEL` background) rebuilt from `categories.sidebar_model`:
    - group headers: 11 px uppercase, `#8C88A3`;
    - tab rows: buttons, with the active one on a `#2A2340` background;
    - `auto` rows: dim labels;
    - hidden rows suffixed " · hidden";
    - empty groups show "No sections yet";
    - a 1 px divider before Settings.
  - The update card frame and a `v{version}` label sit at the bottom of the sidebar.
  - **Contact tab:** Email and Location fields, plus a ListEditor for `content.links` (fields Label and URL).
  - **Categories tab:** one card per category, built with `_categories_tab`:
    - a label Entry, with rename applied on focus-out or Return;
    - ↑ ↓ to move the category;
    - **Delete**, with confirmation;
    - one row per section: a show/hide Checkbutton, ↑ ↓, and a "Move to…" `ttk.Menubutton` listing the other categories;
    - at the bottom, **+ New category**, which opens `simpledialog.askstring` "Name of the new category".
  - Every change calls `categories.normalize`, `mark_dirty()` and `rebuild_sidebar()`.
  - **Toolbar:** a `Sync ▾` `ttk.Menubutton` with "Pull latest content" and "Sync from dev". It replaces those two buttons.
  - **Bottom bar:** add `bottom_update_lbl` and `check_btn`, which calls `self.check_updates(manual=True)` (a stub until Task 8).
  - **New sections** from `merge_missing`: the existing yes/no prompt is replaced by a small dialog with "Show it on the page" (Checkbutton, on) and a "Category" Combobox of the category labels (the default is `category_of` from the site's default categories, else the first). The section is placed with `move_section`.
- [ ] **Step 4: Run the tests and check they pass.** `xvfb-run -a python3.12 -m pytest tests/test_ui_layout.py -q` should pass.
- [ ] **Step 5: Take a screenshot.** Use `xvfb-run` with `import -window root shot-sidebar.png` and compare it by eye with the `Main` mockup.
- [ ] **Step 6: Commit:** "Studio: sidebar by category, Contact and Categories tabs".

### Task 7: Tools tab and tool media

**Files:**
- Modify: `tools/studio/studio.py` (`build_tabs`, `site_assets`, `push_draft`, `publish`, `_fetch_remote`/`pull` to download missing tool icons)
- Create: `tools/studio/tests/test_ui_tools.py`

**Interfaces:**
- Consumes: `tool_icons.*` (Task 4).
- Produces: `Studio.tool_media_dir() -> Path` (`data_dir()/"media"`). `site_assets()` also returns `("media/tools/<file>", bytes)` for each icon the draft uses.

- [ ] **Step 1: Write the failing tests.**
  - `test_add_tool_fetches_icon_and_name`: monkeypatch `tool_icons.fetch_icon` to return `("GitHub", PNG_BYTES, "png")`, add a tool with URL `https://github.com` → `draft.content.tools[0] == {"name": "GitHub", "url": "https://github.com", "icon": "/media/tools/github.png?v=…", "note": ""}`, and the file exists.
  - `test_icon_failure_keeps_tool_and_logs_error`: `fetch_icon` raises `IconError` → the tool is kept with no icon, and `Studio.errors[0][2]` contains the message.
  - `test_site_assets_include_tool_icons`
  - `test_publish_uploads_tool_icons_to_content_branch` (FakeGitHub records `put_bytes("content", "content/media/tools/github.png", …)`).
- [ ] **Step 2: Run the tests and check they fail.**
- [ ] **Step 3: Implement.**
  - A `ListEditor` on `content.tools` with fields `url` "Link", `name` "Name", `note` "Note".
  - An `extra` panel with:
    - a 64 px `PhotoImage` preview (PNG and GIF through Tk; other types show "<ext> icon · <n> KB" text);
    - **Refresh icon**, which runs `fetch_icon` through `run_bg`;
    - **Choose icon file…**, which goes through `filedialog`, `sniff` and the size check, then `store_icon`.
  - The fetch is triggered when the URL field loses focus with a changed value, or when an item is added. A blank name is filled from the page name.
  - `site_assets` adds the icons.
  - `push_draft` and `publish` upload `content/media/tools/<file>` for each icon.
  - `pull` downloads icons that are missing locally from `content/media/tools/`.
- [ ] **Step 4: Run the tests and check they pass.**
- [ ] **Step 5: Commit:** "Studio: Tools tab".

### Task 8: Update UI (dialog, sidebar card, bottom bar)

**Files:**
- Create: `tools/studio/update_ui.py`, `tools/studio/tests/test_update_ui.py`
- Modify: `tools/studio/studio.py` (`check_updates`, `start_update`, periodic 6 h check, `cleanup` at start-up, "Roll back" button in Advanced)

**Interfaces:**
- Consumes: `updater.*` (Task 5), `versioning.whats_new` (Task 2), `paths.FROZEN`/`install_dir` (Task 2).
- Produces:
  - `UpdateDialog(master, installed: str, update: updater.Update, on_update: Callable[[], None], on_later: Callable[[], None])`, with `.set_progress(pct: int, text: str)`, `.fail(text: str)` (red bar, re-enables UPDATE NOW as "Try again") and `.busy(bool)`.
  - `UpdateCard(master)`, with `.show_available(version: str, on_update, on_whats_new)`, `.show_progress(pct: int)` and `.hide()`.
  - `Studio.check_updates(manual: bool = False) -> None`
  - `Studio.available_update: Update | None`

- [ ] **Step 1: Write the failing tests.**
  - `test_dialog_copy`: title, "Version 1.2.0 is out. You have version 1.1.0.", the What's new text equals `whats_new(...)`, and the buttons "UPDATE NOW", "Later", "Release page".
  - `test_check_updates_shows_card_and_bottom_label` (fake `fetch_releases`).
  - `test_check_updates_manual_up_to_date`: `bottom_update_lbl` reads "Studio is up to date.".
  - `test_update_flow_progress_and_failure`: a fake download calls progress 0→100 and then raises `UpdateError("Checksum mismatch")` → the dialog's bar is red, the text has the message, and `updater.start_finish` is never called.
  - `test_source_mode_does_not_swap` (Review Focus #5): with `paths.FROZEN=False`, UPDATE NOW shows "You're running Studio from source. Use git pull in the Drayspo folder to update." and makes no download call.
- [ ] **Step 2: Run the tests and check they fail.**
- [ ] **Step 3: Implement.**
  - **Dialog:** a `Toplevel` with no maximize, 620 px wide, Studio colours, Inter/Segoe UI.
    - The heading is 20 pt bold.
    - What's new is a read-only `Text` that scrolls, about 9 lines.
    - The progress bar is a `ttk.Progressbar` styled `Update.Horizontal.TProgressbar`, purple, or `#F87171` on failure.
    - **Release page** opens `update.page_url`.
    - **UPDATE NOW** is a large flat button, and **Later** sits beside it.
  - **Progress mapping:**
    - saving: 2%
    - download: 5–85% by bytes, with the text "Downloading… NN%"
    - checking the download: 90%
    - unpacking: 95%
    - 100%: "Installing… Studio opens again in a few seconds." Then `updater.start_finish(...)` and `self.on_close()` after 1.2 s.
  - The sidebar card mirrors the percentage.
  - **When the check runs:** `check_updates` runs in `run_bg`-style threads (quiet), at start-up via Task 10 and then every 6 h via `after`.
  - **When it pops up:** it pops up only when the found version differs from the last one dismissed in this session.
  - **Start-up:** run `updater.cleanup`. If env `DRAYSPO_UPDATE_FAILED=1`, add the error "The update couldn't be installed. Studio is still on v<installed>.".
  - **Advanced tab:** add a "Roll back to the previous version" button, shown only if `updater.can_roll_back`.
- [ ] **Step 4: Run the tests and check they pass.**
- [ ] **Step 5: Take a screenshot** of the dialog mid-download and compare it with the `UpdateDialog` mockup.
- [ ] **Step 6: Commit:** "Studio: update dialog and card".

### Task 9: Versioned Publish

**Files:**
- Modify: `tools/studio/studio.py` (`publish`, `GitHub` gains `list_tags(prefix) -> list[str]` and `compare_files(base: str, head: str) -> list[str]`)
- Create: `tools/studio/tests/test_publish_version.py`

**Interfaces:**
- Consumes: `versioning.latest`, `suggest_site_version`, `validate_new` (Task 2).
- Produces: `PublishDialog(master, suggestion: str, reason: str, last: str | None) -> result (version, notes) | None`. Publish writes `draft["release"] = {"version", "date": ISO date, "notes"}` into both draft and live.

- [ ] **Step 1: Write the failing tests.**
  - `test_publish_suggests_minor_when_code_changed`: FakeGitHub tags `["site-v1.0.0"]`, compare returns `["src/x.tsx"]` → the dialog field holds `1.1.0`.
  - `test_publish_rejects_lower_version`: entering `0.9.0` → an inline error, no `put_json`.
  - `test_publish_writes_release_to_live`
  - `test_publish_follows_run_to_released` (the Activity task ends with "Released v1.1.0").
- [ ] **Step 2: Run the tests and check they fail.**
- [ ] **Step 3: Implement.**
  - `list_tags` uses `GET /git/matching-refs/tags/site-v`, and `compare_files` uses `GET /compare/{base}...{head}`, returning `files[].filename`.
  - The suggestion is fetched in the background before the dialog opens. If that fails, the suggestion is `bump(last, "patch")` or `"1.0.0"`, with the reason "Couldn't check GitHub, so this is a patch bump".
  - The dialog has a Version Entry, an inline red error label, a "What changed (optional)" Text, the reason in muted text, and **Publish v{ver}** / **Cancel**.
- [ ] **Step 4: Run the tests and check they pass.**
- [ ] **Step 5: Commit:** "Studio: versioned publish".

### Task 10: Splash screen and start-up sequence, `--self-test`

**Files:**
- Create: `tools/studio/splash.py`, `tools/studio/build/make_splash_frames.py`, `tools/studio/assets/splash/frame-00.png`…`frame-23.png`, `tools/studio/tests/test_startup.py`
- Modify: `tools/studio/studio.py` (`main()`, `Studio.__init__` start-up flow, argv handling for `--self-test` and `--finish-update`)

**Interfaces:**
- Consumes: `paths.resource`, `updater.finish_update` and `start_finish`, `Studio.check_updates`.
- Produces:
  - `Splash(root: tk.Tk, version: str, frames_dir: Path)`, with `.step(n: int, total: int, text: str)` and `.finish(then: Callable[[], None])`. `finish` waits until at least 1.5 s since it was created, fades out (alpha 1→0 over 250 ms, skipped if alpha isn't supported), then destroys the splash and calls `then`.
  - `Studio.startup(timeout: float = 8.0) -> None`
  - `main(argv: list[str] | None = None) -> int`

- [ ] **Step 1: Write the failing tests.**
  - `test_startup_offline_finishes` (Review Focus #1): `GitHub.verify_owner` hangs (an Event never set). Expected: within 9.5 s the main window is visible (`winfo_viewable`), the banner text contains "offline", and no exception.
  - `test_startup_steps_in_order`: a recorder Splash collects the step texts == ["Loading your settings and draft", "Connecting to GitHub", "Getting the latest content", "Checking for updates", "Building the editor"].
  - `test_self_test_exits_zero`: `main(["--self-test"]) == 0`.
  - `test_finish_update_argv_dispatches`: `main(["--finish-update", str(tmp), "--wait-pid", "1"])` calls `updater.finish_update` (monkeypatched).
- [ ] **Step 2: Run the tests and check they fail.**
- [ ] **Step 3: Implement.**
  - **Frames:** `make_splash_frames.py` (Pillow) renders 24 frames at 560×340 on `#0B0B14`:
    - three metaballs (`#7C3AED`, `#F472B6`, `#A78BFA`) on a 2.4 s loop, using a threshold of the summed radial fields, anti-aliased by 2× supersampling;
    - the "Drayspo" / "Studio" wordmark is NOT baked in; Tk draws the text.
  - **Splash window:** an `overrideredirect` `Toplevel` centered on screen, with a canvas that cycles the frames every 100 ms through `after`, the wordmark, the version, a status label, "n of 5", and a thin bar.
  - **Start-up order:** `Studio.__init__` withdraws itself and creates the Splash. `startup()` runs the five steps:
    1. Loading your settings and draft (load from disk, on the UI thread);
    2. Connecting to GitHub (worker thread);
    3. Getting the latest content (worker thread);
    4. Checking for updates (worker thread);
    5. Building the editor (`build_tabs` on the UI thread).
  - Steps 2–4 together share an 8 s deadline. When it's hit, Studio goes on with `self.offline = True` and flashes "You're offline. Studio will keep trying GitHub in the background." The worker keeps running and applies its results when it finishes.
  - **Main window:** shown with alpha 0→1 over 200 ms.
  - **`--self-test`:** builds `Studio(start_connect=False)` hidden, calls `build_tabs`, loads the splash frames, destroys everything and returns 0. Any exception prints a traceback and returns 1.
  - **`--finish-update <dir> --wait-pid <pid>`:** calls `updater.finish_update(Path(sys.executable).parent, Path(dir), pid, launch)` and returns 0.
- [ ] **Step 4: Run the tests and check they pass.** Then do a manual visual check: a screenshot of the splash under Xvfb, compared with the `Splash` mockup.
- [ ] **Step 5: Commit:** "Studio: splash screen and start-up sequence".

### Task 11: Packaging, installer, docs, version 1.1.0

**Files:**
- Create: `tools/studio/build/studio.spec`, `tools/studio/build/version_info.py` (writes the PyInstaller version resource from `VERSION`), `tools/studio/install-studio.ps1`
- Modify: `tools/studio/VERSION` → `1.1.0`, `CHANGELOG.md` (the 1.1.0 entry), `README.md` (rewritten), `requirements.txt` (unchanged runtime), new `requirements-build.txt` (`pyinstaller>=6.10`, `pillow>=10`)

- [ ] **Step 1: Write `studio.spec`.**
  - onedir; name `DrayspoStudio`; `console=False`; `icon=studio.ico`.
  - Data: `VERSION`, `CHANGELOG.md`, `studio.ico`, `studio.png`, `assets/splash/*.png`.
  - `hiddenimports` = `collect_submodules("winrt")` plus `["win32com", "win32com.client", "pythoncom", "keyring.backends.Windows"]`.
  - `version` = the file written by `version_info.py`.
- [ ] **Step 2: Write `install-studio.ps1`.**
  1. Get the latest `studio-v*` release (with the zip asset) from the GitHub API.
  2. Download the zip and its `.sha256`, verify it, and unpack it to `$env:LOCALAPPDATA\Programs\Drayspo Studio`. A running `DrayspoStudio.exe` aborts the install, asking Dray to close it.
  3. Write `install.json` (`{"version", "installedAt"}`).
  4. (Re)create the shortcuts `Desktop\Drayspo Studio.lnk` and `Start Menu\Programs\Drayspo Studio.lnk`, targeting `DrayspoStudio.exe` with the icon from the exe.
  5. Print `Installed Drayspo Studio v<ver>` to the console and to `install-report.txt` in `%TEMP%`.
- [ ] **Step 3: Run the self-test from source.** `python3.12 studio.py --self-test` should exit 0. Locally, also run `pyinstaller build/studio.spec` on Linux as a smoke test of the spec's syntax only (`--noconfirm`). It should produce `dist/DrayspoStudio/DrayspoStudio`, and `dist/DrayspoStudio/DrayspoStudio --self-test` under Xvfb should exit 0.
- [ ] **Step 4: Rewrite the README.** Cover installing (`install-studio.ps1`), everyday use, categories, Tools, versions and Publish, updates and rollback, running from source, and building.
- [ ] **Step 5: Write CHANGELOG 1.1.0.** Use plain sentences covering the user-visible changes.
- [ ] **Step 6: Commit:** "Studio 1.1.0: packaging, installer, docs".

### Task 12: Workflows

**Files:**
- Modify: `.github/workflows/publish.yml`
- Create: `.github/workflows/release-studio.yml`

- [ ] **Step 1: Change `publish.yml`.**
  - The build job gains `outputs: sha` (`git rev-parse HEAD` of main) and `version`, which is `jq -r '.release.version // empty' _content/content/live.json`.
  - A step copies `_content/content/media/.` into `public/media/` if it exists.
  - A new `release` job: `needs: deploy`, `if: needs.build.outputs.version != ''`, `permissions: contents: write`. It runs `actions/checkout@v4` (full history) and then `gh release view site-v$V` (skip if found). If not found, it runs `gh release create site-v$V --target $SHA --title "drayspo.com v$V" --notes-file notes.md`. `notes.md` is `release.notes` followed by the `git log --oneline <prev site tag>..$SHA` list, or "First release." when there's no previous tag.
- [ ] **Step 2: Write `release-studio.yml`.**
  - `on: push` (branches main, paths `tools/studio/VERSION`) plus `workflow_dispatch`.
  - Job `build` on `windows-latest`, with `permissions: contents: write`:
    1. checkout;
    2. read VERSION into `V`;
    3. `gh release view studio-v$V` → skip all further steps if it exists;
    4. `actions/setup-python@v5` 3.12;
    5. `pip install -r tools/studio/requirements.txt -r tools/studio/requirements-build.txt`;
    6. `python tools/studio/studio.py --self-test`;
    7. `pyinstaller tools/studio/build/studio.spec --noconfirm --distpath build/dist --workpath build/work`;
    8. `build/dist/DrayspoStudio/DrayspoStudio.exe --self-test` (wait for exit, and check `$LASTEXITCODE`);
    9. `Compress-Archive` into `DrayspoStudio-$V-win64.zip`;
    10. write `Get-FileHash -Algorithm SHA256` into `.sha256` as `<hash>  <file>`;
    11. extract this version's CHANGELOG section into `notes.md` (PowerShell regex on `## $V`);
    12. `gh release create studio-v$V <zip> <sha> --title "Drayspo Studio v$V" --notes-file notes.md`.
- [ ] **Step 3: Validate the YAML.** `python3.12 -c "import yaml,sys; [yaml.safe_load(open(p)) for p in sys.argv[1:]]" .github/workflows/*.yml`. Run `actionlint` too, if it can be installed.
- [ ] **Step 4: Commit:** "Workflows: site releases and Studio exe builds".

### Task 13: Site changes in Lovable

**Interfaces:** the schema fields and the hash rules from spec §1. Studio relies on `layout.categories`, `content.tools`, top-level `release`, and section id `tools`.

- [ ] **Step 1: Find the Lovable project.** Use `list_workspaces`, then `list_projects` (query "drayspo"). Confirm its `src/config/schema.ts` matches the repo's (via `read_file`).
- [ ] **Step 2: Send the prompt.** `send_message` with the prompt in Appendix A (`plan_mode: false`). If the agent pauses for approval, show Dray the tool and parameters before answering.
- [ ] **Step 3: Review the diff.** Use `get_diff` and check:
  - the schema fields are all optional or defaulted;
  - `SECTION_IDS` includes `tools`;
  - `#thoughts/<id>` handling is kept;
  - the tests exist;
  - nothing is added to `vite.config.ts` (the overlay replaces it).
  
  Send follow-ups for anything missing.
- [ ] **Step 4: Check the build.** Wait for, or ask Dray to trigger, *Sync from upstream* (Studio › Sync › Sync from dev). Then check that `GET /repos/draymcfarlane/Drayspo/actions/workflows/sync-upstream.yml/runs?per_page=1` ends in `success`, and that `src/config/schema.ts` on `main` contains `categories`.

### Task 14: Ship

- [ ] **Step 1: Run the whole Studio suite.** `xvfb-run -a python3.12 -m pytest -q` should pass.
- [ ] **Step 2: Copy the changed files to the PC.** Use `device_commit_files` to copy every changed file into the PC repo. Add `push-studio-1.1.0.bat`, which stages `tools/ .github/`, commits, `pull --rebase --autostash`, pushes, and writes a report.
- [ ] **Step 3: Ask Dray to OK the push.** Then run the script through computer use.
- [ ] **Step 4: Watch the build.** Watch `release-studio.yml` until `studio-v1.1.0` exists with both assets. If it fails, read the run's log, fix, bump nothing (the same version), and push the fix.
- [ ] **Step 5: Install Studio.** With Dray's OK, run `install-studio.ps1` on the PC through computer use. Expected: `install-report.txt` reads "Installed Drayspo Studio v1.1.0", and the shortcuts point at the exe.
- [ ] **Step 6: Check it with Dray.** He launches Studio from the shortcut. The splash should play, the sidebar should show the categories, and Check for updates should say "Studio is up to date.". He then makes the first Publish, as v1.0.0, and checks the footer on drayspo.com.

---

## Appendix A: Lovable prompt (Task 13)

> Please make these changes. Keep every existing section, animation and style as it is unless this says otherwise.
>
> **1. Config schema (`src/config/schema.ts`).** Every addition must be optional or have a default, so older configs still validate.
> - Add `"tools"` to `SECTION_IDS`, between `github` and `music`.
> - Add `layout.categories`: an array of `{ id: string, label: string, sections: SectionId[] }`. Its default is:
>   - `[{id:"home",label:"Home",sections:["hero","about","experience","skills"]}, {id:"work",label:"Work",sections:["projects","github","tools"]}, {id:"personal",label:"Personal",sections:["music","thoughts"]}, {id:"contact",label:"Contact",sections:["contact"]}]`
> - Add `content.tools`: an array of `{ name: string, url: string, icon?: string, note?: string }`, defaulting to `[]`.
> - Add a top-level optional `release`: `{ version: string, date: string, notes?: string }`.
> - Add those defaults to `src/config/default.json` too, with `"tools"` in `sectionOrder` and `hiddenSections` unchanged.
> - Add a helper `resolveCategories(config)` that returns the categories with only visible sections, in this order of rules:
>   - a section in more than one category stays only in the first;
>   - a visible section that's in no category is appended to the first category;
>   - categories with no visible sections are dropped.
>   - Order comes from each category's `sections` array.
>
> **2. One page, category views.**
> - The page renders only the active category's sections. The active category comes from the URL hash, using these rules:
>   - `#<categoryId>` opens that category;
>   - `#<sectionId>` opens the category containing it and scrolls to that section;
>   - `#thoughts/<postId>` opens the category containing Thoughts and opens that post (keep the existing behaviour);
>   - anything else opens the first category.
> - Listen to `hashchange`, so Back and Forward switch categories.
> - Update `resetToHome` (`src/lib/home-start.ts`) so it no longer drops category or section hashes, and keeps the `#thoughts/` deep link working.
> - Switching categories scrolls to the top with a short liquid fade or morph between views. Make it instant when animation intensity is 0 or the user prefers reduced motion.
> - Refresh ScrollTrigger and the liquid entrance animations for the newly shown sections. The intro screen still plays only once per page load.
>
> **3. Side nav (`SideNav.tsx`).**
> - Show one pill per category (its `label`), with the existing goo indicator on the active category. Clicking a pill sets `location.hash` to the category id.
> - Under the active category's pill, list its visible sections as smaller text links (Hero shows as "Home", plus the existing labels, plus Tools → "Tools").
> - Scroll-spy highlights the current section link, and clicking one smooth-scrolls to it within the current view.
> - The mobile burger menu shows the same structure.
>
> **4. New Tools section (`id="tools"`, heading "Tools I use").**
> - A responsive grid of glass cards: 4 columns on desktop, 2 on tablet, 1 on mobile. Use the same glass styling as the GitHub cards.
> - Each card shows:
>   - the icon (`<img>`, about 48 px, rounded 14 px, lazy-loaded);
>   - the name;
>   - the `note` if set, otherwise the URL's host without `www.`;
>   - a small external-link arrow.
> - The whole card is `<a href={url} target="_blank" rel="noopener noreferrer">`.
> - If `icon` is missing or fails to load, show a rounded tile with the name's first letter in white on the theme's primary colour.
> - If `content.tools` is empty, the section renders nothing.
> - Register it in the section map in `src/routes/index.tsx`.
>
> **5. Site-wide footer.**
> - Remove the footer from the Contact section.
> - Add one footer that appears under every category view: `© {content.name} · v{release.version}`. Leave out the ` · v…` part when there's no `release`.
>
> **6. Tests (vitest).**
> - Old configs without `categories`, `tools` or `release` still parse.
> - `resolveCategories` handles duplicates, unassigned and hidden sections.
> - Hash resolution: a category id, a section id, `#thoughts/<id>`, and an unknown hash.
> - The Tools section renders nothing for an empty list, and the letter tile when there's no icon.
>
> Don't change `vite.config.ts`, and don't add new dependencies.
