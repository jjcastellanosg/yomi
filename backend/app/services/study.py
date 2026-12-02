"""Leitner-box spaced repetition over a collection, persisted as JSON.

Each collection gets a study-progress file at `data/study/<slug>.json`:

    {
      "slug": "...",
      "cards": { "水␟みず": {"box": 2, "due": "...", "last": "...",
                            "reps": 3, "lapses": 1} },
      "daily": { "2026-12-02": {"reviews": 10, "known": 7, "again": 3} }
    }

A card lives in a Leitner box (0 = new/unseen, 1..5). "Remembered" promotes it
one box (longer interval); "re-study" drops it back to box 1. The next review is
due after the box's interval. A study queue serves cards that are due now, then
fills with new cards. Progress is keyed on (term, reading) so it survives edits
to the collection and never touches the vocabulary itself.
"""
from __future__ import annotations

import json
import os
import random
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import PROJECT_ROOT
from app.services import collections

STUDY_DIR = PROJECT_ROOT / "data" / "study"

# Leitner intervals in days, indexed by box. Box 0 = new (due immediately).
BOX_INTERVALS = [0, 1, 3, 7, 14, 30]
MAX_BOX = len(BOX_INTERVALS) - 1  # 5 = "mature"

_SEP = "␟"  # visible separator unlikely to appear in a term/reading


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _today() -> str:
    return _now().date().isoformat()


def _key(term: str | None, reading: str | None) -> str:
    return f"{(term or '').strip()}{_SEP}{(reading or '').strip()}"


def _path(slug: str) -> Path:
    return STUDY_DIR / f"{slug}.json"


def _read(slug: str) -> dict:
    try:
        data = json.loads(_path(slug).read_text(encoding="utf-8"))
        data.setdefault("cards", {})
        data.setdefault("daily", {})
        return data
    except (OSError, json.JSONDecodeError):
        return {"slug": slug, "cards": {}, "daily": {}}


def _write(slug: str, data: dict) -> None:
    STUDY_DIR.mkdir(parents=True, exist_ok=True)
    target = _path(slug)
    fd, tmp = tempfile.mkstemp(dir=STUDY_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _is_due(state: dict, now: datetime) -> bool:
    due = state.get("due")
    if not due:
        return True
    try:
        return datetime.fromisoformat(due) <= now
    except ValueError:
        return True


# --- Public API -------------------------------------------------------------
def queue(slug: str, limit: int = 20, new_limit: int = 15) -> dict | None:
    """Return a shuffled study queue: due cards first, then new cards.

    Each returned card merges the vocabulary fields with its current box.
    None if the collection doesn't exist.
    """
    coll = collections.get(slug)
    if coll is None:
        return None
    cards = _read(slug)["cards"]
    now = _now()
    due_cards: list[dict] = []
    new_cards: list[dict] = []
    for it in coll.get("items", []):
        state = cards.get(_key(it.get("term"), it.get("reading")))
        box = (state or {}).get("box", 0)
        merged = {**it, "box": box}
        if not state or box == 0:
            new_cards.append(merged)
        elif _is_due(state, now):
            due_cards.append(merged)
    random.shuffle(due_cards)
    random.shuffle(new_cards)
    out = due_cards[: max(0, limit)]
    if len(out) < limit:
        out += new_cards[: min(new_limit, limit - len(out))]
    random.shuffle(out)
    return {
        "slug": slug,
        "cards": out,
        "due_count": len(due_cards),
        "new_count": len(new_cards),
    }


def review(slug: str, term: str, reading: str | None, result: str) -> dict | None:
    """Record a review ('known' promotes, 'again' resets to box 1).

    Returns the updated card state, or None if the collection is missing.
    """
    if collections.get(slug) is None:
        return None
    progress = _read(slug)
    cards = progress["cards"]
    key = _key(term, reading)
    state = cards.get(key) or {"box": 0, "reps": 0, "lapses": 0}
    now = _now()
    if result == "known":
        state["box"] = min(state.get("box", 0) + 1, MAX_BOX)
        state["reps"] = state.get("reps", 0) + 1
    else:  # "again"
        state["box"] = 1
        state["lapses"] = state.get("lapses", 0) + 1
    interval = BOX_INTERVALS[state["box"]]
    state["due"] = _iso(now + timedelta(days=interval))
    state["last"] = _iso(now)
    cards[key] = state

    day = progress["daily"].setdefault(
        _today(), {"reviews": 0, "known": 0, "again": 0}
    )
    day["reviews"] += 1
    day["known" if result == "known" else "again"] += 1

    _write(slug, progress)
    return {"box": state["box"], "due": state["due"]}


def stats(slug: str) -> dict | None:
    """Return study analytics for a collection, or None if it's missing."""
    coll = collections.get(slug)
    if coll is None:
        return None
    progress = _read(slug)
    cards = progress["cards"]
    now = _now()

    total = 0
    new = learning = young = mature = due = 0
    for it in coll.get("items", []):
        total += 1
        state = cards.get(_key(it.get("term"), it.get("reading")))
        box = (state or {}).get("box", 0)
        if not state or box == 0:
            new += 1
            continue
        if box <= 2:
            learning += 1
        elif box <= 4:
            young += 1
        else:
            mature += 1
        if _is_due(state, now):
            due += 1

    daily = []
    for i in range(6, -1, -1):
        key = (now.date() - timedelta(days=i)).isoformat()
        d = progress["daily"].get(key, {})
        daily.append(
            {
                "day": key,
                "reviews": d.get("reviews", 0),
                "known": d.get("known", 0),
                "again": d.get("again", 0),
            }
        )

    total_known = sum(d.get("known", 0) for d in progress["daily"].values())
    total_reviews = sum(d.get("reviews", 0) for d in progress["daily"].values())
    accuracy = round(100 * total_known / total_reviews) if total_reviews else None

    return {
        "slug": slug,
        "total": total,
        "new": new,
        "learning": learning,
        "young": young,
        "mature": mature,
        "due": due,
        "reviewed_today": progress["daily"].get(_today(), {}).get("reviews", 0),
        "accuracy": accuracy,
        "daily": daily,
    }


def reset(slug: str) -> bool:
    """Clear all study progress for a collection. Returns True if it existed."""
    path = _path(slug)
    if path.exists():
        path.unlink()
        return True
    return False
