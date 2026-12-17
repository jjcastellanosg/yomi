import { useRef, useState } from "react";
import { ocrFile, analyzeVocab, youtubeTranscript } from "../api.js";
import { usePersistentState } from "../hooks/usePersistentState.js";
import AnalysisResult from "./AnalysisResult.jsx";
import VocabSlider from "./VocabSlider.jsx";

// Drag-and-drop an image or PDF → native Vision OCR → optional analysis.
// Extracted text + analysis persist across refreshes and tab switches.
export default function OcrPanel() {
  const [text, setText] = usePersistentState("lw.ocr.text", "");
  const [analysis, setAnalysis] = usePersistentState("lw.ocr.analysis", null);
  const [maxVocab, setMaxVocab] = usePersistentState("lw.maxVocab", 12);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(null);
  const [ytUrl, setYtUrl] = useState("");
  const [source, setSource] = usePersistentState("lw.ocr.source", null);
  const [lyrics, setLyrics] = usePersistentState("lw.lyrics", false);
  const inputRef = useRef(null);

  async function handleFile(file) {
    if (!file) return;
    setBusy("Running OCR…");
    setError(null);
    setAnalysis(null);
    setSource(null);
    try {
      const result = await ocrFile(file);
      setText(result.text || "");
      if (!result.text) setError("No text found in that file.");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  async function fetchYoutube(language) {
    const url = ytUrl.trim();
    if (!url) return;
    const lang = typeof language === "string" ? language : undefined;
    setBusy("Fetching transcript…");
    setError(null);
    setAnalysis(null);
    try {
      const r = await youtubeTranscript(url, lang);
      setText(r.text || "");
      setSource({
        kind: "youtube",
        language: r.language,
        generated: r.generated,
        segments: r.segments,
        available: r.available || [],
      });
      if (!r.text) setError("No transcript text found for that video.");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  async function analyze() {
    if (!text.trim()) return;
    setBusy("Analyzing…");
    setError(null);
    try {
      setAnalysis(await analyzeVocab(text, maxVocab, lyrics));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  function clear() {
    setText("");
    setAnalysis(null);
    setError(null);
    setSource(null);
    setYtUrl("");
  }

  return (
    <div className="space-y-4">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handleFile(e.dataTransfer.files?.[0]);
        }}
        onClick={() => inputRef.current?.click()}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 text-center transition-colors ${
          dragging
            ? "border-accent bg-accent-soft"
            : "border-border bg-surface hover:border-accent"
        }`}
      >
        <UploadIcon />
        <p className="mt-2 font-medium text-fg">
          Drop a screenshot, photo, or PDF
        </p>
        <p className="mt-1 text-sm text-muted">
          or click to choose — read locally with macOS Vision
        </p>
        <input
          ref={inputRef}
          type="file"
          accept="image/*,application/pdf"
          className="hidden"
          onChange={(e) => handleFile(e.target.files?.[0])}
        />
      </div>

      {/* Or pull a transcript from a YouTube video. */}
      <div>
        <div className="mb-2 flex items-center gap-3 text-xs uppercase tracking-wider text-muted">
          <span className="h-px flex-1 bg-border" />
          or a YouTube video
          <span className="h-px flex-1 bg-border" />
        </div>
        <div className="flex items-center gap-2">
          <input
            value={ytUrl}
            onChange={(e) => setYtUrl(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && !busy && fetchYoutube()}
            placeholder="Paste a YouTube URL…"
            className="field h-9 flex-1 py-1"
            aria-label="YouTube URL"
          />
          <button
            onClick={() => fetchYoutube()}
            disabled={!!busy || !ytUrl.trim()}
            className="btn-accent"
          >
            Get transcript
          </button>
        </div>
        <p className="mt-1.5 text-[11px] text-muted">
          Captions are fetched online from YouTube; analysis stays on your Mac.
        </p>
      </div>

      {busy && (
        <p className="flex items-center gap-2 text-sm text-accent">
          <span className="spinner" />
          {busy}
        </p>
      )}
      {error && <p className="text-sm text-lang-ja">{error}</p>}

      {text && (
        <div className="space-y-3">
          <div>
            <div className="mb-1 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="label">
                  {source?.kind === "youtube" ? "Transcript" : "Extracted text"}
                </span>
                {source?.kind === "youtube" && (
                  <span className="flex items-center gap-2">
                    <span className="rounded-full border border-border bg-surface-2 px-2 py-0.5 text-[10px] text-muted">
                      YouTube
                      {source.generated ? " · auto" : ""}
                      {source.segments ? ` · ${source.segments} lines` : ""}
                    </span>
                    {source.available && source.available.length > 1 ? (
                      <select
                        value={source.language || ""}
                        onChange={(e) => fetchYoutube(e.target.value)}
                        disabled={!!busy}
                        className="rounded-md border border-border bg-surface px-1.5 py-0.5 text-[11px] text-fg focus:border-accent focus:outline-none"
                        aria-label="Caption language"
                        title="Caption language"
                      >
                        {source.available.map((a) => (
                          <option key={a.code} value={a.code}>
                            {a.name || a.code}
                          </option>
                        ))}
                      </select>
                    ) : (
                      source.language && (
                        <span className="text-[11px] text-muted">
                          {source.language}
                        </span>
                      )
                    )}
                  </span>
                )}
              </div>
              <button onClick={clear} className="text-xs text-muted hover:text-fg">
                Clear
              </button>
            </div>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={6}
              className="field"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button onClick={analyze} disabled={!!busy} className="btn-accent">
              Analyze &amp; extract vocabulary
            </button>
            <label className="flex cursor-pointer items-center gap-1.5 text-sm text-muted">
              <input
                type="checkbox"
                checked={lyrics}
                onChange={(e) => setLyrics(e.target.checked)}
                className="h-4 w-4 accent-accent"
              />
              Song lyrics
            </label>
            <VocabSlider value={maxVocab} onChange={setMaxVocab} />
          </div>
        </div>
      )}

      <AnalysisResult analysis={analysis} />
    </div>
  );
}

function UploadIcon() {
  return (
    <svg
      width="28"
      height="28"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="text-muted"
      aria-hidden="true"
    >
      <path d="M12 16V4" />
      <path d="m7 9 5-5 5 5" />
      <path d="M5 16v2a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-2" />
    </svg>
  );
}
