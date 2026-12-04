# Drayspo Studio

A desktop app for editing drayspo.com: profile, categories and sections, thoughts, projects, tools, experience, skills, theme colours, your hero card, your resume, your Apple Music playlist, and a live "now playing".

```
 Studio (DrayspoStudio.exe)
   ├─ edit ──► local draft  (%USERPROFILE%\.drayspo-studio\draft.json, autosaved)
   ├─ Preview draft ─► the real site on http://127.0.0.1:4321 with your draft
   ├─ Save draft to GitHub ─► content branch: content/draft.json   (never shipped)
   ├─ Publish v1.2 ─► content/live.json  +  runs "Publish to drayspo.com"  →  release site-v1.2
   └─ Now playing ─► now-playing branch: now-playing.json  (read by the site every minute)
```

Nothing reaches the live site until you press **Publish**. The publish workflow checks the content against the site's schema before building, so a bad edit fails the build instead of breaking the page.

## Install

1. **Download the installer.** On GitHub, open the repo's **Releases**, pick the newest **Drayspo Studio vX.Y**, and download `DrayspoStudio-X.Y-setup.exe`. Windows may say "Windows protected your PC" because the file isn't code-signed: choose **More info › Run anyway**.
2. **Run it and click Install.** It installs Studio for you only (no admin needed) into `%LOCALAPPDATA%\Programs\Drayspo Studio`, adds Start menu and desktop shortcuts and an uninstaller (Settings › Apps), and, if you leave the box ticked, installs Git and Bun with winget so **Preview draft** works. Running it again over an existing install updates it in place; your settings and drafts are kept.
3. **Open Studio** and paste your GitHub token when asked (first run only). Create it under GitHub › Settings › Developer settings › Fine-grained tokens:
   - Repository access: **Only select repositories** › **Drayspo**
   - Permissions: **Contents: Read and write** and **Actions: Read and write**
   - An expiry date, with a reminder before it runs out.

The token lives in Windows Credential Manager, never in a file.

## Everyday use

- **Start-up.** A splash plays while Studio loads your draft, connects to GitHub, gets the latest content and checks for updates. If GitHub doesn't answer within 8 seconds, Studio opens offline and keeps trying.
- **Sidebar.** Your tabs fold under your site's categories (Home, Work, Personal, Contact…); click a category to open or close it. A dot marks the tab you're on, GitHub is tagged AUTO (it reads your GitHub link), and Tools shows how many tools you have. Sections you've taken off the site sit under "Not on the site". Settings (Categories, Resume, Advanced) and your Studio version are at the bottom.
- **Categories.** Each category is a column. Switch a section between Shown and Hidden, move it with ⋯ › Move to, or take it off the site (nothing is deleted). **+ Add section** brings back a section or moves one in. A category's ⋯ menu renames, hides, reorders or deletes it; deleting asks where its sections go. The "Site menu" strip shows what visitors see.
- **Tools.** Paste a tool's link and press **+ Add tool**: Studio fetches the site's icon and name. **Add many…** takes a list, one per line: `Name = Link = Description = Group` (or with `|` or tabs, so you can paste rows from a spreadsheet), shows a preview, then adds them and fetches their icons in the background. Make your own groups with **+ New group** and pick one per tool; on the site each group gets a heading. **Refresh icon** tries again; **Choose icon file…** uses your own. Icons are saved as PNG and published with your content.
- **Shortcuts.** Ctrl+A, C, X, V and Z work in every field (any keyboard layout, Caps Lock on or off), right-click a field for Cut/Copy/Paste/Select all, and Ctrl+S saves your draft to GitHub.
- **Preview draft** builds and opens the real site with your draft. **Save draft to GitHub** backs it up without changing the live site.
- **Publish** suggests the next version (v1.0, v1.1, v1.2 …) and says whether the site's code or only content changed since the last release. Type v2.0 for a big change, and add what changed. Studio follows the build until drayspo.com is updated and the release `site-vX.Y` exists on GitHub. The version shows in the site's footer.
- **Sync ▾** › *Pull latest content* reloads your draft from GitHub; *Sync from dev* brings Lovable's latest design and code into the repo.
- **Thoughts:** *Estimate minutes from post* and *Set link from title* (`#thoughts/<id>`).
- **Music:** paste an Apple Music playlist link. *Start syncing music* reads what's playing in Apple Music, iTunes or music.apple.com every few seconds and updates the site.
- **Resume:** *Choose new resume PDF…* checks it contains your name and cleans Word's metadata. *Download name* sets the file name visitors get (empty means “<your name>-Resume.pdf”). Both go live when you Publish.

## Updates

When a new Studio is out, Studio shows **A new version is ready** with what's new. **UPDATE NOW** saves your draft, downloads the new build (with progress), checks it against its checksum, and reopens Studio on the new version. **Later** keeps the update in the sidebar card and the bottom bar; **Check for updates** looks again any time.

The previous version is kept: **Advanced › Roll back to the previous version** goes back to it.

## Releases

| Tag | Made by | When |
|---|---|---|
| `site-vX.Y` | `publish.yml` | After a Publish has deployed successfully. Notes: your "What changed" plus the commits since the last site release. |
| `studio-vX.Y` | `release-studio.yml` | When `tools/studio/VERSION` changes on `main`. It tests and builds, on Windows, `DrayspoStudio-X.Y-setup.exe` (the installer) and `DrayspoStudio-X.Y-win64.zip` (+ `.sha256`, what Studio's updater downloads). Notes come from `CHANGELOG.md`. |

Versions have two numbers (1.0, 1.1, 2.0). To release a new Studio: change the code, add a `## vX.Y — date` section to `CHANGELOG.md`, put `X.Y` in `VERSION`, and push. Releases from before v1.0 (`studio-v1.0.0`, `studio-v1.1.0`) are ignored and can be deleted on GitHub.

## Running from source (development)

`start-studio.bat` runs `studio.py` with Python 3.12 (it creates `.venv` and installs `requirements.txt`). In this mode **UPDATE NOW** tells you to `git pull` instead. Tests: `pip install pytest` then `python -m pytest tests` (the UI tests need a display). Build the exe locally with `pip install -r requirements-build.txt` and `pyinstaller build/studio.spec`. `python build/make_splash_frames.py` (needs Pillow and numpy) redraws the splash animation.

## Security

- The site is static, so there's no endpoint anyone could post changes to. Every write goes through the GitHub API with your token.
- Studio only connects with a token that belongs to the repo owner (`draymcfarlane`) and can push to the repo.
- Updates are only installed from this repo's releases, and only if the download matches its published SHA-256.
- The preview server listens on `127.0.0.1` only.
- Keep 2FA on your GitHub account, and give the token an expiry date.

## Where everything lives

| Place | What's there |
|---|---|
| `content` branch | `content/draft.json`, `content/live.json` (written only by Publish), the resume, the hero photo, and `content/media/tools/` (tool icons) |
| `now-playing` branch | `now-playing.json`: only the current song |
| `main` | The site code from Lovable, plus the published resume and hero photo |
| `%LOCALAPPDATA%\Programs\Drayspo Studio` | The app. `_previous` holds the last version for rollback |
| `%USERPROFILE%\.drayspo-studio` | Your working draft, settings, media and the preview copy of the site (`site\`) |

Don't delete the `content` or `now-playing` branches: the site's build and the Music section read from them.
