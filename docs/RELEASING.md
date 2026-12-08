# Releasing & Rebranding Guide

## 1. Change App Name or Icon Anytime
- **Name, version, publisher, or GitHub repo:** Edit [`src/sfs/__version__.py`](../src/sfs/__version__.py).
  - The desktop window, PyInstaller `.exe`, Inno Setup installer, MSIX manifest, and GitHub Actions workflow all read from this single file.
- **App icon:** Replace [`packaging/assets/app_icon.svg`](../packaging/assets/app_icon.svg) and run:
  ```powershell
  .\dev.ps1 icons
  ```
  This regenerates `packaging/assets/app_icon.ico` and all 7 Microsoft Store PNG tiles in `packaging/assets/msix/`.

---

## 2. Build Locally on Windows
1. **Standalone app bundle (no Python required):**
   ```powershell
   .\dev.ps1 build
   ```
   Output: `dist/<AppName>/<AppName>.exe`

2. **Website installer (`.exe`, unsigned):**
   Install [Inno Setup 6](https://jrsoftware.org/isinfo.php), then run:
   ```powershell
   iscc /DAppName="SmartVault" /DAppVersion="1.0.0" /DPublisher="SmartVault" packaging\smartvault.iss
   ```
   Output: `dist/installers/SmartVault-Setup-1.0.0.exe`

3. **Microsoft Store package (`.msix`):**
   ```powershell
   .\.venv\Scripts\python.exe packaging\build_msix.py --identity-name "YOUR.IDENTITY" --publisher-cn "CN=YOUR-PUBLISHER-ID"
   ```
   Output: `dist/msix/SmartVault-1.0.0-x64.msix` (if Windows SDK `makeappx.exe` is installed; otherwise stages into `build/msix_stage/`).

---

## 3. Publish an Update (Automated via GitHub Actions)
1. Set `GITHUB_REPO = "owner/repo"` and bump `__version__` (e.g. `"1.0.1"`) in [`src/sfs/__version__.py`](../src/sfs/__version__.py).
2. Commit to `main`, then tag and push:
   ```powershell
   git tag v1.0.1
   git push origin main --tags
   ```
3. GitHub Actions ([`.github/workflows/release.yml`](../.github/workflows/release.yml)) automatically runs tests, builds the `.exe` installer, `.msix`, and `latest.json` (with SHA-256 checksum), and creates a **Draft GitHub Release**.
4. **Website users:** Publish the GitHub Release — SmartVault's **Check for Updates** button will immediately see `v1.0.1` via `latest.json`.
5. **Microsoft Store users:** Upload the `.msix` from the release to Microsoft Partner Center. Microsoft signs it and pushes updates automatically.
