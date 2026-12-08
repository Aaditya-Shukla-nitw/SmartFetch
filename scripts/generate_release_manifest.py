"""Generate `latest.json` update manifest + SHA-256 for a built Windows installer.

Usage:
  python scripts/generate_release_manifest.py dist/installers/SmartVault-Setup-1.0.0.exe \
      --download-url https://github.com/OWNER/REPO/releases/download/v1.0.0/SmartVault-Setup-1.0.0.exe \
      --output dist/installers/latest.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from sfs.__version__ import APP_NAME, __version__  # noqa: E402
from sfs.desktop.updater import compute_sha256  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate latest.json update manifest")
    parser.add_argument("installer", type=Path, help="Path to built installer .exe")
    parser.add_argument("--download-url", required=True, help="Public download URL for the installer")
    parser.add_argument("--version", default=__version__, help="Release version (default: src/sfs/__version__.py)")
    parser.add_argument("--notes", default="", help="Short release notes summary")
    parser.add_argument("--output", type=Path, default=Path("dist/installers/latest.json"))
    args = parser.parse_args()

    if not args.installer.exists():
        raise FileNotFoundError(f"Installer not found: {args.installer}")

    payload = {
        "app_name": APP_NAME,
        "version": args.version.lstrip("v"),
        "download_url": args.download_url,
        "sha256": compute_sha256(args.installer),
        "release_notes": args.notes,
        "published_at": datetime.now(timezone.utc).isoformat(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.output} (v{payload['version']}, sha256={payload['sha256'][:12]}...)")


if __name__ == "__main__":
    main()
