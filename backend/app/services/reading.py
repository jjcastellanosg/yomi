"""Authoritative kana readings via SudachiPy (local morphological analysis).

The LLM guesses readings unreliably. For any Japanese word — including kanji
words outside our JLPT list and inflected forms — SudachiPy returns the correct
reading from a real dictionary, fully offline. We expose it in hiragana (the
preferred display form).

SudachiPy is an optional dependency: if it (or its dictionary) isn't installed,
every call returns None and callers fall back to the LLM's reading, so the app
still runs. The tokenizer is built once and cached.
"""
from __future__ import annotations

from functools import lru_cache

# Katakana block U+30A1–U+30F6 maps to hiragana by subtracting this offset.
_KATA_TO_HIRA_OFFSET = 0x60


@lru_cache(maxsize=1)
def _tokenizer():
    """Build the SudachiPy tokenizer once; None if the package/dict is absent."""
    try:
        from sudachipy import Dictionary

        return Dictionary().tokenizer()
    except Exception:  # noqa: BLE001 — any failure means "no reading engine"
        return None


def available() -> bool:
    """True if SudachiPy loaded, so callers can decide whether to bother."""
    return _tokenizer() is not None


def _kata_to_hira(text: str) -> str:
    """Convert katakana to hiragana, leaving other characters untouched."""
    out = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - _KATA_TO_HIRA_OFFSET))
        else:
            out.append(ch)
    return "".join(out)


@lru_cache(maxsize=4096)
def reading_for(term: str) -> str | None:
    """Return the hiragana reading of a Japanese term, or None if unavailable.

    Tokenizes with the longest-unit split (mode C) and concatenates each
    morpheme's reading. Morphemes with no reading (punctuation, Latin) fall back
    to their surface so nothing is dropped silently.
    """
    tok = _tokenizer()
    if not tok or not term:
        return None
    try:
        from sudachipy import SplitMode

        morphemes = tok.tokenize(term, SplitMode.C)
    except Exception:  # noqa: BLE001 — tokenization failure → let caller fall back
        return None

    parts: list[str] = []
    for m in morphemes:
        r = m.reading_form()
        parts.append(r if r and r != "*" else m.surface())
    reading = _kata_to_hira("".join(parts)).strip()
    return reading or None
