import { useEffect, useState } from "react";

// In-app flashcard preview — renders the current vocabulary as flip cards so you
// can check front/back before exporting to Anki (or just study in the browser).
// Front: term + example context. Back: reading, EN/ES, part of speech + level.
export default function Flashcards({ vocab = [] }) {
  const [i, setI] = useState(0);
  const [flipped, setFlipped] = useState(false);

  // Reset when the vocab set changes (e.g. a new analysis).
  useEffect(() => {
    setI(0);
    setFlipped(false);
  }, [vocab]);

  const next = () => {
    setFlipped(false);
    setI((n) => (n + 1) % vocab.length);
  };
  const prev = () => {
    setFlipped(false);
    setI((n) => (n - 1 + vocab.length) % vocab.length);
  };

  // Keyboard: ← → to move, space/enter to flip.
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "ArrowRight") next();
      else if (e.key === "ArrowLeft") prev();
      else if (e.key === " " || e.key === "Enter") {
        e.preventDefault();
        setFlipped((f) => !f);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vocab.length]);

  if (!vocab.length) return null;
  const card = vocab[i];

  return (
    <div className="space-y-3">
      <div
        className={`flip ${flipped ? "is-flipped" : ""}`}
        onClick={() => setFlipped((f) => !f)}
        role="button"
        tabIndex={0}
        aria-label="Flip card"
      >
        <div className="flip-inner h-60 cursor-pointer select-none">
          {/* Front. Opacity is bound to state as a hard guard so the back
              (meanings) can never show through if the browser doesn't honor
              `backface-visibility` on 3D transforms. */}
          <div
            className="flip-face card px-6 text-center transition-opacity duration-200"
            style={{ opacity: flipped ? 0 : 1 }}
            aria-hidden={flipped}
          >
            <div className="font-display text-4xl font-semibold text-fg">
              {card.term}
            </div>
            {card.example && (
              <p className="mt-3 max-w-sm text-sm italic text-muted">
                {card.example}
              </p>
            )}
            <span className="label mt-5">Tap to flip</span>
          </div>

          {/* Back */}
          <div
            className="flip-back flip-face card px-6 text-center transition-opacity duration-200"
            style={{ opacity: flipped ? 1 : 0 }}
            aria-hidden={!flipped}
          >
            {card.reading && (
              <div className="font-display text-xl text-accent">
                {card.reading}
              </div>
            )}
            <div className="mt-2 space-y-1">
              <p className="text-lg text-fg">
                <span className="mr-2 text-xs font-semibold text-lang-en">
                  EN
                </span>
                {card.meaning_en}
              </p>
              <p className="text-lg text-fg">
                <span className="mr-2 text-xs font-semibold text-lang-es">
                  ES
                </span>
                {card.meaning_es}
              </p>
            </div>
            {(card.part_of_speech || card.level) && (
              <div className="mt-4 text-xs text-muted">
                {[card.part_of_speech, card.level].filter(Boolean).join(" · ")}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Controls */}
      <div className="flex items-center justify-between">
        <button
          onClick={prev}
          className="btn-ghost px-3 py-1.5"
          aria-label="Previous card"
        >
          ‹ Prev
        </button>
        <div className="flex items-center gap-2 text-sm text-muted">
          <span className="tabular-nums">
            {i + 1} / {vocab.length}
          </span>
          <button
            onClick={() => setFlipped((f) => !f)}
            className="btn-ghost px-3 py-1.5"
          >
            Flip
          </button>
        </div>
        <button
          onClick={next}
          className="btn-ghost px-3 py-1.5"
          aria-label="Next card"
        >
          Next ›
        </button>
      </div>
    </div>
  );
}
