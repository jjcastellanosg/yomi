"""OCR service — reuses the native Vision script in `scripts/ocr_vision.py`.

Keeping the heavy pyobjc logic in one standalone script means it stays runnable
from the CLI and from a macOS Shortcut, while the API layer imports it here.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

from app.config import PROJECT_ROOT

_SCRIPT_PATH = PROJECT_ROOT / "scripts" / "ocr_vision.py"
_module: ModuleType | None = None


def _load() -> ModuleType:
    """Lazily import scripts/ocr_vision.py as a module (pyobjc loads on demand)."""
    global _module
    if _module is not None:
        return _module
    spec = importlib.util.spec_from_file_location("ocr_vision", _SCRIPT_PATH)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise ImportError(f"Cannot load OCR script at {_SCRIPT_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["ocr_vision"] = module
    spec.loader.exec_module(module)
    _module = module
    return module


def extract_text(
    path: str | Path, languages: list[str] | None = None, fast: bool = False
) -> dict:
    """Run native Vision OCR on an image or PDF; returns the structured result dict."""
    return _load().ocr_file(path, languages=languages, fast=fast)
