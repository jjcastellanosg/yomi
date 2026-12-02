"""Vocabulary collections — folder-style persistence as plain JSON files.

Each collection is one human-readable JSON file under `data/collections/`:

    data/collections/jlpt-n3-news.json
    {
      "name": "JLPT N3 News",
      "slug": "jlpt-n3-news",
      "created_at": "...", "updated_at": "...",
      "language": "ja",
      "items": [ {term, reading, meaning_en, ...}, ... ]
    }

Design goals: transparent (open the file), portable (copy/back up/share it),
zero dependencies. Items are pooled across many analyzed documents and
deduplicated on (term, reading) so the same word added from several sources
appears once. Writes are atomic (temp file + replace).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from app.config import PROJECT_ROOT

COLLECTIONS_DIR = PROJECT_ROOT / "data" / "collections"
_JLPT_VOCAB_PATH = Path(__file__).resolve().parent.parent / "data" / "jlpt_vocab.json"
_JLPT_LEVELS = ("N5", "N4", "N3", "N2", "N1")

# Fields we persist per item (mirrors VocabItem).
_ITEM_FIELDS = (
    "term",
    "reading",
    "part_of_speech",
    "meaning_en",
    "meaning_es",
    "example",
    "level",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slugify(name: str) -> str:
    """Filesystem-safe, readable slug. Keeps letters (incl. kana/kanji) + digits."""
    slug = re.sub(r"[^\w-]+", "-", name.strip().lower(), flags=re.UNICODE)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug or "collection"


def _path(slug: str) -> Path:
    return COLLECTIONS_DIR / f"{slug}.json"


def _dedup_key(item: dict) -> tuple[str, str]:
    return (str(item.get("term", "")).strip(), str(item.get("reading") or "").strip())


def _clean_item(item: dict) -> dict:
    return {k: item.get(k) for k in _ITEM_FIELDS}


def _read(slug: str) -> dict | None:
    try:
        return json.loads(_path(slug).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _write(data: dict) -> None:
    COLLECTIONS_DIR.mkdir(parents=True, exist_ok=True)
    target = _path(data["slug"])
    fd, tmp = tempfile.mkstemp(dir=COLLECTIONS_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, target)  # atomic
    finally:
        Path(tmp).unlink(missing_ok=True)


def _summary(data: dict) -> dict:
    return {
        "slug": data["slug"],
        "name": data["name"],
        "count": len(data.get("items", [])),
        "language": data.get("language", "unknown"),
        "created_at": data.get("created_at", ""),
        "updated_at": data.get("updated_at", ""),
    }


# --- Public API -------------------------------------------------------------
def list_collections() -> list[dict]:
    """Return summaries of all collections, most recently updated first."""
    if not COLLECTIONS_DIR.exists():
        return []
    out: list[dict] = []
    for path in COLLECTIONS_DIR.glob("*.json"):
        data = _read(path.stem)
        if data:
            out.append(_summary(data))
    out.sort(key=lambda s: s["updated_at"], reverse=True)
    return out


def create(name: str) -> dict:
    """Create a new, empty collection. Slug is made unique on collision."""
    name = name.strip() or "Untitled"
    base = _slugify(name)
    slug = base
    n = 2
    while _path(slug).exists():
        slug = f"{base}-{n}"
        n += 1
    now = _now()
    data = {
        "name": name,
        "slug": slug,
        "created_at": now,
        "updated_at": now,
        "language": "unknown",
        "items": [],
    }
    _write(data)
    return _summary(data)


def get(slug: str) -> dict | None:
    """Return the full collection (with items), or None if missing."""
    return _read(slug)


def add_items(slug: str, items: list[dict], language: str | None = None) -> dict | None:
    """Add items to a collection, deduping on (term, reading).

    Returns {"added", "skipped", "total"} or None if the collection is missing.
    """
    data = _read(slug)
    if data is None:
        return None
    existing = {_dedup_key(it) for it in data["items"]}
    added = 0
    skipped = 0
    for raw in items:
        item = _clean_item(raw)
        if not item.get("term"):
            continue
        key = _dedup_key(item)
        if key in existing:
            skipped += 1
            continue
        existing.add(key)
        data["items"].append(item)
        added += 1
    if added:
        if language and data.get("language", "unknown") == "unknown":
            data["language"] = language
        data["updated_at"] = _now()
        _write(data)
    return {"added": added, "skipped": skipped, "total": len(data["items"])}


def remove_item(slug: str, term: str, reading: str | None = None) -> dict | None:
    """Remove one item by (term, reading). Returns the updated summary or None."""
    data = _read(slug)
    if data is None:
        return None
    target = (str(term).strip(), str(reading or "").strip())
    before = len(data["items"])
    data["items"] = [it for it in data["items"] if _dedup_key(it) != target]
    if len(data["items"]) != before:
        data["updated_at"] = _now()
        _write(data)
    return _summary(data)


def delete(slug: str) -> bool:
    """Delete a collection file. Returns True if it existed."""
    path = _path(slug)
    if path.exists():
        path.unlink()
        return True
    return False


def seed_jlpt_defaults() -> list[dict]:
    """Create the default JLPT N5–N1 collections from the bundled word list.

    Each level becomes a collection (slug `jlpt-n5` … `jlpt-n1`) holding every
    word at that level with its kana reading, English meaning, and level. Spanish
    is left blank (not in the source data). Existing JLPT collections are left
    untouched so a user's study progress and edits are never clobbered. Returns
    summaries of the collections that were created.
    """
    try:
        vocab = json.loads(_JLPT_VOCAB_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    created: list[dict] = []
    for level in _JLPT_LEVELS:
        slug = f"jlpt-{level.lower()}"
        if _path(slug).exists():
            continue
        items = [
            {
                "term": e.get("term", ""),
                "reading": e.get("reading") or None,
                "part_of_speech": None,
                "meaning_en": e.get("meaning_en", ""),
                "meaning_es": "",
                "example": None,
                "level": level,
            }
            for e in vocab.get(level, [])
            if e.get("term")
        ]
        if not items:
            continue
        now = _now()
        data = {
            "name": f"JLPT {level}",
            "slug": slug,
            "created_at": now,
            "updated_at": now,
            "language": "ja",
            "source": "jlpt",
            "items": items,
        }
        _write(data)
        created.append(_summary(data))
    return created
