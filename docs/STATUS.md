# SmartVault — Current Status

_Updated: 2026-12-08_

- **Branch:** `feat/search-relevance-and-file-tabs` (stacked on Phase 2; awaiting user check)
- **Tests:** **100/100 passed** (`.\dev.ps1 test`), 0 lint warnings (`.\dev.ps1 lint`)
- **Commands:** `.\dev.ps1 ui` (fast UI + geometry), `.\dev.ps1 snap` (`--real` / `--native`), `.\dev.ps1 smoke` (3 real images + 2 real docs), `.\dev.ps1 test` (full), `.\dev.ps1 lint` (Ruff), `.\dev.ps1 run` (app)

## Done
- **Core engine + Search Relevance:** Separate Visual Photo Search (`MobileCLIP-S0`) and Documents/OCR (`BGE-small` + FTS5 + WinRT OCR); stop-word filtering for FTS5 & boosts, strict exclusion of `image_ocr` from Documents/All, visual + document relevance cutoffs, built-in `.pptx` slide extraction, and 8 file-type tabs (`All`, `Documents`, `Images`, `PDF`, `Word`, `PPT`, `Text`, `OCR`).
- **Phase 1 — Folder Watch Trust (`T001`–`T005`, approved):** Truthful per-row & summary status, two-way selection sync, dead controls removed, `ConfirmDialog` on removal.
- **Phase 2 — Find & Preview (`T006`–`T009`, polished):** Ghost-row fix (`test_ui_geometry.py` 100% green), explicit searching/empty/error states, rounded `EmptyState` cards, responsive image grid, keyboard focus/arrow/Enter activation, checkable tabs, Fluent SVG preview toolbar icons.
- **Design System, Shell & QA tooling:** Centralized tokens, Fluent SVG icons, grouped sidebar, compact icon rail, `StatusBadge`, `FeedbackBanner`, safe worker shutdown & Ctrl+C exit, automated UI snapshots, geometry checks, real-library sampler.

## Next 3 Tasks (After Phase 2 Visual Sign-Off → Phase 3: Large-Library Responsiveness)
1. **Root-scoped SQL summaries (`T010`):** Replace per-root full-record scans in Folder Watch with fast SQL aggregate queries in `repositories.py` / `docs/repository.py`.
2. **Off-UI-thread preview details & lazy PDF rendering (`T011`, `T012`):** Load doc details off the UI thread, render visible PDF pages lazily with bounded thumbnail/page caches.
3. **Truthful indexing coverage notice (`T013`, `T014`):** Disclose the 60-page / 80-chunk default cap cleanly in Preview when a large document hits the limit, then pause for visual check.

## Key Pointers
- Project guardrails: [`AGENTS.md`](../AGENTS.md)
- Detailed audit & 5-phase plan (read only the active phase): [`docs/desktop-ui-implementation-plan/plan.md`](./desktop-ui-implementation-plan/plan.md)
- Local Qt/PySide6 skills (on-demand): [`skills/README.md`](../skills/README.md)
