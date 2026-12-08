"""Build a Microsoft Store / MSIX staging folder and .msix package from dist/<AppName>/.

Reads APP_NAME, __version__, APP_DESCRIPTION, and PUBLISHER_NAME from `src/sfs/__version__.py`
so renaming the app or changing the icon automatically updates the MSIX package.

Usage:
  python packaging/build_msix.py [--identity-name ...] [--publisher-cn "CN=..."]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from sfs.__version__ import (  # noqa: E402
    APP_DESCRIPTION,
    APP_EXE_NAME,
    APP_NAME,
    MSIX_DISPLAY_NAME,
    MSIX_IDENTITY_NAME,
    MSIX_PUBLISHER_CN,
    PUBLISHER_NAME,
    __version__,
)


def to_msix_version(version: str) -> str:
    """Convert semantic version '1.0.0' into 4-part MSIX version '1.0.0.0'."""
    parts = [p for p in version.strip().lstrip("v").split(".") if p.isdigit()]
    while len(parts) < 4:
        parts.append("0")
    return ".".join(parts[:4])


def render_appx_manifest(
    *,
    identity_name: str,
    publisher_cn: str,
    version: str,
    app_name: str = APP_NAME,
    exe_name: str = APP_EXE_NAME,
    publisher_display: str = PUBLISHER_NAME,
    description: str = APP_DESCRIPTION,
) -> str:
    msix_ver = to_msix_version(version)
    safe_id = "".join(ch for ch in exe_name if ch.isalnum()) or "SmartFetch"
    return f"""<?xml version="1.0" encoding="utf-8"?>
<Package
  xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
  xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
  xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
  IgnorableNamespaces="uap rescap">

  <Identity
    Name="{escape(identity_name)}"
    Publisher="{escape(publisher_cn)}"
    Version="{msix_ver}"
    ProcessorArchitecture="x64" />

  <Properties>
    <DisplayName>{escape(app_name)}</DisplayName>
    <PublisherDisplayName>{escape(publisher_display)}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>

  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.26100.0" />
  </Dependencies>

  <Resources>
    <Resource Language="en-us" />
  </Resources>

  <Applications>
    <Application
      Id="{safe_id}"
      Executable="App\\{escape(exe_name)}.exe"
      EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements
        DisplayName="{escape(app_name)}"
        Description="{escape(description)}"
        BackgroundColor="#2563EB"
        Square150x150Logo="Assets\\Square150x150Logo.png"
        Square44x44Logo="Assets\\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Assets\\Wide310x150Logo.png" />
        <uap:SplashScreen Image="Assets\\SplashScreen.png" BackgroundColor="#F8FAFC" />
      </uap:VisualElements>
    </Application>
  </Applications>

  <Capabilities>
    <Capability Name="internetClient" />
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
"""


def find_makeappx() -> Path | None:
    on_path = shutil.which("makeappx")
    if on_path:
        return Path(on_path)
    kits_root = Path(r"C:\Program Files (x86)\Windows Kits\10\bin")
    if kits_root.exists():
        matches = sorted(kits_root.glob("10.*/x64/makeappx.exe"), reverse=True)
        if matches:
            return matches[0]
    return None


MSIX_RESERVED_PAYLOAD_NAMES = frozenset(
    {
        "[content_types].xml",
        "appxmanifest.xml",
        "appxblockmap.xml",
        "appxsignature.p7x",
        "appxmetadata",
        "_rels",
    }
)
MSIX_FORBIDDEN_CHARS = frozenset('[]<>:"|?*#%{}^~`')
WINDOWS_DEVICE_NAMES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)


def _ignore_msix_incompatible(_src: str, names: list[str]) -> set[str]:
    """Skip unused third-party template directories that violate MSIX/OPC rules."""
    ignored: set[str] = set()
    for name in names:
        if name == "default-docx-template":
            ignored.add(name)
    return ignored


def validate_msix_stage(stage_dir: Path) -> list[str]:
    """Return a list of OPC/MakeAppx path violations in a staged MSIX directory.

    MakeAppx fails with 0x8007007b ('The filename, directory name, or volume label
    syntax is incorrect') when any payload file inside the package uses OPC-reserved
    names (such as `[Content_Types].xml` or `_rels`), forbidden characters (`[`, `]`),
    leading/trailing dots (e.g. `.rels`), or Windows device names.
    """
    violations: list[str] = []
    for path in sorted(stage_dir.rglob("*")):
        rel = path.relative_to(stage_dir)
        # AppxManifest.xml is allowed only at the package root
        if len(rel.parts) == 1 and rel.name.lower() == "appxmanifest.xml":
            continue
        for part in rel.parts:
            low = part.lower()
            stem = low.split(".", 1)[0]
            if low in MSIX_RESERVED_PAYLOAD_NAMES:
                violations.append(f"Reserved OPC/MSIX name '{part}': {rel}")
                break
            if any(ch in MSIX_FORBIDDEN_CHARS for ch in part):
                violations.append(f"Forbidden MSIX character in '{part}': {rel}")
                break
            if part.startswith(".") or part.endswith(".") or part.endswith(" "):
                violations.append(f"Leading/trailing dot or space in '{part}': {rel}")
                break
            if stem in WINDOWS_DEVICE_NAMES:
                violations.append(f"Reserved Windows device name '{part}': {rel}")
                break
    return violations


def build_msix(
    identity_name: str,
    publisher_cn: str,
    *,
    display_name: str = APP_NAME,
    publisher_display: str = PUBLISHER_NAME,
    pack: bool = True,
    dist_app: Path | None = None,
    stage_dir: Path | None = None,
    out_dir: Path | None = None,
) -> Path:
    dist_app = dist_app or (ROOT / "dist" / APP_EXE_NAME)
    if not (dist_app / f"{APP_EXE_NAME}.exe").exists():
        raise FileNotFoundError(
            f"Standalone bundle not found at {dist_app}. Run `.\\dev.ps1 build` first."
        )

    msix_assets = ROOT / "packaging" / "assets" / "msix"
    if not msix_assets.exists():
        raise FileNotFoundError(
            f"MSIX icons missing at {msix_assets}. Run `.\\dev.ps1 icons` first."
        )

    stage_dir = stage_dir or (ROOT / "build" / "msix_stage")
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True)

    shutil.copytree(dist_app, stage_dir / "App", ignore=_ignore_msix_incompatible)
    shutil.copytree(msix_assets, stage_dir / "Assets")
    for doc_name in ("LICENSE", "PRIVACY.md"):
        src_doc = ROOT / doc_name
        if src_doc.exists():
            shutil.copy2(src_doc, stage_dir / doc_name)

    manifest_xml = render_appx_manifest(
        identity_name=identity_name,
        publisher_cn=publisher_cn,
        version=__version__,
        app_name=display_name,
        publisher_display=publisher_display,
    )
    (stage_dir / "AppxManifest.xml").write_text(manifest_xml, encoding="utf-8")

    violations = validate_msix_stage(stage_dir)
    if violations:
        details = "\n  - ".join(violations[:20])
        raise ValueError(
            f"MSIX staging contains {len(violations)} OPC/MakeAppx path violation(s):\n  - {details}"
        )

    out_dir = out_dir or (ROOT / "dist" / "msix")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_msix = out_dir / f"{APP_EXE_NAME}-{__version__}-x64.msix"

    if not pack:
        print(f"Staged MSIX directory at {stage_dir}")
        return stage_dir

    makeappx = find_makeappx()
    if makeappx is None:
        raise FileNotFoundError(
            f"Staged MSIX folder at {stage_dir}, but makeappx.exe (Windows 10/11 SDK) was not found. "
            "Install Windows SDK or pass --stage-only to stage without packing."
        )

    subprocess.run(
        [str(makeappx), "pack", "/d", str(stage_dir), "/p", str(out_msix), "/o"],
        check=True,
    )
    print(f"Built MSIX package: {out_msix}")
    return out_msix


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage and build Microsoft Store .msix package")
    parser.add_argument(
        "--identity-name",
        default=MSIX_IDENTITY_NAME,
        help="Partner Center Package/Identity/Name",
    )
    parser.add_argument(
        "--publisher-cn",
        default=MSIX_PUBLISHER_CN,
        help="Partner Center Package/Identity/Publisher CN",
    )
    parser.add_argument(
        "--display-name",
        default=MSIX_DISPLAY_NAME,
        help="Exact Partner Center reserved product name",
    )
    parser.add_argument(
        "--publisher-display",
        default=PUBLISHER_NAME,
        help="Exact Partner Center Publisher Display Name",
    )
    parser.add_argument("--stage-only", action="store_true", help="Only stage files without calling makeappx.exe")
    args = parser.parse_args()
    build_msix(
        args.identity_name,
        args.publisher_cn,
        display_name=args.display_name,
        publisher_display=args.publisher_display,
        pack=not args.stage_only,
    )


if __name__ == "__main__":
    main()
