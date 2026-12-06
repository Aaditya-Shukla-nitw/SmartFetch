// NextGenFS — Floating Quick-Find Utility + SmartVault Light Workspace

const $ = (id) => document.getElementById(id);

const el = {
  // Floating Quick-Find Utility
  quickOverlay: $("quickOverlay"),
  quickCollapsed: $("quickCollapsed"),
  quickPanel: $("quickPanel"),
  quickForm: $("quickForm"),
  quickInput: $("quickInput"),
  quickClearBtn: $("quickClearBtn"),
  quickCloseBtn: $("quickCloseBtn"),
  quickTabs: Array.from(document.querySelectorAll(".qtab")),
  quickMeta: $("quickMeta"),
  quickResults: $("quickResults"),
  quickPreview: $("quickPreview"),
  quickPreviewTitle: $("quickPreviewTitle"),
  quickPreviewClose: $("quickPreviewClose"),
  quickPreviewImg: $("quickPreviewImg"),
  quickPreviewText: $("quickPreviewText"),
  quickPreviewPager: $("quickPreviewPager"),
  quickPrevPage: $("quickPrevPage"),
  quickNextPage: $("quickNextPage"),
  quickPageLabel: $("quickPageLabel"),
  qfOpenWorkspace: $("qfOpenWorkspace"),
  qfAddPhotoFolder: $("qfAddPhotoFolder"),
  qfAddDocFolder: $("qfAddDocFolder"),
  qfResync: $("qfResync"),

  // Sidebar & Nav
  navItems: Array.from(document.querySelectorAll(".nav-item[data-view]")),
  views: Array.from(document.querySelectorAll(".view")),
  btnOpenQuickSidebar: $("btnOpenQuickSidebar"),
  statusDot: $("statusDot"),
  statusTitle: $("statusTitle"),
  statusMeta: $("statusMeta"),
  meterFill: $("meterFill"),

  // Find Hero
  btnHeroQuickMode: $("btnHeroQuickMode"),
  heroSearchForm: $("heroSearchForm"),
  heroSearchInput: $("heroSearchInput"),
  heroModeToggle: $("heroModeToggle"),
  suggestionChips: Array.from(document.querySelectorAll(".suggestion-chip")),
  spaceCards: Array.from(document.querySelectorAll(".space-card[data-jump]")),
  spaceImagesCount: $("spaceImagesCount"),
  spaceDocsCount: $("spaceDocsCount"),
  spaceOcrStatus: $("spaceOcrStatus"),
  spaceColCount: $("spaceColCount"),
  spaceRootsCount: $("spaceRootsCount"),

  // Images View
  imgSearchForm: $("imgSearchForm"),
  imgSearchInput: $("imgSearchInput"),
  imgLimitSelect: $("imgLimitSelect"),
  imgSearchSummary: $("imgSearchSummary"),
  imgEmptyState: $("imgEmptyState"),
  imgResultsList: $("imgResultsList"),
  imgPreviewEmpty: $("imgPreviewEmpty"),
  imgPreviewCard: $("imgPreviewCard"),
  imgPreviewRank: $("imgPreviewRank"),
  imgPreviewScore: $("imgPreviewScore"),
  imgPreviewEl: $("imgPreviewEl"),
  imgPreviewName: $("imgPreviewName"),
  imgPreviewPath: $("imgPreviewPath"),
  imgPreviewMeta: $("imgPreviewMeta"),
  btnOpenImg: $("btnOpenImg"),
  btnRevealImg: $("btnRevealImg"),
  btnCopyImgPath: $("btnCopyImgPath"),

  // Docs & OCR View
  docMetricDocs: $("docMetricDocs"),
  docMetricChunks: $("docMetricChunks"),
  docMetricOcr: $("docMetricOcr"),
  docStateText: $("docStateText"),
  btnAddDocFolder: $("btnAddDocFolder"),
  docSearchForm: $("docSearchForm"),
  docSearchInput: $("docSearchInput"),
  docTypePills: Array.from(document.querySelectorAll(".dtpill")),
  docEmptyState: $("docEmptyState"),
  docResultsList: $("docResultsList"),
  docReaderEmpty: $("docReaderEmpty"),
  docReaderCard: $("docReaderCard"),
  docReaderBadge: $("docReaderBadge"),
  docReaderPages: $("docReaderPages"),
  docViewToggle: $("docViewToggle"),
  btnDocModePreview: $("btnDocModePreview"),
  btnDocModeText: $("btnDocModeText"),
  docVisualStage: $("docVisualStage"),
  docPreviewImg: $("docPreviewImg"),
  docTextStage: $("docTextStage"),
  docReaderText: $("docReaderText"),
  docPager: $("docPager"),
  btnDocPrevPage: $("btnDocPrevPage"),
  btnDocNextPage: $("btnDocNextPage"),
  docPagerLabel: $("docPagerLabel"),
  docReaderFilename: $("docReaderFilename"),
  docReaderPath: $("docReaderPath"),
  btnOpenDoc: $("btnOpenDoc"),
  btnRevealDoc: $("btnRevealDoc"),
  btnCopyDocPath: $("btnCopyDocPath"),

  // Collections & Folders
  vfolderForm: $("vfolderForm"),
  vfNameInput: $("vfNameInput"),
  vfQueryInput: $("vfQueryInput"),
  vfTopKSelect: $("vfTopKSelect"),
  vfoldersList: $("vfoldersList"),
  btnReindexAll: $("btnReindexAll"),
  btnBrowsePhotoFolder: $("btnBrowsePhotoFolder"),
  btnBrowseDocFolder2: $("btnBrowseDocFolder2"),
  photoRootsList: $("photoRootsList"),
  docRootsList: $("docRootsList"),

  toast: $("toast"),
};

const state = {
  standaloneQuick: new URLSearchParams(window.location.search).get("mode") === "quick",
  quickOpen: false,
  quickMode: "docs", // docs | images | ocr | pdf | collections
  quickResults: [],
  quickSelected: -1,
  quickDebounce: null,
  quickPreviewItem: null,
  quickPreviewPage: 1,

  heroLane: "docs", // docs | images
  imgResults: [],
  imgSelected: -1,

  docTypeFilter: "",
  docResults: [],
  docSelected: -1,
  docViewMode: "preview",
  docPage: 1,
  docPageCount: 1,

  counts: { photos: 0, docs: 0, chunks: 0, collections: 0, photoRoots: 0, docRoots: 0 },
  pollTimer: null,
};

function showToast(msg) {
  el.toast.textContent = msg;
  el.toast.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.toast.classList.add("hidden"), 2600);
}

function formatBytes(b) {
  if (!b) return "0 B";
  const u = ["B", "KB", "MB", "GB"];
  let i = 0;
  let v = b;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(i === 0 ? 0 : 1)} ${u[i]}`;
}

function formatDate(ns) {
  if (!ns) return "";
  return new Date(ns / 1e6).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function shortBreadcrumb(fullPath) {
  const parts = fullPath.split(/[\\/]/).filter(Boolean);
  if (parts.length <= 2) return fullPath;
  return parts.slice(-3, -1).join(" › ");
}

async function apiJson(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { const j = await res.json(); detail = j.detail || detail; } catch {}
    throw new Error(detail);
  }
  return res.json();
}

// =========================================================================
// NAVIGATION & LIVE STATUS
// =========================================================================

function switchView(viewName) {
  document.body.classList.remove("quick-standalone");
  closeQuickFind();
  el.navItems.forEach((b) => b.classList.toggle("active", b.dataset.view === viewName));
  el.views.forEach((v) => v.classList.toggle("active", v.id === `view-${viewName}`));
  if (viewName === "collections") refreshCollections();
  if (viewName === "folders" || viewName === "docs" || viewName === "find") refreshAllStatus();
}

el.navItems.forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));

async function refreshAllStatus() {
  try {
    const [imgSt, docSt, cols] = await Promise.all([
      apiJson("/api/status"),
      apiJson("/api/docs/status"),
      apiJson("/api/vfolders"),
    ]);

    state.counts.photos = imgSt.total_indexed_files || 0;
    state.counts.docs = docSt.total_docs || 0;
    state.counts.chunks = docSt.total_chunks || 0;
    state.counts.collections = (cols || []).length;
    state.counts.photoRoots = (imgSt.watched_roots || []).length;
    state.counts.docRoots = (docSt.doc_roots || []).length;

    const busyImg = imgSt.queued > 0 || Boolean(imgSt.current_file);
    const busyDoc = Boolean(docSt.indexing);
    const ready = imgSt.search_ready !== false;

    if (busyDoc) {
      el.statusDot.className = "status-dot busy";
      const prog = docSt.total_to_index ? `${docSt.processed}/${docSt.total_to_index}` : `${docSt.processed}`;
      el.statusTitle.textContent = `Indexing Docs (${prog})`;
    } else if (busyImg) {
      el.statusDot.className = "status-dot busy";
      el.statusTitle.textContent = `Indexing Photos (${imgSt.queued})`;
    } else if (!ready) {
      el.statusDot.className = "status-dot busy";
      el.statusTitle.textContent = "Warming up AI...";
    } else {
      el.statusDot.className = "status-dot idle";
      el.statusTitle.textContent = "Search Ready";
    }

    el.statusMeta.textContent = `${state.counts.photos} photos • ${state.counts.docs} docs`;
    const pct = Math.min(100, Math.max(12, Math.round(((state.counts.photos + state.counts.docs) / 1000) * 100)));
    el.meterFill.style.width = `${pct}%`;

    // Update My Space cards
    el.spaceImagesCount.textContent = `${state.counts.photos} photos`;
    el.spaceDocsCount.textContent = `${state.counts.docs} docs`;
    el.spaceOcrStatus.textContent = docSt.ocr_available ? "WinRT OCR ready" : "OCR unavailable";
    el.spaceColCount.textContent = `${state.counts.collections} saved`;
    el.spaceRootsCount.textContent = `${state.counts.photoRoots + state.counts.docRoots} watched`;

    // Update Docs metrics bar
    el.docMetricDocs.textContent = String(state.counts.docs);
    el.docMetricChunks.textContent = String(state.counts.chunks);
    el.docMetricOcr.textContent = docSt.ocr_available ? "WinRT OCR Ready" : "Unavailable";
    if (busyDoc) {
      const prog = docSt.total_to_index ? `${docSt.processed}/${docSt.total_to_index}` : `${docSt.processed}`;
      el.docStateText.textContent = `Indexing ${prog}: ${docSt.current_file || "..."}`;
    } else {
      el.docStateText.textContent = state.counts.docs > 0 ? "Ready to Search" : "No Docs Yet";
    }

    renderFolderLists(imgSt.watched_roots || [], docSt.doc_roots || []);

    if (busyImg || busyDoc || !ready) {
      if (!state.pollTimer) state.pollTimer = setInterval(refreshAllStatus, 1400);
    } else if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  } catch {}
}

// =========================================================================
// PRIORITY #1: FLOATING QUICK-FIND UTILITY (Ctrl+Shift+F / ?mode=quick)
// =========================================================================

function openQuickFind(initialMode = null, initialQuery = null) {
  state.quickOpen = true;
  el.quickOverlay.classList.remove("hidden");
  el.quickCollapsed.classList.add("hidden");
  el.quickPanel.classList.remove("hidden");
  if (initialMode) setQuickMode(initialMode, false);
  if (initialQuery !== null) {
    el.quickInput.value = initialQuery;
    el.quickClearBtn.classList.toggle("hidden", !initialQuery);
  }
  el.quickInput.focus();
  if (el.quickInput.value.trim() || state.quickMode === "collections") {
    runQuickSearch();
  }
}

function closeQuickFind() {
  if (state.standaloneQuick) {
    // In standalone ?mode=quick, collapse cleanly to the floating pill
    el.quickPanel.classList.add("hidden");
    el.quickCollapsed.classList.remove("hidden");
    closeQuickPreview();
    return;
  }
  state.quickOpen = false;
  el.quickOverlay.classList.add("hidden");
  closeQuickPreview();
}

function setQuickMode(mode, rerun = true) {
  state.quickMode = mode;
  el.quickTabs.forEach((b) => b.classList.toggle("active", b.dataset.qmode === mode));
  closeQuickPreview();
  if (rerun) runQuickSearch();
}

el.quickTabs.forEach((b) => b.addEventListener("click", () => setQuickMode(b.dataset.qmode)));
el.quickCollapsed.addEventListener("click", () => openQuickFind());
el.quickCloseBtn.addEventListener("click", closeQuickFind);
el.btnOpenQuickSidebar.addEventListener("click", () => openQuickFind());
el.btnHeroQuickMode.addEventListener("click", () => openQuickFind());

el.quickClearBtn.addEventListener("click", () => {
  el.quickInput.value = "";
  el.quickClearBtn.classList.add("hidden");
  state.quickResults = [];
  state.quickSelected = -1;
  closeQuickPreview();
  renderQuickResults();
  el.quickInput.focus();
});

el.quickInput.addEventListener("input", () => {
  const val = el.quickInput.value.trim();
  el.quickClearBtn.classList.toggle("hidden", !val);
  clearTimeout(state.quickDebounce);
  if (!val && state.quickMode !== "collections") {
    el.quickMeta.textContent = "Ready • Press Enter to search";
    return;
  }
  state.quickDebounce = setTimeout(runQuickSearch, 260);
});

el.quickForm.addEventListener("submit", (e) => {
  e.preventDefault();
  runQuickSearch();
});

// Close when clicking backdrop in overlay mode
el.quickOverlay.addEventListener("click", (e) => {
  if (e.target === el.quickOverlay && !state.standaloneQuick) closeQuickFind();
});

async function runQuickSearch() {
  const q = el.quickInput.value.trim();
  const mode = state.quickMode;
  const t0 = performance.now();

  if (mode === "collections") {
    try {
      const cols = await apiJson("/api/vfolders");
      const filtered = q
        ? cols.filter((c) => c.name.toLowerCase().includes(q.toLowerCase()) || c.query.toLowerCase().includes(q.toLowerCase()))
        : cols;
      state.quickResults = filtered.map((c) => ({ kind: "collection", data: c }));
      state.quickSelected = state.quickResults.length ? 0 : -1;
      el.quickMeta.textContent = `${filtered.length} saved collection(s)`;
      renderQuickResults();
    } catch (err) {
      el.quickMeta.textContent = err.message;
    }
    return;
  }

  if (!q) {
    state.quickResults = [];
    state.quickSelected = -1;
    renderQuickResults();
    return;
  }

  el.quickMeta.textContent = "Searching...";
  try {
    if (mode === "images") {
      const data = await apiJson(`/api/search?q=${encodeURIComponent(q)}&limit=15`);
      const ms = Math.round(performance.now() - t0);
      state.quickResults = (data.results || []).map((r) => ({ kind: "image", data: r }));
      state.quickSelected = state.quickResults.length ? 0 : -1;
      el.quickMeta.textContent = `${state.quickResults.length} photo(s) • ${ms} ms`;
    } else {
      const dtype = mode === "pdf" ? "pdf" : mode === "ocr" ? "image_ocr" : "";
      const url = `/api/docs/search?q=${encodeURIComponent(q)}&limit=15` + (dtype ? `&doc_type=${dtype}` : "");
      const data = await apiJson(url);
      const ms = Math.round(performance.now() - t0);
      state.quickResults = (data.results || []).map((r) => ({ kind: "doc", data: r }));
      state.quickSelected = state.quickResults.length ? 0 : -1;
      el.quickMeta.textContent = `${state.quickResults.length} document(s) • ${ms} ms`;
    }
    renderQuickResults();
  } catch (err) {
    el.quickMeta.textContent = `Error: ${err.message}`;
  }
}

function renderQuickResults() {
  el.quickResults.innerHTML = "";
  if (!state.quickResults.length) {
    const empty = document.createElement("div");
    empty.className = "quick-empty";
    empty.innerHTML = el.quickInput.value.trim()
      ? `No matches found for <strong>"${el.quickInput.value.trim()}"</strong> in this tab. Try switching between <strong>Documents</strong> and <strong>Images</strong>.`
      : `Type a query to search <strong>Documents &amp; OCR</strong> or press <strong>Tab</strong> to switch to <strong>Images</strong>.`;
    el.quickResults.appendChild(empty);
    return;
  }

  state.quickResults.forEach((item, idx) => {
    const row = document.createElement("div");
    row.className = "qrow" + (idx === state.quickSelected ? " selected" : "");

    const ico = document.createElement("div");
    ico.className = "qrow-icon";

    const info = document.createElement("div");
    info.className = "qrow-info";
    const nameEl = document.createElement("div");
    nameEl.className = "qrow-name";
    const subEl = document.createElement("div");
    subEl.className = "qrow-sub";
    info.append(nameEl, subEl);

    const actions = document.createElement("div");
    actions.className = "qrow-actions";

    if (item.kind === "image") {
      const r = item.data;
      const img = document.createElement("img");
      img.src = `/api/files/${r.file_id}/thumbnail`;
      ico.appendChild(img);
      nameEl.textContent = r.filename;
      subEl.textContent = `${shortBreadcrumb(r.path)}  •  Visual match #${idx + 1}`;

      const bOpen = makePillBtn("Open", () => apiJson(`/api/files/${r.file_id}/open`, { method: "POST" }));
      const bExp = makePillBtn("Show in Explorer", () => apiJson(`/api/files/${r.file_id}/reveal`, { method: "POST" }));
      const bPrev = makePillBtn("Preview", () => showQuickPreview(item), true);
      actions.append(bOpen, bExp, bPrev);
    } else if (item.kind === "doc") {
      const r = item.data;
      const dt = r.doc_type;
      ico.classList.add(dt === "pdf" ? "pdf" : dt === "image_ocr" ? "ocr" : dt === "docx" ? "docx" : "text");
      ico.textContent = dt === "image_ocr" ? "OCR" : dt === "docx" ? "DOC" : dt.toUpperCase();
      nameEl.textContent = r.filename;
      subEl.textContent = `${shortBreadcrumb(r.path)}  •  p.${r.page_num}/${r.page_count}  •  ${r.snippet}`;

      const bOpen = makePillBtn("Open", () => apiJson(`/api/docs/${r.file_id}/open`, { method: "POST" }));
      const bExp = makePillBtn("Show in Explorer", () => apiJson(`/api/docs/${r.file_id}/reveal`, { method: "POST" }));
      const bPrev = makePillBtn("Preview", () => showQuickPreview(item), true);
      actions.append(bOpen, bExp, bPrev);
    } else {
      const c = item.data;
      ico.classList.add("col");
      ico.textContent = "COL";
      nameEl.textContent = c.name;
      subEl.textContent = `Visual Collection • Query: "${c.query}" (Top ${c.top_k})`;
      const bRun = makePillBtn("Run Search", () => {
        el.quickInput.value = c.query;
        setQuickMode("images", true);
      }, true);
      actions.append(bRun);
    }

    row.append(ico, info, actions);
    row.addEventListener("click", (e) => {
      if (e.target.closest("button")) return;
      state.quickSelected = idx;
      highlightQuickSelection();
      if (item.kind === "collection") {
        el.quickInput.value = item.data.query;
        setQuickMode("images", true);
      } else {
        showQuickPreview(item);
      }
    });
    el.quickResults.appendChild(row);
  });
}

function makePillBtn(label, onClick, isAccent = false) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "pill-btn" + (isAccent ? " accent" : "");
  b.textContent = label;
  b.addEventListener("click", async (e) => {
    e.stopPropagation();
    try { await onClick(); } catch (err) { showToast(err.message); }
  });
  return b;
}

function highlightQuickSelection() {
  Array.from(el.quickResults.children).forEach((n, i) => {
    n.classList.toggle("selected", i === state.quickSelected);
  });
  const sel = el.quickResults.children[state.quickSelected];
  if (sel) sel.scrollIntoView({ block: "nearest" });
}

async function showQuickPreview(item) {
  state.quickPreviewItem = item;
  el.quickPreview.classList.remove("hidden");
  el.quickPreviewImg.classList.add("hidden");
  el.quickPreviewText.classList.add("hidden");
  el.quickPreviewPager.classList.add("hidden");

  if (item.kind === "image") {
    el.quickPreviewTitle.textContent = item.data.filename;
    el.quickPreviewImg.src = `/api/files/${item.data.file_id}/image`;
    el.quickPreviewImg.classList.remove("hidden");
    return;
  }

  if (item.kind === "doc") {
    const r = item.data;
    state.quickPreviewPage = r.page_num || 1;
    el.quickPreviewTitle.textContent = `${r.filename} (p.${state.quickPreviewPage}/${r.page_count})`;
    if (r.doc_type === "pdf" || r.doc_type === "image_ocr") {
      loadQuickPdfPage();
    } else {
      el.quickPreviewText.textContent = "Loading text...";
      el.quickPreviewText.classList.remove("hidden");
      try {
        const d = await apiJson(`/api/docs/${r.file_id}`);
        el.quickPreviewText.textContent = d.full_text || "(Empty)";
      } catch (err) {
        el.quickPreviewText.textContent = err.message;
      }
    }
  }
}

function loadQuickPdfPage() {
  const item = state.quickPreviewItem;
  if (!item || item.kind !== "doc") return;
  const r = item.data;
  const p = Math.max(1, Math.min(state.quickPreviewPage, r.page_count || 1));
  state.quickPreviewPage = p;
  el.quickPreviewTitle.textContent = `${r.filename} (p.${p}/${r.page_count})`;
  el.quickPreviewImg.src = `/api/docs/${r.file_id}/preview?page=${p}`;
  el.quickPreviewImg.classList.remove("hidden");
  if (r.doc_type === "pdf" && r.page_count > 1) {
    el.quickPreviewPager.classList.remove("hidden");
    el.quickPageLabel.textContent = `Page ${p} / ${r.page_count}`;
    el.quickPrevPage.disabled = p <= 1;
    el.quickNextPage.disabled = p >= r.page_count;
  }
}

function closeQuickPreview() {
  state.quickPreviewItem = null;
  el.quickPreview.classList.add("hidden");
}

el.quickPreviewClose.addEventListener("click", closeQuickPreview);
el.quickPrevPage.addEventListener("click", () => { state.quickPreviewPage--; loadQuickPdfPage(); });
el.quickNextPage.addEventListener("click", () => { state.quickPreviewPage++; loadQuickPdfPage(); });

// Quick-Find Bottom Utility Buttons
el.qfOpenWorkspace.addEventListener("click", () => {
  state.standaloneQuick = false;
  document.body.classList.remove("quick-standalone");
  switchView("find");
});
el.qfAddPhotoFolder.addEventListener("click", () => pickAndAddPhotoFolder());
el.qfAddDocFolder.addEventListener("click", () => pickAndAddDocFolder());
el.qfResync.addEventListener("click", () => triggerFullResync());

// Global Keyboard Shortcuts (Ctrl+Shift+F, Ctrl+K, Esc, Arrows, Tab)
document.addEventListener("keydown", (e) => {
  const isShortcut = (e.ctrlKey || e.metaKey) && ((e.shiftKey && e.key.toLowerCase() === "f") || e.key.toLowerCase() === "k");
  if (isShortcut) {
    e.preventDefault();
    if (state.quickOpen && !el.quickPanel.classList.contains("hidden") && !state.standaloneQuick) {
      closeQuickFind();
    } else {
      openQuickFind();
    }
    return;
  }

  if (!state.quickOpen) return;

  if (e.key === "Escape") {
    e.preventDefault();
    if (state.quickPreviewItem) closeQuickPreview();
    else closeQuickFind();
  } else if (e.key === "ArrowDown" && state.quickResults.length) {
    e.preventDefault();
    state.quickSelected = Math.min(state.quickResults.length - 1, state.quickSelected + 1);
    highlightQuickSelection();
  } else if (e.key === "ArrowUp" && state.quickResults.length) {
    e.preventDefault();
    state.quickSelected = Math.max(0, state.quickSelected - 1);
    highlightQuickSelection();
  } else if (e.key === "Tab" && document.activeElement === el.quickInput) {
    e.preventDefault();
    const order = ["docs", "images", "ocr", "pdf", "collections"];
    const next = order[(order.indexOf(state.quickMode) + 1) % order.length];
    setQuickMode(next, true);
  }
});

// =========================================================================
// FIND HERO (SCREEN 1)
// =========================================================================

el.heroModeToggle.addEventListener("click", () => {
  state.heroLane = state.heroLane === "docs" ? "images" : "docs";
  el.heroModeToggle.textContent = state.heroLane === "docs" ? "Docs" : "Images";
});

el.heroSearchForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = el.heroSearchInput.value.trim();
  if (!q) {
    openQuickFind(state.heroLane);
    return;
  }
  if (state.heroLane === "images") {
    el.imgSearchInput.value = q;
    switchView("images");
    runImageSearch();
  } else {
    el.docSearchInput.value = q;
    switchView("docs");
    runDocSearch();
  }
});

el.suggestionChips.forEach((chip) => {
  chip.addEventListener("click", () => {
    const lane = chip.dataset.lane;
    const q = chip.dataset.q;
    openQuickFind(lane, q);
  });
});

el.spaceCards.forEach((card) => {
  card.addEventListener("click", () => {
    const target = card.dataset.jump;
    if (target === "docs-ocr") {
      setDocTypeFilter("image_ocr");
      switchView("docs");
    } else {
      switchView(target);
    }
  });
});

// =========================================================================
// VISUAL IMAGE SEARCH (SCREEN 2 — PURE PHOTOS)
// =========================================================================

async function runImageSearch() {
  const q = el.imgSearchInput.value.trim();
  if (!q) return;
  el.imgSearchSummary.textContent = "Searching...";
  const t0 = performance.now();
  try {
    const limit = Number(el.imgLimitSelect.value) || 25;
    const data = await apiJson(`/api/search?q=${encodeURIComponent(q)}&limit=${limit}`);
    const ms = Math.round(performance.now() - t0);
    state.imgResults = data.results || [];
    state.imgSelected = state.imgResults.length ? 0 : -1;
    el.imgSearchSummary.textContent = `${state.imgResults.length} matches • ${ms} ms`;
    renderImageResults();
  } catch (err) {
    showToast(err.message);
  }
}

function renderImageResults() {
  if (!state.imgResults.length) {
    el.imgResultsList.classList.add("hidden");
    el.imgEmptyState.classList.remove("hidden");
    el.imgPreviewCard.classList.add("hidden");
    el.imgPreviewEmpty.classList.remove("hidden");
    return;
  }
  el.imgEmptyState.classList.add("hidden");
  el.imgResultsList.classList.remove("hidden");
  el.imgResultsList.innerHTML = "";

  state.imgResults.forEach((hit, idx) => {
    const card = document.createElement("div");
    card.className = "item-card" + (idx === state.imgSelected ? " selected" : "");
    const img = document.createElement("img");
    img.className = "item-thumb";
    img.src = `/api/files/${hit.file_id}/thumbnail`;
    const meta = document.createElement("div");
    meta.className = "item-meta";
    meta.innerHTML = `<div class="item-name"></div><div class="item-sub"></div>`;
    meta.querySelector(".item-name").textContent = hit.filename;
    meta.querySelector(".item-sub").textContent = hit.path;
    const badge = document.createElement("span");
    badge.className = "rank-pill" + (idx === 0 ? " primary" : "");
    badge.textContent = idx === 0 ? "#1 Top Match" : `#${idx + 1}`;

    card.append(img, meta, badge);
    card.addEventListener("click", () => selectImageResult(idx));
    el.imgResultsList.appendChild(card);
  });

  if (state.imgSelected >= 0) selectImageResult(state.imgSelected);
}

function selectImageResult(idx) {
  state.imgSelected = idx;
  const hit = state.imgResults[idx];
  if (!hit) return;
  Array.from(el.imgResultsList.children).forEach((n, i) => n.classList.toggle("selected", i === idx));
  el.imgPreviewEmpty.classList.add("hidden");
  el.imgPreviewCard.classList.remove("hidden");
  el.imgPreviewRank.textContent = idx === 0 ? "#1 Top Match" : `#${idx + 1} Match`;
  el.imgPreviewScore.textContent = `Score ${hit.similarity.toFixed(3)}`;
  el.imgPreviewEl.src = `/api/files/${hit.file_id}/image`;
  el.imgPreviewName.textContent = hit.filename;
  el.imgPreviewPath.textContent = hit.path;
  el.imgPreviewMeta.textContent = `${formatBytes(hit.size_bytes)} • ${formatDate(hit.mtime_ns)}`;
}

el.imgSearchForm.addEventListener("submit", (e) => { e.preventDefault(); runImageSearch(); });
el.btnOpenImg.addEventListener("click", () => {
  const h = state.imgResults[state.imgSelected];
  if (h) apiJson(`/api/files/${h.file_id}/open`, { method: "POST" }).catch((e) => showToast(e.message));
});
el.btnRevealImg.addEventListener("click", () => {
  const h = state.imgResults[state.imgSelected];
  if (h) apiJson(`/api/files/${h.file_id}/reveal`, { method: "POST" }).catch((e) => showToast(e.message));
});
el.btnCopyImgPath.addEventListener("click", async () => {
  const h = state.imgResults[state.imgSelected];
  if (h) { await navigator.clipboard.writeText(h.path); showToast("Photo path copied"); }
});

// =========================================================================
// DOCS & OCR + VISUAL PDF PREVIEW (SCREEN 3 — SEPARATE)
// =========================================================================

function setDocTypeFilter(dtype) {
  state.docTypeFilter = dtype;
  el.docTypePills.forEach((b) => b.classList.toggle("active", b.dataset.dtype === dtype));
  if (el.docSearchInput.value.trim()) runDocSearch();
}

el.docTypePills.forEach((b) => b.addEventListener("click", () => setDocTypeFilter(b.dataset.dtype)));

async function runDocSearch() {
  const q = el.docSearchInput.value.trim();
  if (!q) return;
  try {
    const url = `/api/docs/search?q=${encodeURIComponent(q)}&limit=20` + (state.docTypeFilter ? `&doc_type=${state.docTypeFilter}` : "");
    const data = await apiJson(url);
    state.docResults = data.results || [];
    state.docSelected = state.docResults.length ? 0 : -1;
    renderDocResults();
  } catch (err) {
    showToast(err.message);
  }
}

function renderDocResults() {
  if (!state.docResults.length) {
    el.docResultsList.classList.add("hidden");
    el.docEmptyState.classList.remove("hidden");
    el.docReaderCard.classList.add("hidden");
    el.docReaderEmpty.classList.remove("hidden");
    return;
  }
  el.docEmptyState.classList.add("hidden");
  el.docResultsList.classList.remove("hidden");
  el.docResultsList.innerHTML = "";

  state.docResults.forEach((hit, idx) => {
    const card = document.createElement("div");
    card.className = "doc-card" + (idx === state.docSelected ? " selected" : "");
    card.innerHTML = `<div class="doc-card-head"><div class="item-name"></div><div class="doc-badges"><span class="badge-sm"></span><span class="badge-sm ${hit.match_kind}"></span></div></div><div class="doc-snip"></div><div class="item-sub"></div>`;
    card.querySelector(".item-name").textContent = hit.filename;
    const [b1, b2] = card.querySelectorAll(".badge-sm");
    b1.textContent = `${hit.doc_type.replace("_", " ")} • p.${hit.page_num}/${hit.page_count}`;
    b2.textContent = hit.match_kind;
    card.querySelector(".doc-snip").textContent = hit.snippet;
    card.querySelector(".item-sub").textContent = hit.path;
    card.addEventListener("click", () => selectDocResult(idx));
    el.docResultsList.appendChild(card);
  });

  if (state.docSelected >= 0) selectDocResult(state.docSelected);
}

function applyDocReaderMode(hit) {
  const hasVisual = hit.doc_type === "pdf" || hit.doc_type === "image_ocr";
  el.docViewToggle.classList.toggle("hidden", !hasVisual);
  const showVis = hasVisual && state.docViewMode === "preview";
  el.docVisualStage.classList.toggle("hidden", !showVis);
  el.docTextStage.classList.toggle("hidden", showVis);
  el.btnDocModePreview.classList.toggle("active", showVis);
  el.btnDocModeText.classList.toggle("active", !showVis);

  if (showVis) {
    loadDocPage(hit);
  } else {
    el.docPager.classList.add("hidden");
  }
}

function loadDocPage(hit) {
  const p = Math.max(1, Math.min(state.docPage, state.docPageCount));
  state.docPage = p;
  el.docPreviewImg.src = `/api/docs/${hit.file_id}/preview?page=${p}`;
  const multi = hit.doc_type === "pdf" && state.docPageCount > 1;
  el.docPager.classList.toggle("hidden", !multi);
  if (multi) {
    el.docPagerLabel.textContent = `Page ${p} / ${state.docPageCount}`;
    el.btnDocPrevPage.disabled = p <= 1;
    el.btnDocNextPage.disabled = p >= state.docPageCount;
  }
}

async function selectDocResult(idx) {
  state.docSelected = idx;
  const hit = state.docResults[idx];
  if (!hit) return;
  Array.from(el.docResultsList.children).forEach((n, i) => n.classList.toggle("selected", i === idx));

  state.docPage = hit.page_num || 1;
  state.docPageCount = hit.page_count || 1;
  state.docViewMode = (hit.doc_type === "pdf" || hit.doc_type === "image_ocr") ? "preview" : "text";

  el.docReaderEmpty.classList.add("hidden");
  el.docReaderCard.classList.remove("hidden");
  el.docReaderBadge.textContent = hit.doc_type.replace("_", " ").toUpperCase();
  el.docReaderPages.textContent = `Match on Page ${hit.page_num} of ${hit.page_count}`;
  el.docReaderFilename.textContent = hit.filename;
  el.docReaderPath.textContent = hit.path;
  el.docReaderText.textContent = "Loading extracted text...";

  applyDocReaderMode(hit);
  try {
    const d = await apiJson(`/api/docs/${hit.file_id}`);
    el.docReaderText.textContent = d.full_text || "(No text extracted)";
  } catch (err) {
    el.docReaderText.textContent = err.message;
  }
}

el.docSearchForm.addEventListener("submit", (e) => { e.preventDefault(); runDocSearch(); });
el.btnDocModePreview.addEventListener("click", () => { state.docViewMode = "preview"; applyDocReaderMode(state.docResults[state.docSelected]); });
el.btnDocModeText.addEventListener("click", () => { state.docViewMode = "text"; applyDocReaderMode(state.docResults[state.docSelected]); });
el.btnDocPrevPage.addEventListener("click", () => { state.docPage--; loadDocPage(state.docResults[state.docSelected]); });
el.btnDocNextPage.addEventListener("click", () => { state.docPage++; loadDocPage(state.docResults[state.docSelected]); });
el.btnOpenDoc.addEventListener("click", () => {
  const h = state.docResults[state.docSelected];
  if (h) apiJson(`/api/docs/${h.file_id}/open`, { method: "POST" }).catch((e) => showToast(e.message));
});
el.btnRevealDoc.addEventListener("click", () => {
  const h = state.docResults[state.docSelected];
  if (h) apiJson(`/api/docs/${h.file_id}/reveal`, { method: "POST" }).catch((e) => showToast(e.message));
});
el.btnCopyDocPath.addEventListener("click", async () => {
  const h = state.docResults[state.docSelected];
  if (h) { await navigator.clipboard.writeText(h.path); showToast("Document path copied"); }
});

// =========================================================================
// COLLECTIONS & FOLDERS
// =========================================================================

async function refreshCollections() {
  try {
    const cols = await apiJson("/api/vfolders");
    el.vfoldersList.innerHTML = "";
    if (!cols.length) {
      el.vfoldersList.innerHTML = `<div class="empty-card">No saved collections yet. Create one above.</div>`;
      return;
    }
    for (const c of cols) {
      const card = document.createElement("div");
      card.className = "item-card";
      const meta = document.createElement("div");
      meta.className = "item-meta";
      meta.innerHTML = `<div class="item-name"></div><div class="item-sub"></div>`;
      meta.querySelector(".item-name").textContent = c.name;
      meta.querySelector(".item-sub").textContent = `Visual query: "${c.query}" • Top ${c.top_k}`;

      const viewBtn = makePillBtn("View Photos", () => {
        el.imgSearchInput.value = c.query;
        switchView("images");
        runImageSearch();
      }, true);
      const delBtn = document.createElement("button");
      delBtn.className = "btn-danger";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", async () => {
        await apiJson(`/api/vfolders/${c.id}`, { method: "DELETE" });
        showToast(`Deleted "${c.name}"`);
        refreshCollections();
        refreshAllStatus();
      });
      card.append(meta, viewBtn, delBtn);
      el.vfoldersList.appendChild(card);
    }
  } catch (err) {
    showToast(err.message);
  }
}

el.vfolderForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiJson("/api/vfolders", {
      method: "POST",
      body: JSON.stringify({
        name: el.vfNameInput.value.trim(),
        query: el.vfQueryInput.value.trim(),
        top_k: Number(el.vfTopKSelect.value) || 25,
      }),
    });
    el.vfNameInput.value = "";
    el.vfQueryInput.value = "";
    showToast("Collection saved");
    refreshCollections();
    refreshAllStatus();
  } catch (err) {
    showToast(err.message);
  }
});

function renderFolderLists(photoRoots, docRoots) {
  el.photoRootsList.innerHTML = photoRoots.length ? "" : `<div class="muted-text">No photo folders added yet.</div>`;
  for (const r of photoRoots) {
    const card = document.createElement("div");
    card.className = "item-card";
    const meta = document.createElement("div");
    meta.className = "item-meta";
    meta.innerHTML = `<div class="item-name"></div><div class="item-sub">Visual photo index</div>`;
    meta.querySelector(".item-name").textContent = r.path;
    const rm = document.createElement("button");
    rm.className = "btn-danger";
    rm.textContent = "Remove";
    rm.addEventListener("click", async () => {
      await apiJson(`/api/roots/${r.id}`, { method: "DELETE" });
      showToast("Removed photo folder");
      refreshAllStatus();
    });
    card.append(meta, rm);
    el.photoRootsList.appendChild(card);
  }

  el.docRootsList.innerHTML = docRoots.length ? "" : `<div class="muted-text">No document folders added yet.</div>`;
  for (const r of docRoots) {
    const card = document.createElement("div");
    card.className = "item-card";
    const meta = document.createElement("div");
    meta.className = "item-meta";
    meta.innerHTML = `<div class="item-name"></div><div class="item-sub">PDF, Word, Text &amp; WinRT OCR</div>`;
    meta.querySelector(".item-name").textContent = r.path;
    const rm = document.createElement("button");
    rm.className = "btn-danger";
    rm.textContent = "Remove";
    rm.addEventListener("click", async () => {
      await apiJson(`/api/docs/roots/${r.id}`, { method: "DELETE" });
      showToast("Removed document folder & cleaned chunks");
      refreshAllStatus();
    });
    card.append(meta, rm);
    el.docRootsList.appendChild(card);
  }
}

async function pickAndAddPhotoFolder() {
  try {
    const res = await apiJson("/api/dialog/pick-folder", { method: "POST" });
    if (!res.path) return;
    await apiJson("/api/roots", { method: "POST", body: JSON.stringify({ path: res.path, recursive: true }) });
    showToast(`Indexing photos in ${res.path}`);
    refreshAllStatus();
  } catch (err) { showToast(err.message); }
}

async function pickAndAddDocFolder() {
  try {
    const res = await apiJson("/api/dialog/pick-folder", { method: "POST" });
    if (!res.path) return;
    await apiJson("/api/docs/roots", { method: "POST", body: JSON.stringify({ path: res.path, recursive: true, index_immediately: false }) });
    showToast(`Indexing documents in ${res.path}`);
    refreshAllStatus();
  } catch (err) { showToast(err.message); }
}

async function triggerFullResync() {
  showToast("Re-syncing photos and documents...");
  try {
    await Promise.all([
      apiJson("/api/reindex", { method: "POST" }),
      apiJson("/api/docs/reconcile", { method: "POST" }),
    ]);
    showToast("All folders synced!");
    refreshAllStatus();
  } catch (err) { showToast(err.message); }
}

el.btnBrowsePhotoFolder.addEventListener("click", pickAndAddPhotoFolder);
el.btnAddDocFolder.addEventListener("click", pickAndAddDocFolder);
el.btnBrowseDocFolder2.addEventListener("click", pickAndAddDocFolder);
el.btnReindexAll.addEventListener("click", triggerFullResync);

// =========================================================================
// INITIAL BOOT
// =========================================================================
refreshAllStatus();
if (state.standaloneQuick) {
  document.body.classList.add("quick-standalone");
  openQuickFind("docs");
}
