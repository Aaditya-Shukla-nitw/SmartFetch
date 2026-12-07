# SmartVault (NextGenFS): Handoff Guide for the Next Agent

_Last updated: 2026-12-07. Written for an AI coding agent picking up this repo with no earlier context._

---

## 1. What this app is

SmartVault is a **Windows desktop app built with PySide6 (Qt for Python)**. It lets people search their own files **100% offline**:

| Library | What it finds | AI model | Storage |
|---|---|---|---|
| **Visual Photo Search** | Photos matched by meaning ("dog on beach") | Apple **MobileCLIP-S0** (ONNX, 512-d) | SQLite + binary/f16 vectors |
| **Documents** | PDF, DOCX, TXT, MD, CSV, JSON, LOG, plus scanned images read with OCR | **BGE-small-en-v1.5 INT8** (ONNX, 384-d) + SQLite **FTS5** + **WinRT OCR** | SQLite (`doc_*` tables) |

These two libraries are **strictly separate**. Never mix their scores or result lists.

- Launch: `.\.venv\Scripts\python.exe -m sfs.cli desktop`
- Run the tests: `$env:QT_QPA_PLATFORM="offscreen"; .\.venv\Scripts\python.exe -m pytest -v` (76 tests, about 20 s)
- User data: `%LOCALAPPDATA%\NextGenFileSystem\` (`sfs.db`, `models\`)
- Python 3.12, with the venv at `.venv`. The user's CPU has **AVX2 but not AVX-512**.

> [!IMPORTANT]
> Read `AGENTS.md` at the repo root first. It holds the project's hard rules: git workflow, the LLM privacy boundary, ONNX/RAM hygiene, PySide6 drag-and-drop rules, and a regression test for every bug.

---

## 2. Git state (as of handoff)

| Branch | Status |
|---|---|
| `main` | Stable. `40de814`. 60 tests passing. |
| `feat/publish-unified-sink-polish` (`90203e2`) | One unified drop zone, multi-folder threads, "Documents" / "Folder Watch" labels, Coming Soon tabs. **Waiting for the user's visual check.** |
| `feat/ui-redesign-phase1-foundation` (`e41996e`) | Phase 1: central design system. Built on top of the branch above. |
| `feat/ui-redesign-phase2-shell` (`a19cae3`) | **Current branch.** Phase 2: app shell (sidebar, top bar, status badge, message banners). 76 tests passing. |
| `feat/organiser-phase1-foundation` (`6cf17bf`) | **Shelved** Smart Organiser experiment (local Qwen 2.5 1.5B LLM). Not on `main`. Holds the `docs/smart_organiser_*.md` research docs. |

The three newest branches stack in a chain (`publish-polish → phase1 → phase2`). After the user approves, merge them into `main` with `--no-ff`.

---

## 3. Folder map (`src/sfs/`)

```
sfs/
├── cli.py              # Typer CLI: `desktop`, `serve`, index/search commands
├── config.py           # Settings (pydantic, SFS_* env vars). Paths, model IDs, thresholds
├── container.py        # SfsContainer: wires every repo, model, pipeline, watcher and search engine
├── api/                # FastAPI backend (app.py, routes.py). DO NOT break its API contracts
├── core/               # Shared types and hashing
├── storage/            # db.py (SQLite schema, SCHEMA_VERSION, auto-backup), repositories.py
├── models/             # vision_clip.py: MobileCLIP ONNX embedder (lazy load/unload)
├── ingestion/          # pipeline.py: photo indexing (batching, dHash near-dup skip, _active_runs refcount)
├── search/             # engine.py: two-stage binary → f16 visual search
├── docs/               # Documents subsystem
│   ├── extractors.py   #   PDF/DOCX/TXT extraction + WinRtOcrBackend
│   ├── chunker.py      #   280-word chunks, 40-word overlap
│   ├── embedder.py     #   OnnxBgeTextEmbedder
│   ├── pipeline.py     #   DocIndexingPipeline (pause/resume/cancel, _active_runs refcount)
│   ├── repository.py   #   doc_files / doc_chunks / FTS5
│   └── search.py       #   Hybrid FTS5 + semantic search, min-similarity filter (0.56)
├── watcher/            # monitor.py (live watcher), reconciler.py (offline move/rename detection, os.stat fast skip)
├── platform/           # windows.py (file IDs), memory.py (release_unused_memory, RSS via ctypes)
├── organizer/          # contracts.py only (stub). The real code lives on the shelved branch
└── desktop/            # ===== PySide6 UI =====
    ├── app.py          # Entry point: QApplication, startup warm-up/reconcile thread, Ctrl+C Win32 handler
    ├── main_window.py  # SmartVaultWindow: sidebar, top bar, page stack, notify(), status badge
    ├── workers.py      # QThread/QRunnable workers, IdleModelManager (2-min idle unload)
    ├── drag_drop.py    # FolderDropZone (deferred drop signal), build_file_mime_data (drag OUT)
    ├── preview_pane.py # Right-side preview: continuous PDF scroll, zoom, details, OCR text, drag-out
    ├── theme.py        # Backward-compatible wrapper → design/ (old COLOR_* constants, make_glyph_icon)
    ├── design/         # ===== Phase 1 DESIGN SYSTEM (single source of truth) =====
    │   ├── tokens.py      # COLORS, TYPOGRAPHY, SPACE (4px), RADIUS, DIMS, contrast_ratio()
    │   ├── icons.py       # Fluent-style SVG icons via QtSvg, @2x HiDPI, lru_cache
    │   ├── components.py  # PrimaryButton, SecondaryButton, DestructiveButton, IconButton,
    │   │                  # SearchInput, Card, NavItemButton, StatusBadge, FeedbackBanner,
    │   │                  # EmptyState, LoadingIndicator, ConfirmDialog
    │   └── stylesheet.py  # build_stylesheet(): all QSS, built from tokens
    ├── views/
    │   ├── home_view.py    # Welcome, feature cards, recent searches, quick-drop zone
    │   ├── find_view.py    # Search (Find/Documents/Images modes), list/grid, drag-out, preview
    │   └── folders_view.py # Folder Watch: one drop zone, watched list, progress, pause/resume
    └── (legacy, unused by the main window: launcher.py, tray.py, win_glass.py, folders_dialog.py, preview_popup.py)
```

---

## 4. How the main flows work

**Startup** (`desktop/app.py`): build `SfsContainer` → show the window → a background thread warms up models (only if `preload_models_on_startup`, which is False by default) and reconciles watched folders → Qt signals update the status badge and counts.

**Indexing**: dropping folders on Home or Folder Watch calls `FoldersView.enqueue_folders(folders, "both")`. That creates **separate photo and document workers** in a `QThreadPool` (8 threads or more). The pipelines use an `_active_runs` reference count, so ONNX models unload only after the **last** run finishes. Progress is polled by a QTimer.

**Search**: `FindView` sends queries to a persistent search thread. Visual search runs binary Hamming → f16 rerank. Document search runs FTS5 + BGE semantic, then filters by `doc_min_semantic_similarity`.

**Memory**: models load lazily. `IdleModelManager` unloads them after 120 s idle, but skips while indexing. Unloading calls `release_unused_memory()` (`gc.collect` + `K32EmptyWorkingSet`). The user measured 300–400 MB RAM and about 0–1% idle CPU.

---

## 5. UI redesign plan (in progress)

The user gave a 6-phase plan: Fluent 2 / Linear style, Segoe UI Variable, primary colour `#2563EB`, **no purple, no emojis**, WCAG 2.2 AA.

| Phase | Status |
|---|---|
| 1. Design system (tokens, icons, components, QSS) | ✅ Done (`tests/test_design_system.py`) |
| 2. App shell (grouped sidebar, icons-only strip below 1000 px, breadcrumb, StatusBadge, `notify()` banners, Ctrl+1..7) | ✅ Done (`tests/test_ui_shell_phase2.py`). **Waiting for the user's visual check** |
| 3. Redesign each screen: Home, Find, Documents, Images, Collections (proper empty state), Folder Watch, Organize | ⏭ Next |
| 4. Accessibility (keyboard, screen reader, high contrast, text scaling) | Pending |
| 5. Responsiveness / performance / drag-and-drop reliability | Pending |
| 6. Testing and final polish | Pending |

**How to work on Phase 3:**
- Use the `sfs.desktop.design` components and tokens. Don't hard-code colours, and don't use emoji or Unicode-arrow buttons. `preview_pane.py` still has `✕ ◀ ▶ −` buttons that need replacing.
- Inspect each view first and keep existing object names, signals and attributes that tests rely on (e.g. `win._crumb_lbl`, `win._status_pill`, `win._meter_counts`, `win._nav_buttons[key][0]`, `find_view._search_input`).
- Visual changes only. Don't change search, indexing or OCR behaviour.

---

## 6. Hard-won lessons (don't repeat these bugs)

- **64-bit ctypes:** always set `restype = c_void_p` and `argtypes` on Win32 calls, or handles get silently truncated.
- Pipelines expose `get_status()`, not `status()`.
- **Test PNGs** must be over 512 bytes (`min_image_bytes`). Draw shapes on them, not solid colours.
- **Drag-IN:** never open a modal dialog inside `dropEvent`. Defer with `QTimer.singleShot(0, …)`.
- **ONNX:** set `allow_spinning = "0"` on both intra- and inter-op threads. Never wrap ONNX in a `ThreadPoolExecutor`. Load once per folder run.
- **Offscreen tests** open a small window (880 px), so the sidebar is **compact** (icons only). Check `NavItemButton.label()`, not `.text()`.
- `llama-cpp-python` 0.3.38 crashes on this CPU (AVX-512). 0.3.2 works. This only matters if the Organiser is revived.
- **Smart Organiser** (shelved): a 1.5B model plus bi-encoder retrieval was not accurate enough. 190 unrelated files got pulled into one folder because of BGE "hubness", and the model did no real reasoning. See the research docs on the organiser branch before trying again.

---

## 7. Working agreement with the user

- Explain things in **plain, simple English**: short sentences, tables, no dense jargon.
- **One feature branch per phase.** Run the full pytest suite, then **let the user visually check** before merging to `main`.
- Every bug gets a real regression test. No `except Exception: pass`; use `logger.exception` and show the error in the UI.
- **Privacy:** no LLM ever receives raw file content (images, PDF text, OCR text). Only instructions and aggregate metadata.
- Prefer simplicity. Cut workarounds instead of stacking them.

---

## 8. Markdown docs in the repo

| File | Where |
|---|---|
| `AGENTS.md` | Repo root (all branches). Project rules |
| `README.md` | Repo root. **Outdated**: describes older versions and should be rewritten for publishing |
| `docs/HANDOFF.md` | This file |
| `docs/smart_organiser_plan.md`, `_problem_statement.md`, `_diagnosis_and_fixes.md`, `_reasoning_upgrade_plan.md` | **Only on branch `feat/organiser-phase1-foundation`** |
