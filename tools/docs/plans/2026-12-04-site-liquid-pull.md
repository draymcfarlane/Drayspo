# drayspo.com liquid pull and full tool descriptions: plan

Spec: tools/docs/specs/2026-12-04-site-tools-nav-liquid-pull-design.md (approved 2026-12-04)

## Task 1: Publish syncs Lovable's code first (this repo)
- `.github/workflows/sync-upstream.yml`: add the `workflow_call` trigger.
- `.github/workflows/publish.yml`:
  - Add a first job, `sync`, that `uses: ./.github/workflows/sync-upstream.yml`, with contents: write and secrets: inherit.
  - build: `needs: sync`, `if: ${{ !cancelled() }}`, plus a step "Warn when the site code couldn't be synced".
  - deploy and release: spell out `!cancelled()` together with the direct need's result, because a failed ancestor would
    otherwise skip them through the implicit success().
- Tests in `tools/studio/tests/test_workflows.py`:
  - test_sync_from_lovable_can_be_run_by_publish
  - test_publish_syncs_lovable_code_before_building
  - test_a_failed_sync_still_publishes_content_from_main
- Verify: `pytest tools/studio/tests/test_workflows.py` → all pass; `actionlint` is clean; full Studio suite is green.

## Task 2: Site changes (Lovable project d12d6dd0)
- Send the spec's sections 1 and 3, with the prototype's look and timings, to Lovable.
- Pure module `src/lib/category-pull.ts`, overlay `src/components/CategoryPull.tsx`, flood replaces the dissolve in
  `src/routes/index.tsx`, a Next link at the end of each category view.
- `.tool-note` without a clamp, and `.tool-grid` using auto-fill minmax(260px, 1fr).
- Lovable adds the vitest cases named in the spec. Review its diff.

## Task 3: Ship Task 1 from Dray's PC
- Dray saves the two workflow files. `ship-1204.bat` copies the tests and docs, commits and pushes.

## Task 4: Verify and go live
- After Lovable's change reaches main, build main with the published content.
- Check with Playwright:
  - no description is cut at 1440, 1180, 1024, 900, 768 or 390 px;
  - pull down / stop short / flood / pull up lands at the end / a pill floods / the Next link;
  - reduced motion gives a bar with no goo.
- Dray presses Publish. Check that the run synced first, that site-v1.1 exists, and that drayspo.com shows the new
  design.
