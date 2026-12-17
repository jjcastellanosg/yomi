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
# The bundled JLPT decks created by seed_jlpt_defaults(). Smart collections skip
# these so pooling "all N2 words" draws from the user's own collections rather
# than re-importing a whole seed level.
_SEED_SLUGS = frozenset(f"jlpt-{level.lower()}" for level in _JLPT_LEVELS)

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


# A slug is safe only if it is a single path segment of word chars (incl.
# kana/kanji) and hyphens — no "/", no ".", no "..". This blocks path traversal
# from an imported backup that carries a hostile slug.
_SAFE_SLUG = re.compile(r"\A[\w-]+\Z", re.UNICODE)


def is_safe_slug(slug: object) -> bool:
    """True if `slug` is a safe single filename segment (no path traversal)."""
    return isinstance(slug, str) and bool(_SAFE_SLUG.match(slug))


def _slugify(name: str) -> str:
    """Filesystem-safe, readable slug. Keeps letters (incl. kana/kanji) + digits."""
    slug = re.sub(r"[^\w-]+", "-", name.strip().lower(), flags=re.UNICODE)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug or "collection"


def _path(slug: str) -> Path:
    if not is_safe_slug(slug):
        raise ValueError(f"Unsafe collection id: {slug!r}")
    return COLLECTIONS_DIR / f"{slug}.json"


def _dedup_key(item: dict) -> tuple[str, str]:
    return (str(item.get("term", "")).strip(), str(item.get("reading") or "").strip())


def _clean_item(item: dict) -> dict:
    return {k: item.get(k) for k in _ITEM_FIELDS}


def _read(slug: str) -> dict | None:
    try:
        return json.loads(_path(slug).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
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
    out = {
        "slug": data["slug"],
        "name": data["name"],
        "count": len(data.get("items", [])),
        "language": data.get("language", "unknown"),
        "created_at": data.get("created_at", ""),
        "updated_at": data.get("updated_at", ""),
        "kind": data.get("kind", "static"),
    }
    if data.get("kind") == "smart":
        out["levels"] = list(data.get("rule", {}).get("levels", []))
    return out


def _is_seed(data: dict) -> bool:
    """Is this one of the bundled JLPT N5–N1 decks?"""
    return data.get("source") == "jlpt" or data.get("slug") in _SEED_SLUGS


# --- Smart (level-pooled) collections ---------------------------------------
def _all_data() -> list[dict]:
    """Read every collection file on disk (raw, no materialization)."""
    if not COLLECTIONS_DIR.exists():
        return []
    out: list[dict] = []
    for path in COLLECTIONS_DIR.glob("*.json"):
        data = _read(path.stem)
        if data:
            out.append(data)
    return out


def _eligible_sources(exclude: set[str], self_slug: str | None) -> list[dict]:
    """Collections a smart pool may draw from: not smart, not seed, not excluded."""
    sources = []
    for data in _all_data():
        slug = data.get("slug")
        if data.get("kind") == "smart" or _is_seed(data):
            continue
        if slug == self_slug or slug in exclude:
            continue
        sources.append(data)
    return sources


def _materialize(data: dict) -> dict:
    """Recompute a smart collection's items from its rule. Mutates and returns data."""
    rule = data.get("rule", {})
    levels = {str(x) for x in rule.get("levels", [])}
    exclude = {str(x) for x in rule.get("exclude", [])}
    pooled: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for src in _eligible_sources(exclude, data.get("slug")):
        for raw in src.get("items", []):
            if raw.get("level") not in levels:
                continue
            item = _clean_item(raw)
            if not item.get("term"):
                continue
            key = _dedup_key(item)
            if key in seen:
                continue
            seen.add(key)
            pooled.append(item)
    data["items"] = pooled
    return data


def create_smart(name: str, levels: list[str], exclude: list[str] | None = None) -> dict:
    """Create a self-updating collection that pools words by JLPT level.

    Draws from all collections except the JLPT seed decks and other smart
    collections. Items are a cache recomputed on every read.
    """
    name = (name or "").strip() or "Smart collection"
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
        "kind": "smart",
        "rule": {
            "levels": [lv for lv in levels if lv in _JLPT_LEVELS],
            "exclude": list(exclude or []),
        },
        "created_at": now,
        "updated_at": now,
        "language": "ja",
        "items": [],
    }
    _materialize(data)
    _write(data)
    return _summary(data)


def update_smart(
    slug: str, levels: list[str], exclude: list[str] | None = None
) -> dict | None:
    """Update a smart collection's rule and re-materialize. None if missing/not smart."""
    data = _read(slug)
    if data is None or data.get("kind") != "smart":
        return None
    data["rule"] = {
        "levels": [lv for lv in levels if lv in _JLPT_LEVELS],
        "exclude": list(exclude or []),
    }
    _materialize(data)
    data["updated_at"] = _now()
    _write(data)
    return _summary(data)


def pool_preview(levels: list[str], exclude: list[str] | None = None) -> dict:
    """Preview how many words a smart rule would pool, broken down by source."""
    want = {str(x) for x in levels}
    ex = {str(x) for x in (exclude or [])}
    seen: set[tuple[str, str]] = set()
    by_source: list[dict] = []
    for src in _eligible_sources(ex, None):
        matched = 0
        for raw in src.get("items", []):
            if raw.get("level") not in want:
                continue
            item = _clean_item(raw)
            if not item.get("term"):
                continue
            key = _dedup_key(item)
            if key in seen:
                continue
            seen.add(key)
            matched += 1
        by_source.append(
            {"slug": src.get("slug"), "name": src.get("name"), "count": matched}
        )
    by_source.sort(key=lambda s: s["count"], reverse=True)
    return {"count": len(seen), "by_source": by_source}


# --- Public API -------------------------------------------------------------
def list_collections() -> list[dict]:
    """Return summaries of all collections, most recently updated first.

    Smart collections are materialized in memory (no write) so their counts are
    current without a full read of each.
    """
    out: list[dict] = []
    for data in _all_data():
        if data.get("kind") == "smart":
            _materialize(data)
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
    """Return the full collection (with items), or None if missing.

    A smart collection is re-materialized from its rule and persisted, so every
    consumer (detail view, study, export) sees current membership.
    """
    data = _read(slug)
    if data is None:
        return None
    if data.get("kind") == "smart":
        before = [_dedup_key(it) for it in data.get("items", [])]
        _materialize(data)
        if [_dedup_key(it) for it in data["items"]] != before:
            data["updated_at"] = _now()
            _write(data)
    return data


def add_items(slug: str, items: list[dict], language: str | None = None) -> dict | None:
    """Add items to a collection, deduping on (term, reading).

    Returns {"added", "skipped", "total"} or None if the collection is missing.
    """
    data = _read(slug)
    if data is None:
        return None
    if data.get("kind") == "smart":  # read-only pool; membership comes from the rule
        return {"added": 0, "skipped": len(items), "total": len(data["items"]), "smart": True}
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
    if data.get("kind") == "smart":  # read-only pool; nothing to remove by hand
        return _summary(data)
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
