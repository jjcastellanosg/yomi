import { useRef, useState } from "react";
import { ocrFile, analyzeVocab } from "../api.js";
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
  const inputRef = useRef(null);

  async function handleFile(file) {
    if (!file) return;
    setBusy("Running OCR…");
    setError(null);
    setAnalysis(null);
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

  async function analyze() {
    if (!text.trim()) return;
    setBusy("Analyzing…");
    setError(null);
    try {
      setAnalysis(await analyzeVocab(text, maxVocab));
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
            <div className="mb-1 flex items-center justify-between">
              <span className="label">Extracted text</span>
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
            <VocabSlider value={maxVocab} onChange={setMaxVocab} />
          </div>
        </div>
      )}

      <AnalysisResult analysis={analysis} deckName="Yomi OCR" />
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
