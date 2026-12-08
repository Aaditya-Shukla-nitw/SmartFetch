# SmartVault — Current Status

_Updated: 2026-12-08_

- **Branch:** `feat/ui-redesign-phase2-shell` (checkpoint `f233cc5`, stacked on `feat/publish-unified-sink-polish` → `feat/ui-redesign-phase1-foundation`)
- **Tests:** 86 passed (`.\dev.ps1 test`)
- **Commands:** `.\dev.ps1 ui` (fast UI + geometry), `.\dev.ps1 snap` (`--real` / `--native`), `.\dev.ps1 smoke` (3 real images + 2 real docs), `.\dev.ps1 test` (full), `.\dev.ps1 lint` (Ruff), `.\dev.ps1 run` (app)

## Done
- **Core engine:** Separate Visual Photo Search (`MobileCLIP-S0`) and Documents/OCR (`BGE-small` + FTS5 + WinRT OCR), lazy model load + 2-min idle unload (~300–400 MB RAM, ~0–1% idle CPU).
- **Unified Folder Watch:** Single drag-in sink routing images + docs concurrently on `QThreadPool`, with pause/resume/cancel and Folder Watch layout redesign.
- **Design System (Phase 1):** Centralized tokens, Fluent SVG icons, reusable accessible components, QSS (`src/sfs/desktop/design/`).
- **App Shell (Phase 2):** Grouped sidebar, compact icon rail (<1000 px), breadcrumb, `StatusBadge`, app-wide `FeedbackBanner`.
- **Reliability hardening:** Safe worker shutdown & Ctrl+C exit, stale search/preview sequence guards, deferred OLE drag-in, local Qt/PySide6 skills in `skills/`.

## Next 3 Tasks (Audit Implementation — Phase 1: Folder Watch Trust)
1. **Truthful folder status (`T001`):** Show real indexing/paused/idle/error state per watched root; never show "Up to date" / "Just now" without a real indexing run (`src/sfs/desktop/views/folders_view.py`).
2. **Sync selection & remove dead controls (`T002`, `T003`):** Keep checkboxes, list selection, selected count, and Remove state in sync; remove inert List/Grid, sort, and `...` buttons.
3. **Confirm folder removal (`T004`):** Add `ConfirmDialog` before removing watched roots, stating clearly that files on disk stay untouched, then run `.\dev.ps1 ui` and pause for Windows visual check (`T005`).

## Key Pointers
- Project guardrails: [`AGENTS.md`](../AGENTS.md)
- Detailed audit & 5-phase plan (read only the active phase): [`docs/desktop-ui-implementation-plan/plan.md`](./desktop-ui-implementation-plan/plan.md)
- Local Qt/PySide6 skills (on-demand): [`skills/README.md`](../skills/README.md)
