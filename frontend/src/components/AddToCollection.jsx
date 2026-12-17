import { useEffect, useState } from "react";
import {
  addToCollection,
  createCollection,
  listCollections,
} from "../api.js";

// Compact control to pool the currently-kept vocab into a saved collection
// ("folder"). Lets the user pick an existing collection or create a new one,
// then adds the kept items (deduped server-side across documents).
export default function AddToCollection({ vocabulary, language }) {
  const [cols, setCols] = useState([]);
  const [slug, setSlug] = useState("");
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  async function refresh() {
    try {
      // Smart collections are read-only pools — not valid add targets.
      const list = (await listCollections()).filter((c) => c.kind !== "smart");
      setCols(list);
      // Default selection to the first collection if none chosen yet.
      setSlug((s) => s || (list[0]?.slug ?? ""));
      if (list.length === 0) setCreating(true);
    } catch {
      /* ignore — backend may be momentarily down */
    }
  }

  useEffect(() => {
    refresh();
    const on = () => refresh();
    window.addEventListener("yomi:collections", on);
    return () => window.removeEventListener("yomi:collections", on);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleAdd(targetSlug) {
    if (!targetSlug || !vocabulary.length) return;
    setBusy(true);
    setMsg(null);
    try {
      const r = await addToCollection(targetSlug, vocabulary, language);
      const skipped = r.skipped ? `, ${r.skipped} dup${r.skipped > 1 ? "s" : ""} skipped` : "";
      setMsg({ ok: true, text: `Added ${r.added}${skipped} · ${r.total} in folder` });
    } catch (e) {
      setMsg({ ok: false, text: e.message });
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateAndAdd() {
    const name = newName.trim();
    if (!name) return;
    setBusy(true);
    setMsg(null);
    try {
      const created = await createCollection(name);
      setSlug(created.slug);
      setCreating(false);
      setNewName("");
      await handleAdd(created.slug);
    } catch (e) {
      setMsg({ ok: false, text: e.message });
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap items-center gap-2">
        {creating ? (
          <>
            <input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleCreateAndAdd()}
              placeholder="New collection name…"
              className="field h-9 w-48 py-1"
              autoFocus
            />
            <button
              onClick={handleCreateAndAdd}
              disabled={busy || !newName.trim() || !vocabulary.length}
              className="btn-accent"
            >
              {busy && <span className="spinner" />}
              Create &amp; add {vocabulary.length}
            </button>
            {cols.length > 0 && (
              <button onClick={() => setCreating(false)} className="btn-ghost">
                Cancel
              </button>
            )}
          </>
        ) : (
          <>
            <select
              value={slug}
              onChange={(e) => {
                if (e.target.value === "__new__") {
                  setCreating(true);
                } else {
                  setSlug(e.target.value);
                }
              }}
              className="field h-9 w-48 py-1"
              aria-label="Choose a collection"
            >
              {cols.map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.name} ({c.count})
                </option>
              ))}
              <option value="__new__">＋ New collection…</option>
            </select>
            <button
              onClick={() => handleAdd(slug)}
              disabled={busy || !slug || !vocabulary.length}
              className="btn-accent"
            >
              {busy && <span className="spinner" />}
              Add {vocabulary.length} to folder
            </button>
          </>
        )}
      </div>
      {msg && (
        <span className={`text-xs ${msg.ok ? "text-accent" : "text-lang-ja"}`}>
          {msg.text}
        </span>
      )}
    </div>
  );
}
