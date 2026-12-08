# SmartVault Desktop UI Audit — Implementation Plan

**Date:** 2026-12-08  
**Source:** [Desktop UI audit](../desktop-ui-audit.md) and the user's request for
phase-by-phase manual visual approval.

## Summary

Implement the audit findings in five independently reviewable phases. Each
phase includes focused regression tests and a Windows manual-visual checklist.
A phase is complete only when its automated checks pass **and** the user marks
its manual checklist as passed. Pause after each phase for user feedback before
starting the next one or merging the phase branch.

The plan preserves the document indexing limits: 60 PDF pages and 80 chunks
per file by default. It improves truthful coverage messaging and keeps preview
behavior aligned with indexed results; it does not attempt to index every page
or chunk of a large PDF.

## Technical Context

| Area | Current project |
|---|---|
| Language / UI | Python 3.12, PySide6 |
| Desktop structure | `SmartVaultWindow` page stack; Home, Folder Watch, Find, and shared Preview |
| Data and search | SQLite repositories; separate photo and document/OCR pipelines |
| Background work | Existing Qt worker objects and signals; UI widgets remain on the UI thread |
| Tests | pytest, PySide6 offscreen, local mock embedders and synthetic fixtures |
| Main source files | `src/sfs/desktop/views/{folders_view,find_view,home_view}.py`, `src/sfs/desktop/preview_pane.py`, `src/sfs/desktop/workers.py`, `src/sfs/storage/repositories.py`, `src/sfs/docs/` |
| Current PDF limits | `doc_max_pages_per_pdf=60`; `doc_max_chunks_per_file=80` |

The current index cap is intentional. The pipeline truncates to the first
configured number of chunks, so very large files can have incomplete search
coverage, biased toward earlier pages. The UI should disclose this tradeoff.
Do not raise or remove the limits as part of this work.

### Project constraints

- Keep photo search and document/OCR search separate; do not mix their scores,
  results, workers, or indexes.
- Do not send images, PDFs, OCR text, or document contents to any LLM. Test
  with synthetic/local fixtures.
- Keep slow work off the UI thread and communicate results through Qt signals.
  Do not wrap ONNX calls in Python `ThreadPoolExecutor`.
- Never show a modal dialog synchronously from `dropEvent()`; preserve deferred
  drop-signal handling.
- Add a real regression test for every corrected behavior. Use offscreen Qt
  tests and local mock embedders.
- If implementation requires persisted schema changes, bump the schema version
  and preserve the existing automatic database backup/upgrade behavior. Prefer
  a clear coverage notice that avoids a schema change when adequate.
- Follow `AGENTS.md`: one feature branch per phase, do not discard existing
  worktree changes, run the full suite before merge, and wait for the user's
  visual approval.

**Baseline safety:** The worktree contained pre-existing modifications when
this plan was written. Before implementation, inspect and preserve them; do
not reset or overwrite them while preparing phase branches.

## Constitution Check

No separate `constitution.md` or project topology was found. The applicable
project principles are in [`AGENTS.md`](../../AGENTS.md) and
[`docs/HANDOFF.md`](../HANDOFF.md).

| Principle | Plan decision | Gate |
|---|---|---|
| Local-only personal content | Keep all indexing, search, and fixtures local; no LLM content flow | Review each phase for data leaving the device |
| Photo/document isolation | Keep their separate modes, repositories, and worker pipelines | Existing isolation tests remain green |
| Qt thread affinity | Database summaries may use efficient SQL; heavier preview/index work remains on workers | No worker directly changes widgets |
| Windows drag/drop | Keep the current deferred drop signal; Browse is an additional path | Explorer drag-in manual check after UI changes |
| Error honesty | Show actual status/errors; no success-shaped fallback | Tests assert visible state and exact outcomes |
| Regression quality | Add focused tests against production code paths | Focused tests per phase, full suite at final gate |
| Branch hygiene | One feature branch per phase and preserve current edits | No merge before tests and user visual approval |

**Gate result:** Pass, provided these constraints are retained.

## Applied Guidelines

- **Project PySide skill**: signal-based UI communication, widget/thread
  affinity, accessible interactions, and focused pytest-qt coverage.
- **Qt Company `qt-ui-design` reference**: clear visual hierarchy, accessible
  state, purposeful controls, and responsive layout.
- **Joey-1123 `py-side6-gui-design` reference**: PySide widget composition,
  sizing, and consistent desktop interaction patterns.
- The `guidelines` lookup found no migration/transformation guideline matching
  this UI-only change.

Reuse `sfs.desktop.design` tokens, Fluent icons, and components rather than
adding another visual system.

## Phase Completion Protocol

For each phase:

1. Implement only that phase on its own `feat/...` branch, preserving existing
   worktree changes.
2. Run the phase's focused tests and address any regressions.
3. Launch the real Windows app and perform the manual checklist in this plan.
4. Share the phase result and pause. The user marks it **Pass** or reports what
   needs adjustment.
5. Do not start the next phase or merge this phase until the user approves.

Offscreen tests prove behavior and geometry, not final Windows font rendering.
The user's native visual check is therefore a required phase gate, not an
optional polish step.

## Implementation Phases

### Phase 1 — Folder Watch trust and safe actions

**Plan items:** 1.1–1.4  
**Requirements:** REQ-001, REQ-002, REQ-003  
**Primary files:** `src/sfs/desktop/views/folders_view.py`, related desktop UI
tests.

**Scope**

- Derive row and summary status from actual pipeline state. Show a truthful
  neutral state for roots with no successful indexing; never show “Just now”
  merely because the pipeline is idle.
- Synchronize list selection, row styling, checkboxes, selected count, and
  Remove enabled state in both directions.
- Remove the nonfunctional List/Grid and ellipsis controls rather than
  inventing actions for them. Keep one clear folder-list presentation.
- Remove the inert “Last Updated” control unless a concrete sort behavior is
  required; default this plan to removing it to reduce clutter.
- Confirm destructive removal and state clearly that only the app's index/root
  registration is removed; source files are untouched. Cancel must be harmless.

**Tasks**

- [ ] T001 [Plan:1.1] Derive folder-row and summary status from actual indexing, paused, idle, and error state in `src/sfs/desktop/views/folders_view.py`; add regression tests in `tests/test_desktop_window.py`.
- [ ] T002 [Plan:1.2] Synchronize checkbox and QListWidget selection in `src/sfs/desktop/views/folders_view.py`; cover mouse, keyboard, selected count, and Remove state in `tests/test_desktop_window.py`.
- [ ] T003 [Plan:1.2] Remove inert List/Grid, sort, and row-more affordances from `src/sfs/desktop/views/folders_view.py`; update UI tests to assert only working controls are presented.
- [ ] T004 [Plan:1.3] Add a confirmation step to watched-root removal in `src/sfs/desktop/views/folders_view.py`; test cancel, confirm, index cleanup, and source-file preservation.
- [ ] T005 [Plan:1.4] Pause after Phase 1 tests, present the Windows checklist to the user, and record approval or requested corrections before Phase 2.

**Automated gate**

Run the focused Folder Watch tests in `tests/test_desktop_window.py`, plus any
new tests added for status, selection, and confirmation. Confirm the existing
drag-in deferral tests still pass.

**Your manual visual check**

- Create or select an empty watched folder. Its row must not appear
  successfully indexed; the summary must not claim “Just now.”
- Start indexing, pause, resume, and wait for completion. Visible state and
  progress must match what the app is doing.
- Select/deselect the same row by checkbox, row click, and keyboard. Checkbox,
  highlight, count, and Remove state must always agree.
- Confirm the dead controls are gone and the remaining row actions are clear.
- Start removal and cancel: the row and its source file remain. Confirm removal:
  the row/index disappears but the source file still exists.
- Check the page at 880×560 and 1180×760; controls and text must not clip.

**Phase success:** All automated checks pass and the user approves every
visible behavior above.

### Phase 2 — Find feedback and keyboard access

**Plan items:** 2.1–2.3  
**Requirements:** REQ-005, REQ-006  
**Primary files:** `src/sfs/desktop/views/find_view.py`,
`src/sfs/desktop/preview_pane.py`, related Find/preview tests.

**Scope**

- Make query transitions explicit. On a new query, show the query's searching
  state and clear old results or visibly label them as previous results.
  On failure, never leave old results looking like the failed query succeeded.
- Make result rows/cards reachable and selectable using the keyboard, with a
  clear activation path to open the inline preview.
- Expose the selected Find mode, list/grid mode, and Preview tab through
  checkable/selected semantics, not only a QSS `active` property.
- Give icon-only preview controls explicit accessible names and consistent
  shared icons where those controls are touched.

**Tasks**

- [ ] T006 [Plan:2.1] Implement clear searching, success, empty, and failure states in `src/sfs/desktop/views/find_view.py`; add a regression test that renders results, submits a different query, and exercises failure.
- [ ] T007 [Plan:2.2] Add keyboard focus, selection, and activation semantics to result rows/cards in `src/sfs/desktop/views/find_view.py`; test preview selection using keyboard input.
- [ ] T008 [Plan:2.2] Represent Find modes, layout choices, Preview tabs, and icon-only preview controls accessibly in `src/sfs/desktop/views/find_view.py` and `src/sfs/desktop/preview_pane.py`; test selected states and accessible names.
- [ ] T009 [Plan:2.3] Pause after Phase 2 tests, present the Windows checklist to the user, and record approval or requested corrections before Phase 3.

**Automated gate**

Run `tests/test_desktop_phase2.py`, `tests/test_desktop_phase3.py`, and
`tests/test_desktop_window.py`. Preserve strict Documents/Images separation and
the existing stale-worker sequence checks.

**Your manual visual check**

- Search for a query with known local results. Change the query: the screen
  must make it obvious that the new query is running and must not mislabel old
  results.
- Switch between All, Documents, and Images. The selected mode must be
  visually obvious; Documents and Images must still show only their own
  results.
- Use Tab/arrow keys to reach and select a result, then Enter/Space to open it
  in Preview. Confirm focus is visible and does not jump unpredictably.
- Switch Preview, Details, and Text tabs by keyboard and pointer; the selected
  tab must be apparent. Preview icons must have understandable accessible
  names.
- Confirm the empty, searching, and error states have readable spacing and do
  not overlap the results or preview.

**Phase success:** Automated tests pass, keyboard paths work, and the user
approves the visible Find and Preview states.

### Phase 3 — Large-library and large-document responsiveness

**Plan items:** 3.1–3.4  
**Requirements:** REQ-004, REQ-007, REQ-008  
**Primary files:** `src/sfs/desktop/views/folders_view.py`,
`src/sfs/storage/repositories.py`, `src/sfs/docs/repository.py`,
`src/sfs/desktop/preview_pane.py`, `src/sfs/desktop/workers.py`,
`src/sfs/desktop/views/find_view.py`, `src/sfs/config.py`,
`src/sfs/docs/`.

**Scope**

- Replace per-root full-record scans with root-scoped SQL summaries for counts,
  newest timestamps, and OCR counts. Preserve Windows path correctness,
  including roots containing SQL wildcard characters.
- Keep expensive text/detail and PDF rendering work off the UI thread.
  Render PDF pages lazily around the visible/matched page; avoid rescanning
  every loaded page on each resize.
- Bound thumbnail and rendered-page caches by an explicit size/byte policy.
- Keep the existing 60-page and 80-chunk indexing defaults. Align preview
  behavior with the indexed page count so a valid matched page is not silently
  clamped. Add a concise user-visible notice that very large PDFs may only be
  indexed partially. Do not imply that all content was searched.
- Do not add a schema migration merely to show a generic coverage notice. If
  exact physical PDF page counts are later required, treat that as a separately
  reviewed schema change with a version bump and backup test.

**Tasks**

- [ ] T010 [Plan:3.1] Add root-scoped aggregate methods to `src/sfs/storage/repositories.py` and `src/sfs/docs/repository.py`; update `src/sfs/desktop/views/folders_view.py` to use them; test counts and timestamps against seeded records.
- [ ] T011 [Plan:3.2] Make document-detail loading and large text display nonblocking in `src/sfs/desktop/preview_pane.py`; preserve worker-to-UI signal delivery and explicit error reporting.
- [ ] T012 [Plan:3.2] Render PDF pages on demand and bound page pixmaps in `src/sfs/desktop/preview_pane.py`/`src/sfs/desktop/workers.py`; bound thumbnail caching in `src/sfs/desktop/views/find_view.py`; test eviction and matched-page priority.
- [ ] T013 [Plan:3.3] Align preview limits with indexed page metadata and disclose the configured PDF page/chunk coverage in `src/sfs/desktop/preview_pane.py` or the Documents UI; test default caps and higher-page stored results without silently substituting another page.
- [ ] T014 [Plan:3.4] Pause after Phase 3 tests, present the Windows checklist to the user, and record approval or requested corrections before Phase 4.

**Automated gate**

Run repository/document tests and the focused UI/worker tests. Use synthetic
large libraries, long text, and generated multi-page PDFs. Assert exact caps,
coverage messaging, cache bounds, matched-page behavior, cancellation safety,
and no widget access from workers.

**Your manual visual check**

- Open Folder Watch with a large synthetic watched-folder library. Refresh and
  switch pages; the window must remain responsive and status labels must settle
  without a long blank/frozen period.
- Search a generated multi-page PDF containing distinct phrases on early and
  later pages. Verify the app clearly communicates its configured indexing
  limit and does not claim that later unindexed content was searched.
- Open a long text document and a many-page PDF. The matched page should appear
  first; scrolling and resizing should remain usable while other pages load.
- Repeat searches across many unique images. The UI should stay responsive and
  thumbnails should reload normally after cache eviction.
- Confirm photo and document results/counts remain separate throughout.

**Phase success:** Automated resource/cap checks pass and the user approves the
visible loading, coverage, and scrolling behavior.

### Phase 4 — Home, responsive layout, and visual consistency

**Plan items:** 4.1–4.5  
**Requirements:** REQ-009, REQ-010, REQ-011, REQ-012  
**Primary files:** `src/sfs/desktop/views/home_view.py`,
`src/sfs/desktop/drag_drop.py`, `src/sfs/desktop/views/find_view.py`,
`src/sfs/desktop/design/tokens.py`, `src/sfs/desktop/design/stylesheet.py`,
`src/sfs/desktop/preview_pane.py`.

**Scope**

- Remove fabricated entries under “Recent Searches.” Show true local history if
  available; otherwise show a clearly labeled “Try a search” example state.
- Do not promote unavailable Smart Sort/Collections routes as working actions.
  Keep any “Coming Soon” status clear and visually secondary.
- Add a keyboard-accessible “Choose folder…” path alongside drag/drop while
  preserving deferred drop behavior.
- Make Find's grid respond to actual available width and preserve the full
  filename through wrapping or an accessible tooltip.
- Bring touched typography, colors, spacing, and preview icons into the current
  design-token/Fluent SVG system. Remove redundant visual controls; preserve
  focus, hover, disabled, and error states.

**Tasks**

- [ ] T015 [Plan:4.1] Replace seeded “recent” queries and clarify unavailable Home actions in `src/sfs/desktop/views/home_view.py`; test first-run and post-search states.
- [ ] T016 [Plan:4.2] Add an accessible Browse/Choose Folder action to `src/sfs/desktop/drag_drop.py` and wire it from Home and Folder Watch using the existing add-folder path; test keyboard activation and registration.
- [ ] T017 [Plan:4.3] Make the image grid responsive and expose full filenames in `src/sfs/desktop/views/find_view.py`; test minimum supported width and preview-open layout.
- [ ] T018 [Plan:4.4] Replace remaining one-off typography/color/icon treatments in touched UI with `sfs.desktop.design` tokens and Fluent icons; preserve semantic colors and test design-system contracts.
- [ ] T019 [Plan:4.5] Pause after Phase 4 tests, present the Windows checklist to the user, and record approval or requested corrections before final verification.

**Automated gate**

Run Home, Find, shell, drag/drop, and design-system tests. Verify the Choose
Folder route does not emit a synchronous modal from `dropEvent()`.

**Your manual visual check**

- On a fresh profile, verify the Home page does not call sample queries “Recent
  Searches.” After searching, verify real recent history is clearly distinct
  from suggestions.
- Confirm unfinished features are not styled like available primary actions.
- Use only the keyboard to activate “Choose folder…” and add a local test
  folder; also verify Explorer drag-in still gives its hover cue and succeeds.
- At 880×560, 1180×760, and a wide window, use Find Grid with Preview both
  closed and open. No card may be clipped; complete filenames must be
  discoverable.
- Review the screen at 100%, 150%, and 200% Windows scaling. Typography,
  spacing, icons, focus rings, and button sizes should remain legible and
  consistent. Confirm no unwanted horizontal scroll bleed.

**Phase success:** Automated tests pass and the user approves Home, Find, and
the shared visual system at the listed sizes/scales.

### Phase 5 — Integrated verification and final user sign-off

**Plan items:** 5.1  
**Requirements:** REQ-013, REQ-014, and all phase requirements  
**Primary files:** Existing focused UI tests and full test suite; source changes
only if a regression is found.

**Scope**

- Run the full project test suite after the phase branches have been integrated
  in the agreed order.
- Re-run the manual end-to-end checklist across Home → add folder → Folder
  Watch → Find Documents/Images → Preview.
- Fix only regressions introduced by these phases; do not use final polish as
  an excuse for unrelated changes.
- Wait for final user approval before merging into `main`.

**Tasks**

- [ ] T020 [Plan:5.1] Run `.\.venv\Scripts\python.exe -m pytest -v`, resolve phase-caused failures, and record the result without suppressing unrelated baseline failures.
- [ ] T021 [Plan:5.1] Perform the integrated Windows manual checklist at minimum and normal window sizes; collect the user's final approval before merge.

**Your manual visual check**

- Add a test folder from Home using Browse and by Explorer drag/drop. Confirm
  both indexing pipelines report independent, truthful progress.
- Pause/resume, remove/cancel, and confirm source files remain untouched.
- Search one document and one image; verify strict separation, clear loading,
  result selection, and preview.
- Resize while previewing a large document; verify the UI remains responsive
  and the matched page is correct.
- Confirm there are no clipping, stale-result, false-status, focus, or
  inconsistent-icon issues in the final build.

**Phase success:** Full tests pass and the user explicitly approves final
Windows behavior and appearance. Only then is merge readiness reached.

## Requirement Mapping

| REQ ID | Requirement | Plan items | Implementation evidence |
|---|---|---|---|
| REQ-001 | Folder status reflects real indexing state and never fabricates freshness | 1.1 | `folders_view.py`; `test_desktop_window.py` |
| REQ-002 | Folder controls are functional or removed; selection states stay synchronized | 1.2 | `folders_view.py`; Folder Watch tests |
| REQ-003 | Folder removal is confirmed and never deletes source files | 1.3 | `folders_view.py`; removal regression tests |
| REQ-004 | Folder summary refresh avoids full-library UI-thread scans | 3.1 | `repositories.py`, `docs/repository.py`, `folders_view.py` |
| REQ-005 | A new/failed query cannot leave results misleadingly current | 2.1 | `find_view.py`; Find failure regression test |
| REQ-006 | Results, modes, tabs, and preview actions are keyboard and assistive-technology operable | 2.2 | `find_view.py`, `preview_pane.py`; keyboard tests |
| REQ-007 | Text and PDF preview do not block the UI; rendered/thumbnail memory is bounded | 3.2 | `preview_pane.py`, `workers.py`, `find_view.py`; cache/responsiveness tests |
| REQ-008 | PDF page/chunk caps remain bounded, aligned with preview, and honestly disclosed | 3.3 | `config.py`, `docs/`, `preview_pane.py`; cap/coverage tests |
| REQ-009 | Home history and unavailable features are labeled truthfully | 4.1 | `home_view.py`, `main_window.py`; Home tests |
| REQ-010 | Folder selection is possible without drag-and-drop | 4.2 | `drag_drop.py`, `home_view.py`, `folders_view.py`; keyboard test |
| REQ-011 | Find grid adapts to viewport and preserves full filenames | 4.3 | `find_view.py`; geometry/UI tests |
| REQ-012 | Touched UI uses consistent tokens, typography, and accessible iconography | 4.4 | `design/`, `home_view.py`, `preview_pane.py`; design-system tests |
| REQ-013 | Every phase has a user-visible manual acceptance gate | 1.4, 2.3, 3.4, 4.5, 5.1 | Phase-approval tasks T005, T009, T014, T019, T021 |
| REQ-014 | Final integrated suite and Windows journey pass before merge | 5.1 | Full pytest result and user-approved final manual checklist |

## Project Structure

```text
src/sfs/desktop/views/folders_view.py
src/sfs/desktop/views/find_view.py
src/sfs/desktop/views/home_view.py
src/sfs/desktop/preview_pane.py
src/sfs/desktop/workers.py
src/sfs/desktop/drag_drop.py
src/sfs/desktop/design/
src/sfs/storage/repositories.py
src/sfs/docs/
tests/test_desktop_window.py
tests/test_desktop_phase2.py
tests/test_desktop_phase3.py
tests/test_desktop_workers.py
tests/test_docs_ocr.py
tests/test_design_system.py
```

No source changes are included in this planning deliverable.
