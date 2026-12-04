# drayspo.com: approved Tools and nav live, full descriptions, liquid pull between categories

Date: 2026-12-04 · Status: approved by Dray 2026-12-04 (after seeing the prototype video)

## Why

Dray approved Tools B (note cards) and Nav A on 2026-12-03, but drayspo.com still shows the old design. The cause: Publish
builds whatever is on main at that moment, and Lovable's code (b81de82) only reached main with the scheduled sync at
07:59 UTC on 2026-12-04, after the 17:38 UTC Publish. He also wants every tool description shown in full, his tool groups
shown apart, and a way to scroll on into the next category with a liquid animation.

## Goals

1. Every tool card shows its whole description at every width.
2. Publish always builds from Lovable's latest site code, so an approved design can't miss a release again.
3. Scrolling past the end of a category carries you into the next one with a liquid "pull to the next" animation;
   scrolling up past the top carries you back.
4. The approved designs go live: Tools B note cards split by Dray's groups, and Nav A.

## Non-goals and anti-goals

- No single long page. Each category stays its own view (the "one long page" option was rejected as heavier).
- No snap-on-first-touch. A small accidental scroll at the bottom must never switch category
  (rejected "snap on the edge" option).
- No changes to Studio in this round.

## Approaches considered

- **Pull to the next (picked by Dray):** each category stays its own view; extra scroll at an edge raises liquid that
  floods into the neighbouring category. Light, keeps the current structure, gives the animation a clear moment.
- One long page with gooey waves at the boundaries: heavier (all sections load at once), and the page gets very long.
- Snap on the edge: quicker, but easy to trigger by accident.

## Design

### 1. Tool descriptions in full (site, via Lovable)
- Remove the 3-line clamp on `.tool-note`.
- Grid: `repeat(auto-fill, minmax(260px, 1fr))` as in the Nav A mock, in place of fixed 2/3 columns, so cards never get
  narrow enough to look cramped. Cards in a row keep equal height.
- Measured before the change: at 1024 px and 768 px wide, 10 of the 23 descriptions are cut.

### 2. Publish syncs first (workflows, saved by Dray)
- `sync-upstream.yml` gains a `workflow_call` trigger.
- `publish.yml` runs it as a first job (contents: write). The build job `needs` it but runs if it failed
  (`!cancelled()`), so a broken Lovable build never blocks a content-only Publish. It builds main as it stands, and
  leaves a warning in the run summary.
- Studio needs no change: its Publish button already runs `publish.yml`.

### 3. Liquid pull between categories (site, via Lovable)
- **Order:** the nav order (Home → Work → Personal → Contact). No pull past the ends.
- **Down:**
  - At the very bottom of the page (footer in view), further downward input builds a "pull". Input means wheel,
    trackpad, touch drag, or PageDown / Space / ↓.
  - Liquid in the brand purple-to-pink gradient, with a gooey edge, rises from the bottom edge in step with the pull.
  - It carries the next category's name, e.g. "Personal ↓".
- **Up:**
  - At the very top of a category, upward input pulls liquid down from the top edge, with "↑ Work".
  - You land at the end of the previous category. *(My call: landing at its top would undo where you were.)*
- **Threshold:**
  - About a third of the viewport height of extra scroll.
  - Input only counts after the page has rested at the edge for about 150 ms, so trackpad momentum hitting the bottom
    can't trigger it.
  - If you stop short (no input for about 250 ms), the liquid drains back.
- **Past the threshold:**
  - The liquid floods the screen (about 450 ms).
  - The hash changes (#personal), so Back works, and the view swaps underneath.
  - The liquid then drains away to reveal the new category (about 450 ms).
- **Pills:** clicking a pill for another category plays the same flood, in place of today's 240 ms dissolve. Section
  links inside a category still scroll smoothly, as now.
- **Always reachable:**
  - Each category ends with a small "Next: Personal ↓" link (focusable, keyboard and screen-reader friendly) that
    plays the flood.
  - *(My call: it's also the visible hint that there's more below.)*
- **Reduced motion, or animation intensity 0:** no liquid. The pull shows a plain bar with the name, and the switch
  uses the existing fade.
- **Phones:** the same pull, driven by touch. The page's own overscroll bounce is turned off so it doesn't fight the pull.
- **Performance:** a single fixed overlay, animated with transforms and the existing gooey filter. Nothing is mounted
  until a pull starts.

### 4. Go live
After Lovable's change is synced to main, Publish (from Studio). The Publish workflow change ships at the same time.

## Left to the builder
- The exact wave shape and easing of the liquid.
- How it is drawn: the existing GooeyDefs filter or a clip-path wave.
- The exact pixel threshold, within "about a third of the viewport".
