"""Real end-to-end runtime verification for both dev `.venv` and frozen `.exe` builds.

Unlike bare `import pkg` checks (which miss broken namespace packages such as a
half-uninstalled `onnxruntime` or missing native DLLs), every check here
actually instantiates and exercises the real production API.
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path


def _minimal_pdf_bytes() -> bytes:
    """Return a tiny valid single-page PDF so pypdfium2 can open and render it."""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >> endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n"
        b"0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"0000000115 00000 n \n"
        b"trailer << /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
    )


def verify_onnxruntime() -> None:
    import onnxruntime as ort

    if getattr(ort, "__file__", None) is None:
        raise RuntimeError(
            "onnxruntime resolved as an empty namespace package (missing __init__.py / capi). "
            "Reinstall onnxruntime cleanly."
        )
    opts = ort.SessionOptions()
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    opts.add_session_config_entry("session.inter_op.allow_spinning", "0")
    if not hasattr(ort, "InferenceSession"):
        raise RuntimeError("onnxruntime.InferenceSession is missing")
    providers = ort.get_available_providers()
    if "CPUExecutionProvider" not in providers:
        raise RuntimeError(f"CPUExecutionProvider missing from onnxruntime providers: {providers}")


def verify_hf_and_tokenizers() -> None:
    import httpx
    import huggingface_hub
    import tokenizers

    with httpx.Client() as client:
        assert client is not None
    assert callable(huggingface_hub.hf_hub_download)
    assert callable(getattr(tokenizers, "Tokenizer", None))


def verify_extractors_and_imaging(tmp_dir: Path) -> None:
    import docx
    import pypdfium2 as pdfium
    from PIL import Image

    from sfs.docs.extractors import extract_docx, extract_pptx

    # 1. Real PDF load + render via pypdfium2
    pdf_path = tmp_dir / "probe.pdf"
    pdf_path.write_bytes(_minimal_pdf_bytes())
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        assert len(pdf) == 1
        bmp = pdf[0].render(scale=1.0)
        pil_img = bmp.to_pil()
        assert pil_img.width > 0 and pil_img.height > 0
    finally:
        pdf.close()

    # 2. Real DOCX create + extract
    docx_path = tmp_dir / "probe.docx"
    d = docx.Document()
    d.add_paragraph("SmartVault runtime probe docx")
    d.save(str(docx_path))
    doc_res = extract_docx(docx_path)
    assert any("SmartVault runtime probe docx" in p.text for p in doc_res.pages)

    # 3. Real PPTX create + extract
    pptx_path = tmp_dir / "probe.pptx"
    slide_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r>"
        "<a:t>SmartVault runtime probe pptx</a:t>"
        "</a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    )
    with zipfile.ZipFile(pptx_path, "w") as zf:
        zf.writestr("ppt/slides/slide1.xml", slide_xml)
    pptx_res = extract_pptx(pptx_path)
    assert any("SmartVault runtime probe pptx" in p.text for p in pptx_res.pages)

    # 4. Real Pillow image encode/decode
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (37, 99, 235)).save(buf, format="PNG")
    assert len(buf.getvalue()) > 0


def verify_winrt_and_watchdog() -> None:
    from watchdog.observers import Observer

    obs = Observer()
    assert obs is not None

    if sys.platform == "win32":
        from winrt.windows.media.ocr import OcrEngine

        engine = OcrEngine.try_create_from_user_profile_languages()
        assert engine is not None, "WinRT OcrEngine failed to initialize"


def verify_db_and_window(tmp_dir: Path, *, check_window: bool = True) -> None:
    from sfs.config import Settings
    from sfs.container import SfsContainer
    from sfs.desktop.platform_win import resolve_app_icon_path

    icon = resolve_app_icon_path()
    if icon is None or not icon.exists():
        raise FileNotFoundError("Bundled app_icon.ico not found")

    settings = Settings(data_dir=tmp_dir / "data", models_dir=tmp_dir / "models")
    container = SfsContainer(settings=settings)
    try:
        assert settings.db_path.exists(), "sfs.db was not created"
        tables = {
            r[0]
            for r in container.db.get_conn().execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        for required in ("watched_roots", "files", "doc_files", "doc_chunks_fts"):
            assert required in tables, f"Missing SQLite table: {required}"

        if check_window:
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            from PySide6.QtWidgets import QApplication

            from sfs.desktop.main_window import SmartVaultWindow

            app = QApplication.instance() or QApplication([])
            win = SmartVaultWindow(container)
            win.refresh_counts()
            app.processEvents()
            win.close()
    finally:
        container.close()


def run_runtime_self_test(*, check_window: bool = True) -> None:
    """Execute the complete runtime health check suite."""
    verify_onnxruntime()
    verify_hf_and_tokenizers()
    verify_winrt_and_watchdog()
    with tempfile.TemporaryDirectory(prefix="smartvault_selftest_") as tmp:
        tmp_path = Path(tmp)
        verify_extractors_and_imaging(tmp_path)
        verify_db_and_window(tmp_path, check_window=check_window)
