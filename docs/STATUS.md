# SmartVault — Current Status

_Updated: 2026-12-08_

- **Branch:** `feat/audit-phase1-folder-watch` (Phase 1 complete, awaiting user Windows visual sign-off)
- **Tests:** 18/18 Folder Watch & drag tests passed; real-library smoke passed (`seed=510822`)
- **Commands:** `.\dev.ps1 ui` (fast UI + geometry), `.\dev.ps1 snap` (`--real` / `--native`), `.\dev.ps1 smoke` (3 real images + 2 real docs), `.\dev.ps1 test` (full), `.\dev.ps1 lint` (Ruff), `.\dev.ps1 run` (app)

## Done
- **Core engine:** Separate Visual Photo Search (`MobileCLIP-S0`) and Documents/OCR (`BGE-small` + FTS5 + WinRT OCR), lazy model load + 2-min idle unload (~300–400 MB RAM, ~0–1% idle CPU).
- **Unified Folder Watch + Phase 1 Trust (`T001`–`T004`):** Truthful per-row & summary status (`Not indexed` / `Indexing...` / `Paused` / `Needs attention` / `Indexed`), two-way checkbox ↔ list selection sync (mouse + keyboard `Space`), dead controls removed, `ConfirmDialog` on folder removal, wrapped subtitle & middle-elided paths.
- **Design System & App Shell:** Centralized tokens, Fluent SVG icons, reusable accessible components, grouped sidebar, compact icon rail (<1000 px), breadcrumb, `StatusBadge`, app-wide `FeedbackBanner`.
- **Reliability & QA tooling:** Safe worker shutdown & Ctrl+C exit, deferred OLE drag-in, automated UI snapshots (`dev.ps1 snap`), geometry checks, real-library sampler (`dev.ps1 smoke`), local Qt/PySide6 skills in `skills/`.

## Next 3 Tasks (After Phase 1 Visual Sign-Off → Phase 2: Find & Preview)
1. **Fix `FindView` ghost overlapping rows/cards (`tests/test_ui_geometry.py`):** Properly detach/hide old widgets when switching List ↔ Grid or re-rendering results.
2. **Explicit query states & keyboard access (`T006`–`T009`):** Clear searching/empty/error states, keyboard focus/selection/activation on results, checkable mode/tab semantics.
3. **PreviewPane Fluent icons & narrow-window polish:** Replace broken Unicode `▯` toolbar symbols with Fluent SVG `IconButton`s, fix `Copy` button clipping at `880×560`, elide long filenames/status text.

## Key Pointers
- Project guardrails: [`AGENTS.md`](../AGENTS.md)
- Detailed audit & 5-phase plan (read only the active phase): [`docs/desktop-ui-implementation-plan/plan.md`](./desktop-ui-implementation-plan/plan.md)
- Local Qt/PySide6 skills (on-demand): [`skills/README.md`](../skills/README.md)
