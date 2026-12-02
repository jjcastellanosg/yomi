#!/usr/bin/env python3
"""Native macOS Vision OCR — zero-cloud text extraction from images and PDFs.

Uses Apple's on-device `VNRecognizeTextRequest` via pyobjc. No network, no keys,
no third-party OCR engine. Supports Japanese (ja-JP), English (en-US), and
Spanish (es-ES) out of the box.

Usage:
    python scripts/ocr_vision.py image.png
    python scripts/ocr_vision.py scan.pdf --languages ja-JP,en-US
    python scripts/ocr_vision.py photo.jpg --json          # structured output

Output (default --json): a dict with per-page lines, confidences, and full text.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import Quartz
    import Vision
    from Foundation import NSURL
except ImportError:  # pragma: no cover - macOS only
    sys.stderr.write(
        "ERROR: pyobjc Vision/Quartz not available. This script is macOS-only.\n"
        "Install with: pip install -r backend/requirements.txt\n"
    )
    raise SystemExit(2)


# Map a Vision recognition-level constant; Accurate is slower but far better for CJK.
_LEVEL_ACCURATE = Vision.VNRequestTextRecognitionLevelAccurate
_LEVEL_FAST = Vision.VNRequestTextRecognitionLevelFast

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".gif", ".heic", ".webp"}


def _recognize_cgimage(cgimage, languages: list[str], fast: bool) -> list[dict]:
    """Run a single VNRecognizeTextRequest against one CGImage."""
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(_LEVEL_FAST if fast else _LEVEL_ACCURATE)
    request.setUsesLanguageCorrection_(True)
    if languages:
        request.setRecognitionLanguages_(languages)

    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cgimage, None)
    ok, err = handler.performRequests_error_([request], None)
    if not ok:
        raise RuntimeError(f"Vision request failed: {err}")

    lines: list[dict] = []
    for observation in request.results() or []:
        candidate = observation.topCandidates_(1)
        if not candidate:
            continue
        top = candidate[0]
        lines.append({"text": top.string(), "confidence": round(float(top.confidence()), 4)})
    return lines


def _image_to_cgimage(path: Path):
    url = NSURL.fileURLWithPath_(str(path))
    source = Quartz.CGImageSourceCreateWithURL(url, None)
    if source is None:
        raise RuntimeError(f"Could not read image: {path}")
    cgimage = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None)
    if cgimage is None:
        raise RuntimeError(f"Could not decode image: {path}")
    return cgimage


def _pdf_page_to_cgimage(page, scale: float = 2.0):
    """Rasterize one PDF page to a CGImage at `scale`x for OCR-grade resolution."""
    media = Quartz.CGPDFPageGetBoxRect(page, Quartz.kCGPDFMediaBox)
    width = int(media.size.width * scale)
    height = int(media.size.height * scale)

    color_space = Quartz.CGColorSpaceCreateDeviceRGB()
    ctx = Quartz.CGBitmapContextCreate(
        None, width, height, 8, 0, color_space,
        Quartz.kCGImageAlphaPremultipliedLast,
    )
    # White background so dark text stays legible.
    Quartz.CGContextSetRGBFillColor(ctx, 1.0, 1.0, 1.0, 1.0)
    Quartz.CGContextFillRect(ctx, Quartz.CGRectMake(0, 0, width, height))
    Quartz.CGContextScaleCTM(ctx, scale, scale)
    Quartz.CGContextDrawPDFPage(ctx, page)
    return Quartz.CGBitmapContextCreateImage(ctx)


def ocr_file(path: str | Path, languages: list[str] | None = None, fast: bool = False) -> dict:
    """Extract text from an image or PDF. Returns a structured dict."""
    path = Path(path).expanduser()
    if not path.exists():
        raise FileNotFoundError(path)
    languages = languages or ["ja-JP", "en-US", "es-ES"]

    pages: list[dict] = []

    if path.suffix.lower() == ".pdf":
        doc = Quartz.CGPDFDocumentCreateWithURL(NSURL.fileURLWithPath_(str(path)))
        if doc is None:
            raise RuntimeError(f"Could not open PDF: {path}")
        count = Quartz.CGPDFDocumentGetNumberOfPages(doc)
        for i in range(1, count + 1):
            page = Quartz.CGPDFDocumentGetPage(doc, i)
            cgimage = _pdf_page_to_cgimage(page)
            lines = _recognize_cgimage(cgimage, languages, fast)
            pages.append({"page": i, "lines": lines})
    elif path.suffix.lower() in IMAGE_SUFFIXES:
        cgimage = _image_to_cgimage(path)
        lines = _recognize_cgimage(cgimage, languages, fast)
        pages.append({"page": 1, "lines": lines})
    else:
        raise ValueError(f"Unsupported file type: {path.suffix} ({path.name})")

    full_text = "\n".join(
        line["text"] for page in pages for line in page["lines"]
    )
    return {
        "source": str(path),
        "languages": languages,
        "page_count": len(pages),
        "pages": pages,
        "text": full_text,
    }


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Native macOS Vision OCR (zero-cloud).")
    parser.add_argument("file", help="Path to an image or PDF.")
    parser.add_argument(
        "--languages",
        default="ja-JP,en-US,es-ES",
        help="Comma-separated BCP-47 language hints (default: ja-JP,en-US,es-ES).",
    )
    parser.add_argument("--fast", action="store_true", help="Fast (lower accuracy) mode.")
    parser.add_argument(
        "--text-only", action="store_true", help="Print only the plain extracted text."
    )
    args = parser.parse_args(argv)

    langs = [s.strip() for s in args.languages.split(",") if s.strip()]
    try:
        result = ocr_file(args.file, languages=langs, fast=args.fast)
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        sys.stderr.write(f"OCR failed: {exc}\n")
        return 1

    if args.text_only:
        print(result["text"])
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
