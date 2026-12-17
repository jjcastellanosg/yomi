"""Ollama client wrapper — structured JSON inference for the language workbench.

Talks to a local Ollama server over HTTP (no cloud, no API keys). Uses Ollama's
`format: json` mode plus strict prompts so responses map cleanly onto our Pydantic
models. Handles graceful fallback when the primary model isn't installed/running.

Run standalone to smoke-test:
    python -m backend.app.services.ollama_client "水を飲みます"
"""
from __future__ import annotations

import json
import re
import sys

import requests

from app.config import get_settings
from app.models import Analysis, Language, QuickActionResult, VocabItem
from app.services import jlpt
from app.services import reading as reading_svc


class OllamaError(RuntimeError):
    """Raised when Ollama is unreachable or returns an unusable response."""


class OllamaClient:
    """Thin wrapper around the local Ollama `/api/generate` endpoint."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        fallback_model: str | None = None,
        timeout: int | None = None,
        temperature: float | None = None,
    ) -> None:
        s = get_settings()
        self.base_url = (base_url or s.ollama_base_url).rstrip("/")
        self.model = model or s.ollama_model
        self.fallback_model = fallback_model or s.ollama_fallback_model
        self.timeout = timeout or s.ollama_timeout
        self.temperature = s.ollama_temperature if temperature is None else temperature

    # ----------------------------------------------------------------- health
    def is_running(self) -> bool:
        """Return True if the Ollama server answers at all."""
        try:
            requests.get(f"{self.base_url}/api/tags", timeout=3).raise_for_status()
            return True
        except requests.RequestException:
            return False

    def installed_models(self) -> list[str]:
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=5)
            resp.raise_for_status()
            return [m["name"] for m in resp.json().get("models", [])]
        except requests.RequestException:
            return []

    def _pick_model(self) -> str:
        """Choose primary if installed, else fallback, else primary (let it error)."""
        installed = self.installed_models()
        if not installed:
            return self.model
        # Match on the family prefix so qwen2.5:7b matches qwen2.5:7b-instruct-q4, etc.
        for candidate in (self.model, self.fallback_model):
            base = candidate.split(":")[0]
            if any(name == candidate or name.startswith(base) for name in installed):
                return candidate
        return self.model

    # -------------------------------------------------------------- core call
    def _generate_json(self, prompt: str, system: str) -> dict:
        """Call Ollama in JSON mode and parse the response into a dict."""
        if not self.is_running():
            raise OllamaError(
                f"Ollama is not reachable at {self.base_url}. "
                "Start it with `ollama serve` (or `brew services start ollama`)."
            )
        model = self._pick_model()
        payload = {
            "model": model,
            "prompt": prompt,
            "system": system,
            "format": "json",
            "stream": False,
            "keep_alive": "15m",  # keep the model resident between calls
            "options": {"temperature": self.temperature},
        }
        try:
            resp = requests.post(
                f"{self.base_url}/api/generate", json=payload, timeout=self.timeout
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise OllamaError(f"Ollama request failed ({model}): {exc}") from exc

        raw = resp.json().get("response", "").strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise OllamaError(
                f"Model {model} did not return valid JSON:\n{raw[:500]}"
            ) from exc

    # ------------------------------------------------------------- public API
    def detect_language(self, text: str) -> Language:
        """Return the detected language (en / ja / es / unknown)."""
        system = (
            "You are a precise language detector. Respond with JSON only: "
            '{"language": "en|ja|es|unknown"}. No prose.'
        )
        data = self._generate_json(f"Detect the language of this text:\n{text}", system)
        value = str(data.get("language", "unknown")).lower().strip()
        try:
            return Language(value)
        except ValueError:
            return Language.UNKNOWN

    def translate(self, text: str) -> dict:
        """Lightweight translation to EN + ES with language detection.

        Returns {"detected_language": Language, "translation_en": str,
        "translation_es": str}. Cheaper than a full analyze().
        """
        system = (
            "You are a professional translator for English, Japanese, and Spanish. "
            "Detect the source language and translate faithfully. "
            "Respond with JSON ONLY: "
            '{"detected_language": "en|ja|es", '
            '"translation_en": "string", "translation_es": "string"}. No prose.'
        )
        data = self._generate_json(f"Translate this text:\n{text}", system)
        return {
            "detected_language": _coerce_language(
                data.get("detected_language"), Language.UNKNOWN
            ),
            "translation_en": str(data.get("translation_en", "")).strip(),
            "translation_es": str(data.get("translation_es", "")).strip(),
        }

    def analyze(
        self,
        text: str,
        source_language: Language | None = None,
        max_vocab: int = 12,
        lyrics: bool = False,
    ) -> Analysis:
        """Full breakdown: translation (EN+ES), summary, grammar note, vocabulary.

        `max_vocab` caps how many vocabulary items the model returns. When `lyrics`
        is True, the text is treated as song lyrics: translations preserve the line
        structure and an `interpretation` (themes, imagery, tone) replaces the plain
        summary. Vocabulary extraction is unchanged.
        """
        max_vocab = max(1, min(int(max_vocab), 50))
        # The analysis prompt detects the language itself, so avoid a second,
        # separate detect_language() round trip (it roughly doubled latency).
        lang = source_language or Language.UNKNOWN

        # Shared vocabulary schema + rules, reused by both the prose and lyrics prompts.
        vocab_schema = (
            '  "vocabulary": [\n'
            "    {\n"
            '      "term": "string (in the source language)",\n'
            '      "reading": "hiragana reading only (katakana for loanwords), '
            'no romaji and no parentheses; null if not Japanese",\n'
            '      "part_of_speech": "noun|verb|adjective|... or null",\n'
            '      "meaning_en": "definition in English",\n'
            '      "meaning_es": "definition in Spanish (español), never English",\n'
            '      "example": "a short example sentence in the source language only, '
            'with no translation or parenthetical gloss",\n'
            '      "level": "JLPT N5.. or CEFR A1.. if known, else null"\n'
            "    }\n"
            "  ]\n"
        )
        vocab_rules = (
            f"Aim to return {max_vocab} vocabulary items. Cover useful nouns, verbs, "
            "adjectives, and set expressions — not only nouns — and prefer the less "
            "common or harder words a learner would actually study. Return fewer than "
            f"{max_vocab} only when the text genuinely has fewer distinct content words. "
            "Do not repeat the same dictionary form twice. "
            "Skip bare grammatical particles (は, を, に, で, へ, から, まで, と, も, "
            "etc.), standalone pronouns, and punctuation — they do not make useful "
            "flashcards. "
            "Use the dictionary (lemma) form for 'term' and 'reading', never an "
            "inflected surface form — e.g. 食べる not 食べます, 飲む not 飲んで, "
            "行く not 行きます, 大きい not 大きな. "
            "For Japanese, 'reading' must be the kana reading only (hiragana, or "
            "katakana for loanwords) — never romaji or Latin letters. "
            "Write 'meaning_es' in natural Spanish, never English and never a copy "
            "of 'meaning_en' — e.g. ticket → EN 'ticket', ES 'boleto'; venue → "
            "EN 'venue', ES 'lugar'; crowd → EN 'crowd', ES 'multitud'. "
            "The 'example' must be written only in the source language, with no "
            "translation, reading, or parenthetical gloss like '(merchandise sales)'. "
            "Do not add extra keys."
        )

        if lyrics:
            system = (
                "You are an expert trilingual (English, Japanese, Spanish) language "
                "tutor and a thoughtful music critic. The source text is SONG LYRICS. "
                "Produce a study-ready breakdown. Respond with JSON ONLY, matching "
                "exactly this schema:\n"
                "{\n"
                '  "detected_language": "en|ja|es",\n'
                '  "translation_en": "the lyrics translated to English, line by line",\n'
                '  "translation_es": "the lyrics translated to Spanish, line by line",\n'
                '  "summary": "",\n'
                '  "interpretation": "a few sentences on the song\'s meaning, themes, '
                'imagery, and emotional tone",\n'
                '  "grammar_note": "one notable grammar point or idiom in the lyrics, '
                'explained simply",\n'
                + vocab_schema
                + "}\n"
                "Translate the lyrics faithfully while keeping their poetic line "
                "structure: output one translated line per source line, separate lines "
                "with \\n, and put a blank line between stanzas. Keep translation_en "
                "and translation_es aligned to that same line structure. Write "
                "'interpretation' in English and leave 'summary' empty. "
                + vocab_rules
            )
        else:
            system = (
                "You are an expert trilingual (English, Japanese, Spanish) language "
                "tutor. Given a source text, produce a study-ready breakdown. "
                "Respond with JSON ONLY, matching exactly this schema:\n"
                "{\n"
                '  "detected_language": "en|ja|es",\n'
                '  "translation_en": "string",\n'
                '  "translation_es": "string",\n'
                '  "summary": "two short lines summarizing the text",\n'
                '  "grammar_note": "one key grammatical point, explained simply",\n'
                + vocab_schema
                + "}\n"
                + vocab_rules
            )
        hint = "Song lyrics" if lyrics else "Text"
        prompt = f"Source language hint: {lang.value}\n{hint}:\n{text}"
        data = self._generate_json(prompt, system)

        # Deterministically drop noise the model leaks despite the prompt:
        # bare particles, punctuation, and empty terms don't make flashcards.
        raw_items: list[dict] = []
        seen: set[str] = set()
        for raw in data.get("vocabulary", []) or []:
            item = _coerce_vocab(raw)
            pos = (item.get("part_of_speech") or "").lower()
            term = item["term"]
            if not term or term in seen:
                continue
            if "particle" in pos or "punctuation" in pos:
                continue
            # The model guesses JLPT levels unreliably (basic words land at N3).
            # Override with an authoritative local lookup when the word is listed;
            # otherwise keep the model's guess for rare/jargon words.
            level = jlpt.lookup_level(term, item.get("reading"))
            if level:
                item["level"] = level
            # The model garbles readings (even kana loanwords); prefer the kana
            # term itself or the dictionary reading over its guess.
            item["reading"] = _resolve_reading(term, item.get("reading"))
            seen.add(term)
            raw_items.append(item)
        raw_items = raw_items[:max_vocab]  # hard upper bound, independent of the model

        # The model often fills meaning_es with English (or copies meaning_en),
        # especially for loanword/jargon vocab. Repair those with a focused
        # EN→ES pass that reuses the model's strong sentence-translation ability.
        self._repair_spanish(raw_items)

        vocab = [VocabItem(**it) for it in raw_items]
        return Analysis(
            detected_language=_coerce_language(data.get("detected_language"), lang),
            translation_en=str(data.get("translation_en", "")).strip(),
            translation_es=str(data.get("translation_es", "")).strip(),
            summary=str(data.get("summary", "")).strip(),
            interpretation=str(data.get("interpretation", "")).strip(),
            grammar_note=str(data.get("grammar_note", "")).strip(),
            vocabulary=vocab,
        )

    def _translate_en_to_es(self, phrases: list[str]) -> list[str]:
        """Translate English words/definitions to Spanish. Returns a same-length list."""
        if not phrases:
            return []
        system = (
            "You are a professional English→Spanish translator. Translate each "
            "English term or short definition into natural Spanish. Respond with "
            'JSON ONLY: {"translations": ["...", ...]} — exactly one Spanish string '
            "per input, in the same order. Spanish only; never return English."
        )
        numbered = "\n".join(f"{i + 1}. {p}" for i, p in enumerate(phrases))
        data = self._generate_json(f"Translate to Spanish:\n{numbered}", system)
        out = data.get("translations") or []
        result = [str(x).strip() for x in out][: len(phrases)]
        result += [""] * (len(phrases) - len(result))  # pad if the model returned fewer
        return result

    def _repair_spanish(self, items: list[dict]) -> None:
        """Re-translate meaning_es in place for items the model left in English."""
        targets = [it for it in items if _needs_es_repair(it)]
        if not targets:
            return
        try:
            translations = self._translate_en_to_es(
                [it["meaning_en"] for it in targets]
            )
        except OllamaError:
            return  # keep the imperfect originals rather than failing the analysis
        for it, es in zip(targets, translations):
            if es and es.strip().lower() != (it.get("meaning_en") or "").strip().lower():
                it["meaning_es"] = es

    def quick_action(self, text: str) -> QuickActionResult:
        """One-shot breakdown shaped for the hotkey overlay + clipboard."""
        a = self.analyze(text)
        return QuickActionResult(
            source_text=text,
            detected_language=a.detected_language,
            translation_en=a.translation_en,
            translation_es=a.translation_es,
            summary=a.summary,
            grammar_note=a.grammar_note,
            vocabulary=a.vocabulary,
        )


# --------------------------------------------------------------------- helpers
def _coerce_language(value: object, default: Language) -> Language:
    try:
        return Language(str(value).lower().strip())
    except (ValueError, AttributeError):
        return default


def _clean_reading(reading: object) -> str | None:
    """Keep Japanese readings kana-only: strip romaji, Latin letters, and parens.

    The model sometimes answers "ねこ (neko)" or even "neko" despite the prompt.
    We drop any parenthetical, any Latin letters, and surrounding punctuation so
    the Reading field is pure kana (hiragana/katakana) or None.
    """
    if not reading:
        return None
    text = str(reading)
    text = re.sub(r"[（(].*?[)）]", "", text)  # drop "(neko)" style parentheticals
    text = re.sub(r"[A-Za-z]+", "", text)  # drop stray romaji / Latin letters
    text = text.strip(" 　·・/|,，、()（）[]【】\t")
    return text or None


# Hiragana, katakana, the prolonged sound mark ー, and the middle dot ・.
_KANA_RE = re.compile(r"^[぀-ゟ゠-ヿ・]+$")


def _is_kana(text: str) -> bool:
    """True if the term is written entirely in kana (so it is its own reading)."""
    return bool(_KANA_RE.match(text))


def _resolve_reading(term: str, llm_reading: str | None) -> str | None:
    """Pick the most reliable kana reading for a term.

    Order of trust: a kana-only term reads as itself (fixes katakana loanwords
    like スタッフ/グッズ the model garbles) → the dictionary's reading for a
    listed word → SudachiPy's morphological reading for any other word →
    the cleaned LLM reading as a last resort (only if SudachiPy is unavailable).
    """
    if not term:
        return None
    if _is_kana(term):
        return term
    dict_reading = jlpt.lookup_reading(term)
    if dict_reading:
        return dict_reading
    sudachi_reading = reading_svc.reading_for(term)
    if sudachi_reading:
        return sudachi_reading
    return llm_reading


def _normalize_level(level: object) -> str | None:
    """Normalize level labels to a consistent form: "JLPT N4" -> "N4", CEFR -> "A1".

    The model writes levels inconsistently ("JLPT N4", "jlpt n4", "N4", "CEFR A1").
    We unify them so the UI never shows mixed styles alongside dictionary lookups.
    """
    if not level:
        return None
    text = str(level)
    jlpt_match = re.search(r"[Nn]\s*([1-5])", text)
    if jlpt_match:
        return f"N{jlpt_match.group(1)}"
    cefr_match = re.search(r"([ABCabc])\s*([12])", text)
    if cefr_match:
        return f"{cefr_match.group(1).upper()}{cefr_match.group(2)}"
    return text.strip() or None


def _clean_example(example: object) -> str | None:
    """Strip English/romaji parenthetical glosses from a Japanese example sentence.

    The model sometimes appends a translation inside the example, e.g.
    'グッズ販売 (merchandise sales)' — which then shows on the FRONT of a card.
    For examples containing Japanese we drop any parenthetical that has Latin
    letters. Latin-script examples (English/Spanish) are left untouched.
    """
    if not example:
        return None
    text = str(example)
    if re.search(r"[぀-ヿ一-鿿]", text):
        text = re.sub(r"\s*[（(][^（()）]*[A-Za-z][^（()）]*[)）]", "", text)
    return text.strip() or None


def _needs_es_repair(item: dict) -> bool:
    """True when meaning_es is missing or just a copy of the English meaning."""
    en = (item.get("meaning_en") or "").strip().lower()
    es = (item.get("meaning_es") or "").strip().lower()
    return bool(en) and (not es or es == en)


def _coerce_vocab(v: dict) -> dict:
    """Normalize a raw vocab dict so VocabItem validation won't choke on nulls."""
    return {
        "term": str(v.get("term", "")).strip(),
        "reading": _clean_reading(v.get("reading")),
        "part_of_speech": (v.get("part_of_speech") or None),
        "meaning_en": str(v.get("meaning_en", "")).strip(),
        "meaning_es": str(v.get("meaning_es", "")).strip(),
        "example": _clean_example(v.get("example")),
        "level": _normalize_level(v.get("level")),
    }


def _main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write('Usage: python -m backend.app.services.ollama_client "text"\n')
        return 2
    text = " ".join(argv)
    client = OllamaClient()
    if not client.is_running():
        sys.stderr.write(
            f"Ollama not running at {client.base_url}. Start it with `ollama serve`.\n"
        )
        return 1
    try:
        result = client.quick_action(text)
    except OllamaError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    # Allow `python -m backend.app.services.ollama_client` from repo root.
    raise SystemExit(_main(sys.argv[1:]))
