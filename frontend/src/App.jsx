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
          <h1 className="flex items-center gap-2.5 text-2xl font-bold text-fg">
            <Logo size={26} />
            Yomi
          </h1>
          <p className="mt-0.5 text-sm text-muted">
            Local EN · JA · ES reading &amp; language workbench
          </p>
        </div>
        <div className="flex items-center gap-2">
          <HealthBadge status={status} />
          <ThemeToggle theme={theme} />
        </div>
      </header>

      <nav className="mb-5 inline-flex w-full gap-1 rounded-xl border border-border bg-surface-2 p-1">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
              tab === t.id
                ? "bg-surface text-fg shadow-sm"
                : "text-muted hover:text-fg"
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
  const icon = { system: "🖥", light: "☀", dark: "☾" }[theme.theme];
  return (
    <button
      onClick={next}
      className="btn-ghost h-9 w-9 p-0 text-base"
      title={`Theme: ${theme.theme} (click to change)`}
      aria-label={`Theme: ${theme.theme}`}
    >
      {icon}
    </button>
  );
}

function HealthBadge({ status }) {
  if (!status) return <span className="text-xs text-muted">checking…</span>;
  const ok = status.ollama_running;
  return (
    <div
      className="flex items-center gap-1.5 rounded-full border border-border bg-surface px-2.5 py-1 text-xs font-medium"
      title={status.active_model ? `Model: ${status.active_model}` : undefined}
    >
      <span
        className={`h-2 w-2 rounded-full ${ok ? "bg-accent" : "bg-lang-es"}`}
      />
      <span className={ok ? "text-fg" : "text-muted"}>
        {ok ? "Ollama ready" : "Ollama offline"}
      </span>
    </div>
  );
}
