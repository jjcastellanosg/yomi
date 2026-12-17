"""Pydantic schemas shared across services and (Step 4) API endpoints."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Language(str, Enum):
    """Supported languages for detection and analysis."""

    EN = "en"
    JA = "ja"
    ES = "es"
    UNKNOWN = "unknown"


class VocabItem(BaseModel):
    """A single vocabulary / expression highlight for study and Anki export."""

    term: str = Field(..., description="Word or expression in the source language.")
    reading: str | None = Field(
        None, description="Reading/furigana (kana) for Japanese, else None."
    )
    part_of_speech: str | None = Field(None, description="noun, verb, adjective, …")
    meaning_en: str = Field(..., description="English definition.")
    meaning_es: str = Field(..., description="Spanish definition.")
    example: str | None = Field(None, description="Example sentence in the source language.")
    level: str | None = Field(
        None, description="Approximate difficulty, e.g. JLPT N3, CEFR B1."
    )


class Analysis(BaseModel):
    """Full structured breakdown returned by the LLM for a chunk of text."""

    detected_language: Language = Language.UNKNOWN
    translation_en: str = ""
    translation_es: str = ""
    summary: str = Field("", description="Two-line summary.")
    interpretation: str = Field(
        "", description="Song interpretation — themes, imagery, tone (lyrics mode only)."
    )
    grammar_note: str = Field("", description="One key grammatical explanation.")
    vocabulary: list[VocabItem] = Field(default_factory=list)


class QuickActionResult(BaseModel):
    """Compact payload for the system-wide hotkey overlay."""

    source_text: str
    detected_language: Language
    translation_en: str
    translation_es: str
    summary: str
    grammar_note: str
    vocabulary: list[VocabItem] = Field(default_factory=list)

    def to_clipboard(self) -> str:
        """Render a clean, human-readable block for the clipboard."""
        lines = [
            f"[{self.detected_language.value.upper()}] {self.source_text}",
            "",
            f"EN: {self.translation_en}",
            f"ES: {self.translation_es}",
            "",
            f"Summary: {self.summary}",
            f"Grammar: {self.grammar_note}",
        ]
        if self.vocabulary:
            lines.append("")
            lines.append("Vocabulary:")
            for v in self.vocabulary:
                reading = f" ({v.reading})" if v.reading else ""
                lines.append(f"  • {v.term}{reading} — {v.meaning_en} / {v.meaning_es}")
        return "\n".join(lines)
