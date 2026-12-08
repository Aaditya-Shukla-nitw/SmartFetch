# SmartVault Desktop UI Audit

## Scope and method

This audit covers every page registered in the main window: Home, Folder Watch,
Find (including Documents and Images modes), the shared preview pane, and the
Collections/Organize placeholder routes. It also reviews the shared navigation,
design tokens, and the relevant repository and worker paths where they affect
page responsiveness or correctness.

The review used the project source and tests, the project PySide guidance in
[`.github/skills/pyqt/SKILL.md](../.github/skills/pyqt/SKILL.md) and the two
requested design references:

- [Qt Company Agent Skills](https://github.com/TheQtCompanyRnD/agent-skills)
  (`qt-ui-design`)
- [Joey-1123 PySide6 GUI Design](https://github.com/Joey-1123/opencode-v2-skills/tree/main/skills/py-side6-gui-design)

The guides informed the checks for clear hierarchy, consistent controls,
accessible interaction, responsive layouts, and keeping slow work off the UI
thread. Findings below are grounded in the implementation; recommendations are
not claims that a visual defect was reproduced on a production Windows display.
Standalone launcher/tray surfaces and dormant legacy dialogs are outside the
active-page scope.

## Summary

No Critical issue was confirmed in the reviewed pages. There are, however,
several Warning-level correctness and usability problems: Folder Watch presents
status that does not reflect indexing, some visible controls do nothing,
selection state can diverge, removal immediately purges index data, folder
refresh can scan the entire photo metadata table on the UI thread, and a failed
search leaves old results looking current. The PDF indexing and preview limits
are separately implemented, so their coverage contract should stay aligned and
visible.

The strongest design foundation to preserve is the shared token/style system,
Fluent icon set, explicit photo/document separation, background search and
thumbnail workers, stale-search sequence checks, and deferred drag/drop
signals. The recommendations below build on those patterns rather than
replacing them.

## Suggested remediation order

1. Correct Folder Watch status, selection synchronization, and removal
   confirmation; remove or wire its inert controls.
2. Replace broad synchronous folder metadata reads and make failed-search
   results unambiguously stale.
3. Keep PDF indexing and preview limits aligned and visible; bound
   preview/thumbnail work and memory.
4. Add keyboard/assistive semantics and a non-drag folder selection path.
5. Refine Home’s history/coming-soon messaging, narrow-window result layout,
   and token-based typography/iconography; validate on Windows at multiple DPI
   scales.

## Findings

### Warning — Folder Watch reports health and freshness it has not established

Each folder row unconditionally displays “Up to date,” and the summary displays
“Just now” whenever no background work is active
([`folders_view.py`](../src/sfs/desktop/views/folders_view.py#L607),
[`folders_view.py`](../src/sfs/desktop/views/folders_view.py#L769)). An empty,
never-indexed folder therefore appears healthy. The current UI test explicitly
asserts this state for such a folder
([`test_desktop_window.py`](../tests/test_desktop_window.py#L150)), so the test
currently preserves the misleading behavior.

**Action:** Derive row state from real indexing/reconciliation/error state and
record a real last-success timestamp. Until that is available, show a truthful
neutral state such as “Not indexed” or “Idle”; do not substitute the current
time for “last indexed.”

**Regression check:** An empty root must not show “Up to date” or “Just now.”
Assert distinct visible states for indexing, paused, failed, and successfully
indexed roots.

### Warning — Folder Watch exposes controls that are not wired to actions

The List, Grid, and “Last Updated” buttons are constructed without click
handlers
([`folders_view.py`](../src/sfs/desktop/views/folders_view.py#L203)). The row
ellipsis handler only selects the row; it does not open an action menu
([`folders_view.py`](../src/sfs/desktop/views/folders_view.py#L620)).

**Action:** Implement the advertised view/sort/menu behavior, or remove or
visibly disable those controls until it exists. An affordance should not imply
an action that cannot happen.

**Regression check:** Click each retained control and assert its observable
result: changed layout/order or an opened menu with working actions.

### Warning — Folder row checkboxes and list selection can get out of sync

Checkbox toggles select the corresponding list item, but
`_update_selection_footer()` only reads list selection and updates row styling;
it does not update the checkbox
([`folders_view.py`](../src/sfs/desktop/views/folders_view.py#L438),
[`folders_view.py`](../src/sfs/desktop/views/folders_view.py#L536)). Selecting
or deselecting a row by mouse or keyboard can therefore leave its checkbox
showing the opposite state.

**Action:** Synchronize checkbox state from selection changes as well as checkbox
toggles, blocking signals during programmatic updates to avoid feedback loops.

**Regression check:** Select and deselect rows through both the checkbox and
the list/keyboard; assert checkbox, row highlight, count, and Remove enabled
state all agree.

### Warning — Removing watched folders immediately purges index entries

`_remove_selected_folder()` cancels the photo root and removes its indexed
records, and removes the document root, without a confirmation step
([`folders_view.py`](../src/sfs/desktop/views/folders_view.py#L886)). The source
files are not removed, but the action deletes the app’s indexed state and can
trigger a costly re-index if the folder is added again.

**Action:** Confirm the affected folder count and explain that source files
remain untouched while indexed metadata is removed. Consider an undo/re-add
path if the data model supports it.

**Regression check:** Cancel leaves root registrations and index records
unchanged; confirm removes the registrations and index records but never the
source files.

### Warning — Folder refresh performs broad metadata reads on the UI thread

`refresh_lists()` calls `_make_folder_item()` synchronously for each root
([`folders_view.py`](../src/sfs/desktop/views/folders_view.py#L642)). For each
photo root, `list_files_under_prefix()` executes the full photo-file query and
filters every returned path in Python
([`repositories.py`](../src/sfs/storage/repositories.py#L436)); document rows
also load every file for the root
([`repository.py`](../src/sfs/docs/repository.py#L220)). This work grows with
the indexed library and can block page entry, refresh, or removal feedback.

**Action:** Replace per-row full-record loading with root-scoped SQL counts and
aggregates (count, newest timestamp, OCR count). If a refresh still performs
material work, move it to a worker and publish results back through signals.

**Regression check:** Verify repository summary queries are root-scoped and
return the same counts/timestamps as fixtures; exercise Folder Watch refresh
with a large synthetic index while confirming the UI remains responsive.

### Warning — Failed searches leave old results appearing current

Starting a non-empty query increments the sequence and submits work without
clearing or relabeling the displayed bundle. If that search fails,
`_on_search_failed()` shows an error but leaves those results in place
([`find_view.py`](../src/sfs/desktop/views/find_view.py#L611),
[`find_view.py`](../src/sfs/desktop/views/find_view.py#L633)). Users can
mistake results for the failed query.

**Action:** On submission, show a searching state associated with the new
query and either clear old results or explicitly label them as previous
results. On failure, leave no ambiguity about which query produced visible
items.

**Regression check:** Render successful results, submit a different query,
then fail it; assert old results are cleared or explicitly marked stale and
the failed query is visible in the error state.

### Warning — Result selection and active modes lack keyboard/selected semantics

Document and image result containers are clickable `QFrame`s with mouse-based
selection/preview behavior, but the base frame does not establish a keyboard
focus or activation path
([`find_view.py`](../src/sfs/desktop/views/find_view.py#L87)). The mode and
preview-tab buttons indicate the current choice through a QSS `active` property
rather than a checkable/selected state
([`find_view.py`](../src/sfs/desktop/views/find_view.py#L406),
[`preview_pane.py`](../src/sfs/desktop/preview_pane.py#L236)). Child action
buttons such as Open remain available, but they do not provide keyboard access
to selecting a result for the inline preview.

**Action:** Give results a focusable, named, keyboard-operable selection and
preview action (or use an item view with suitable semantics). Represent modes
and preview tabs with an exclusive checkable group or tab control, and give
icon-only preview controls explicit accessible names.

**Regression check:** Navigate/select/activate results using only the keyboard
and verify the preview updates; assert assistive state reflects the selected
mode and tab.

### Opportunity — Keep PDF indexing and preview limits aligned and visible

The bounded indexing strategy is reasonable: defaults limit PDF extraction to
60 pages and limit each file to 80 chunks
([`config.py`](../src/sfs/config.py#L42),
[`extractors.py`](../src/sfs/docs/extractors.py#L130),
[`pipeline.py`](../src/sfs/docs/pipeline.py#L265)). Under those unchanged
defaults, a freshly indexed PDF should not yield a search hit beyond page 60;
the earlier audit overstated that as a current, ordinary failure.

The preview independently hard-codes a 60-page cap and clamps both
`page_count` and the matched `page_num`
([`preview_pane.py`](../src/sfs/desktop/preview_pane.py#L394)). That duplicate
limit can become a mismatch if the indexing setting is raised or a database
contains results indexed under a different limit; then a valid higher-page hit
would silently open on page 60. Also, `ExtractedDocument.page_count` is the
number of extracted pages, so the stored count represents indexed coverage,
not necessarily the PDF’s physical page count
([`types.py`](../src/sfs/docs/types.py#L22)).
Because chunking follows page order and the pipeline retains the first
`max_chunks` entries
([`chunker.py`](../src/sfs/docs/chunker.py#L47),
[`pipeline.py`](../src/sfs/docs/pipeline.py#L265)), the per-file chunk cap can
also bias search coverage toward earlier pages. That may be an acceptable
resource/recall tradeoff, but it should be intentional and communicated.

**Action:** Keep the page/chunk caps; they bound extraction and embedding work.
Treat the limits as one explicit indexing/preview contract, avoid silently
clamping a valid matched page if older or differently configured data is
present, and disclose partial coverage (ideally “indexed N of M pages” if the
physical count is retained). If late-document recall matters, consider
distributing the chunk budget across pages rather than taking only a prefix.

**Regression check:** With defaults, index a PDF longer than 60 pages and
assert extraction stays capped and the UI clearly describes indexed coverage.
With a higher configured cap or a stored hit above page 60, verify preview
opens the matched page or explicitly says it is unavailable rather than
silently showing page 60.

### Warning — Previewing large documents can do substantial work on the UI thread

`PreviewPane.load_item()` synchronously retrieves full document detail and
calls `setPlainText()` on the UI thread
([`preview_pane.py`](../src/sfs/desktop/preview_pane.py#L392)). Plain-text
extraction permits up to 400,000 characters
([`extractors.py`](../src/sfs/docs/extractors.py#L201)). For PDFs, up to 60
page placeholders are created, page renders are queued, all returned pixmaps
are retained, and resizing synchronously rescales every loaded page
([`preview_pane.py`](../src/sfs/desktop/preview_pane.py#L365),
[`preview_pane.py`](../src/sfs/desktop/preview_pane.py#L494),
[`preview_pane.py`](../src/sfs/desktop/preview_pane.py#L552)).

**Action:** Load large text/detail content asynchronously or in bounded
chunks. Render PDF pages lazily around the visible/matched page and use a
bounded page cache; avoid rescanning/rescaling every retained page on each
resize.

**Regression check:** Exercise a large text document and a many-page PDF;
assert the matched page appears promptly and UI input/resize remains responsive
while rendering continues.

### Warning — Thumbnail cache has no size or eviction policy

`FindView` retains each decoded thumbnail in `_thumb_cache`, keyed by path,
with no visible maximum or eviction
([`find_view.py`](../src/sfs/desktop/views/find_view.py#L354),
[`find_view.py`](../src/sfs/desktop/views/find_view.py#L758)). Repeated searches
over a large library can grow image memory for the lifetime of the window.

**Action:** Use a bounded LRU or byte-budgeted cache and discard obsolete
thumbnail targets when a search is replaced.

**Regression check:** Load more unique thumbnails than the configured budget
and assert cache size/bytes remain bounded while a recently used item can
still be displayed.

### Opportunity — Home presents sample searches as user history and promotes
unfinished features as primary actions

Home seeds “Recent Searches” with fixed examples at construction
([`home_view.py`](../src/sfs/desktop/views/home_view.py#L19),
[`home_view.py`](../src/sfs/desktop/views/home_view.py#L70)); the label does not
identify them as examples. Smart Sort and Collections cards route to
“Coming Soon” placeholders
([`home_view.py`](../src/sfs/desktop/views/home_view.py#L116),
[`main_window.py`](../src/sfs/desktop/main_window.py#L194)).

**Action:** Show real locally stored history, or label starter queries as
examples and replace them once the user searches. De-emphasize, badge, disable,
or remove cards for unavailable features so the Home page prioritizes working
tasks.

**Regression check:** A fresh profile must not present fabricated searches as
history; placeholder navigation must be clearly disclosed before the user
commits to the action.

### Opportunity — Folder drop areas have no non-drag alternative

`FolderDropZone` accepts Explorer drops and displays instructions, but is a
drop-only `QFrame` with no browse/select action
([`drag_drop.py`](../src/sfs/desktop/drag_drop.py#L80)). This excludes
keyboard-only users and users who cannot conveniently initiate a drag.

**Action:** Add an adjacent “Choose folder…” button using the existing folder
picker flow. Keep the existing deferred drop-signal behavior for Windows OLE
compatibility.

**Regression check:** Activate the browse action by keyboard and verify it
registers the selected folder through the same safe add-folder path as a drop.

### Opportunity — Find’s grid is not sized for the narrowest supported window

Image cards have a fixed width of 214 px
([`find_view.py`](../src/sfs/desktop/views/find_view.py#L281)). In Grid mode,
the “All” mode creates two columns inside the Images panel even though the
Documents and Images panels share the available width
([`find_view.py`](../src/sfs/desktop/views/find_view.py#L721)); the main window
minimum width is 880 px
([`main_window.py`](../src/sfs/desktop/main_window.py#L128)). At that minimum,
the card footprint can exceed the image panel and require nested horizontal
scrolling. Long filenames are truncated without a full-name tooltip
([`find_view.py`](../src/sfs/desktop/views/find_view.py#L295)).

**Action:** Choose grid columns from the actual viewport width, or stack the
result panels below a width breakpoint. Preserve full filenames through
wrapping, elision with a tooltip, or the details pane.

**Regression check:** At the minimum window width and with preview open, verify
no result is clipped and there is no unexpected horizontal scrolling; verify
the complete filename is available to pointer and keyboard users.

### Opportunity — Some styling bypasses the shared visual system

The project has centralized typography, color, spacing, and sizing tokens
([`tokens.py`](../src/sfs/desktop/design/tokens.py#L12)), but the stylesheet
still contains several one-off 11–13 px font sizes
([`stylesheet.py`](../src/sfs/desktop/design/stylesheet.py#L502)) and Home
assigns individual hard-coded icon colors
([`home_view.py`](../src/sfs/desktop/views/home_view.py#L108)). Preview controls
also use Unicode glyphs for close and page navigation rather than the shared
icon system
([`preview_pane.py`](../src/sfs/desktop/preview_pane.py#L152)).

**Action:** Route text styles through the existing type scale and use shared,
semantic icon/color tokens. Keep category color only where it communicates
meaning, and verify interactive states, contrast, and target sizes at common
Windows DPI scales.

**Regression check:** Add token/style assertions only for semantic contracts;
visually review screenshots at 100%, 150%, and 200% Windows scaling, including
focus, hover, disabled, and error states.

## Positive patterns to preserve

- Search, thumbnail, and preview work use worker objects rather than wrapping
  ONNX calls in a Python thread pool; search results are sequence-checked to
  discard late responses.
- Documents/OCR and visual photo search have separate modes and result panels.
- Preview layout responds to its open state, and drag/drop feedback is visible.
- Home action cards have accessible names/descriptions and keyboard focus.
- Shared tokens, Fluent SVG icons, and contrast tests already provide a good
  base for consistent visual refinement.
- Folder drop signals are deferred instead of performing modal work inside
  `dropEvent()`, preserving the Windows Explorer drag lifecycle.

## Validation and limitations

Ran the focused active desktop UI suite:

```text
55 passed, 1 warning in 7.71s
```

The warning is a Qt deprecation notice for the `QDragEnterEvent` constructor in
`tests/test_desktop_window.py`; it is test-code maintenance, not a confirmed
production failure. This was a focused UI run, not a complete project test run.

Offscreen Qt rendering in this environment did not have the Windows UI fonts
available, so it is not reliable for judging final typography or visual polish.
The report therefore treats visual token consistency and responsive geometry
as code-based opportunities; final appearance and DPI behavior still need
validation on a Windows display.
