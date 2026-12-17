import { useEffect, useState } from "react";
import { exportAnki } from "../api.js";
import AddToCollection from "./AddToCollection.jsx";
import Flashcards from "./Flashcards.jsx";

const LANG_LABEL = { en: "English", ja: "Japanese", es: "Spanish" };

// Renders a full Analysis: language chip, translations, summary, grammar note,
// and a curatable vocabulary list. Uncheck items you already know, OCR errors,
// or jargon; only the kept items are exported to Anki.
export default function AnalysisResult({ analysis, deckName = "Yomi" }) {
  const vocab = analysis?.vocabulary || [];
  const [view, setView] = useState("table");
  const [selected, setSelected] = useState(() => new Set(vocab.map((_, i) => i)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  // Reset the selection whenever a new analysis arrives.
  useEffect(() => {
    setSelected(new Set((analysis?.vocabulary || []).map((_, i) => i)));
  }, [analysis]);

  if (!analysis) return null;
  const lang = analysis.detected_language || "unknown";
  const kept = vocab.filter((_, i) => selected.has(i));

  function toggle(i) {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(i) ? next.delete(i) : next.add(i);
      return next;
    });
  }
  function setAll(on) {
    setSelected(on ? new Set(vocab.map((_, i) => i)) : new Set());
  }

  async function handleExport(fmt) {
    if (!kept.length) return;
    setBusy(true);
    setError(null);
    try {
      const blob = await exportAnki({
        vocabulary: kept,
        deck_name: deckName,
        language: lang,
        fmt,
        with_audio: false,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fmt === "csv" ? "deck.csv" : "deck.apkg";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="animate-fade-up space-y-4">
      <LangChip lang={lang} />

      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="English">{analysis.translation_en}</Field>
        <Field label="Español">{analysis.translation_es}</Field>
      </div>

      {analysis.summary && <Field label="Summary">{analysis.summary}</Field>}
      {analysis.grammar_note && (
        <Field label="Grammar">{analysis.grammar_note}</Field>
      )}

      {vocab.length > 0 && (
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <h3 className="font-display text-base font-semibold text-fg">
                Vocabulary
              </h3>
              <span className="text-sm text-muted">
                <span className="num">{kept.length}</span> of{" "}
                <span className="num">{vocab.length}</span> kept
              </span>
              <Segmented
                value={view}
                onChange={setView}
                options={[
                  { id: "table", label: "Table" },
                  { id: "cards", label: "Cards" },
                ]}
              />
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => handleExport("apkg")}
                disabled={busy || !kept.length}
                className="btn-accent"
              >
                {busy && <span className="spinner" />}
                {busy ? "Building…" : `Export ${kept.length} to Anki`}
              </button>
              <button
                onClick={() => handleExport("csv")}
                disabled={busy || !kept.length}
                className="btn-ghost"
              >
                CSV
              </button>
            </div>
          </div>

          <div className="flex items-center gap-3 text-xs text-muted">
            <span>Uncheck words you already know, OCR errors, or jargon.</span>
            <button onClick={() => setAll(true)} className="hover:text-fg">
              Select all
            </button>
            <span aria-hidden>·</span>
            <button onClick={() => setAll(false)} className="hover:text-fg">
              Clear
            </button>
          </div>

          {/* Pool the kept items into a saved collection ("folder") to build a
              single vocabulary list across many documents. */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-surface-2 px-3 py-2.5">
            <span className="text-xs text-muted">
              Save to a collection to combine vocab from several documents into
              one deck:
            </span>
            <AddToCollection vocabulary={kept} language={lang} />
          </div>

          {view === "table" ? (
            <VocabTable vocab={vocab} selected={selected} onToggle={toggle} />
          ) : kept.length ? (
            <Flashcards vocab={kept} />
          ) : (
            <p className="rounded-xl border border-border bg-surface-2 px-3 py-6 text-center text-sm text-muted">
              No cards kept — check some items in the table view.
            </p>
          )}
        </section>
      )}

      {error && (
        <p className="rounded-lg border border-border bg-surface-2 px-3 py-2 text-sm text-lang-ja">
          {error}
        </p>
      )}
    </div>
  );
}

function LangChip({ lang }) {
  const color = { en: "text-lang-en", ja: "text-lang-ja", es: "text-lang-es" }[lang] || "text-muted";
  return (
    <div className="flex items-center gap-2 text-sm text-muted">
      <span className={`inline-flex items-center gap-1.5 font-medium ${color}`}>
        <span className="h-2 w-2 rounded-full bg-current" />
        {LANG_LABEL[lang] || "Unknown"}
      </span>
      <span>detected</span>
    </div>
  );
}

function Field({ label, children }) {
  return (
    <div className="card p-3">
      <div className="label mb-1">{label}</div>
      <div className="whitespace-pre-wrap text-fg">{children}</div>
    </div>
  );
}

function Segmented({ value, onChange, options }) {
  return (
    <div className="inline-flex rounded-lg border border-border bg-surface-2 p-0.5">
      {options.map((o) => (
        <button
          key={o.id}
          onClick={() => onChange(o.id)}
          className={`rounded-md px-3 py-1 text-sm font-medium transition-colors ${
            value === o.id
              ? "bg-surface text-fg shadow-sm"
              : "text-muted hover:text-fg"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function VocabTable({ vocab, selected, onToggle }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-border">
      <table className="min-w-full text-left text-sm">
        <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
          <tr>
            <th className="w-10 px-3 py-2 font-semibold">Keep</th>
            <th className="px-3 py-2 font-semibold">Term</th>
            <th className="px-3 py-2 font-semibold">Reading</th>
            <th className="px-3 py-2 font-semibold">EN</th>
            <th className="px-3 py-2 font-semibold">ES</th>
            <th className="px-3 py-2 font-semibold">Level</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {vocab.map((v, idx) => {
            const on = selected.has(idx);
            return (
              <tr
                key={idx}
                onClick={() => onToggle(idx)}
                className={`cursor-pointer bg-surface transition-colors hover:bg-surface-2 ${
                  on ? "" : "opacity-45"
                }`}
              >
                <td className="px-3 py-2">
                  <input
                    type="checkbox"
                    checked={on}
                    onChange={() => onToggle(idx)}
                    onClick={(e) => e.stopPropagation()}
                    className="h-4 w-4 cursor-pointer accent-accent"
                    aria-label={`Keep ${v.term}`}
                  />
                </td>
                <td
                  className={`px-3 py-2 font-medium text-fg ${
                    on ? "" : "line-through"
                  }`}
                >
                  {v.term}
                </td>
                <td className="px-3 py-2 text-accent">{v.reading || "—"}</td>
                <td className="px-3 py-2 text-muted">{v.meaning_en}</td>
                <td className="px-3 py-2 text-muted">{v.meaning_es}</td>
                <td className="px-3 py-2 text-xs text-muted">{v.level || "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
