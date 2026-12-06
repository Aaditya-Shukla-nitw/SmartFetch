// NextGenFS Modular Desktop GUI Controller

const state = {
  results: [],
  selectedIndex: -1,
  roots: [],
  statusTimer: null,
};

const el = {
  navItems: document.querySelectorAll(".nav-item[data-view]"),
  views: document.querySelectorAll(".view"),
  statusDot: document.getElementById("statusDot"),
  statusTitle: document.getElementById("statusTitle"),
  statusMeta: document.getElementById("statusMeta"),
  statusCurrent: document.getElementById("statusCurrent"),

  searchForm: document.getElementById("searchForm"),
  searchInput: document.getElementById("searchInput"),
  clearBtn: document.getElementById("clearBtn"),
  folderFilter: document.getElementById("folderFilter"),
  limitSelect: document.getElementById("limitSelect"),
  searchSummary: document.getElementById("searchSummary"),
  resultsList: document.getElementById("resultsList"),
  emptyState: document.getElementById("emptyState"),
  goFoldersBtn: document.getElementById("goFoldersBtn"),

  previewEmpty: document.getElementById("previewEmpty"),
  previewContent: document.getElementById("previewContent"),
  previewImage: document.getElementById("previewImage"),
  topMatchBadge: document.getElementById("topMatchBadge"),
  previewFilename: document.getElementById("previewFilename"),
  previewScore: document.getElementById("previewScore"),
  previewPath: document.getElementById("previewPath"),
  previewMeta: document.getElementById("previewMeta"),
  btnOpenFile: document.getElementById("btnOpenFile"),
  btnRevealFile: document.getElementById("btnRevealFile"),
  btnCopyPath: document.getElementById("btnCopyPath"),

  btnBrowseFolder: document.getElementById("btnBrowseFolder"),
  btnReindexAll: document.getElementById("btnReindexAll"),
  manualFolderForm: document.getElementById("manualFolderForm"),
  manualFolderInput: document.getElementById("manualFolderInput"),
  recursiveCheck: document.getElementById("recursiveCheck"),
  rootsList: document.getElementById("rootsList"),
  vfolderForm: document.getElementById("vfolderForm"),
  vfNameInput: document.getElementById("vfNameInput"),
  vfQueryInput: document.getElementById("vfQueryInput"),
  vfTopKSelect: document.getElementById("vfTopKSelect"),
  vfoldersList: document.getElementById("vfoldersList"),
  docSearchForm: document.getElementById("docSearchForm"),
  docSearchInput: document.getElementById("docSearchInput"),
  docStatusSummary: document.getElementById("docStatusSummary"),
  docMetricDocs: document.getElementById("docMetricDocs"),
  docMetricChunks: document.getElementById("docMetricChunks"),
  docMetricOcr: document.getElementById("docMetricOcr"),
  docStateDot: document.getElementById("docStateDot"),
  docStateText: document.getElementById("docStateText"),
  btnAddDocFolder: document.getElementById("btnAddDocFolder"),
  docFoldersBar: document.getElementById("docFoldersBar"),
  docEmptyState: document.getElementById("docEmptyState"),
  docResultsList: document.getElementById("docResultsList"),
  docReaderPlaceholder: document.getElementById("docReaderPlaceholder"),
  docReaderContent: document.getElementById("docReaderContent"),
  docReaderBadge: document.getElementById("docReaderBadge"),
  docReaderPages: document.getElementById("docReaderPages"),
  docViewToggle: document.getElementById("docViewToggle"),
  btnDocModePreview: document.getElementById("btnDocModePreview"),
  btnDocModeText: document.getElementById("btnDocModeText"),
  docPreviewStage: document.getElementById("docPreviewStage"),
  docPreviewImg: document.getElementById("docPreviewImg"),
  docPager: document.getElementById("docPager"),
  btnDocPrevPage: document.getElementById("btnDocPrevPage"),
  btnDocNextPage: document.getElementById("btnDocNextPage"),
  docPagerLabel: document.getElementById("docPagerLabel"),
  docReaderBox: document.getElementById("docReaderBox"),
  docReaderText: document.getElementById("docReaderText"),
  docReaderFilename: document.getElementById("docReaderFilename"),
  docReaderPath: document.getElementById("docReaderPath"),
  docReaderMeta: document.getElementById("docReaderMeta"),
  btnOpenDoc: document.getElementById("btnOpenDoc"),
  btnRevealDoc: document.getElementById("btnRevealDoc"),
  btnCopyDocPath: document.getElementById("btnCopyDocPath"),
  toast: document.getElementById("toast"),
};

function showToast(message) {
  el.toast.textContent = message;
  el.toast.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.toast.classList.add("hidden"), 2600);
}

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx++;
  }
  return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

function formatDate(mtimeNs) {
  if (!mtimeNs) return "";
  const d = new Date(mtimeNs / 1e6);
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function switchView(viewName) {
  el.navItems.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  el.views.forEach((v) => {
    v.classList.toggle("active", v.id === `view-${viewName}`);
  });
  if (viewName === "folders") {
    refreshStatusAndRoots();
  } else if (viewName === "collections") {
    refreshVirtualFolders();
  } else if (viewName === "docs") {
    refreshDocsStatus();
  }
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json();
}

// --- Status & Roots ---

async function refreshStatusAndRoots() {
  try {
    const status = await apiJson("/api/status");
    const busy = status.queued > 0 || Boolean(status.current_file);
    const searchReady = status.search_ready !== false;

    if (busy) {
      el.statusDot.className = "status-dot busy";
      el.statusTitle.textContent = `Indexing (${status.queued} queued)`;
    } else if (!searchReady) {
      el.statusDot.className = "status-dot busy";
      el.statusTitle.textContent = "Loading Search Model...";
    } else {
      el.statusDot.className = "status-dot idle";
      el.statusTitle.textContent = "Search Ready";
    }
    const imgCount = status.total_indexed_files;
    state.lastImageCount = imgCount;
    updateSidebarMeta();

    if (!searchReady && !el.searchSummary.textContent) {
      el.searchSummary.textContent = "Warming up search model...";
    } else if (searchReady && el.searchSummary.textContent === "Warming up search model...") {
      el.searchSummary.textContent = "Search ready";
    }

    if (status.current_file) {
      const name = status.current_file.split(/[\\/]/).pop();
      el.statusCurrent.textContent = `Processing: ${name}`;
      el.statusCurrent.classList.remove("hidden");
    } else {
      el.statusCurrent.classList.add("hidden");
    }

    state.roots = status.watched_roots || [];
    renderRoots();
    renderFolderFilter();

    // Poll fast while indexing or loading search model, slower once ready
    clearTimeout(state.statusTimer);
    state.statusTimer = setTimeout(refreshStatusAndRoots, (busy || !searchReady) ? 800 : 5000);
  } catch {
    el.statusTitle.textContent = "Backend Offline";
    el.statusDot.className = "status-dot";
  }
}

function renderFolderFilter() {
  const currentVal = el.folderFilter.value;
  el.folderFilter.innerHTML = `<option value="">All Indexed Folders</option>`;
  for (const r of state.roots) {
    const opt = document.createElement("option");
    opt.value = r.path;
    opt.textContent = r.path;
    el.folderFilter.appendChild(opt);
  }
  if ([...el.folderFilter.options].some((o) => o.value === currentVal)) {
    el.folderFilter.value = currentVal;
  }
}

function renderRoots() {
  if (!state.roots.length) {
    el.rootsList.innerHTML = `<div class="empty-state compact">No folders added yet. Click <strong>+ Browse &amp; Add Folder</strong> to begin.</div>`;
    return;
  }
  el.rootsList.innerHTML = "";
  for (const r of state.roots) {
    const card = document.createElement("div");
    card.className = "root-card";

    const info = document.createElement("div");
    const pathEl = document.createElement("div");
    pathEl.className = "root-path";
    pathEl.textContent = r.path;
    const metaEl = document.createElement("div");
    metaEl.className = "root-meta";
    metaEl.textContent = r.recursive ? "Watching folder & subfolders" : "Watching top folder only";
    info.append(pathEl, metaEl);

    const removeBtn = document.createElement("button");
    removeBtn.className = "btn-danger";
    removeBtn.textContent = "Remove";
    removeBtn.addEventListener("click", () => removeRoot(r.id, r.path));

    card.append(info, removeBtn);
    el.rootsList.appendChild(card);
  }
}

async function addFolder(folderPath) {
  if (!folderPath || !folderPath.trim()) return;
  try {
    const res = await apiJson("/api/roots", {
      method: "POST",
      body: JSON.stringify({
        path: folderPath.trim(),
        recursive: el.recursiveCheck.checked,
        index_immediately: false,
      }),
    });
    showToast(`Added folder (${res.queued_files} images queued for indexing)`);
    el.manualFolderInput.value = "";
    refreshStatusAndRoots();
  } catch (err) {
    showToast(`Error: ${err.message}`);
  }
}

async function removeRoot(rootId, folderPath) {
  const purge = confirm(
    `Remove "${folderPath}" from watched folders?\n\nClick OK to also remove its indexed entries from the database.`
  );
  try {
    await apiJson(`/api/roots/${rootId}?purge_files=${purge ? "true" : "false"}`, {
      method: "DELETE",
    });
    showToast("Folder removed");
    refreshStatusAndRoots();
  } catch (err) {
    showToast(`Error: ${err.message}`);
  }
}

// --- Search & Previews ---

async function runSearch(e) {
  if (e) e.preventDefault();
  const q = el.searchInput.value.trim();
  if (!q) return;

  el.searchSummary.textContent = "Searching...";
  const t0 = performance.now();
  try {
    const payload = {
      query: q,
      limit: Number(el.limitSelect.value) || 12,
    };
    if (el.folderFilter.value) {
      payload.path_prefix = el.folderFilter.value;
    }

    const data = await apiJson("/api/search", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const ms = (performance.now() - t0).toFixed(0);
    state.results = data.results || [];
    el.searchSummary.textContent = `${state.results.length} matches in ${ms} ms`;

    renderResults();
    if (state.results.length > 0) {
      selectResult(0);
    } else {
      clearPreview();
    }
  } catch (err) {
    el.searchSummary.textContent = "";
    showToast(`Search failed: ${err.message}`);
  }
}

function renderResults() {
  el.resultsList.innerHTML = "";
  if (!state.results.length) {
    el.resultsList.innerHTML = `
      <div class="empty-state">
        <div class="empty-icon">🔎</div>
        <h3>No indexed images found</h3>
        <p>Make sure you have added at least one folder in <strong>Folders &amp; Indexing</strong>.</p>
      </div>`;
    return;
  }

  state.results.forEach((hit, idx) => {
    const row = document.createElement("div");
    row.className = "result-item";
    row.dataset.index = String(idx);

    const img = document.createElement("img");
    img.className = "result-thumb";
    img.loading = "lazy";
    img.src = `/api/files/${hit.file_id}/thumbnail?size=160`;
    img.alt = hit.filename;

    const info = document.createElement("div");
    info.className = "result-info";
    const nameEl = document.createElement("div");
    nameEl.className = "result-name";
    nameEl.textContent = hit.filename;
    const pathEl = document.createElement("div");
    pathEl.className = "result-path";
    pathEl.textContent = hit.path;
    info.append(nameEl, pathEl);

    const badge = document.createElement("span");
    badge.className = "result-rank-badge";
    badge.textContent = `#${idx + 1} · ${hit.similarity.toFixed(3)}`;

    row.append(img, info, badge);
    row.addEventListener("click", () => selectResult(idx));
    el.resultsList.appendChild(row);
  });
}

function clearPreview() {
  state.selectedIndex = -1;
  el.previewContent.classList.add("hidden");
  el.previewEmpty.classList.remove("hidden");
}

function selectResult(idx) {
  if (idx < 0 || idx >= state.results.length) return;
  state.selectedIndex = idx;

  const items = el.resultsList.querySelectorAll(".result-item");
  items.forEach((item, i) => {
    const active = i === idx;
    item.classList.toggle("selected", active);
    if (active) {
      item.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  });

  const hit = state.results[idx];
  el.previewEmpty.classList.add("hidden");
  el.previewContent.classList.remove("hidden");
  el.topMatchBadge.classList.toggle("hidden", idx !== 0);

  el.previewImage.src = `/api/files/${hit.file_id}/image`;
  el.previewFilename.textContent = hit.filename;
  el.previewScore.textContent = `Similarity ${hit.similarity.toFixed(4)}`;
  el.previewPath.textContent = hit.path;
  el.previewMeta.textContent = `${formatBytes(hit.size_bytes)}  •  Modified ${formatDate(hit.mtime_ns)}`;
}

// --- Event Wiring ---

el.navItems.forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});

el.goFoldersBtn.addEventListener("click", () => switchView("folders"));
el.searchForm.addEventListener("submit", runSearch);
el.folderFilter.addEventListener("change", () => {
  if (el.searchInput.value.trim()) runSearch();
});
el.limitSelect.addEventListener("change", () => {
  if (el.searchInput.value.trim()) runSearch();
});

el.searchInput.addEventListener("input", () => {
  el.clearBtn.classList.toggle("hidden", !el.searchInput.value);
});

el.clearBtn.addEventListener("click", () => {
  el.searchInput.value = "";
  el.clearBtn.classList.add("hidden");
  el.searchInput.focus();
});

document.addEventListener("keydown", (e) => {
  if (!state.results.length) return;
  if (e.key === "ArrowDown") {
    e.preventDefault();
    selectResult(Math.min(state.results.length - 1, state.selectedIndex + 1));
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    selectResult(Math.max(0, state.selectedIndex - 1));
  }
});

el.btnOpenFile.addEventListener("click", async () => {
  const hit = state.results[state.selectedIndex];
  if (!hit) return;
  await apiJson(`/api/files/${hit.file_id}/open`, { method: "POST" });
});

el.btnRevealFile.addEventListener("click", async () => {
  const hit = state.results[state.selectedIndex];
  if (!hit) return;
  await apiJson(`/api/files/${hit.file_id}/reveal`, { method: "POST" });
});

el.btnCopyPath.addEventListener("click", async () => {
  const hit = state.results[state.selectedIndex];
  if (!hit) return;
  await navigator.clipboard.writeText(hit.path);
  showToast("Path copied to clipboard");
});

el.btnBrowseFolder.addEventListener("click", async () => {
  try {
    const res = await apiJson("/api/dialog/pick-folder", { method: "POST" });
    if (res.path) {
      await addFolder(res.path);
    }
  } catch (err) {
    showToast(`Folder picker error: ${err.message}`);
  }
});

el.manualFolderForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  await addFolder(el.manualFolderInput.value);
});

el.btnReindexAll.addEventListener("click", async () => {
  showToast("Re-syncing watched folders...");
  try {
    const res = await apiJson("/api/reindex", { method: "POST" });
    const s = res.summary || {};
    showToast(`Sync complete: ${s.indexed || 0} new, ${s.moved || 0} moved, ${s.deleted || 0} removed`);
    refreshStatusAndRoots();
  } catch (err) {
    showToast(`Re-sync failed: ${err.message}`);
  }
});

// --- Saved Collections ---

async function refreshVirtualFolders() {
  try {
    const folders = await apiJson("/api/vfolders");
    if (!folders.length) {
      el.vfoldersList.innerHTML = `<div class="empty-state compact">No saved collections yet. Create one above to pin a live visual search.</div>`;
      return;
    }
    el.vfoldersList.innerHTML = "";
    for (const vf of folders) {
      const card = document.createElement("div");
      card.className = "root-card";

      const info = document.createElement("div");
      const nameEl = document.createElement("div");
      nameEl.className = "root-path";
      nameEl.textContent = vf.name;
      const metaEl = document.createElement("div");
      metaEl.className = "root-meta";
      metaEl.textContent = `Query: "${vf.query}"  •  Top ${vf.top_k}`;
      info.append(nameEl, metaEl);

      const actions = document.createElement("div");
      actions.style.display = "flex";
      actions.style.gap = "8px";

      const openBtn = document.createElement("button");
      openBtn.className = "btn-secondary";
      openBtn.textContent = "View Photos";
      openBtn.addEventListener("click", () => {
        el.searchInput.value = vf.query;
        el.clearBtn.classList.remove("hidden");
        switchView("search");
        runSearch();
      });

      const delBtn = document.createElement("button");
      delBtn.className = "btn-danger";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", async () => {
        await apiJson(`/api/vfolders/${vf.id}`, { method: "DELETE" });
        showToast(`Deleted collection "${vf.name}"`);
        refreshVirtualFolders();
      });

      actions.append(openBtn, delBtn);
      card.append(info, actions);
      el.vfoldersList.appendChild(card);
    }
  } catch (err) {
    showToast(`Failed loading collections: ${err.message}`);
  }
}

el.vfolderForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const vf = await apiJson("/api/vfolders", {
      method: "POST",
      body: JSON.stringify({
        name: el.vfNameInput.value.trim(),
        query: el.vfQueryInput.value.trim(),
        top_k: Number(el.vfTopKSelect.value) || 25,
      }),
    });
    el.vfNameInput.value = "";
    el.vfQueryInput.value = "";
    showToast(`Saved collection "${vf.name}"`);
    refreshVirtualFolders();
  } catch (err) {
    showToast(`Error: ${err.message}`);
  }
});

// Initial load
const docState = {
  results: [],
  selectedIndex: -1,
  pollTimer: null,
  totalDocs: 0,
  currentPage: 1,
  pageCount: 1,
  viewMode: "preview", // "preview" | "text"
};

function updateSidebarMeta() {
  const imgs = state.lastImageCount ?? 0;
  const docs = docState.totalDocs ?? 0;
  el.statusMeta.textContent = `${imgs} images • ${docs} docs`;
}

refreshStatusAndRoots();
refreshDocsStatus();

// --- Separate Documents & OCR Workspace ---

async function refreshDocsStatus() {
  try {
    const st = await apiJson("/api/docs/status");
    docState.totalDocs = st.total_docs || 0;
    updateSidebarMeta();

    el.docMetricDocs.textContent = String(st.total_docs || 0);
    el.docMetricChunks.textContent = String(st.total_chunks || 0);
    el.docMetricOcr.textContent = st.ocr_available ? "WinRT OCR" : "Unavailable";

    if (st.indexing) {
      el.docStateDot.className = "status-dot busy";
      const progress = st.total_to_index ? `${st.processed}/${st.total_to_index}` : `${st.processed}`;
      el.docStateText.textContent = `Indexing ${progress}: ${st.current_file || "..."}`;
      if (!docState.pollTimer) {
        docState.pollTimer = setInterval(refreshDocsStatus, 1000);
      }
    } else {
      if (docState.pollTimer) {
        clearInterval(docState.pollTimer);
        docState.pollTimer = null;
      }
      el.docStateDot.className = "status-dot idle";
      el.docStateText.textContent = st.total_docs > 0 ? "Ready to Search" : "No Docs Yet";
    }

    const roots = st.doc_roots || [];
    if (!roots.length) {
      el.docFoldersBar.classList.add("hidden");
      el.docFoldersBar.innerHTML = "";
    } else {
      el.docFoldersBar.classList.remove("hidden");
      el.docFoldersBar.innerHTML = "";
      for (const r of roots) {
        const chip = document.createElement("span");
        chip.className = "doc-folder-chip";
        const label = document.createElement("span");
        label.textContent = `📁 ${r.path}`;
        const rm = document.createElement("button");
        rm.title = "Remove document folder";
        rm.textContent = "×";
        rm.addEventListener("click", async () => {
          await apiJson(`/api/docs/roots/${r.id}`, { method: "DELETE" });
          showToast("Removed document folder");
          refreshDocsStatus();
        });
        chip.append(label, rm);
        el.docFoldersBar.appendChild(chip);
      }
    }
  } catch (err) {
    el.docStatusSummary.textContent = `Docs status error: ${err.message}`;
  }
}

el.btnAddDocFolder.addEventListener("click", async () => {
  try {
    const res = await apiJson("/api/dialog/pick-folder", { method: "POST" });
    if (!res.path) return;
    await apiJson("/api/docs/roots", {
      method: "POST",
      body: JSON.stringify({ path: res.path, recursive: true, index_immediately: false }),
    });
    showToast(`Indexing documents in ${res.path}...`);
    refreshDocsStatus();
  } catch (err) {
    showToast(`Could not add doc folder: ${err.message}`);
  }
});

async function runDocSearch() {
  const q = el.docSearchInput.value.trim();
  if (!q) return;
  el.docStatusSummary.textContent = `Searching documents for "${q}"...`;
  const t0 = performance.now();
  try {
    const data = await apiJson(`/api/docs/search?q=${encodeURIComponent(q)}&limit=20`);
    const ms = Math.round(performance.now() - t0);
    docState.results = data.results || [];
    docState.selectedIndex = docState.results.length ? 0 : -1;
    el.docStatusSummary.textContent = `${docState.results.length} document match(es) in ${ms} ms`;
    renderDocResults();
  } catch (err) {
    showToast(`Document search failed: ${err.message}`);
  }
}

function renderDocResults() {
  if (!docState.results.length) {
    el.docResultsList.classList.add("hidden");
    el.docEmptyState.classList.remove("hidden");
    el.docReaderContent.classList.add("hidden");
    el.docReaderPlaceholder.classList.remove("hidden");
    return;
  }

  el.docEmptyState.classList.add("hidden");
  el.docResultsList.classList.remove("hidden");
  el.docResultsList.innerHTML = "";

  docState.results.forEach((hit, idx) => {
    const card = document.createElement("div");
    card.className = "doc-card" + (idx === docState.selectedIndex ? " selected" : "");

    const top = document.createElement("div");
    top.className = "doc-card-top";

    const name = document.createElement("div");
    name.className = "result-name";
    name.textContent = hit.filename;

    const badges = document.createElement("div");
    badges.className = "doc-badges";

    const typePill = document.createElement("span");
    typePill.className = "doc-pill";
    typePill.textContent = `${hit.doc_type.replace("_", " ")} • p.${hit.page_num}/${hit.page_count}`;

    const kindPill = document.createElement("span");
    kindPill.className = `doc-pill ${hit.match_kind}`;
    kindPill.textContent = hit.match_kind;

    badges.append(typePill, kindPill);
    top.append(name, badges);

    const snip = document.createElement("div");
    snip.className = "doc-snippet";
    snip.textContent = hit.snippet;

    const pathEl = document.createElement("div");
    pathEl.className = "result-path";
    pathEl.textContent = hit.path;

    card.append(top, snip, pathEl);
    card.addEventListener("click", () => selectDocResult(idx));
    el.docResultsList.appendChild(card);
  });

  if (docState.selectedIndex >= 0) {
    selectDocResult(docState.selectedIndex);
  }
}

function applyDocViewMode(hit) {
  const supportsVisual = hit.doc_type === "pdf" || hit.doc_type === "image_ocr";
  el.docViewToggle.classList.toggle("hidden", !supportsVisual);

  const showPreview = supportsVisual && docState.viewMode === "preview";
  el.docPreviewStage.classList.toggle("hidden", !showPreview);
  el.docReaderBox.classList.toggle("hidden", showPreview);

  el.btnDocModePreview.classList.toggle("active", showPreview);
  el.btnDocModeText.classList.toggle("active", !showPreview);

  if (showPreview) {
    loadDocPageImage(hit);
  }
}

function loadDocPageImage(hit) {
  const page = Math.max(1, Math.min(docState.currentPage, docState.pageCount));
  docState.currentPage = page;
  el.docPreviewImg.src = `/api/docs/${hit.file_id}/preview?page=${page}`;
  const multiPage = hit.doc_type === "pdf" && docState.pageCount > 1;
  el.docPager.classList.toggle("hidden", !multiPage);
  if (multiPage) {
    el.docPagerLabel.textContent = `Page ${page} / ${docState.pageCount}`;
    el.btnDocPrevPage.disabled = page <= 1;
    el.btnDocNextPage.disabled = page >= docState.pageCount;
  }
}

async function selectDocResult(idx) {
  docState.selectedIndex = idx;
  const hit = docState.results[idx];
  if (!hit) return;

  Array.from(el.docResultsList.children).forEach((node, i) => {
    node.classList.toggle("selected", i === idx);
  });

  docState.currentPage = hit.page_num || 1;
  docState.pageCount = hit.page_count || 1;
  docState.viewMode = (hit.doc_type === "pdf" || hit.doc_type === "image_ocr") ? "preview" : "text";

  el.docReaderPlaceholder.classList.add("hidden");
  el.docReaderContent.classList.remove("hidden");
  el.docReaderBadge.textContent = hit.doc_type.replace("_", " ").toUpperCase();
  el.docReaderPages.textContent = `Match on Page ${hit.page_num} of ${hit.page_count}${hit.ocr_pages ? ` (${hit.ocr_pages} OCR)` : ""}`;
  el.docReaderFilename.textContent = hit.filename;
  el.docReaderPath.textContent = hit.path;
  el.docReaderMeta.textContent = `${formatBytes(hit.size_bytes)} • ${formatDate(hit.mtime_ns)}`;
  el.docReaderText.textContent = "Loading extracted text...";

  applyDocViewMode(hit);

  try {
    const detail = await apiJson(`/api/docs/${hit.file_id}`);
    el.docReaderText.textContent = detail.full_text || "(No text extracted)";
  } catch (err) {
    el.docReaderText.textContent = `Could not load text: ${err.message}`;
  }
}

el.btnDocModePreview.addEventListener("click", () => {
  const hit = docState.results[docState.selectedIndex];
  if (!hit) return;
  docState.viewMode = "preview";
  applyDocViewMode(hit);
});

el.btnDocModeText.addEventListener("click", () => {
  const hit = docState.results[docState.selectedIndex];
  if (!hit) return;
  docState.viewMode = "text";
  applyDocViewMode(hit);
});

el.btnDocPrevPage.addEventListener("click", () => {
  const hit = docState.results[docState.selectedIndex];
  if (!hit || docState.currentPage <= 1) return;
  docState.currentPage -= 1;
  loadDocPageImage(hit);
});

el.btnDocNextPage.addEventListener("click", () => {
  const hit = docState.results[docState.selectedIndex];
  if (!hit || docState.currentPage >= docState.pageCount) return;
  docState.currentPage += 1;
  loadDocPageImage(hit);
});

el.docSearchForm.addEventListener("submit", (e) => {
  e.preventDefault();
  runDocSearch();
});

el.btnOpenDoc.addEventListener("click", async () => {
  const hit = docState.results[docState.selectedIndex];
  if (!hit) return;
  try {
    await apiJson(`/api/docs/${hit.file_id}/open`, { method: "POST" });
  } catch (err) {
    showToast(err.message);
  }
});

el.btnRevealDoc.addEventListener("click", async () => {
  const hit = docState.results[docState.selectedIndex];
  if (!hit) return;
  try {
    await apiJson(`/api/docs/${hit.file_id}/reveal`, { method: "POST" });
  } catch (err) {
    showToast(err.message);
  }
});

el.btnCopyDocPath.addEventListener("click", async () => {
  const hit = docState.results[docState.selectedIndex];
  if (!hit) return;
  try {
    await navigator.clipboard.writeText(hit.path);
    showToast("Document path copied");
  } catch {
    showToast(hit.path);
  }
});
