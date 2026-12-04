<p align="center">
  <a href="https://drayspo.com"><img src="tools/docs/readme/banner.svg" alt="Drayspo: portfolio site and Studio desktop app" width="100%"></a>
</p>

<p align="center">
  <a href="https://drayspo.com"><img alt="drayspo.com latest release" src="https://img.shields.io/github/v/release/draymcfarlane/Drayspo?filter=site-*&label=drayspo.com&color=7C3AED&style=for-the-badge"></a>
  <a href="https://github.com/draymcfarlane/Drayspo/releases?q=studio&expanded=true"><img alt="Drayspo Studio latest release" src="https://img.shields.io/github/v/release/draymcfarlane/Drayspo?filter=studio-*&label=Studio&color=DB2777&style=for-the-badge"></a>
  <a href="https://github.com/draymcfarlane/Drayspo/actions/workflows/publish.yml"><img alt="Publish workflow status" src="https://img.shields.io/github/actions/workflow/status/draymcfarlane/Drayspo/publish.yml?label=publish&style=for-the-badge"></a>
</p>

<p align="center">
  <b>Dray McFarlane's portfolio, and the desktop app that runs it.</b><br>
  <a href="https://drayspo.com">Visit drayspo.com</a> ·
  <a href="#drayspo-studio">Get Drayspo Studio</a> ·
  <a href="#how-it-fits-together">How it fits together</a>
</p>

<p align="center"><img src="tools/docs/readme/wave.svg" width="100%" alt=""></p>

## Two parts, one site

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="public/icon-192.png" width="56" alt=""><br>
      <h3>drayspo.com</h3>
      The portfolio itself: who I am, what I build and what I'm into, in four views (Home, Work, Personal and Contact). It's a static React site, prerendered and served from GitHub Pages. Every word, link, tool and colour comes from one content file.
    </td>
    <td width="50%" valign="top">
      <img src="tools/studio/studio.png" width="56" alt=""><br>
      <h3>Drayspo Studio</h3>
      A Windows app for editing that content without touching code. Write a draft, preview it on the real site, then publish it as a numbered release. Studio keeps itself up to date from this repo's releases.
    </td>
  </tr>
</table>

## drayspo.com

<p align="center"><img src="tools/docs/readme/site-home.jpg" alt="drayspo.com home page: name, hero card with photo, and the category nav" width="100%"></p>

- **Categories instead of one long scroll.** Home, Work, Personal and Contact each have their own view. The nav marks where you are and lists that category's sections beside it.
- **Liquid motion.** The site has a WebGL background and gooey pills and highlights. Keep scrolling at the end of a category, and liquid rises, floods the screen and drains into the next one.
- **Tools I use.** Note cards with each tool's icon, link and note, split into the groups set in Studio.
- **Light, dark or auto,** where auto follows sunrise and sunset.
- **Built for phones too,** with a full-screen liquid menu.

<table>
  <tr>
    <td width="68%" align="center">
      <img src="tools/docs/readme/site-liquid-pull.gif" alt="Scrolling past the end of Work: liquid rises with 'Personal', floods the screen and drains into Personal" width="100%"><br>
      <sub>Keep scrolling at the end of a category to pull the next one in.</sub>
    </td>
    <td width="32%" align="center">
      <img src="tools/docs/readme/site-phone-menu.gif" alt="Phone menu: liquid fills the screen with the categories, then floods into Personal" width="100%"><br>
      <sub>On a phone, the menu is the same liquid.</sub>
    </td>
  </tr>
</table>

<table>
  <tr>
    <td width="62%"><img src="tools/docs/readme/site-tools.jpg" alt="Tools I use: note cards under the heading Design, mobile and enterprise" width="100%"></td>
    <td width="19%"><img src="tools/docs/readme/site-phone.jpg" alt="Projects on a phone" width="100%"></td>
    <td width="19%"><img src="tools/docs/readme/site-phone-menu.jpg" alt="The phone menu open on Work, with its sections" width="100%"></td>
  </tr>
</table>

<p align="center"><img src="tools/docs/readme/wave.svg" width="100%" alt=""></p>

## Drayspo Studio

<p align="center"><img src="tools/docs/readme/studio-update.png" alt="Drayspo Studio showing 'A new version is ready': version 1.1 is out, you have version 1.0, with what's new and an Update now button" width="100%"></p>
<p align="center"><sub><b>Check for updates</b> reads this repo's releases. When a new Studio version is out, it shows what's new and installs it with one click.</sub></p>

- **Draft, preview, publish.**
  - Edits save as a draft, on your PC and on GitHub.
  - **Preview draft** runs the real site on your PC with your draft.
  - **Publish** asks for a version (like v1.2) and notes, then the site rebuilds in a minute or two.
- **Categories.** Each category is a column. Add sections, switch them between Shown and Hidden, or take them off the site without losing anything.
- **Tools.** Make your own groups, and paste a whole list with **Add many…** (Name = Link = Description = Group). Studio fetches each tool's icon, falling back to the site's favicon.
- **Everything else on the site:** profile, hero card photo, experience, skills, projects, thoughts, music and your resume PDF.
- **Sync from dev** brings in the latest site code from the site editor. Publish does this first anyway.
- **Updates itself** from this repo's releases, with the notes shown before it installs.

<table>
  <tr>
    <td width="50%" align="center"><img src="tools/docs/readme/studio-tools.png" alt="Studio's Tools tab: tools in groups with their icons, Figma selected" width="100%"><br><sub>Tools, in your own groups.</sub></td>
    <td width="50%" align="center"><img src="tools/docs/readme/studio-categories.png" alt="Studio's Categories tab: Home, Work, Personal and Contact as columns of sections" width="100%"><br><sub>Categories and the sections in each.</sub></td>
  </tr>
</table>

### Install Studio

1. Download `DrayspoStudio-X.Y-setup.exe` from the newest **Drayspo Studio** release on the [Releases page](https://github.com/draymcfarlane/Drayspo/releases?q=studio&expanded=true). Windows may warn that the file isn't code-signed: choose **More info › Run anyway**.
2. Run it and click **Install**. It needs no admin rights. Leave the box ticked to install Git and Bun, which **Preview draft** needs.
3. Open Studio and paste a GitHub token on first run. The token steps are in [`tools/studio/README.md`](tools/studio/README.md).

<p align="center"><img src="tools/docs/readme/wave.svg" width="100%" alt=""></p>

## How it fits together

```mermaid
flowchart LR
  editor["Site editor<br/>site design and code"] -- "Sync from upstream" --> main[("main")]
  studio["Drayspo Studio"] -- "Save draft" --> content[("content branch")]
  studio -- "Publish vX.Y" --> publish{{"Publish workflow"}}
  main --> publish
  content --> publish
  publish -- "sync, test, build, deploy" --> site(["drayspo.com"])
  publish -- "tag site-vX.Y" --> releases[("Releases")]
  main -- "VERSION change" --> release{{"Release Studio"}}
  release -- "setup .exe and zip" --> releases
  releases -- "Check for updates" --> studio
  classDef app fill:#7C3AED,stroke:#5B21B6,color:#fff
  classDef flow fill:#DB2777,stroke:#9D174D,color:#fff
  class studio,site,editor app
  class publish,release flow
```

- **The site's code** is designed and edited in the site editor. The **Sync from upstream** workflow copies it into `main`, so edits made directly to the app code here are overwritten by the next sync. See [`tools/upstream-sync/README.md`](tools/upstream-sync/README.md).
- **The content** lives on the `content` branch. Studio writes the draft there, and **Publish** promotes it to `live.json`.
- **Publish** brings in the site editor's latest code first, checks the content against the site's schema, runs the tests, builds, deploys to GitHub Pages and tags the release `site-vX.Y`.
- **Studio releases** are built on Windows whenever `tools/studio/VERSION` changes, and published as `studio-vX.Y` with the setup `.exe`.

## Working on the site locally

```sh
bun install
bun run dev      # local dev server
bun run test     # unit tests
bun run build    # static site in dist/client
```

| Folder | What's in it |
| --- | --- |
| `src/`, `public/` | The site, synced from the site editor. Don't edit the app code here. |
| `tools/studio/` | Drayspo Studio (Python and Tk), its installer and its tests |
| `tools/upstream-sync/` | Copies the site editor's code into `main` |
| `tools/content/` | Content schema checks used by Publish and Preview |
| `tools/docs/readme/` | The images in this README |
| `.github/workflows/` | Publish, Sync from upstream and Release Studio |

<p align="center"><img src="tools/docs/readme/wave.svg" width="100%" alt=""></p>

<p align="center"><sub>Built by Dray McFarlane · <a href="https://drayspo.com">drayspo.com</a></sub></p>
