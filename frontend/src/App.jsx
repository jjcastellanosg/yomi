import { useEffect } from "react";
import { health } from "./api.js";
import { usePersistentState } from "./hooks/usePersistentState.js";
import Logo from "./components/Logo.jsx";
import OcrPanel from "./components/OcrPanel.jsx";
import AnalyzePanel from "./components/AnalyzePanel.jsx";
import Collections from "./components/Collections.jsx";
import Study from "./components/Study.jsx";

const TABS = [
  { id: "ocr", label: "Upload & OCR" },
  { id: "analyze", label: "Text Analyzer" },
  { id: "collections", label: "Collections" },
  { id: "study", label: "Study" },
];

export default function App() {
  const [tab, setTab] = usePersistentState("lw.tab", "ocr");
  const [status, setStatus] = usePersistentState("lw.health", null);
  const theme = useTheme();

  useEffect(() => {
    health()
      .then(setStatus)
      .catch(() => setStatus({ status: "offline", ollama_running: false }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:py-10">
      <header className="mb-6 flex items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2.5 text-2xl font-bold tracking-tight text-fg">
            <Logo size={28} />
            Yomi
          </h1>
          <p className="mt-1 text-sm text-muted">
            Local EN · JA · ES reading &amp; language workbench
          </p>
        </div>
        <div className="flex items-center gap-2">
          <HealthBadge status={status} />
          <ThemeToggle theme={theme} />
        </div>
      </header>

      <nav className="mb-6 inline-flex w-full gap-1 rounded-2xl border border-border bg-surface-2 p-1">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            aria-current={tab === t.id ? "page" : undefined}
            className={`flex-1 rounded-xl px-3 py-2 text-sm transition duration-150 ease-out ${
              tab === t.id
                ? "bg-surface font-semibold text-fg shadow-sm"
                : "font-medium text-muted hover:text-fg"
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {/* Both panels stay mounted; inactive one is hidden so state is preserved. */}
      <main>
        <div hidden={tab !== "ocr"}>
          <OcrPanel />
        </div>
        <div hidden={tab !== "analyze"}>
          <AnalyzePanel />
        </div>
        <div hidden={tab !== "collections"}>
          <Collections />
        </div>
        <div hidden={tab !== "study"}>
          <Study />
        </div>
      </main>

      <footer className="mt-10 text-center text-xs text-muted">
        No cloud · no API keys · runs entirely on your Mac
      </footer>
    </div>
  );
}

// --- Theme (light / dark / system) -----------------------------------------
function useTheme() {
  const [theme, setTheme] = usePersistentState("lw.theme", "system");

  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = theme === "dark" || (theme === "system" && mq.matches);
      document.documentElement.classList.toggle("dark", dark);
    };
    apply();
    if (theme === "system") {
      mq.addEventListener("change", apply);
      return () => mq.removeEventListener("change", apply);
    }
  }, [theme]);

  return { theme, setTheme };
}

function ThemeToggle({ theme }) {
  const order = ["system", "light", "dark"];
  const next = () =>
    theme.setTheme(order[(order.indexOf(theme.theme) + 1) % order.length]);
  return (
    <button
      onClick={next}
      className="btn-ghost h-9 w-9 p-0"
      title={`Theme: ${theme.theme} (click to change)`}
      aria-label={`Theme: ${theme.theme}`}
    >
      <ThemeIcon which={theme.theme} />
    </button>
  );
}

function ThemeIcon({ which }) {
  const common = {
    width: 16,
    height: 16,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round",
    strokeLinejoin: "round",
    "aria-hidden": true,
  };
  if (which === "light")
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
      </svg>
    );
  if (which === "dark")
    return (
      <svg {...common}>
        <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
      </svg>
    );
  return (
    <svg {...common}>
      <rect x="2" y="4" width="20" height="13" rx="2" />
      <path d="M8 21h8M12 17v4" />
    </svg>
  );
}

function HealthBadge({ status }) {
  if (!status)
    return (
      <span className="flex items-center gap-1.5 rounded-full border border-border bg-surface px-2.5 py-1 text-xs text-muted">
        <span className="spinner" style={{ width: ".6rem", height: ".6rem" }} />
        checking…
      </span>
    );
  const ok = status.ollama_running;
  return (
    <div
      className="flex items-center gap-1.5 rounded-full border border-border bg-surface px-2.5 py-1 text-xs font-medium"
      title={status.active_model ? `Model: ${status.active_model}` : undefined}
    >
      <span className="relative flex h-2 w-2">
        {ok && (
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-accent opacity-60" />
        )}
        <span
          className={`relative inline-flex h-2 w-2 rounded-full ${
            ok ? "bg-accent" : "bg-lang-es"
          }`}
        />
      </span>
      <span className={ok ? "text-fg" : "text-muted"}>
        {ok ? "Ollama ready" : "Ollama offline"}
      </span>
    </div>
  );
}
