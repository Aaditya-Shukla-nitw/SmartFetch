"""Real runtime dependency health tests.

Catches broken/half-uninstalled native packages (e.g. onnxruntime namespace
corruption, missing sqlite-vec DLL, broken pypdfium2/WinRT OCR/httpx) during
regular `pytest` runs even though unit tests use mock embedders.
"""

from __future__ import annotations

from pathlib import Path

from sfs.runtime_check import (
    verify_db_and_window,
    verify_extractors_and_imaging,
    verify_hf_and_tokenizers,
    verify_onnxruntime,
    verify_winrt_and_watchdog,
)


def test_real_onnxruntime_session_options_and_cpu_provider():
    verify_onnxruntime()


def test_real_huggingface_httpx_and_tokenizers():
    verify_hf_and_tokenizers()


def test_real_pdf_docx_pptx_and_imaging_extractors(tmp_path: Path):
    verify_extractors_and_imaging(tmp_path)


def test_real_winrt_ocr_and_watchdog():
    verify_winrt_and_watchdog()


def test_real_db_schema_and_window_bootstrap(tmp_path: Path):
    verify_db_and_window(tmp_path, check_window=True)
