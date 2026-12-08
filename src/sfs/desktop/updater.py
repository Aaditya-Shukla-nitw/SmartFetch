"""Lightweight in-app update checker for website installs via GitHub Releases.

Microsoft Store (MSIX) installs receive automatic updates from the Store, so
update checks are skipped automatically when `is_packaged_msix()` is True.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from sfs.__version__ import APP_NAME, GITHUB_REPO, __version__
from sfs.desktop.platform_win import is_packaged_msix

logger = logging.getLogger(__name__)

_VERSION_PART_RE = re.compile(r"\d+")


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    download_url: str
    sha256: str = ""
    release_notes: str = ""
    published_at: str = ""


def parse_version(version_str: str) -> tuple[int, ...]:
    """Parse a semantic version like 'v1.2.3' or '1.2.3' into an integer tuple."""
    parts = [int(p) for p in _VERSION_PART_RE.findall(version_str or "")]
    return tuple(parts) if parts else (0,)


def is_newer_version(current: str, candidate: str) -> bool:
    """Return True if `candidate` is strictly newer than `current`."""
    cur = parse_version(current)
    cand = parse_version(candidate)
    max_len = max(len(cur), len(cand))
    cur_padded = cur + (0,) * (max_len - len(cur))
    cand_padded = cand + (0,) * (max_len - len(cand))
    return cand_padded > cur_padded


def default_manifest_url(repo: str = GITHUB_REPO) -> str | None:
    """Return the direct GitHub Releases manifest URL (no API rate limit)."""
    cleaned = (repo or "").strip().strip("/")
    if not cleaned:
        return None
    return f"https://github.com/{cleaned}/releases/latest/download/latest.json"


def parse_manifest(payload: dict) -> UpdateInfo:
    """Validate and convert a `latest.json` payload into UpdateInfo."""
    version = str(payload.get("version", "")).strip()
    download_url = str(payload.get("download_url", "")).strip()
    if not version or not download_url:
        raise ValueError("Update manifest is missing 'version' or 'download_url'")
    return UpdateInfo(
        version=version,
        download_url=download_url,
        sha256=str(payload.get("sha256", "")).strip().lower(),
        release_notes=str(payload.get("release_notes", "")).strip(),
        published_at=str(payload.get("published_at", "")).strip(),
    )


def check_for_update(
    *,
    current_version: str = __version__,
    repo: str = GITHUB_REPO,
    manifest_url: str | None = None,
    timeout_s: float = 8.0,
    ignore_msix: bool = False,
) -> UpdateInfo | None:
    """Fetch `latest.json` and return UpdateInfo if a newer version exists."""
    if not ignore_msix and is_packaged_msix():
        return None

    url = manifest_url or default_manifest_url(repo)
    if not url:
        return None

    req = urllib.request.Request(
        url,
        headers={"User-Agent": f"{APP_NAME}/{current_version}"},
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    info = parse_manifest(data)
    if is_newer_version(current_version, info.version):
        return info
    return None


def compute_sha256(file_path: Path) -> str:
    """Return lowercase hex SHA-256 digest for a file."""
    h = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def verify_sha256(file_path: Path, expected_hex: str) -> bool:
    """Verify a downloaded installer matches its expected SHA-256 checksum."""
    expected = (expected_hex or "").strip().lower()
    if not expected:
        return True
    return compute_sha256(file_path) == expected


def download_and_verify_installer(
    info: UpdateInfo,
    dest_dir: Path,
    *,
    timeout_s: float = 60.0,
) -> Path:
    """Download the update installer to `dest_dir` and verify SHA-256 if provided."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = Path(info.download_url.split("?")[0]).name or f"{APP_NAME}-Setup-{info.version}.exe"
    target = dest_dir / filename

    req = urllib.request.Request(
        info.download_url,
        headers={"User-Agent": f"{APP_NAME}/{__version__}"},
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp, target.open("wb") as out:
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            out.write(chunk)

    if info.sha256 and not verify_sha256(target, info.sha256):
        target.unlink(missing_ok=True)
        raise ValueError("Downloaded installer failed SHA-256 checksum verification")

    return target
