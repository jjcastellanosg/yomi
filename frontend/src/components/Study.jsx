import { useCallback, useEffect, useRef, useState } from "react";
import {
  listCollections,
  seedJlptDecks,
  studyQueue,
  studyReview,
  studyStats,
} from "../api.js";
import { usePersistentState } from "../hooks/usePersistentState.js";

const SWIPE_THRESHOLD = 110; // px to commit a swipe

// FSRS grades shown after reveal. Swipe is a shortcut for the two common ones
// (left = Again, right = Good); number keys 1–4 hit any grade.
const GRADES = [
  { id: "again", label: "Again", key: "1", cls: "border-lang-es text-lang-es" },
  { id: "hard", label: "Hard", key: "2", cls: "border-border-strong text-muted" },
  { id: "good", label: "Good", key: "3", cls: "border-accent text-accent" },
  { id: "easy", label: "Easy", key: "4", cls: "border-lang-en text-lang-en" },
];

// Study tab: pick a collection, then review its cards as swipeable flip cards.
// Swipe right / → = remembered (promote), left / ← = re-study (reset). Progress
// is Leitner-boxed and spaced on the backend; analytics summarize each deck.
export default function Study() {
  const [slug, setSlug] = usePersistentState("lw.study.slug", "");
  const [cols, setCols] = useState([]);

  const refreshCols = useCallback(async () => {
    try {
      setCols(await listCollections());
    } catch {
      /* backend may be momentarily down */
    }
  }, []);

  useEffect(() => {
    refreshCols();
    const on = () => refreshCols();
    window.addEventListener("yomi:collections", on);
    return () => window.removeEventListener("yomi:collections", on);
  }, [refreshCols]);

  if (!slug) {
    return <DeckPicker cols={cols} onPick={setSlug} />;
  }
  const active = cols.find((c) => c.slug === slug);
  return (
    <StudySession
      slug={slug}
      name={active?.name || slug}
      onExit={() => setSlug("")}
    />
  );
}

// --- Deck picker ------------------------------------------------------------
function DeckPicker({ cols, onPick }) {
  const [seeding, setSeeding] = useState(false);
  const hasJlpt = cols.some((c) => c.slug.startsWith("jlpt-"));
  const yours = cols.filter((c) => !c.slug.startsWith("jlpt-"));
  const jlpt = cols.filter((c) => c.slug.startsWith("jlpt-"));

  async function loadJlpt() {
    setSeeding(true);
    try {
      await seedJlptDecks();
    } finally {
      setSeeding(false);
    }
  }

  return (
    <div className="space-y-5">
      <p className="text-sm text-muted">
        Pick a deck to study. Swipe{" "}
        <span className="text-accent">right = Good</span>,{" "}
        <span className="text-lang-es">left = Again</span>, or grade{" "}
        <span className="num">1–4</span> after flipping. Intervals adapt to each
        card with FSRS — the scheduler Anki uses.
      </p>

      {cols.length === 0 && (
        <p className="rounded-xl border border-border bg-surface-2 px-3 py-8 text-center text-sm text-muted">
          No decks yet. Save vocabulary into a collection, or load the JLPT decks
          below.
        </p>
      )}

      {yours.length > 0 && (
        <DeckGroup title="Your collections" cols={yours} onPick={onPick} />
      )}

      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="label">JLPT levels</h3>
          {!hasJlpt && (
            <button onClick={loadJlpt} disabled={seeding} className="btn-accent">
              {seeding && <span className="spinner" />}
              {seeding ? "Loading…" : "Load JLPT N5–N1 decks"}
            </button>
          )}
        </div>
        {hasJlpt ? (
          <DeckGroup cols={jlpt} onPick={onPick} />
        ) : (
          <p className="text-xs text-muted">
            ~7,900 words across five levels, with readings and English meanings.
          </p>
        )}
      </div>
    </div>
  );
}

function DeckGroup({ title, cols, onPick }) {
  const order = ["jlpt-n5", "jlpt-n4", "jlpt-n3", "jlpt-n2", "jlpt-n1"];
  const sorted = [...cols].sort(
    (a, b) => order.indexOf(a.slug) - order.indexOf(b.slug)
  );
  return (
    <div className="space-y-2">
      {title && <h3 className="label">{title}</h3>}
      <div className="grid gap-2 sm:grid-cols-2">
        {sorted.map((c) => (
          <button
            key={c.slug}
            onClick={() => onPick(c.slug)}
            className="card card-interactive group flex items-center justify-between gap-2 px-4 py-3 text-left hover:border-accent"
          >
            <span className="min-w-0 truncate font-medium text-fg">{c.name}</span>
            <span className="flex shrink-0 items-center gap-1.5 text-xs text-muted">
              <span className="num">{c.count}</span> cards
              <span className="text-border-strong transition-transform group-hover:translate-x-0.5 group-hover:text-accent">
                ›
              </span>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

// --- Study session ----------------------------------------------------------
function StudySession({ slug, name, onExit }) {
  const [queue, setQueue] = useState(null);
  const [stats, setStats] = useState(null);
  const [idx, setIdx] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [dragX, setDragX] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [flyX, setFlyX] = useState(0);
  const [session, setSession] = useState({ known: 0, again: 0 });
  const [error, setError] = useState(null);
  const committing = useRef(false);
  const startX = useRef(null);

  const load = useCallback(async () => {
    setError(null);
    setIdx(0);
    setFlipped(false);
    setSession({ known: 0, again: 0 });
    try {
      const [q, s] = await Promise.all([studyQueue(slug), studyStats(slug)]);
      setQueue(q);
      setStats(s);
    } catch (e) {
      setError(e.message);
    }
  }, [slug]);

  useEffect(() => {
    load();
  }, [load]);

  const cards = queue?.cards || [];
  const card = cards[idx];
  const done = queue && idx >= cards.length;

  const rate = useCallback(
    (grade) => {
      if (committing.current || !card) return;
      committing.current = true;
      const again = grade === "again";
      setFlyX(again ? -1 : 1);
      studyReview(slug, card.term, card.reading, grade).catch(() => {});
      setSession((s) => {
        const bucket = again ? "again" : "known";
        return { ...s, [bucket]: s[bucket] + 1 };
      });
      setTimeout(() => {
        setFlyX(0);
        setDragX(0);
        setFlipped(false);
        setIdx((i) => i + 1);
        committing.current = false;
      }, 220);
    },
    [card, slug]
  );

  // Keyboard: 1–4 grade, ←/→ shortcut (Again/Good), space/enter flip.
  useEffect(() => {
    if (!card) return undefined;
    const onKey = (e) => {
      if (e.key === "ArrowRight") rate("good");
      else if (e.key === "ArrowLeft") rate("again");
      else if (e.key >= "1" && e.key <= "4") rate(GRADES[Number(e.key) - 1].id);
      else if (e.key === " " || e.key === "Enter") {
        e.preventDefault();
        setFlipped((f) => !f);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [card, rate]);

  function onPointerDown(e) {
    if (committing.current) return;
    startX.current = e.clientX;
    setDragging(true);
    e.currentTarget.setPointerCapture?.(e.pointerId);
  }
  function onPointerMove(e) {
    if (startX.current == null) return;
    setDragX(e.clientX - startX.current);
  }
  function onPointerUp() {
    if (startX.current == null) return;
    const dx = dragX;
    startX.current = null;
    setDragging(false);
    if (dx > SWIPE_THRESHOLD) rate("good");
    else if (dx < -SWIPE_THRESHOLD) rate("again");
    else setDragX(0);
  }

  const offset = flyX ? flyX * 1000 : dragX;
  const cardStyle = {
    transform: `translateX(${offset}px) rotate(${offset * 0.03}deg)`,
    transition: dragging ? "none" : "transform 0.22s ease",
  };
  const knownHint = Math.max(0, Math.min(1, dragX / SWIPE_THRESHOLD));
  const againHint = Math.max(0, Math.min(1, -dragX / SWIPE_THRESHOLD));

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <button onClick={onExit} className="btn-ghost px-3 py-1.5 text-sm">
          ‹ Decks
        </button>
        <h2 className="min-w-0 truncate font-display text-lg font-semibold text-fg">
          {name}
        </h2>
        <span className="num text-sm text-muted">
          {done ? cards.length : Math.min(idx + 1, cards.length)} /{" "}
          {cards.length}
        </span>
      </div>

      {error && <p className="text-sm text-lang-ja">{error}</p>}

      {!queue ? (
        <p className="flex items-center gap-2 py-10 text-sm text-accent">
          <span className="spinner" /> Loading deck…
        </p>
      ) : cards.length === 0 ? (
        <AllCaughtUp stats={stats} onExit={onExit} />
      ) : done ? (
        <SessionSummary
          session={session}
          stats={stats}
          onMore={load}
          onExit={onExit}
        />
      ) : (
        <>
          {/* Swipe hints */}
          <div className="relative select-none">
            <div
              className="pointer-events-none absolute left-3 top-3 z-10 rounded-lg border-2 border-lang-es px-2 py-1 text-xs font-bold uppercase text-lang-es"
              style={{ opacity: againHint }}
            >
              ↻ Again
            </div>
            <div
              className="pointer-events-none absolute right-3 top-3 z-10 rounded-lg border-2 border-accent px-2 py-1 text-xs font-bold uppercase text-accent"
              style={{ opacity: knownHint }}
            >
              ✓ Good
            </div>

            <div
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              onPointerCancel={onPointerUp}
              onClick={() => !dragging && setFlipped((f) => !f)}
              style={cardStyle}
              className="card flex min-h-[15rem] cursor-grab touch-none flex-col items-center justify-center gap-3 px-6 py-8 text-center active:cursor-grabbing"
            >
              <div className="font-display text-4xl font-semibold text-fg">
                {card.term}
              </div>
              {flipped ? (
                <div className="space-y-2">
                  {card.reading && (
                    <div className="font-display text-xl text-accent">
                      {card.reading}
                    </div>
                  )}
                  <p className="text-lg text-fg">
                    <span className="mr-1.5 text-xs font-semibold text-lang-en">
                      EN
                    </span>
                    {card.meaning_en}
                  </p>
                  {card.meaning_es && (
                    <p className="text-lg text-fg">
                      <span className="mr-1.5 text-xs font-semibold text-lang-es">
                        ES
                      </span>
                      {card.meaning_es}
                    </p>
                  )}
                  {card.example && (
                    <p className="max-w-sm text-sm italic text-muted">
                      {card.example}
                    </p>
                  )}
                </div>
              ) : (
                <span className="label">Tap to reveal</span>
              )}
              <div className="mt-1 text-xs capitalize text-muted">
                {[card.level, card.state && card.state !== "new" ? card.state : null]
                  .filter(Boolean)
                  .join(" · ")}
              </div>
            </div>
          </div>

          {/* Controls — four FSRS grades (+ Flip). */}
          <div className="space-y-2">
            <div className="grid grid-cols-4 gap-2">
              {GRADES.map((g) => (
                <button
                  key={g.id}
                  onClick={() => rate(g.id)}
                  className={`rounded-xl border bg-surface py-2.5 text-sm font-semibold
                             transition duration-150 ease-out hover:-translate-y-px hover:bg-surface-2 hover:shadow-sm
                             active:translate-y-0 active:shadow-none ${g.cls}`}
                >
                  {g.label}
                  <span className="num ml-1 text-[10px] opacity-50">{g.key}</span>
                </button>
              ))}
            </div>
            <button
              onClick={() => setFlipped((f) => !f)}
              className="btn-ghost w-full py-2 text-sm"
            >
              Flip <span className="ml-1 text-xs opacity-60">space</span>
            </button>
          </div>

          <div className="flex justify-center gap-4 text-xs text-muted">
            <span>
              <span className="text-accent">●</span>{" "}
              <span className="num">{session.known}</span> remembered
            </span>
            <span>
              <span className="text-lang-es">●</span>{" "}
              <span className="num">{session.again}</span> re-study
            </span>
            {queue.due_count + queue.new_count > cards.length && (
              <span>
                <span className="num">{queue.due_count}</span> due ·{" "}
                <span className="num">{queue.new_count}</span> new
              </span>
            )}
          </div>
        </>
      )}

      {stats && !done && cards.length > 0 && <StatsPanel stats={stats} compact />}
    </div>
  );
}

function AllCaughtUp({ stats, onExit }) {
  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-border bg-surface-2 px-4 py-10 text-center">
        <div className="text-3xl">🎉</div>
        <p className="mt-2 font-medium text-fg">All caught up!</p>
        <p className="mt-1 text-sm text-muted">
          No cards are due right now. Come back later, or study another deck.
        </p>
        <button onClick={onExit} className="btn-ghost mt-4">
          ‹ Back to decks
        </button>
      </div>
      {stats && <StatsPanel stats={stats} />}
    </div>
  );
}

function SessionSummary({ session, stats, onMore, onExit }) {
  const total = session.known + session.again;
  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-border bg-surface-2 px-4 py-6 text-center">
        <p className="font-display text-lg font-semibold text-fg">
          Session complete
        </p>
        <p className="mt-1 text-sm text-muted">
          <span className="num">{total}</span> reviewed ·{" "}
          <span className="num text-accent">{session.known}</span> remembered ·{" "}
          <span className="num text-lang-es">{session.again}</span> to re-study
        </p>
        <div className="mt-4 flex justify-center gap-2">
          <button onClick={onMore} className="btn-accent">
            Study more
          </button>
          <button onClick={onExit} className="btn-ghost">
            ‹ Decks
          </button>
        </div>
      </div>
      {stats && <StatsPanel stats={stats} />}
    </div>
  );
}

// --- Analytics --------------------------------------------------------------
function StatsPanel({ stats, compact = false }) {
  const tiles = [
    { label: "Due", value: stats.due, tone: "text-accent" },
    { label: "New", value: stats.new, tone: "text-fg" },
    { label: "Learning", value: stats.learning, tone: "text-lang-es" },
    { label: "Young", value: stats.young, tone: "text-lang-en" },
    { label: "Mature", value: stats.mature, tone: "text-accent" },
    {
      label: "Accuracy",
      value: stats.accuracy == null ? "—" : `${stats.accuracy}%`,
      tone: "text-fg",
    },
  ];
  return (
    <div className={compact ? "space-y-0" : "card space-y-4 px-4 py-4"}>
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
        {tiles.map((t) => (
          <div
            key={t.label}
            className="rounded-xl border border-border bg-surface-2 px-2 py-2.5 text-center"
          >
            <div className={`num text-xl font-semibold leading-none ${t.tone}`}>
              {t.value}
            </div>
            <div className="mt-1.5 text-[10px] font-medium uppercase tracking-wide text-muted">
              {t.label}
            </div>
          </div>
        ))}
      </div>
      {!compact && <ActivityChart daily={stats.daily} />}
    </div>
  );
}

function ActivityChart({ daily = [] }) {
  const max = Math.max(1, ...daily.map((d) => d.reviews));
  const total = daily.reduce((s, d) => s + d.reviews, 0);
  const dayLabel = (iso) =>
    new Date(iso + "T00:00:00").toLocaleDateString(undefined, {
      weekday: "short",
    })[0];
  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <span className="label">Last 7 days</span>
        <div className="flex items-center gap-3 text-[11px] text-muted">
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-sm bg-accent" /> remembered
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-sm bg-lang-es" /> re-study
          </span>
          <span className="num text-fg">{total}</span>
        </div>
      </div>
      <div className="flex h-24 items-end gap-1.5 border-b border-border pb-px">
        {daily.map((d) => {
          const empty = d.reviews === 0;
          return (
            <div
              key={d.day}
              className="group flex flex-1 flex-col items-center gap-1"
              title={`${d.day}: ${d.reviews} reviews (${d.known} ✓ / ${d.again} ↻)`}
            >
              <div className="flex w-full flex-1 origin-bottom animate-grow-up flex-col justify-end">
                {empty ? (
                  <div className="h-[3px] w-full rounded-full bg-border" />
                ) : (
                  <>
                    <div
                      className="w-full rounded-t-sm bg-lang-es transition-opacity group-hover:opacity-80"
                      style={{ height: `${(d.again / max) * 100}%` }}
                    />
                    <div
                      className="w-full bg-accent transition-opacity group-hover:opacity-80"
                      style={{ height: `${(d.known / max) * 100}%` }}
                    />
                  </>
                )}
              </div>
              <span className="text-[10px] text-muted">{dayLabel(d.day)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
