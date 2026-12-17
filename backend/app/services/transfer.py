"""Yomi↔Yomi transfer — move collections (and optionally study progress) between
machines that both run Yomi.

A transfer is a single JSON **bundle** of the plain-JSON files Yomi already stores:

    {
      "yomi_export": 1,
      "exported_at": "2026-12-17T...",
      "collections": [ { full collection file }, ... ],
      "study": { "<slug>": { study-progress file }, ... }   # omitted if not included
    }

Export gathers those files; import is **non-destructive**: new collections are
created, existing ones gain any new words (deduped on term+reading), and nothing in
the target is ever deleted. Study progress is applied only when the importer asks
for it: cards missing locally are added, cards present in both keep the one reviewed
more recently, and daily activity is merged per-day by max so re-importing never
double-counts. A fresh machine therefore gets a clean restore.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.services import collections, study

BUNDLE_VERSION = 1


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def export_bundle(
    slugs: list[str] | None = None, include_study: bool = False
) -> dict:
    """Build a transfer bundle for all collections, or just `slugs`."""
    if slugs is None:
        cols = [collections.get(d["slug"]) for d in collections._all_data()]
    else:
        cols = [collections.get(s) for s in slugs]
    cols = [c for c in cols if c is not None]

    bundle: dict = {
        "yomi_export": BUNDLE_VERSION,
        "exported_at": _now(),
        "collections": cols,
    }
    if include_study:
        prog: dict[str, dict] = {}
        for c in cols:
            slug = c["slug"]
            if study._path(slug).exists():
                prog[slug] = study._read(slug)
        bundle["study"] = prog
    return bundle


def _later(a: dict, b: dict) -> dict:
    """Return whichever card entry has the later last_review (ties → a)."""
    da = study._parse_dt(a.get("card", {}).get("last_review"))
    db = study._parse_dt(b.get("card", {}).get("last_review"))
    if db is not None and (da is None or db > da):
        return b
    return a


def _merge_study(existing: dict, incoming: dict) -> dict:
    """Merge two study-progress files non-destructively."""
    cards = dict(existing.get("cards", {}))
    for key, entry in incoming.get("cards", {}).items():
        cards[key] = _later(cards[key], entry) if key in cards else entry
    daily = dict(existing.get("daily", {}))
    for day, counts in incoming.get("daily", {}).items():
        cur = daily.get(day, {})
        daily[day] = {
            k: max(int(cur.get(k, 0)), int(counts.get(k, 0)))
            for k in ("reviews", "known", "again")
        }
    return {"slug": existing.get("slug", incoming.get("slug")), "cards": cards, "daily": daily}


def import_bundle(bundle: dict, restore_study: bool = False) -> dict:
    """Merge a transfer bundle into this machine. Raises ValueError if malformed."""
    if not isinstance(bundle, dict) or bundle.get("yomi_export") != BUNDLE_VERSION:
        raise ValueError("Not a recognized Yomi backup file.")

    incoming_cols = bundle.get("collections") or []
    study_in = bundle.get("study") or {}

    # Validate every identifier before touching disk. A genuine Yomi export only
    # ever carries slugs produced by _slugify; a slug with path separators or ".."
    # could otherwise escape the data directory, so reject the whole bundle.
    for col in incoming_cols:
        if isinstance(col, dict) and col.get("slug") is not None:
            if not collections.is_safe_slug(col.get("slug")):
                raise ValueError(f"Backup contains an invalid collection id: {col.get('slug')!r}")
    for slug in study_in:
        if not collections.is_safe_slug(slug):
            raise ValueError(f"Backup contains an invalid study id: {slug!r}")

    added = merged = items_added = 0
    for col in incoming_cols:
        slug = col.get("slug")
        if not slug:
            continue
        existing = collections._read(slug)
        if existing is None:
            collections._write(col)  # brand-new collection, kept verbatim
            added += 1
            items_added += len(col.get("items", []))
            continue
        # Merge into an existing collection: add new items, keep target's own.
        if col.get("kind") == "smart":
            existing["kind"] = "smart"
            existing["rule"] = col.get("rule", existing.get("rule", {}))
        seen = {collections._dedup_key(it) for it in existing.get("items", [])}
        before = len(existing["items"])
        for raw in col.get("items", []):
            item = collections._clean_item(raw)
            if not item.get("term"):
                continue
            key = collections._dedup_key(item)
            if key in seen:
                continue
            seen.add(key)
            existing["items"].append(item)
        existing["updated_at"] = _now()
        collections._write(existing)
        merged += 1
        items_added += len(existing["items"]) - before

    study_restored = 0
    if restore_study and study_in:
        for slug, prog in study_in.items():
            prog = {**prog, "slug": slug}
            if study._path(slug).exists():
                prog = _merge_study(study._read(slug), prog)
            study._write(slug, prog)
            study_restored += 1

    return {
        "collections_added": added,
        "collections_merged": merged,
        "items_added": items_added,
        "study_restored": study_restored,
    }
