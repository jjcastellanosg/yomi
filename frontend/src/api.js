// Thin client for the local FastAPI backend. All calls go through the Vite
// dev proxy (/api → http://localhost:8000), so no base URL is needed in dev.

async function asJson(res) {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function health() {
  return asJson(await fetch("/api/health"));
}

export async function ocrFile(file, languages) {
  const form = new FormData();
  form.append("file", file);
  if (languages) form.append("languages", languages);
  return asJson(await fetch("/api/ocr", { method: "POST", body: form }));
}

export async function youtubeTranscript(url, language) {
  const body = { url };
  if (language) body.languages = [language];
  return asJson(
    await fetch("/api/youtube", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
  );
}

export async function analyzeVocab(text, maxVocab, lyrics = false) {
  const body = { text };
  if (maxVocab) body.max_vocab = maxVocab;
  if (lyrics) body.lyrics = true;
  return asJson(
    await fetch("/api/analyze-vocab", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
  );
}

export async function translate(text) {
  return asJson(
    await fetch("/api/translate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    })
  );
}

async function asBlob(res) {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.blob();
}

// Triggers a browser download of a Blob with the given filename.
export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

// --- Collections (folder-style vocabulary lists) ---------------------------
// Mutations fire a "yomi:collections" window event so open views can refresh.
function collectionsChanged() {
  window.dispatchEvent(new Event("yomi:collections"));
}

export async function listCollections() {
  return asJson(await fetch("/api/collections"));
}

export async function createCollection(name) {
  const out = await asJson(
    await fetch("/api/collections", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    })
  );
  collectionsChanged();
  return out;
}

export async function getCollection(slug) {
  return asJson(await fetch(`/api/collections/${encodeURIComponent(slug)}`));
}

// --- Smart (level-pooled, self-updating) collections -----------------------
export async function createSmartCollection(name, levels, exclude = []) {
  const out = await asJson(
    await fetch("/api/collections/smart", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, levels, exclude }),
    })
  );
  collectionsChanged();
  return out;
}

export async function updateSmartCollection(slug, levels, exclude = []) {
  const out = await asJson(
    await fetch(`/api/collections/${encodeURIComponent(slug)}/smart`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ levels, exclude }),
    })
  );
  collectionsChanged();
  return out;
}

export async function poolPreview(levels, exclude = []) {
  return asJson(
    await fetch("/api/collections/smart/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ levels, exclude }),
    })
  );
}

export async function addToCollection(slug, vocabulary, language) {
  const out = await asJson(
    await fetch(`/api/collections/${encodeURIComponent(slug)}/items`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ vocabulary, language }),
    })
  );
  collectionsChanged();
  return out;
}

export async function removeFromCollection(slug, term, reading) {
  const out = await asJson(
    await fetch(`/api/collections/${encodeURIComponent(slug)}/remove`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ term, reading }),
    })
  );
  collectionsChanged();
  return out;
}

export async function deleteCollection(slug) {
  const out = await asJson(
    await fetch(`/api/collections/${encodeURIComponent(slug)}`, {
      method: "DELETE",
    })
  );
  collectionsChanged();
  return out;
}

// --- Transfer: move collections between machines running Yomi ---------------
export async function exportAll(includeStudy = false) {
  const q = new URLSearchParams({ include_study: String(includeStudy) });
  return asBlob(await fetch(`/api/export?${q}`));
}

export async function exportCollectionBundle(slug, includeStudy = false) {
  const q = new URLSearchParams({ include_study: String(includeStudy) });
  return asBlob(
    await fetch(`/api/collections/${encodeURIComponent(slug)}/export?${q}`)
  );
}

export async function importBundle(bundle, restoreStudy = false) {
  const out = await asJson(
    await fetch("/api/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ bundle, restore_study: restoreStudy }),
    })
  );
  collectionsChanged();
  return out;
}

export async function seedJlptDecks() {
  const out = await asJson(
    await fetch("/api/collections/seed-jlpt", { method: "POST" })
  );
  collectionsChanged();
  return out;
}

// --- Study (Leitner spaced repetition) -------------------------------------
export async function studyQueue(slug, { limit = 20, newLimit = 15 } = {}) {
  const q = new URLSearchParams({ limit: String(limit), new_limit: String(newLimit) });
  return asJson(
    await fetch(`/api/study/${encodeURIComponent(slug)}/queue?${q}`)
  );
}

export async function studyReview(slug, term, reading, result) {
  return asJson(
    await fetch(`/api/study/${encodeURIComponent(slug)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ term, reading, result }),
    })
  );
}

export async function studyStats(slug) {
  return asJson(await fetch(`/api/study/${encodeURIComponent(slug)}/stats`));
}

export async function studyReset(slug) {
  return asJson(
    await fetch(`/api/study/${encodeURIComponent(slug)}/reset`, { method: "POST" })
  );
}
