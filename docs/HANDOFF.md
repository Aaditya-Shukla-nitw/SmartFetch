# SmartVault Desktop — Handoff

_Updated: 2026-12-08. This document records the project context and work completed during the recent frontend sessions._

## 1. Application at a glance

SmartVault is a Windows desktop app built with Python 3.12 and PySide6. It
searches the user's files locally:

| Library | Content | Search/index technology |
|---|---|---|
| Visual Photo Search | Images and photos | MobileCLIP-S0 ONNX embeddings, SQLite vectors |
| Documents | PDF, DOCX, TXT, MD, CSV, JSON, LOG, scanned images | BGE-small ONNX embeddings, SQLite FTS5, WinRT OCR |

Photo search and document/OCR search are separate systems. Never mix their
result lists, scores, indexes, or workers. User files, images, OCR text, and
document contents must remain local.

## 2. Start, test, and project rules

```powershell
.\.venv\Scripts\python.exe -m sfs.cli desktop
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -v
```

Read [`AGENTS.md`](../AGENTS.md) before making changes. It remains authoritative
for branch workflow, privacy, independent photo/document workers, ONNX and RAM
hygiene, Windows drag-and-drop, cancellation, error reporting, and regression
tests. The user's project-specific requirements also include:

- Never open a modal dialog synchronously in `dropEvent()`; defer work so
  Windows Explorer's OLE drag operation can complete.
- Keep all UI access on the Qt main thread and finish background work before
  closing its database/container.
- Use local fixtures and mock embedders; do not send personal file contents to
  any LLM or network service.
- Add an automated regression test for each fixed crash or broken behavior.

User data is under `%LOCALAPPDATA%\NextGenFileSystem\`. Models are lazy-loaded;
do not preload both models or move ONNX execution into a Python
`ThreadPoolExecutor`.

## 3. Git and worktree context

The last recorded working branch is `feat/ui-redesign-phase2-shell`. Earlier
handoff notes described the UI branches as stacked:

1. `feat/publish-unified-sink-polish`
2. `feat/ui-redesign-phase1-foundation`
3. `feat/ui-redesign-phase2-shell`

Those branch names and commit IDs are historical context, not a fresh Git
status check. The worktree already contained changes before the latest audit
and documentation work. Inspect `git status` and the current diff before
continuing; preserve existing edits and do not reset or discard them.

## 4. Architecture and active desktop surfaces

- [`src/sfs/desktop/app.py`](../src/sfs/desktop/app.py) starts the desktop app,
  builds the container, runs startup reconciliation, and handles Windows
  console shutdown.
- [`src/sfs/desktop/main_window.py`](../src/sfs/desktop/main_window.py)
  provides the main shell, navigation, status, and page stack.
- [`src/sfs/desktop/views/home_view.py`](../src/sfs/desktop/views/home_view.py)
  contains Home, quick actions, recent searches, and the folder drop area.
- [`src/sfs/desktop/views/folders_view.py`](../src/sfs/desktop/views/folders_view.py)
  manages watched roots, indexing controls, progress, and selection.
- [`src/sfs/desktop/views/find_view.py`](../src/sfs/desktop/views/find_view.py)
  provides Find, Documents, and Images modes, result lists, and search-state
  handling.
- [`src/sfs/desktop/preview_pane.py`](../src/sfs/desktop/preview_pane.py)
  is the shared in-window PDF, image, details, and text preview.
- [`src/sfs/desktop/workers.py`](../src/sfs/desktop/workers.py) owns Qt
  workers for search, indexing, reconciliation, and preview rendering.
- [`src/sfs/desktop/design/`](../src/sfs/desktop/design/) holds shared tokens,
  icons, components, and styles.
- Collections and Organize are placeholder routes. The separate tray/launcher
  surfaces are implemented in
  [`src/sfs/desktop/tray.py`](../src/sfs/desktop/tray.py),
  [`src/sfs/desktop/launcher.py`](../src/sfs/desktop/launcher.py), and
  [`src/sfs/desktop/preview_popup.py`](../src/sfs/desktop/preview_popup.py).

The API, CLI, storage, photo pipeline, document/OCR pipeline, and watcher are
separate from the desktop presentation. UI work should preserve their
contracts and the photo/document boundary.

## 5. Changes made during the recent frontend work

The following changes were made across the recent sessions. They are
uncommitted unless the current Git status proves otherwise.

### Folder Watch redesign and fixes

- Redesigned Folder Watch from the user's screenshots with a clearer folder
  list, summary/help content, row status/progress, and selection footer. Kept
  the unified folder-add flow for photo and document indexing.
- Improved row spacing and removed duplicate icon/status rendering. Row widgets
  are cached separately by normalized path; do not store a QWidget in
  `QListWidgetItem` data (that caused a Windows heap crash).
- Added folder drop support across the watched-folder list, with a visible
  hover/accept cue. Drop handling remains deferred to protect Explorer's OLE
  operation.
- Fixed the folder-selection crash caused by treating
  `QListWidgetItem` objects as hashable. Selection state now uses each item's
  `isSelected()` value.
- Added/updated Folder Watch behavior and regression coverage in
  [`tests/test_desktop_window.py`](../tests/test_desktop_window.py).
- Updated related row, summary, and drop-cue styling in
  [`src/sfs/desktop/design/stylesheet.py`](../src/sfs/desktop/design/stylesheet.py).

### Worker lifecycle, search, preview, and error handling

- Added shutdown/cancellation behavior for active indexing and Qt worker-pool
  work in [`src/sfs/desktop/workers.py`](../src/sfs/desktop/workers.py) and
  [`src/sfs/ingestion/pipeline.py`](../src/sfs/ingestion/pipeline.py).
  Worker threads are waited on before the application closes the container.
- Made startup model warm-up sequential and kept photo and document
  reconciliation on independent threads. The standalone app and tray retain
  and join their startup work during shutdown.
- Added explicit Win32 ctypes signatures for the console handler and surfaced
  startup/reconciliation failures instead of silently ignoring them.
  Corresponding changes are in
  [`src/sfs/desktop/app.py`](../src/sfs/desktop/app.py) and
  [`src/sfs/desktop/tray.py`](../src/sfs/desktop/tray.py).
- Hardened Ctrl+C shutdown so its watchdog does not terminate the app once
  orderly shutdown has started, and kept a timed-out indexing worker tracked
  until it exits.
- Added request sequence handling so late search results and errors do not
  replace newer state. Clearing a query invalidates its outstanding response.
  Updated [`src/sfs/desktop/views/find_view.py`](../src/sfs/desktop/views/find_view.py)
  and [`src/sfs/desktop/launcher.py`](../src/sfs/desktop/launcher.py).
- Moved Quick Launcher PDF/image preview rendering off the UI thread, ignored
  stale preview responses, and added preview-worker shutdown in
  [`src/sfs/desktop/preview_popup.py`](../src/sfs/desktop/preview_popup.py).
- Added safe Folder Watch worker shutdown and avoided repeated photo metadata
  queries for each root in
  [`src/sfs/desktop/views/folders_view.py`](../src/sfs/desktop/views/folders_view.py).
- Updated main-window close behavior to stop page workers in
  [`src/sfs/desktop/main_window.py`](../src/sfs/desktop/main_window.py).
- Made Home action cards keyboard-focusable semantic buttons with accessible
  names/descriptions and focus styling in
  [`src/sfs/desktop/views/home_view.py`](../src/sfs/desktop/views/home_view.py)
  and the shared stylesheet.
- Added a few navigation-boundary comments to
  [`src/sfs/desktop/main_window.py`](../src/sfs/desktop/main_window.py) and
  [`src/sfs/desktop/views/home_view.py`](../src/sfs/desktop/views/home_view.py)
  after the user requested a progressive, human-oriented frontend walkthrough.
- Added regression coverage in
  [`tests/test_desktop_phase2.py`](../tests/test_desktop_phase2.py),
  [`tests/test_desktop_workers.py`](../tests/test_desktop_workers.py), and
  [`tests/test_desktop_window.py`](../tests/test_desktop_window.py).

### Skills and references

- The three Qt/PySide6 reference skills are installed directly in the project under [`skills/`](../skills/README.md) so any agent can read them on demand:
  - [`skills/pyqt/`](../skills/pyqt/SKILL.md) — full PyQt/PySide hub + sub-skills (`core`, `widgets`, `threading`, `dialogs`, `styling`, `testing`, `multimedia`) from [CodeAtCode/oss-ai-skills (`frameworks/pyqt`)](https://github.com/CodeAtCode/oss-ai-skills/tree/master/frameworks/pyqt) (`UPSTREAM_LICENSE.txt` preserved).
  - [`skills/qt-ui-design/`](../skills/qt-ui-design/SKILL.md) — Qt UI design guide from [TheQtCompanyRnD/agent-skills (`skills/qt-ui-design`)](https://github.com/TheQtCompanyRnD/agent-skills/tree/main/skills/qt-ui-design) (`LICENSE.txt` preserved).
  - [`skills/py-side6-gui-design/`](../skills/py-side6-gui-design/SKILL.md) — PySide6 GUI design, accessibility, interaction, and performance references from [Joey-1123/opencode-v2-skills (`skills/py-side6-gui-design`)](https://github.com/Joey-1123/opencode-v2-skills/tree/main/skills/py-side6-gui-design) (`UPSTREAM_LICENSE.txt` preserved).
- `.github/skills/pyqt/SKILL.md` also remains from the earlier workspace setup. `AGENTS.md` points agents to `skills/`.

## 6. Audit and implementation plan

The page-by-page audit is in
[`docs/desktop-ui-audit.md`](./desktop-ui-audit.md). It covers Home,
Folder Watch, Find/Documents/Images, Preview, shell, placeholders, and relevant
repository/worker paths. It found no confirmed Critical issue in the reviewed
pages, but recorded correctness, responsiveness, accessibility, and visual
consistency risks, with concrete remediation and test suggestions.

The phase-wise plan is in
[`docs/desktop-ui-implementation-plan/plan.md`](./desktop-ui-implementation-plan/plan.md).
Its traceability files are
[`spec-to-plan.yaml`](./desktop-ui-implementation-plan/checkpoints/spec-to-plan.yaml)
and
[`plan-to-tasks.yaml`](./desktop-ui-implementation-plan/checkpoints/plan-to-tasks.yaml).
The plan has five phases, 21 tasks, and manual Windows visual approval gates.
No application code was changed while producing the audit or plan; those
proposed fixes have not been implemented by that documentation work.

The audit's main open findings are:

1. Folder Watch can show “Up to date” or “Just now” without a successful
   indexing event; several visible view/sort/more controls are inert; checkbox
   and ordinary list selection can diverge.
2. Removing a watched root purges indexed state without confirmation.
3. Folder refresh loads broad photo/document metadata synchronously; replace it
   with root-scoped aggregates and keep expensive work off the UI thread.
4. A failed new search can leave old results visible without a clear stale
   label. Result selection and mode/tab selected states also need stronger
   keyboard/accessibility semantics.
5. Thumbnail and PDF page caches are not bounded. Large document details and
   PDF resizing/rendering may do too much UI-thread work.
6. Home's sample searches can look like real history; unavailable features
   are prominent actions; drop zones need a non-drag alternative.
7. Review narrow-window result layout, long filenames, and centralized
   typography/icon styling on a native Windows display.

PDF indexing is intentionally capped by defaults at 60 pages and 80 chunks
per file. The audit does not recommend removing those resource bounds. It
notes that chunk truncation favors earlier pages, and the preview's separate
60-page cap should remain aligned with indexing and avoid silently clamping a
valid hit from older or differently configured data.

## 7. Recorded validation

Test counts below are from different snapshots as the suite changed; they are
not a claim that the current worktree has just been tested:

- A full project run after the reliability hardening reported **84 passed**.
- A later full run reported **86 passed** after additional shutdown fixes.
- A later UI-focused run for the audit reported **55 passed, 1 Qt deprecation
  warning** (`QDragEnterEvent` construction in a test).
- Earlier Folder Watch redesign snapshots reported **77 passed**; the focused
  desktop UI set later reported **33 passed**.
- The plan and its YAML traceability were checked for parseability, task
  consistency, and resolving Markdown links.
- Offscreen Qt tests do not certify native Windows fonts, DPI, drag feel, or
  final visual polish. No fresh native screenshot review is recorded here.

Focused Ruff syntax/import checks and `git diff --check` passed after the
reliability fixes. A broader Ruff run at another snapshot reported three
remaining diagnostics: a nested `if` in
[`main_window.py`](../src/sfs/desktop/main_window.py), a broad formatting
fallback catch in
[`find_view.py`](../src/sfs/desktop/views/find_view.py), and an unused test
variable. Treat both as historical results and re-run lint before relying on
them; do not expand scope to fix unrelated findings without review.

## 8. Suggested next steps

1. Check the current branch and worktree before editing. Preserve all existing
   changes.
2. If implementing the audit, start with Phase 1 in the plan. Run its focused
   tests, launch the real Windows app, and pause for the user's visual approval
   before moving to Phase 2.
3. Keep the 60-page/80-chunk defaults and implement transparent coverage
   messaging rather than indexing every page/chunk.
4. Treat the audit as a list of verified code-level observations, not proof of
   native appearance defects. Verify typography, spacing, focus, and DPI on
   Windows.
5. Consult the relevant guides under [`skills/`](../skills/README.md) when working on PySide6 layouts, threading, styling, accessibility, or UI audits.
