#!/usr/bin/env python3
"""Build the local JLPT level lookup table that ships with Yomi.

Downloads the vetted N5–N1 vocabulary lists from the open-anki-jlpt-decks
project (CC-licensed, derived from the classic Tanos/JLPT lists) and bakes
them into one compact JSON file: `backend/app/data/jlpt.json`.

The resulting file is committed to the repo so new users get accurate JLPT
levels offline, with no network call at runtime. Re-run this only to refresh
the data:

    python scripts/build_jlpt.py

Output shape:
    {
      "source": "...",
      "by_term":    {"水": "N5", "食べる": "N5", ...},
      "by_reading": {"みず": "N5", "たべる": "N5", ...}
    }

When a word appears in several levels we keep the EASIEST one (N5 is easiest,
N1 hardest) — that's the level a learner first meets the word at.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import urllib.request
from pathlib import Path

RAW_BASE = "https://raw.githubusercontent.com/jamsinclair/open-anki-jlpt-decks/master/src"
# Process hardest → easiest so the easiest level wins on overwrite.
LEVELS = ["n1", "n2", "n3", "n4", "n5"]
_DATA_DIR = Path(__file__).resolve().parents[1] / "backend" / "app" / "data"
OUT_PATH = _DATA_DIR / "jlpt.json"
VOCAB_PATH = _DATA_DIR / "jlpt_vocab.json"


def _fetch(level: str) -> str:
    url = f"{RAW_BASE}/{level}.csv"
    req = urllib.request.Request(url, headers={"User-Agent": "yomi-build/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (trusted host)
        return resp.read().decode("utf-8")


def build() -> tuple[dict, dict]:
    """Return (lookup_tables, vocab_by_level).

    Lookup tables power runtime level/reading lookups; vocab_by_level is the full
    per-level word list (term, reading, English meaning) used to seed study decks.
    Each word is kept at its EASIEST level only (N5 easiest) — we process hardest
    first so the easiest level wins on overwrite.
    """
    by_term: dict[str, str] = {}
    by_reading: dict[str, str] = {}
    reading_by_term: dict[str, str] = {}
    # term -> {reading, meaning_en, level}; later (easier) levels overwrite.
    entries: dict[str, dict] = {}
    for level in LEVELS:
        tag = level.upper()  # n5 -> N5
        text = _fetch(level)
        count = 0
        for row in csv.DictReader(io.StringIO(text)):
            count += 1
            term = (row.get("expression") or "").strip()
            reading = (row.get("reading") or "").strip()
            meaning = (row.get("meaning") or "").strip()
            if term:
                by_term[term] = tag
                if reading:
                    reading_by_term[term] = reading
                entries[term] = {
                    "term": term,
                    "reading": reading,
                    "meaning_en": meaning,
                    "level": tag,
                }
            if reading:
                by_reading[reading] = tag
        print(f"  {tag}: {count} words")

    vocab_by_level: dict[str, list[dict]] = {}
    for entry in entries.values():
        vocab_by_level.setdefault(entry["level"], []).append(entry)
    for level in vocab_by_level:
        vocab_by_level[level].sort(key=lambda e: e["term"])

    lookup = {
        "source": "jamsinclair/open-anki-jlpt-decks (Tanos JLPT lists)",
        "by_term": by_term,
        "by_reading": by_reading,
        "reading_by_term": reading_by_term,
    }
    return lookup, vocab_by_level


def main() -> int:
    print("Fetching JLPT word lists…")
    lookup, vocab_by_level = build()
    _DATA_DIR.mkdir(parents=True, exist_ok=True)

    OUT_PATH.write_text(
        json.dumps(lookup, ensure_ascii=False, separators=(",", ":"), sort_keys=True),
        encoding="utf-8",
    )
    kb = OUT_PATH.stat().st_size / 1024
    print(
        f"Wrote {OUT_PATH.name} "
        f"({len(lookup['by_term'])} terms, {len(lookup['by_reading'])} readings, {kb:.0f} KB)"
    )

    VOCAB_PATH.write_text(
        json.dumps(vocab_by_level, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    vkb = VOCAB_PATH.stat().st_size / 1024
    counts = ", ".join(f"{lvl}:{len(vocab_by_level.get(lvl, []))}" for lvl in ("N5", "N4", "N3", "N2", "N1"))
    print(f"Wrote {VOCAB_PATH.name} ({counts}; {vkb:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
