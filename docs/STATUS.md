# SmartVault — Current Status

_Updated: 2026-12-08_

- **Branch:** `feat/release-packaging` (branched from clean `main` @ `acc3213`, version `1.0.0`)
- **Tests:** **107/107 passed** (`.\dev.ps1 test`), 0 lint warnings (`.\dev.ps1 lint`)
- **Commands:** `.\dev.ps1 ui`, `.\dev.ps1 test`, `.\dev.ps1 lint`, `.\dev.ps1 run`, `.\dev.ps1 snap` (`--real`/`--native`), `.\dev.ps1 smoke`, `.\dev.ps1 icons`, `.\dev.ps1 build`

## Done
- **Release Packaging, Rebranding & Auto-Updates (Phases 1–6):**
  - **Single-source identity & easy rebranding:** [`src/sfs/__version__.py`](../src/sfs/__version__.py) (`APP_NAME`, `__version__`, `PUBLISHER_NAME`, `GITHUB_REPO`) + [`packaging/assets/app_icon.svg`](../packaging/assets/app_icon.svg) + `.\dev.ps1 icons` (generates `.ico` and all 7 Microsoft Store PNG tiles).
  - **Standalone Windows bundle:** [`packaging/smartvault.spec`](../packaging/smartvault.spec) + `.\dev.ps1 build` → verified `dist/SmartVault/SmartVault.exe` (209.2 MB uncompressed, boots cleanly).
  - **Native Windows integration:** `AppUserModelID`, `SingleInstanceGuard`, rotating local logs (`%LOCALAPPDATA%\NextGenFileSystem\logs\smartvault.log`), MSIX detection (`is_packaged_msix()`), `AboutDialog` (`v1.0.0` button in top bar), `LICENSE`, and `PRIVACY.md`.
  - **Website Installer & Updates:** Inno Setup script ([`packaging/smartvault.iss`](../packaging/smartvault.iss)), SHA-256-verified GitHub Releases update checker ([`src/sfs/desktop/updater.py`](../src/sfs/desktop/updater.py)), and `latest.json` generator ([`scripts/generate_release_manifest.py`](../scripts/generate_release_manifest.py)).
  - **Microsoft Store & CI/CD:** MSIX staging/packaging script ([`packaging/build_msix.py`](../packaging/build_msix.py)), GitHub Actions release pipeline ([`.github/workflows/release.yml`](../.github/workflows/release.yml)), and [`docs/RELEASING.md`](./RELEASING.md).
- **Core engine, Search Relevance & UI Phases 1–2:** Merged cleanly into `main`.

## Next Optional Polish (Can ship as `v1.0.1`)
- UI Audit Phases 3–4 (SQL folder summary counts, lazy PDF rendering, Home polish) — see [`docs/desktop-ui-implementation-plan/plan.md`](./desktop-ui-implementation-plan/plan.md).
- When ready to publish publicly: set `GITHUB_REPO` in `src/sfs/__version__.py`, push tag `v1.0.0`, and upload the `.msix` to Microsoft Partner Center.

## Key Pointers
- Releasing & rebranding guide: [`docs/RELEASING.md`](./RELEASING.md)
- Project guardrails: [`AGENTS.md`](../AGENTS.md)
