"""FastAPI application — local language workbench API.

Endpoints
    GET  /api/health          Ollama + OCR availability
    POST /api/ocr             image/PDF upload → extracted text
    POST /api/translate       text → EN + ES translation
    POST /api/analyze-vocab   text → full Analysis (translation, summary, vocab)
    POST /api/anki/export     vocab list → downloadable .apkg (or .csv)
    POST /api/quick-action    text → compact overlay payload + clipboard string

Everything runs locally. Run with:
    cd backend && uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import sys
import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import PROJECT_ROOT, get_settings
from app.models import Analysis, Language, QuickActionResult, VocabItem
from app.services import anki, collections, ocr, study, youtube
from app.services.ollama_client import OllamaClient, OllamaError

settings = get_settings()
app = FastAPI(title="Yomi", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_client = OllamaClient()
DATA_DIR = PROJECT_ROOT / "data"
UPLOAD_DIR = DATA_DIR / "uploads"


# --- Request schemas --------------------------------------------------------
class TextRequest(BaseModel):
    text: str = Field(..., min_length=1)
    max_vocab: int = Field(default=12, ge=1, le=50)


class AnkiExportRequest(BaseModel):
    vocabulary: list[VocabItem] = Field(..., min_length=1)
    deck_name: str = "Yomi"
    language: Language = Language.UNKNOWN
    fmt: str = Field("apkg", pattern="^(apkg|csv)$")
    with_audio: bool = False


class CreateCollectionRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


class AddItemsRequest(BaseModel):
    vocabulary: list[VocabItem] = Field(..., min_length=1)
    language: Language = Language.UNKNOWN


class RemoveItemRequest(BaseModel):
    term: str = Field(..., min_length=1)
    reading: str | None = None


_JLPT_LEVELS = frozenset(("N5", "N4", "N3", "N2", "N1"))


class SmartCollectionRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    levels: list[str] = Field(..., min_length=1)
    exclude: list[str] = Field(default_factory=list)


class UpdateSmartRequest(BaseModel):
    levels: list[str] = Field(..., min_length=1)
    exclude: list[str] = Field(default_factory=list)


class PoolPreviewRequest(BaseModel):
    levels: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)


class ReviewRequest(BaseModel):
    term: str = Field(..., min_length=1)
    reading: str | None = None
    # FSRS grades; "known"/"again" kept as legacy aliases (→ Good/Again).
    result: str = Field(..., pattern="^(again|hard|good|easy|known)$")


class YoutubeRequest(BaseModel):
    url: str = Field(..., min_length=1)
    languages: list[str] | None = None


# --- Helpers ----------------------------------------------------------------
def _require_ollama() -> OllamaClient:
    if not _client.is_running():
        raise HTTPException(
            status_code=503,
            detail=(
                f"Ollama is not reachable at {_client.base_url}. "
                "Start it with `ollama serve`."
            ),
        )
    return _client


# --- Endpoints --------------------------------------------------------------
@app.get("/api/health")
def health() -> dict:
    running = _client.is_running()
    return {
        "status": "ok" if running else "degraded",
        "ollama_running": running,
        "ollama_models": _client.installed_models() if running else [],
        "active_model": _client.model,
        "ocr": "native-macos-vision" if sys.platform == "darwin" else "unavailable",
        "languages": settings.ocr_language_list,
    }


@app.post("/api/ocr")
async def api_ocr(
    file: UploadFile = File(...),
    languages: str | None = Form(None),
) -> dict:
    """Extract text from an uploaded image or PDF via native macOS Vision."""
    if sys.platform != "darwin":
        raise HTTPException(503, "Native Vision OCR is only available on macOS.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "upload").suffix
    tmp = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    try:
        tmp.write_bytes(await file.read())
        langs = (
            [s.strip() for s in languages.split(",") if s.strip()]
            if languages
            else settings.ocr_language_list
        )
        return ocr.extract_text(tmp, languages=langs)
    except Exception as exc:  # noqa: BLE001 - surface a clean 400
        raise HTTPException(400, f"OCR failed: {exc}") from exc
    finally:
        tmp.unlink(missing_ok=True)


@app.post("/api/youtube")
def api_youtube(req: YoutubeRequest) -> dict:
    """Fetch a YouTube video's captions as plain text (the only networked call)."""
    result = youtube.transcript(req.url, languages=req.languages)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


@app.post("/api/translate")
def api_translate(req: TextRequest) -> dict:
    client = _require_ollama()
    try:
        result = client.translate(req.text)
    except OllamaError as exc:
        raise HTTPException(502, str(exc)) from exc
    result["detected_language"] = result["detected_language"].value
    return result


@app.post("/api/analyze-vocab", response_model=Analysis)
def api_analyze(req: TextRequest) -> Analysis:
    client = _require_ollama()
    try:
        return client.analyze(req.text, max_vocab=req.max_vocab)
    except OllamaError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/quick-action", response_model=QuickActionResult)
def api_quick_action(req: TextRequest) -> QuickActionResult:
    """One-shot breakdown for the system-wide hotkey overlay."""
    client = _require_ollama()
    try:
        return client.quick_action(req.text)
    except OllamaError as exc:
        raise HTTPException(502, str(exc)) from exc


def _build_deck_file(
    vocabulary: list[VocabItem],
    deck_name: str,
    fmt: str,
    language: Language,
    with_audio: bool,
) -> FileResponse:
    """Shared deck/CSV builder used by ad-hoc export and collection export."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c for c in deck_name if c.isalnum() or c in " -_").strip()
    safe_name = safe_name.replace(" ", "_") or "deck"
    out_dir = Path(tempfile.mkdtemp(prefix="lw_anki_", dir=DATA_DIR))
    try:
        if fmt == "csv":
            out = anki.build_csv(vocabulary, out_dir / f"{safe_name}.csv")
            media_type = "text/csv"
        else:
            out = anki.build_apkg(
                vocabulary,
                deck_name,
                out_dir / f"{safe_name}.apkg",
                language=language,
                with_audio=with_audio,
            )
            media_type = "application/octet-stream"
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Deck build failed: {exc}") from exc
    return FileResponse(path=out, media_type=media_type, filename=out.name)


@app.post("/api/anki/export")
def api_anki_export(req: AnkiExportRequest) -> FileResponse:
    """Build a downloadable Anki deck (.apkg) or CSV from vocabulary items."""
    return _build_deck_file(
        req.vocabulary, req.deck_name, req.fmt, req.language, req.with_audio
    )


# --- Collections (folder-style vocabulary lists) ----------------------------
@app.get("/api/collections")
def api_collections_list() -> list[dict]:
    """List all saved collections (summaries), most recently updated first."""
    return collections.list_collections()


@app.post("/api/collections")
def api_collections_create(req: CreateCollectionRequest) -> dict:
    """Create a new, empty collection."""
    return collections.create(req.name)


def _validate_levels(levels: list[str]) -> list[str]:
    valid = [lv for lv in levels if lv in _JLPT_LEVELS]
    if not valid:
        raise HTTPException(422, "Select at least one JLPT level (N5–N1).")
    return valid


@app.post("/api/collections/smart")
def api_collections_create_smart(req: SmartCollectionRequest) -> dict:
    """Create a self-updating collection that pools words by JLPT level."""
    return collections.create_smart(req.name, _validate_levels(req.levels), req.exclude)


@app.post("/api/collections/smart/preview")
def api_collections_pool_preview(req: PoolPreviewRequest) -> dict:
    """Preview how many words a smart rule would pool, by source collection."""
    return collections.pool_preview(req.levels, req.exclude)


@app.put("/api/collections/{slug}/smart")
def api_collections_update_smart(slug: str, req: UpdateSmartRequest) -> dict:
    """Update a smart collection's level/source rule and re-pool its words."""
    result = collections.update_smart(slug, _validate_levels(req.levels), req.exclude)
    if result is None:
        raise HTTPException(404, f"Smart collection '{slug}' not found.")
    return result


@app.get("/api/collections/{slug}")
def api_collections_get(slug: str) -> dict:
    """Return a collection with all its pooled vocabulary items."""
    data = collections.get(slug)
    if data is None:
        raise HTTPException(404, f"Collection '{slug}' not found.")
    return data


@app.post("/api/collections/{slug}/items")
def api_collections_add(slug: str, req: AddItemsRequest) -> dict:
    """Add vocabulary to a collection, deduping on (term, reading)."""
    items = [v.model_dump() for v in req.vocabulary]
    result = collections.add_items(slug, items, language=req.language.value)
    if result is None:
        raise HTTPException(404, f"Collection '{slug}' not found.")
    return result


@app.post("/api/collections/{slug}/remove")
def api_collections_remove(slug: str, req: RemoveItemRequest) -> dict:
    """Remove a single item from a collection by (term, reading)."""
    result = collections.remove_item(slug, req.term, req.reading)
    if result is None:
        raise HTTPException(404, f"Collection '{slug}' not found.")
    return result


@app.delete("/api/collections/{slug}")
def api_collections_delete(slug: str) -> dict:
    """Delete an entire collection."""
    if not collections.delete(slug):
        raise HTTPException(404, f"Collection '{slug}' not found.")
    return {"deleted": slug}


@app.post("/api/collections/seed-jlpt")
def api_collections_seed_jlpt() -> dict:
    """Create the default JLPT N5–N1 decks from the bundled dictionary."""
    created = collections.seed_jlpt_defaults()
    return {"created": created, "count": len(created)}


# --- Study (Leitner spaced repetition) --------------------------------------
@app.get("/api/study/{slug}/queue")
def api_study_queue(slug: str, limit: int = 20, new_limit: int = 15) -> dict:
    """Return a shuffled study queue (due cards first, then new) for a collection."""
    result = study.queue(slug, limit=limit, new_limit=new_limit)
    if result is None:
        raise HTTPException(404, f"Collection '{slug}' not found.")
    return result


@app.post("/api/study/{slug}/review")
def api_study_review(slug: str, req: ReviewRequest) -> dict:
    """Record an FSRS review grade (again/hard/good/easy) for a card."""
    result = study.review(slug, req.term, req.reading, req.result)
    if result is None:
        raise HTTPException(404, f"Collection '{slug}' not found.")
    return result


@app.get("/api/study/{slug}/stats")
def api_study_stats(slug: str) -> dict:
    """Return study analytics (state breakdown, due count, 7-day activity)."""
    result = study.stats(slug)
    if result is None:
        raise HTTPException(404, f"Collection '{slug}' not found.")
    return result


@app.post("/api/study/{slug}/reset")
def api_study_reset(slug: str) -> dict:
    """Clear all study progress for a collection."""
    return {"reset": study.reset(slug)}


@app.get("/api/collections/{slug}/export")
def api_collections_export(
    slug: str, fmt: str = "apkg", with_audio: bool = False
) -> FileResponse:
    """Export a whole collection as a downloadable .apkg or CSV."""
    if fmt not in ("apkg", "csv"):
        raise HTTPException(400, "fmt must be 'apkg' or 'csv'.")
    data = collections.get(slug)
    if data is None:
        raise HTTPException(404, f"Collection '{slug}' not found.")
    items = [VocabItem(**it) for it in data.get("items", [])]
    if not items:
        raise HTTPException(400, "Collection is empty — nothing to export.")
    try:
        language = Language(data.get("language", "unknown"))
    except ValueError:
        language = Language.UNKNOWN
    return _build_deck_file(items, data["name"], fmt, language, with_audio)


# Convenience root.
@app.get("/")
def root() -> dict:
    return {"name": "Yomi API", "docs": "/docs", "health": "/api/health"}
