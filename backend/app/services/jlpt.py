"""Authoritative JLPT level lookup from a local word list (zero-cloud).

The LLM guesses JLPT levels unreliably (it tags basic words like 水 as N3).
This module replaces that guess with a real lookup against the vetted N5–N1
vocabulary list baked into `app/data/jlpt.json` (built by scripts/build_jlpt.py).

Lookup is by surface term first, then by kana reading. Returns a normalized
level string like "N5", or None when the word isn't in the list (rare, proper,
or jargon words) — in which case callers may keep the model's own guess.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "jlpt.json"


@lru_cache(maxsize=1)
def _tables() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """Load (by_term, by_reading, reading_by_term); empty dicts if file missing."""
    try:
        data = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
        return (
            data.get("by_term", {}),
            data.get("by_reading", {}),
            data.get("reading_by_term", {}),
        )
    except (OSError, json.JSONDecodeError):
        return {}, {}, {}


def available() -> bool:
    """True if the JLPT dataset loaded (so callers can skip lookups cheaply)."""
    by_term, by_reading, _ = _tables()
    return bool(by_term or by_reading)


def lookup_level(term: str | None, reading: str | None = None) -> str | None:
    """Return the JLPT level ("N5".."N1") for a Japanese word, or None.

    Matches the surface term first (e.g. 食べる), then falls back to the kana
    reading (e.g. たべる) for kana-written or inflected surfaces.
    """
    by_term, by_reading, _ = _tables()
    if term:
        hit = by_term.get(term.strip())
        if hit:
            return hit
    if reading:
        hit = by_reading.get(reading.strip())
        if hit:
            return hit
    return None


def lookup_reading(term: str | None) -> str | None:
    """Return the authoritative kana reading for a listed word, or None.

    Used to replace the LLM's unreliable readings (it garbles even katakana
    loanwords) with the dictionary's for the ~7,900 common words we ship.
    """
    if not term:
        return None
    _, _, reading_by_term = _tables()
    return reading_by_term.get(term.strip())
