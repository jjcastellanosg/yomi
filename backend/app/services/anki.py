"""Anki deck generation — compiles vocabulary into styled flashcards.

Primary output is a `.apkg` (via `genanki`), importable directly into Anki.
A CSV export is also provided for users who prefer Anki's text importer.

Card design:
  Front:  target term + example sentence (context)
  Back:   reading (furigana), EN + ES meanings, part of speech / level,
          grammar explanation, and an optional audio clip.

Audio is 100% local and optional: when enabled on macOS we synthesize clips with
the built-in `say` command (no cloud, no keys). Otherwise the Audio field stays a
`[sound:...]` placeholder you can fill later.

CLI:
    cd backend
    python -m app.services.anki vocab.json --name "JA Study" --out ../data/deck.apkg --audio
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import genanki

from app.models import Analysis, Language, VocabItem

# --- Stable IDs -------------------------------------------------------------
# genanki needs stable model/deck IDs so re-imports update rather than duplicate.
MODEL_ID = 1607392319  # fixed, chosen once for this note type
_DECK_ID_BASE = 2059400110


def _deck_id(name: str) -> int:
    """Derive a stable 31-bit deck id from the deck name."""
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
    return _DECK_ID_BASE ^ (int(digest[:8], 16) & 0x7FFFFFFF)


# --- Note type (fields + templates + styling) -------------------------------
_FIELDS = [
    {"name": "Term"},
    {"name": "Reading"},
    {"name": "Example"},
    {"name": "MeaningEN"},
    {"name": "MeaningES"},
    {"name": "PartOfSpeech"},
    {"name": "Level"},
    {"name": "Audio"},
]

_CSS = """
.card { font-family: -apple-system, "Hiragino Sans", "Helvetica Neue", sans-serif;
        font-size: 20px; text-align: center; color: #1a1a2e; background: #fafafe; }
.term { font-size: 40px; font-weight: 700; margin-bottom: 6px; }
.reading { font-size: 20px; color: #6c5ce7; margin-bottom: 14px; }
.example { font-size: 19px; color: #444; font-style: italic; margin: 10px 20px; }
.meaning { font-size: 21px; margin: 6px 0; }
.meaning .flag { color: #888; font-size: 14px; margin-right: 6px; }
.meta { font-size: 13px; color: #999; margin-top: 12px; }
.note { font-size: 15px; color: #2d3436; margin: 14px 20px 0;
        padding-top: 10px; border-top: 1px solid #e6e6f0; text-align: left; }
hr#answer { border: none; border-top: 1px solid #ddd; margin: 16px 0; }
"""

_FRONT = """
<div class="term">{{Term}}</div>
{{#Example}}<div class="example">{{Example}}</div>{{/Example}}
"""

_BACK = """
{{FrontSide}}
<hr id="answer">
{{#Reading}}<div class="reading">{{Reading}}</div>{{/Reading}}
<div class="meaning"><span class="flag">EN</span>{{MeaningEN}}</div>
<div class="meaning"><span class="flag">ES</span>{{MeaningES}}</div>
{{#PartOfSpeech}}<div class="meta">{{PartOfSpeech}}{{#Level}} · {{Level}}{{/Level}}</div>{{/PartOfSpeech}}
{{^PartOfSpeech}}{{#Level}}<div class="meta">{{Level}}</div>{{/Level}}{{/PartOfSpeech}}
{{Audio}}
"""

_MODEL = genanki.Model(
    MODEL_ID,
    "Yomi Vocab",
    fields=_FIELDS,
    templates=[{"name": "Recognition", "qfmt": _FRONT, "afmt": _BACK}],
    css=_CSS,
)

# BCP-47-ish language → macOS `say` voice (best-effort; `say` falls back if absent).
_SAY_VOICE = {
    Language.JA: "Kyoko",
    Language.ES: "Monica",
    Language.EN: "Samantha",
}


def _say_available() -> bool:
    return sys.platform == "darwin" and shutil.which("say") is not None


def _synthesize_audio(text: str, language: Language, media_dir: Path) -> str | None:
    """Generate a local AIFF clip with macOS `say`. Returns the media filename."""
    if not text or not _say_available():
        return None
    media_dir.mkdir(parents=True, exist_ok=True)
    stem = "lw_" + hashlib.sha1(f"{language.value}:{text}".encode("utf-8")).hexdigest()[:16]
    out = media_dir / f"{stem}.aiff"
    if not out.exists():
        cmd = ["say", "-o", str(out)]
        voice = _SAY_VOICE.get(language)
        if voice:
            cmd += ["-v", voice]
        cmd.append(text)
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=30)
        except (subprocess.SubprocessError, OSError):
            return None
    return out.name


def _note_for(item: VocabItem, deck_name: str, audio_field: str) -> genanki.Note:
    # Stable GUID keyed on the word's identity (term + reading) within a deck, so
    # re-exporting a growing collection updates existing cards instead of making
    # duplicates — even if the LLM later phrases the definition differently.
    guid = genanki.guid_for(item.term, item.reading or "", deck_name)
    return genanki.Note(
        model=_MODEL,
        guid=guid,
        fields=[
            item.term,
            item.reading or "",
            item.example or "",
            item.meaning_en,
            item.meaning_es,
            item.part_of_speech or "",
            item.level or "",
            audio_field,
        ],
    )


# --- Public API -------------------------------------------------------------
def build_apkg(
    items: list[VocabItem],
    deck_name: str,
    out_path: str | Path,
    *,
    language: Language = Language.UNKNOWN,
    with_audio: bool = False,
) -> Path:
    """Build a `.apkg` from vocabulary items. Returns the written path."""
    out_path = Path(out_path).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    media_dir = out_path.parent / "_media"

    deck = genanki.Deck(_deck_id(deck_name), deck_name)
    media_files: list[str] = []

    for item in items:
        audio_field = ""
        if with_audio:
            # Prefer the term's own language for Japanese; else the deck language.
            lang = Language.JA if item.reading else language
            fname = _synthesize_audio(item.term, lang, media_dir)
            if fname:
                audio_field = f"[sound:{fname}]"
                media_files.append(str(media_dir / fname))
        deck.add_note(_note_for(item, deck_name, audio_field))

    package = genanki.Package(deck)
    if media_files:
        package.media_files = media_files
    package.write_to_file(str(out_path))
    return out_path


def build_csv(items: list[VocabItem], out_path: str | Path) -> Path:
    """Export vocabulary as an Anki-importable CSV (UTF-8, header row)."""
    out_path = Path(out_path).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["Term", "Reading", "Example", "MeaningEN", "MeaningES", "PartOfSpeech", "Level"]
        )
        for item in items:
            writer.writerow(
                [
                    item.term,
                    item.reading or "",
                    item.example or "",
                    item.meaning_en,
                    item.meaning_es,
                    item.part_of_speech or "",
                    item.level or "",
                ]
            )
    return out_path


def from_analysis(
    analysis: Analysis, deck_name: str, out_path: str | Path, *, with_audio: bool = False
) -> Path:
    """Convenience: build a deck straight from an LLM Analysis result."""
    return build_apkg(
        analysis.vocabulary,
        deck_name,
        out_path,
        language=analysis.detected_language,
        with_audio=with_audio,
    )


# --- CLI --------------------------------------------------------------------
def _load_items(path: Path) -> tuple[list[VocabItem], Language]:
    """Load vocab from a JSON file: either an Analysis dict or a bare list."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "vocabulary" in data:
        analysis = Analysis(**data)
        return analysis.vocabulary, analysis.detected_language
    if isinstance(data, list):
        return [VocabItem(**v) for v in data], Language.UNKNOWN
    raise ValueError("JSON must be an Analysis object or a list of vocab items.")


def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build an Anki deck from vocabulary JSON.")
    parser.add_argument("json_file", help="Analysis JSON or a list of vocab items.")
    parser.add_argument("--name", default="Yomi", help="Deck name.")
    parser.add_argument("--out", default="../data/deck.apkg", help="Output .apkg path.")
    parser.add_argument("--csv", help="Also write a CSV to this path.")
    parser.add_argument(
        "--audio", action="store_true", help="Synthesize local audio with macOS `say`."
    )
    args = parser.parse_args(argv)

    items, language = _load_items(Path(args.json_file).expanduser())
    if not items:
        sys.stderr.write("No vocabulary items found in input.\n")
        return 1

    apkg = build_apkg(items, args.name, args.out, language=language, with_audio=args.audio)
    print(f"Wrote {len(items)} cards → {apkg}")
    if args.csv:
        csv_path = build_csv(items, args.csv)
        print(f"Wrote CSV → {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
