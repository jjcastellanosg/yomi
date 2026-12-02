import { useState } from "react";
import { analyzeVocab } from "../api.js";
import { usePersistentState } from "../hooks/usePersistentState.js";
import AnalysisResult from "./AnalysisResult.jsx";
import VocabSlider from "./VocabSlider.jsx";

// Paste any text → full trilingual breakdown. Text + result persist across
// refreshes and tab switches via localStorage.
export default function AnalyzePanel() {
  const [text, setText] = usePersistentState("lw.analyze.text", "");
  const [analysis, setAnalysis] = usePersistentState("lw.analyze.analysis", null);
  const [maxVocab, setMaxVocab] = usePersistentState("lw.maxVocab", 12);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function run() {
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      setAnalysis(await analyzeVocab(text, maxVocab));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function clear() {
    setText("");
    setAnalysis(null);
    setError(null);
  }

  return (
    <div className="space-y-4">
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Paste English, Japanese, or Spanish text…"
        rows={5}
        className="field"
      />
      <div className="flex items-center gap-3">
        <button onClick={run} disabled={busy || !text.trim()} className="btn-accent">
          {busy && <span className="spinner" />}
          {busy ? "Analyzing…" : "Analyze"}
        </button>
        {(text || analysis) && (
          <button onClick={clear} className="btn-ghost">
            Clear
          </button>
        )}
        <div className="ml-auto">
          <VocabSlider value={maxVocab} onChange={setMaxVocab} />
        </div>
        {error && <span className="text-sm text-lang-ja">{error}</span>}
      </div>
      <AnalysisResult analysis={analysis} deckName="Yomi" />
    </div>
  );
}
