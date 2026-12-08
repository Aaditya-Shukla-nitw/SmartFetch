# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for SmartVault standalone Windows desktop bundle.

Reads APP_NAME from `src/sfs/__version__.py` so renaming the app automatically
updates the built executable and folder name.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
VERSION_FILE = ROOT / "src" / "sfs" / "__version__.py"

_spec = importlib.util.spec_from_file_location("sfs_version", VERSION_FILE)
_mod = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(_mod)

APP_NAME = _mod.APP_EXE_NAME
ICON_PATH = ROOT / "packaging" / "assets" / "app_icon.ico"

datas = []
binaries = []
hiddenimports = [
    "sqlite_vec",
    "onnxruntime",
    "huggingface_hub",
    "httpx",
    "tokenizers",
    "pypdfium2",
    "docx",
    "watchdog.observers.read_directory_changes",
]

# Collect native libraries and data for packages with C/Rust extensions
for pkg in ("sqlite_vec", "pypdfium2", "pypdfium2_raw", "onnxruntime"):
    try:
        pkg_datas, pkg_bins, pkg_hidden = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_bins
        hiddenimports += pkg_hidden
    except Exception:
        pass

# Collect Windows Runtime (WinRT) OCR bindings
for winrt_pkg in (
    "winrt",
    "winrt.windows.media.ocr",
    "winrt.windows.graphics.imaging",
    "winrt.windows.storage.streams",
    "winrt.windows.globalization",
    "winrt.windows.storage",
):
    try:
        hiddenimports += collect_submodules(winrt_pkg)
        binaries += collect_dynamic_libs(winrt_pkg)
    except Exception:
        pass

# Bundle all non-Python package data files inside src/sfs (e.g. sfs/storage/schema.sql)
SRC_SFS = ROOT / "src" / "sfs"
for data_file in SRC_SFS.rglob("*"):
    if data_file.is_file() and data_file.suffix not in {".py", ".pyc", ".pyo"}:
        rel_dir = Path("sfs") / data_file.relative_to(SRC_SFS).parent
        datas.append((str(data_file), str(rel_dir)))

# Bundle the app icon so QWindow / tray can load it at runtime
if ICON_PATH.exists():
    datas.append((str(ICON_PATH), "assets"))

excludes = [
    "tkinter",
    "unittest",
    "pytest",
    "ruff",
    "fastapi",
    "uvicorn",
    "starlette",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DAnimation",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtSql",
    "PySide6.QtTest",
]

a = Analysis(
    [str(ROOT / "packaging" / "desktop_entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=list(dict.fromkeys(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# Strip python-docx's unused unzipped template folder (contains [Content_Types].xml
# and _rels/.rels, which violate MSIX/OPC payload rules and fail MakeAppx with 0x8007007b).
a.datas = [
    entry
    for entry in a.datas
    if "default-docx-template" not in entry[0].replace("\\", "/")
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ICON_PATH) if ICON_PATH.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)
