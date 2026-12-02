import { useCallback, useEffect, useState } from "react";
import {
  createCollection,
  deleteCollection,
  downloadBlob,
  exportCollection,
  getCollection,
  listCollections,
  removeFromCollection,
} from "../api.js";
import { usePersistentState } from "../hooks/usePersistentState.js";

// Folder browser: lists saved collections, opens one to review/curate its
// pooled vocabulary, and exports the whole collection to Anki or CSV.
export default function Collections() {
  const [cols, setCols] = useState([]);
  const [openSlug, setOpenSlug] = usePersistentState("lw.openCollection", "");
  const [detail, setDetail] = useState(null);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const refreshList = useCallback(async () => {
    try {
      setCols(await listCollections());
    } catch (e) {
      setError(e.message);
    }
  }, []);

  const refreshDetail = useCallback(async (slug) => {
    if (!slug) {
      setDetail(null);
      return;
    }
    try {
      setDetail(await getCollection(slug));
    } catch {
      setDetail(null); // likely deleted
    }
  }, []);

  useEffect(() => {
    refreshList();
    const on = () => refreshList();
    window.addEventListener("yomi:collections", on);
    return () => window.removeEventListener("yomi:collections", on);
  }, [refreshList]);

  useEffect(() => {
    refreshDetail(openSlug);
    const on = () => refreshDetail(openSlug);
    window.addEventListener("yomi:collections", on);
    return () => window.removeEventListener("yomi:collections", on);
  }, [openSlug, refreshDetail]);

  async function handleCreate() {
    const name = newName.trim();
    if (!name) return;
    try {
      const created = await createCollection(name);
      setNewName("");
      setOpenSlug(created.slug);
    } catch (e) {
      setError(e.message);
    }
  }

  async function handleExport(fmt) {
    if (!detail) return;
    setBusy(true);
    setError(null);
    try {
      const blob = await exportCollection(detail.slug, fmt);
      downloadBlob(blob, `${detail.slug}.${fmt === "csv" ? "csv" : "apkg"}`);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteCollection() {
    if (!detail) return;
    if (!window.confirm(`Delete collection "${detail.name}" and all its items?`))
      return;
    try {
      await deleteCollection(detail.slug);
      setOpenSlug("");
    } catch (e) {
      setError(e.message);
    }
  }

  const items = detail?.items || [];

  return (
    <div className="space-y-4">
      {/* New collection */}
      <div className="flex items-center gap-2">
        <input
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleCreate()}
          placeholder="New collection name…"
          className="field h-9 flex-1 py-1"
        />
        <button
          onClick={handleCreate}
          disabled={!newName.trim()}
          className="btn-accent"
        >
          Create
        </button>
      </div>

      {error && <p className="text-sm text-lang-ja">{error}</p>}

      {cols.length === 0 ? (
        <p className="rounded-xl border border-border bg-surface-2 px-3 py-8 text-center text-sm text-muted">
          No collections yet. Analyze a document, keep the words you want, then
          “Add to folder” — or create one above.
        </p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-[minmax(0,13rem)_1fr]">
          {/* Folder list */}
          <ul className="space-y-1.5">
            {cols.map((c) => (
              <li key={c.slug}>
                <button
                  onClick={() => setOpenSlug(c.slug)}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-sm transition-colors ${
                    c.slug === openSlug
                      ? "border-accent bg-accent-soft text-fg"
                      : "border-border bg-surface text-muted hover:text-fg"
                  }`}
                >
                  <span className="min-w-0 truncate font-medium">{c.name}</span>
                  <span className="shrink-0 tabular-nums text-xs text-muted">
                    {c.count}
                  </span>
                </button>
              </li>
            ))}
          </ul>

          {/* Open collection */}
          <div className="min-w-0">
            {!detail ? (
              <p className="rounded-xl border border-border bg-surface-2 px-3 py-8 text-center text-sm text-muted">
                Select a collection to view its words.
              </p>
            ) : (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <h3 className="font-display text-base font-semibold text-fg">
                      {detail.name}
                    </h3>
                    <span className="text-sm text-muted tabular-nums">
                      {items.length} word{items.length === 1 ? "" : "s"}
                    </span>
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={() => handleExport("apkg")}
                      disabled={busy || !items.length}
                      className="btn-accent"
                    >
                      {busy && <span className="spinner" />}
                      Export to Anki
                    </button>
                    <button
                      onClick={() => handleExport("csv")}
                      disabled={busy || !items.length}
                      className="btn-ghost"
                    >
                      CSV
                    </button>
                    <button
                      onClick={handleDeleteCollection}
                      className="btn-ghost text-lang-ja"
                      title="Delete this collection"
                    >
                      Delete
                    </button>
                  </div>
                </div>

                {items.length === 0 ? (
                  <p className="rounded-xl border border-border bg-surface-2 px-3 py-6 text-center text-sm text-muted">
                    This collection is empty.
                  </p>
                ) : (
                  <div className="overflow-x-auto rounded-xl border border-border">
                    <table className="min-w-full text-left text-sm">
                      <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
                        <tr>
                          <th className="px-3 py-2 font-semibold">Term</th>
                          <th className="px-3 py-2 font-semibold">Reading</th>
                          <th className="px-3 py-2 font-semibold">EN</th>
                          <th className="px-3 py-2 font-semibold">Level</th>
                          <th className="w-10 px-3 py-2" />
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {items.map((v, i) => (
                          <tr key={`${v.term}-${i}`} className="bg-surface">
                            <td className="px-3 py-2 font-medium text-fg">
                              {v.term}
                            </td>
                            <td className="px-3 py-2 text-accent">
                              {v.reading || "—"}
                            </td>
                            <td className="px-3 py-2 text-muted">
                              {v.meaning_en}
                            </td>
                            <td className="px-3 py-2 text-xs text-muted">
                              {v.level || "—"}
                            </td>
                            <td className="px-3 py-2">
                              <button
                                onClick={() =>
                                  removeFromCollection(
                                    detail.slug,
                                    v.term,
                                    v.reading
                                  )
                                }
                                className="text-muted hover:text-lang-ja"
                                title={`Remove ${v.term}`}
                                aria-label={`Remove ${v.term}`}
                              >
                                ✕
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
