import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  createCollection,
  createSmartCollection,
  deleteCollection,
  downloadBlob,
  exportAll,
  exportCollectionBundle,
  getCollection,
  importBundle,
  listCollections,
  poolPreview,
  removeFromCollection,
  updateSmartCollection,
} from "../api.js";
import { usePersistentState } from "../hooks/usePersistentState.js";

const LEVELS = ["N5", "N4", "N3", "N2", "N1"];
// The bundled JLPT seed decks — never offered as smart-pool sources.
const isSeedSlug = (slug) => /^jlpt-n[1-5]$/.test(slug);

// Folder browser: lists saved collections, opens one to review/curate its
// pooled vocabulary, builds self-updating "smart" collections that pool words by
// JLPT level across collections, and moves collections between machines running
// Yomi via import/export bundles.
export default function Collections() {
  const [cols, setCols] = useState([]);
  const [openSlug, setOpenSlug] = usePersistentState("lw.openCollection", "");
  const [detail, setDetail] = useState(null);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [levelFilter, setLevelFilter] = useState("ALL");

  // Transfer (import/export) state.
  const [includeStudy, setIncludeStudy] = usePersistentState(
    "lw.transferStudy",
    true
  );
  const [transferMsg, setTransferMsg] = useState(null);
  const importRef = useRef(null);

  // Smart-collection builder state (null when closed; "create" or a slug to edit).
  const [builder, setBuilder] = useState(null);
  const [smartName, setSmartName] = useState("");
  const [smartLevels, setSmartLevels] = useState([]);
  const [included, setIncluded] = useState(() => new Set());
  const [preview, setPreview] = useState(null);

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

  useEffect(() => {
    setLevelFilter("ALL");
  }, [openSlug]);

  // Collections a smart pool may draw from (not seeds, not other smart pools).
  const sourceCols = useMemo(
    () => cols.filter((c) => c.kind !== "smart" && !isSeedSlug(c.slug)),
    [cols]
  );
  const excludeList = useMemo(
    () => sourceCols.filter((c) => !included.has(c.slug)).map((c) => c.slug),
    [sourceCols, included]
  );

  // Live preview of how many words the current rule would pool.
  const levelsKey = smartLevels.join(",");
  const excludeKey = excludeList.join(",");
  useEffect(() => {
    if (!builder || smartLevels.length === 0) {
      setPreview(null);
      return;
    }
    let alive = true;
    poolPreview(smartLevels, excludeList)
      .then((p) => alive && setPreview(p))
      .catch(() => alive && setPreview(null));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [builder, levelsKey, excludeKey]);

  function openCreateBuilder() {
    setBuilder("create");
    setSmartName("");
    setSmartLevels([]);
    setIncluded(new Set(sourceCols.map((c) => c.slug))); // all included by default
  }

  function openEditBuilder(d) {
    setBuilder(d.slug);
    setSmartName(d.name);
    setSmartLevels(d.rule?.levels || []);
    const ex = new Set(d.rule?.exclude || []);
    setIncluded(new Set(sourceCols.filter((c) => !ex.has(c.slug)).map((c) => c.slug)));
  }

  function closeBuilder() {
    setBuilder(null);
    setPreview(null);
  }

  function toggleLevel(lv) {
    setSmartLevels((cur) =>
      cur.includes(lv) ? cur.filter((x) => x !== lv) : [...cur, lv]
    );
  }

  function toggleSource(slug) {
    setIncluded((cur) => {
      const next = new Set(cur);
      next.has(slug) ? next.delete(slug) : next.add(slug);
      return next;
    });
  }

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

  async function handleSaveSmart() {
    const name = smartName.trim();
    if (!name || smartLevels.length === 0) return;
    setError(null);
    try {
      const saved =
        builder === "create"
          ? await createSmartCollection(name, smartLevels, excludeList)
          : await updateSmartCollection(builder, smartLevels, excludeList);
      closeBuilder();
      setOpenSlug(saved.slug);
    } catch (e) {
      setError(e.message);
    }
  }

  async function handleExportOne() {
    if (!detail) return;
    setBusy(true);
    setError(null);
    try {
      const blob = await exportCollectionBundle(detail.slug, includeStudy);
      downloadBlob(blob, `${detail.slug}.yomi.json`);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleExportAll() {
    setBusy(true);
    setError(null);
    setTransferMsg(null);
    try {
      const blob = await exportAll(includeStudy);
      const today = new Date().toISOString().slice(0, 10);
      downloadBlob(blob, `yomi-backup-${today}.json`);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleImportFile(file) {
    if (!file) return;
    setBusy(true);
    setError(null);
    setTransferMsg(null);
    try {
      const bundle = JSON.parse(await file.text());
      const r = await importBundle(bundle, includeStudy);
      const parts = [];
      if (r.collections_added) parts.push(`${r.collections_added} new`);
      if (r.collections_merged) parts.push(`${r.collections_merged} merged`);
      const study = r.study_restored
        ? `; study restored for ${r.study_restored}`
        : "";
      setTransferMsg(
        `Imported ${parts.join(", ") || "0 collections"} · ` +
          `${r.items_added} word${r.items_added === 1 ? "" : "s"} added${study}.`
      );
    } catch (e) {
      setError(
        e instanceof SyntaxError ? "That file isn't a valid Yomi backup." : e.message
      );
    } finally {
      setBusy(false);
      if (importRef.current) importRef.current.value = "";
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

  const isSmart = detail?.kind === "smart";
  const items = detail?.items || [];
  const filteredItems =
    levelFilter === "ALL"
      ? items
      : items.filter((v) => (v.level || "") === levelFilter);
  const levelsInView = LEVELS.filter((lv) => items.some((v) => v.level === lv));

  return (
    <div className="space-y-4">
      {/* New collection + smart builder toggle */}
      <div className="flex flex-wrap items-center gap-2">
        <input
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleCreate()}
          placeholder="New collection name…"
          className="field h-9 min-w-0 flex-1 py-1"
        />
        <button
          onClick={handleCreate}
          disabled={!newName.trim()}
          className="btn-accent"
        >
          Create
        </button>
        <button
          onClick={() => (builder ? closeBuilder() : openCreateBuilder())}
          className="btn-ghost"
          title="Pool words by JLPT level across collections"
        >
          {builder ? "Close" : "✨ Smart collection"}
        </button>
      </div>

      {/* Transfer bar — move collections to another computer running Yomi */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-border bg-surface-2 px-3 py-2 text-sm">
        <span className="font-medium text-muted">Transfer</span>
        <label className="flex cursor-pointer items-center gap-1.5 text-muted">
          <input
            type="checkbox"
            checked={includeStudy}
            onChange={(e) => setIncludeStudy(e.target.checked)}
            className="h-4 w-4 accent-accent"
          />
          Include study progress
        </label>
        <div className="flex-1" />
        <button
          onClick={handleExportAll}
          disabled={busy || cols.length === 0}
          className="btn-ghost"
          title="Download all collections as one backup file"
        >
          Export all
        </button>
        <button
          onClick={() => importRef.current?.click()}
          disabled={busy}
          className="btn-ghost"
          title="Import a Yomi backup from another computer"
        >
          Import…
        </button>
        <input
          ref={importRef}
          type="file"
          accept=".json,application/json"
          className="hidden"
          onChange={(e) => handleImportFile(e.target.files?.[0])}
        />
      </div>

      {transferMsg && (
        <p className="rounded-lg border border-accent bg-accent-soft px-3 py-2 text-sm text-fg">
          {transferMsg}
        </p>
      )}

      {/* Smart-collection builder */}
      {builder && (
        <div className="card space-y-3 p-4">
          <div className="flex items-center justify-between">
            <h3 className="font-display text-sm font-semibold text-fg">
              {builder === "create" ? "New smart collection" : `Edit rule · ${smartName}`}
            </h3>
            <span className="text-xs text-muted">
              Self-updating · pools words by level
            </span>
          </div>

          {builder === "create" && (
            <input
              value={smartName}
              onChange={(e) => setSmartName(e.target.value)}
              placeholder="Name (e.g. “N2 pool”)…"
              className="field h-9 w-full py-1"
            />
          )}

          <div>
            <p className="label mb-1.5">JLPT levels</p>
            <div className="flex flex-wrap gap-1.5">
              {LEVELS.map((lv) => {
                const on = smartLevels.includes(lv);
                return (
                  <button
                    key={lv}
                    onClick={() => toggleLevel(lv)}
                    aria-pressed={on}
                    className={`num rounded-lg border px-3 py-1 text-sm transition ${
                      on
                        ? "border-accent bg-accent-soft text-fg"
                        : "border-border bg-surface text-muted hover:border-border-strong hover:text-fg"
                    }`}
                  >
                    {lv}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <p className="label mb-1.5">
              Source collections{" "}
              <span className="font-normal normal-case text-muted">
                (all included by default; seed JLPT decks excluded)
              </span>
            </p>
            {sourceCols.length === 0 ? (
              <p className="text-sm text-muted">
                No eligible collections yet — analyze some text and save words first.
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {sourceCols.map((c) => {
                  const on = included.has(c.slug);
                  return (
                    <button
                      key={c.slug}
                      onClick={() => toggleSource(c.slug)}
                      aria-pressed={on}
                      className={`rounded-lg border px-2.5 py-1 text-sm transition ${
                        on
                          ? "border-accent bg-accent-soft text-fg"
                          : "border-border bg-surface text-muted line-through hover:text-fg"
                      }`}
                    >
                      {c.name}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
            <p className="text-sm text-muted">
              {smartLevels.length === 0 ? (
                "Pick at least one level."
              ) : preview ? (
                <>
                  ≈ <span className="num text-fg">{preview.count}</span> word
                  {preview.count === 1 ? "" : "s"} from{" "}
                  <span className="num text-fg">
                    {preview.by_source.filter((s) => s.count > 0).length}
                  </span>{" "}
                  collection
                  {preview.by_source.filter((s) => s.count > 0).length === 1
                    ? ""
                    : "s"}
                </>
              ) : (
                "…"
              )}
            </p>
            <button
              onClick={handleSaveSmart}
              disabled={!smartName.trim() || smartLevels.length === 0}
              className="btn-accent"
            >
              {builder === "create" ? "Create smart collection" : "Save rule"}
            </button>
          </div>
        </div>
      )}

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
                  className={`flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-2 text-left text-sm transition duration-150 ease-out ${
                    c.slug === openSlug
                      ? "border-accent bg-accent-soft text-fg shadow-sm"
                      : "border-border bg-surface text-muted hover:border-border-strong hover:bg-surface-2 hover:text-fg"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-1.5">
                    {c.kind === "smart" && (
                      <span
                        className="shrink-0 text-accent"
                        title="Smart collection (auto-updates)"
                      >
                        ✨
                      </span>
                    )}
                    <span className="min-w-0 truncate font-medium">{c.name}</span>
                  </span>
                  <span className="num shrink-0 text-xs text-muted">{c.count}</span>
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
                      {isSmart && <span className="text-accent">✨ </span>}
                      {detail.name}
                    </h3>
                    <span className="text-sm text-muted">
                      <span className="num">{items.length}</span> word
                      {items.length === 1 ? "" : "s"}
                    </span>
                  </div>
                  <div className="flex gap-2">
                    {isSmart && (
                      <button
                        onClick={() => openEditBuilder(detail)}
                        className="btn-ghost"
                        title="Edit the pooling rule"
                      >
                        Edit rule
                      </button>
                    )}
                    <button
                      onClick={handleExportOne}
                      disabled={busy || !items.length}
                      className="btn-ghost"
                      title="Download this collection as a Yomi bundle"
                    >
                      {busy && <span className="spinner" />}
                      Export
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

                {isSmart && (
                  <p className="rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs text-muted">
                    Auto-updating pool ·{" "}
                    <span className="num text-fg">
                      {(detail.rule?.levels || []).join(" · ") || "no levels"}
                    </span>{" "}
                    · from all collections except the JLPT seed decks
                    {(detail.rule?.exclude || []).length
                      ? ` and ${detail.rule.exclude.length} excluded`
                      : ""}
                    . New collections' matching words are added automatically.
                  </p>
                )}

                {/* Level filter */}
                {levelsInView.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {["ALL", ...levelsInView].map((lv) => {
                      const on = levelFilter === lv;
                      return (
                        <button
                          key={lv}
                          onClick={() => setLevelFilter(lv)}
                          className={`rounded-lg border px-2.5 py-0.5 text-xs transition ${
                            on
                              ? "border-accent bg-accent-soft text-fg"
                              : "border-border bg-surface text-muted hover:text-fg"
                          }`}
                        >
                          {lv === "ALL" ? "All" : <span className="num">{lv}</span>}
                        </button>
                      );
                    })}
                  </div>
                )}

                {items.length === 0 ? (
                  <p className="rounded-xl border border-border bg-surface-2 px-3 py-6 text-center text-sm text-muted">
                    {isSmart
                      ? "No words match this rule yet. Save words at these levels, or adjust the rule."
                      : "This collection is empty."}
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
                          {!isSmart && <th className="w-10 px-3 py-2" />}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {filteredItems.map((v, i) => (
                          <tr
                            key={`${v.term}-${i}`}
                            className="group bg-surface transition-colors hover:bg-surface-2"
                          >
                            <td className="px-3 py-2 font-medium text-fg">
                              {v.term}
                            </td>
                            <td className="px-3 py-2 text-accent">
                              {v.reading || "—"}
                            </td>
                            <td className="px-3 py-2 text-muted">{v.meaning_en}</td>
                            <td className="px-3 py-2 text-xs text-muted">
                              {v.level || "—"}
                            </td>
                            {!isSmart && (
                              <td className="px-3 py-2 text-right">
                                <button
                                  onClick={() =>
                                    removeFromCollection(
                                      detail.slug,
                                      v.term,
                                      v.reading
                                    )
                                  }
                                  className="rounded-md px-1.5 text-muted opacity-0 transition hover:text-lang-ja focus-visible:opacity-100 group-hover:opacity-100"
                                  title={`Remove ${v.term}`}
                                  aria-label={`Remove ${v.term}`}
                                >
                                  ✕
                                </button>
                              </td>
                            )}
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
