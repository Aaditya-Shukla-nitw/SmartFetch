# SmartVault — Current Status

_Updated: 2026-12-08_

- **Branch:** `feat/audit-phase2-find-preview` (Phase 2 complete, awaiting user Windows visual sign-off)
- **Tests:** 70/70 desktop UI & geometry tests passed (`.\dev.ps1 ui`); real-library smoke passed (`seed=906379`)
- **Commands:** `.\dev.ps1 ui` (fast UI + geometry), `.\dev.ps1 snap` (`--real` / `--native`), `.\dev.ps1 smoke` (3 real images + 2 real docs), `.\dev.ps1 test` (full), `.\dev.ps1 lint` (Ruff), `.\dev.ps1 run` (app)

## Done
- **Core engine:** Separate Visual Photo Search (`MobileCLIP-S0`) and Documents/OCR (`BGE-small` + FTS5 + WinRT OCR), lazy model load + 2-min idle unload (~300–400 MB RAM, ~0–1% idle CPU).
- **Phase 1 — Folder Watch Trust (`T001`–`T005`, user approved):** Truthful per-row & summary status, two-way checkbox ↔ list selection sync, dead controls removed, `ConfirmDialog` on folder removal, wrapped subtitle & middle-elided paths.
- **Phase 2 — Find & Preview (`T006`–`T008`):** Eliminated ghost overlapping result rows/cards (`tests/test_ui_geometry.py` 100% green), explicit searching/empty/error states (never leaving stale results on error), keyboard focus + arrow navigation + Enter/Space preview activation, checkable Find modes/layout/Preview tabs, Fluent SVG toolbar icons with accessible names, narrow-window clipping fixed.
- **Design System, Shell & QA tooling:** Centralized tokens, Fluent SVG icons, grouped sidebar, compact icon rail, `StatusBadge`, `FeedbackBanner`, safe worker shutdown & Ctrl+C exit, automated UI snapshots, geometry checks, real-library sampler.

## Next 3 Tasks (After Phase 2 Visual Sign-Off → Phase 3: Large-Library Responsiveness)
1. **Root-scoped SQL summaries (`T010`):** Replace per-root full-record scans in Folder Watch with fast SQL aggregate queries in `repositories.py` / `docs/repository.py`.
2. **Off-UI-thread preview details & lazy PDF rendering (`T011`, `T012`):** Load doc details off the UI thread, render visible PDF pages lazily with bounded thumbnail/page caches.
3. **Truthful indexing coverage notice (`T013`, `T014`):** Disclose the 60-page / 80-chunk default cap cleanly in Preview when a large document hits the limit, then pause for visual check.

## Key Pointers
- Project guardrails: [`AGENTS.md`](../AGENTS.md)
- Detailed audit & 5-phase plan (read only the active phase): [`docs/desktop-ui-implementation-plan/plan.md`](./desktop-ui-implementation-plan/plan.md)
- Local Qt/PySide6 skills (on-demand): [`skills/README.md`](../skills/README.md)
