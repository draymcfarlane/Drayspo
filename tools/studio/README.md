# Drayspo Studio

A desktop app for editing drayspo.com: profile, categories and sections, thoughts, projects, tools, experience, skills, theme colours, your hero card, your resume, your Apple Music playlist, and a live "now playing".

```
 Studio (DrayspoStudio.exe)
   ├─ edit ──► local draft  (%USERPROFILE%\.drayspo-studio\draft.json, autosaved)
   ├─ Preview draft ─► the real site on http://127.0.0.1:4321 with your draft
   ├─ Save draft to GitHub ─► content branch: content/draft.json   (never shipped)
   ├─ Publish v1.2.3 ─► content/live.json  +  runs "Publish to drayspo.com"  →  release site-v1.2.3
   └─ Now playing ─► now-playing branch: now-playing.json  (read by the site every minute)
```

Nothing reaches the live site until you press **Publish**. The publish workflow checks the content against the site's schema before building, so a bad edit fails the build instead of breaking the page.

## Install

1. **Install Bun and Git** (Preview runs the site locally with them). `install-tools.bat` installs Bun with winget; get Git for Windows from git-scm.com if `git --version` doesn't work.
2. **Double-click `install-studio.bat`.** It downloads the latest Studio from the repo's GitHub Releases, checks it, installs it in `%LOCALAPPDATA%\Programs\Drayspo Studio` (no admin needed) and adds **Drayspo Studio** to your Desktop and Start menu.
3. **Open Studio** and paste your GitHub token when asked (first run only). Create it under GitHub › Settings › Developer settings › Fine-grained tokens:
   - Repository access: **Only select repositories** › **Drayspo**
   - Permissions: **Contents: Read and write** and **Actions: Read and write**
   - An expiry date, with a reminder before it runs out.

The token lives in Windows Credential Manager, never in a file.

## Everyday use

- **Start-up.** A splash plays while Studio loads your draft, connects to GitHub, gets the latest content and checks for updates. If GitHub doesn't answer within 8 seconds, Studio opens offline and keeps trying.
- **Sidebar.** Your tabs are grouped by your site's categories (Home, Work, Personal, Contact…), with Settings (Categories, Resume, Advanced) at the bottom. GitHub shows as "automatic": it reads your GitHub link.
- **Categories.** Create, rename, reorder and delete categories, and move sections between them with **Move to…**. On the site, the menu shows your categories and each category shows only its own sections. Untick a section to hide it.
- **Tools.** Paste a tool's link and press **+ Add tool**: Studio fetches the site's icon and name. **Refresh icon** tries again; **Choose icon file…** uses your own (PNG, ICO, SVG, JPG, WebP or GIF, up to 512 KB). Icons are published with your content, so visitors never load them from another site.
- **Preview draft** builds and opens the real site with your draft. **Save draft to GitHub** backs it up without changing the live site.
- **Publish** suggests the next version: a patch (1.2.3 → 1.2.4) when only content changed, a minor (→ 1.3.0) when the site's code changed since the last release. Change it if you like and add what changed. Studio follows the build until drayspo.com is updated and the release `site-vX.Y.Z` exists on GitHub. The version shows in the site's footer.
- **Sync ▾** › *Pull latest content* reloads your draft from GitHub; *Sync from dev* brings Lovable's latest design and code into the repo.
- **Thoughts:** *Estimate minutes from post* and *Set link from title* (`#thoughts/<id>`).
- **Music:** paste an Apple Music playlist link. *Start syncing music* reads what's playing in Apple Music, iTunes or music.apple.com every few seconds and updates the site.
- **Resume:** *Choose new resume PDF…* checks it contains your name and cleans Word's metadata. It goes live when you Publish.

## Updates

When a new Studio is out, Studio shows **A new version is ready** with what's new. **UPDATE NOW** saves your draft, downloads the new build (with progress), checks it against its checksum, and reopens Studio on the new version. **Later** keeps the update in the sidebar card and the bottom bar; **Check for updates** looks again any time.

The previous version is kept: **Advanced › Roll back to the previous version** goes back to it.

## Releases

| Tag | Made by | When |
|---|---|---|
| `site-vX.Y.Z` | `publish.yml` | After a Publish has deployed successfully. Notes: your "What changed" plus the commits since the last site release. |
| `studio-vX.Y.Z` | `release-studio.yml` | When `tools/studio/VERSION` changes on `main`. It tests and builds `DrayspoStudio-X.Y.Z-win64.zip` (+ `.sha256`) on Windows and attaches them. Notes come from `CHANGELOG.md`. |

To release a new Studio: change the code, add a `## X.Y.Z — date` section to `CHANGELOG.md`, put `X.Y.Z` in `VERSION`, and push.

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
