# Yomi

A **100% local, zero-subscription** macOS productivity + language-learning workbench
for **English, Japanese, and Spanish**. Read anything, break it down, build a
vocabulary deck, and study it with spaced repetition — all processed on your Mac.
(The only feature that touches the network is optional YouTube caption import.)

- **Inference** → local [Ollama](https://ollama.com) (`qwen2.5:7b` / `gemma2:9b`)
- **OCR** → native macOS **Vision framework** (`VNRecognizeTextRequest`) — no cloud, no keys
- **Japanese readings** → [SudachiPy](https://github.com/WorksApplications/SudachiPy) morphological analysis (accurate kana for any word)
- **JLPT levels** → bundled N5–N1 dictionary lookup (not an LLM guess)
- **Backend** → FastAPI (OCR, translate, analyze, collections, study, transfer)
- **Frontend** → Vite + React + Tailwind dashboard
- **System-wide trigger** → macOS Quick Action / Shortcut / Raycast → local endpoint

Clone it on any Mac, run two commands, done. No API keys exist in this repo.

---

## What it does

**Read → Analyze → Collect → Study → Export**, processed on your Mac:

- **Import** — drag a screenshot, photo, or PDF (native Vision extracts the text —
  Japanese, English, Spanish), or paste a **YouTube URL** to pull the video's
  captions as text. Captions are the one feature that reaches the network; the
  transcript is then analyzed locally like anything else.
- **Analyze** — the local model returns EN + ES translations, a summary, a grammar
  note, and a curated vocabulary list. Each item is cleaned up deterministically:
  - **Readings** are kana-only (hiragana, or katakana for loanwords). A kana word
    reads as itself, listed words use the bundled dictionary, and everything else
    gets an accurate reading from **SudachiPy** — the LLM is only a last resort.
  - **JLPT levels** come from a vetted N5–N1 word list, so basic words aren't
    mislabeled (no more 水 tagged N3).
  - **Spanish** is enforced: if the model lazily copies the English, a repair pass
    re-translates it (e.g. `ticket → boleto`).
  - **Song lyrics** — tick the toggle (Text Analyzer or Import) and a dedicated
    prompt interprets the song (themes, imagery, tone) and translates it line by
    line, so the EN/ES translations render as lyric blocks. Vocabulary is still
    extracted.
- **Curate** — tick/untick items to drop words you already know, OCR errors, or
  jargon before saving.
- **Collections** — pool vocabulary from many documents into named "folders"
  (plain JSON files), deduplicated on (term, reading).
- **Smart collections** — self-updating pools filtered by JLPT level: pick levels
  (e.g. N2 + N1) and Yomi pools every matching word from your collections,
  excluding the bundled JLPT seed decks. Membership is recomputed on open, so
  words from collections you add later appear automatically; study works on them
  like any folder.
- **Transfer** — move your work to another computer running Yomi. Export one
  collection or a full backup of all of them to a single JSON bundle (optionally
  with FSRS study progress), then import it on the other machine. Import is
  non-destructive: new collections are created, existing ones gain any new words,
  and nothing is overwritten.
- **Study** — a swipeable flashcard tab powered by **FSRS-6** (the Free Spaced
  Repetition Scheduler Anki uses). Grade each card **Again / Hard / Good / Easy**
  (swipe left = Again, right = Good, or press 1–4); FSRS models each card's memory
  and schedules the next review to hit a target retention (90%). Runs fully
  offline via the local [`fsrs`](https://github.com/open-spaced-repetition/py-fsrs)
  library, with per-deck analytics. Progress from the earlier Leitner scheduler is
  migrated automatically.
- **JLPT decks** — one click loads **N5–N1** as ready-to-study decks (~7,900 words
  with readings, English meanings, and levels) from the bundled dictionary.
- **System-wide hotkey** — grab highlighted text anywhere → instant breakdown on
  the clipboard + overlay.

---

## Quick start (fresh clone)

On a new Mac, from the repo root:

```bash
./scripts/setup.sh
```

Checks prerequisites, creates the Python venv and installs dependencies (including
SudachiPy + its ~77 MB dictionary), installs the frontend packages, creates
`.env`, and offers to pull the Ollama model (~4.7 GB). Safe to re-run.

```bash
./scripts/dev.sh
```

Starts Ollama (if needed), the API, and the dashboard together — then open
**http://localhost:5173**. Press Ctrl+C to stop everything.

**Prerequisites** (install first if the setup script reports them missing):

```bash
brew install python@3.12 node ollama
```

Prefer to do it by hand? See [Manual setup](#manual-setup) below.

---

## The dashboard

Open **http://localhost:5173** and work across four tabs:

| Tab | What it does |
|-----|--------------|
| **Import** | Drag an image/PDF (native Vision OCR) or paste a YouTube URL (captions) → analyze → curate → save to a collection. |
| **Text Analyzer** | Paste EN/JA/ES text → translations, summary, grammar, vocabulary. Tick **Song lyrics** for a song interpretation and line-preserving lyric translations. |
| **Collections** | Browse your folders, review/remove pooled words, build **smart collections** (self-updating pools of words by JLPT level across your collections), and export/import bundles to move them between machines. |
| **Study** | Pick a deck, grade cards Again/Hard/Good/Easy (FSRS-6 scheduling), see analytics. |

On any analysis you can adjust how many vocabulary items to extract, flip between
a table and flashcard view, and **Add to folder** to build up a collection.

---

## Repository layout

```
yomi/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app + routes
│   │   ├── config.py          # settings loaded from .env
│   │   ├── models.py          # Pydantic request/response schemas
│   │   ├── data/
│   │   │   ├── jlpt.json       # bundled N5–N1 lookup (levels + readings)
│   │   │   └── jlpt_vocab.json # bundled per-level word lists (for JLPT decks)
│   │   └── services/
│   │       ├── ocr.py          # thin wrapper over scripts/ocr_vision.py
│   │       ├── youtube.py       # YouTube caption fetch (only networked service)
│   │       ├── ollama_client.py  # Ollama wrapper (detect/translate/analyze)
│   │       ├── reading.py      # SudachiPy kana readings (local, graceful)
│   │       ├── jlpt.py         # JLPT level + reading dictionary lookup
│   │       ├── transfer.py     # import/export bundles (collections + study)
│   │       ├── collections.py  # folder-style vocab collections (JSON)
│   │       └── study.py        # FSRS-6 spaced-repetition engine
│   └── requirements.txt
├── frontend/                  # Vite + React + Tailwind dashboard
├── scripts/
│   ├── setup.sh               # one-command bootstrap for a fresh clone
│   ├── dev.sh                 # start backend + frontend (+ Ollama) together
│   ├── ocr_vision.py          # standalone native Vision OCR CLI
│   └── build_jlpt.py          # regenerate the bundled JLPT data files
├── shortcuts/                 # macOS Quick Action / Raycast / hotkey
├── data/                      # (gitignored) your data, created at runtime
│   ├── collections/           #   vocab folders — your decks + JLPT N5–N1
│   └── study/                 #   per-deck spaced-repetition progress
├── .env.example
└── README.md
```

Everything under `data/` is yours and gitignored — collections, study progress,
OCR uploads, and generated decks never leave your machine or enter version control.

---

## API

FastAPI serves everything under `/api` (docs at http://localhost:8000/docs):

- **Analysis** — `POST /api/ocr`, `/api/youtube`, `/api/translate`,
  `/api/analyze-vocab`, `/api/quick-action`
- **Collections** — `GET/POST /api/collections`, `GET/DELETE /api/collections/{slug}`,
  `POST /api/collections/{slug}/items`, `/remove`, `POST /api/collections/seed-jlpt`;
  smart: `POST /api/collections/smart`, `/smart/preview`, `PUT /api/collections/{slug}/smart`
- **Transfer** — `GET /api/export`, `GET /api/collections/{slug}/export` (Yomi
  bundles, `?include_study=`), `POST /api/import`
- **Study** — `GET /api/study/{slug}/queue`, `POST /api/study/{slug}/review`,
  `GET /api/study/{slug}/stats`, `POST /api/study/{slug}/reset`

---

## Manual setup

### 1. Install Ollama + pull a model

```bash
brew install ollama
ollama serve            # leave running (or: brew services start ollama)
ollama pull qwen2.5:7b  # primary (good JA/ES/EN, ~4.7GB)
ollama pull gemma2:9b   # optional fallback
```

Recommended models (pick by RAM):

| Model         | Size   | Notes                                    |
|---------------|--------|------------------------------------------|
| `qwen2.5:7b`  | ~4.7GB | **Default.** Strong JA + ES + EN.        |
| `gemma2:9b`   | ~5.4GB | Good fallback, slightly heavier.         |
| `qwen2.5:3b`  | ~1.9GB | For 8–16GB Macs; lower quality.          |

### 2. Install the Python backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env     # then edit ../.env if needed
```

> `pyobjc-framework-Vision` is macOS-only and gives Python direct access to
> Apple's on-device OCR — no Xcode build step. `sudachipy` + `sudachidict_core`
> (~77 MB) provide accurate Japanese readings and are optional: if absent, Yomi
> falls back to the bundled dictionary and the model.

### 3. Verify the local services

**OCR** (native Vision, any image or PDF) — from the repo root:

```bash
python scripts/ocr_vision.py /path/to/screenshot.png
python scripts/ocr_vision.py /path/to/document.pdf --languages ja-JP,en-US
```

**Ollama inference** (detection + translation + vocab breakdown) — run from the
`backend/` directory so the `app.*` package resolves:

```bash
cd backend && python -m app.services.ollama_client "水を飲みます"
```

### 4. (Optional) Regenerate the JLPT data

The bundled `app/data/jlpt.json` and `jlpt_vocab.json` ship with the repo. To
refresh them from the upstream JLPT word lists:

```bash
python scripts/build_jlpt.py
```

---

## Running the full app

**Terminal 1 — backend** (from `backend/`, venv active):

```bash
cd backend && uvicorn app.main:app --reload --port 8000
```

API docs at http://localhost:8000/docs · health at `/api/health`.

**Terminal 2 — frontend**:

```bash
cd frontend && npm install && npm run dev
```

Dashboard at http://localhost:5173 (Vite proxies `/api` → backend automatically).
Set `API_TARGET` to point the proxy at a different backend port if needed.

### System-wide hotkey

A ready-to-use script grabs highlighted text, calls `/api/quick-action`, copies a
clean result to the clipboard, and shows a notification + overlay. Bind it via an
Apple Shortcut, Automator Quick Action, Raycast, or a raw remapper — see
[shortcuts/README.md](shortcuts/README.md).

```bash
chmod +x shortcuts/quick_action.sh shortcuts/raycast-yomi.sh
shortcuts/quick_action.sh --grab   # copies current selection, then analyzes
```

---

## Accuracy notes

- **Readings** are resolved in order of trust: a kana-only term reads as itself →
  the bundled JLPT dictionary → SudachiPy → the model. The model rarely touches a
  reading, so katakana loanwords and conjugations come out correct.
- **JLPT levels** are dictionary lookups, accurate for the ~7,900 listed words;
  rarer words fall back to the model's (imperfect) guess.
- **Spanish** is produced directly by the model and repaired when it slips into
  English. The default JLPT decks ship with English meanings only.

---

## Credits

JLPT word lists derive from
[open-anki-jlpt-decks](https://github.com/jamsinclair/open-anki-jlpt-decks)
(based on the classic Tanos JLPT lists). Readings via
[SudachiPy](https://github.com/WorksApplications/SudachiPy). Spaced-repetition
scheduling via [FSRS](https://github.com/open-spaced-repetition/py-fsrs). YouTube
captions via
[youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api). OCR
via Apple's Vision framework. Inference via [Ollama](https://ollama.com).
