"""FSRS-6 spaced repetition over a collection, persisted as JSON.

Scheduling uses the Free Spaced Repetition Scheduler (FSRS-6) via the local,
MIT-licensed `fsrs` package — the same algorithm Anki recommends, running
entirely offline. Each collection gets a study-progress file at
`data/study/<slug>.json`:

    {
      "slug": "...",
      "cards": {
        "水␟みず": {
          "card": {"card_id": ..., "state": 2, "step": null,
                   "stability": 12.3, "difficulty": 5.1,
                   "due": "...", "last_review": "..."},
          "logs": [{"rating": 3, "review_datetime": "..."}],
          "reps": 3, "lapses": 1
        }
      },
      "daily": {"2026-12-02": {"reviews": 10, "known": 7, "again": 3}}
    }

A card not present in `cards` is "new" (never reviewed). A grade of
again/hard/good/easy feeds FSRS, which updates the card's memory state
(stability + difficulty) and schedules the next review to hit the target
retention. Per-card `logs` are kept so the FSRS optimizer can later tune
parameters from real history. Progress is keyed on (term, reading), so it
survives edits to the collection and never touches the vocabulary itself.

Legacy Leitner progress (box/interval files from the previous scheduler) is
migrated to FSRS state transparently on first read.
"""
from __future__ import annotations

import json
import os
import random
import tempfile
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from fsrs import Card, Rating, Scheduler, State

from app.config import PROJECT_ROOT
from app.services import collections

STUDY_DIR = PROJECT_ROOT / "data" / "study"

# FSRS target recall probability for scheduling (Anki's default). Higher means
# more frequent reviews and better retention.
DEFAULT_RETENTION = 0.9
# Stability (in days) at or above which a "review" card counts as mature — the
# same 21-day convention Anki uses for its mature/young split.
MATURE_STABILITY_DAYS = 21.0

# String grades accepted from the UI → FSRS ratings. "known"/"again" are legacy
# aliases from the old binary Leitner UI.
_RATINGS = {
    "again": Rating.Again,
    "hard": Rating.Hard,
    "good": Rating.Good,
    "easy": Rating.Easy,
    "known": Rating.Good,
}

# Legacy Leitner intervals (days) by box, used only to warm-start migration.
_BOX_INTERVALS = [0, 1, 3, 7, 14, 30]

_SEP = "␟"  # visible separator unlikely to appear in a term/reading


@lru_cache(maxsize=1)
def _scheduler() -> Scheduler:
    """Shared FSRS scheduler with default FSRS-6 parameters.

    Defaults already outperform SM-2 for ~99.6% of users; per-deck optimization
    from `logs` can be added later via fsrs[optimizer].
    """
    return Scheduler(desired_retention=DEFAULT_RETENTION)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _today() -> str:
    return _now().date().isoformat()


def _key(term: str | None, reading: str | None) -> str:
    return f"{(term or '').strip()}{_SEP}{(reading or '').strip()}"


def _path(slug: str) -> Path:
    if not collections.is_safe_slug(slug):
        raise ValueError(f"Unsafe study id: {slug!r}")
    return STUDY_DIR / f"{slug}.json"


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _migrate_entry(old: dict) -> dict | None:
    """Convert a legacy Leitner entry {box, due, ...} to an FSRS entry.

    Box 0 (new/unseen) returns None so the card stays "new". Boxes 1..5 become
    FSRS review cards warm-started with stability ≈ the box's old interval.
    """
    box = int(old.get("box", 0) or 0)
    if box <= 0:
        return None
    stability = float(_BOX_INTERVALS[min(box, len(_BOX_INTERVALS) - 1)]) or 1.0
    card = Card(
        state=State.Review,
        step=None,
        stability=stability,
        difficulty=5.0,  # neutral mid-point; FSRS will adapt from real grades
        due=_parse_dt(old.get("due")) or _now(),
        last_review=_parse_dt(old.get("last")),
    )
    return {
        "card": card.to_dict(),
        "logs": [],
        "reps": int(old.get("reps", 0) or 0),
        "lapses": int(old.get("lapses", 0) or 0),
    }


def _read(slug: str) -> dict:
    try:
        data = json.loads(_path(slug).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return {"slug": slug, "cards": {}, "daily": {}}
    data.setdefault("cards", {})
    data.setdefault("daily", {})
    # Transparently migrate any legacy Leitner entries (no "card" key).
    migrated: dict[str, dict] = {}
    for key, entry in data["cards"].items():
        if isinstance(entry, dict) and "card" in entry:
            migrated[key] = entry
        elif isinstance(entry, dict):  # legacy Leitner shape
            converted = _migrate_entry(entry)
            if converted is not None:
                migrated[key] = converted
    data["cards"] = migrated
    return data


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


def _load_card(entry: dict) -> Card:
    return Card.from_dict(entry["card"])


# --- Public API -------------------------------------------------------------
def queue(slug: str, limit: int = 20, new_limit: int = 15) -> dict | None:
    """Return a shuffled study queue: due cards first, then new cards.

    Each returned card merges the vocabulary fields with its FSRS `state`
    ("new" | "learning" | "review" | "relearning"). None if the collection
    doesn't exist.
    """
    coll = collections.get(slug)
    if coll is None:
        return None
    cards = _read(slug)["cards"]
    now = _now()
    due_cards: list[dict] = []
    new_cards: list[dict] = []
    for it in coll.get("items", []):
        entry = cards.get(_key(it.get("term"), it.get("reading")))
        if not entry:
            new_cards.append({**it, "state": "new"})
            continue
        card = _load_card(entry)
        if card.due <= now:
            due_cards.append({**it, "state": card.state.name.lower()})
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
    """Record an FSRS grade (again/hard/good/easy) and reschedule the card.

    Returns the updated card's state, next due time, and predicted
    retrievability, or None if the collection is missing.
    """
    if collections.get(slug) is None:
        return None
    rating = _RATINGS.get(result, Rating.Good)
    progress = _read(slug)
    cards = progress["cards"]
    key = _key(term, reading)
    entry = cards.get(key)
    card = _load_card(entry) if entry else Card()
    now = _now()

    card, _log = _scheduler().review_card(card, rating, review_datetime=now)

    logs = list(entry.get("logs", [])) if entry else []
    logs.append({"rating": int(rating), "review_datetime": _iso(now)})
    reps = (entry.get("reps", 0) if entry else 0) + 1
    lapses = (entry.get("lapses", 0) if entry else 0) + (rating == Rating.Again)
    cards[key] = {
        "card": card.to_dict(),
        "logs": logs,
        "reps": reps,
        "lapses": int(lapses),
    }

    day = progress["daily"].setdefault(
        _today(), {"reviews": 0, "known": 0, "again": 0}
    )
    day["reviews"] += 1
    day["again" if rating == Rating.Again else "known"] += 1

    _write(slug, progress)
    return {
        "state": card.state.name.lower(),
        "due": _iso(card.due),
        "retrievability": round(_scheduler().get_card_retrievability(card, now), 3),
    }


def stats(slug: str) -> dict | None:
    """Return study analytics for a collection, or None if it's missing."""
    coll = collections.get(slug)
    if coll is None:
        return None
    progress = _read(slug)
    cards = progress["cards"]
    now = _now()
    sched = _scheduler()

    total = 0
    new = learning = young = mature = due = 0
    retrievabilities: list[float] = []
    for it in coll.get("items", []):
        total += 1
        entry = cards.get(_key(it.get("term"), it.get("reading")))
        if not entry:
            new += 1
            continue
        card = _load_card(entry)
        if card.state in (State.Learning, State.Relearning):
            learning += 1
        elif (card.stability or 0) >= MATURE_STABILITY_DAYS:
            mature += 1
        else:
            young += 1
        if card.due <= now:
            due += 1
        retrievabilities.append(sched.get_card_retrievability(card, now))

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
    retention = (
        round(100 * sum(retrievabilities) / len(retrievabilities))
        if retrievabilities
        else None
    )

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
        "retention": retention,
        "daily": daily,
    }


def reset(slug: str) -> bool:
    """Clear all study progress for a collection. Returns True if it existed."""
    path = _path(slug)
    if path.exists():
        path.unlink()
        return True
    return False
