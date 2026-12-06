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
  btnMountDrive: document.getElementById("btnMountDrive"),
  btnUnmountDrive: document.getElementById("btnUnmountDrive"),
  driveNoticeCard: document.getElementById("driveNoticeCard"),
  driveNoticeText: document.getElementById("driveNoticeText"),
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
    el.statusMeta.textContent = `${status.total_indexed_files} images (${status.total_unique_contents} unique)`;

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

// --- Collections / Virtual Folders ---

async function refreshDriveStatus() {
  try {
    const st = await apiJson("/api/drive/status");
    el.btnMountDrive.classList.toggle("hidden", st.mounted);
    el.btnUnmountDrive.classList.toggle("hidden", !st.mounted);
    if (st.mounted) {
      el.driveNoticeCard.classList.remove("hidden");
      el.driveNoticeText.textContent = `Mounted live at ${st.mountpoint}\\ — open in Windows Explorer to browse your Collections or ${st.mountpoint}\\_search\\<query>\\.`;
    } else if (!st.available && st.message) {
      el.driveNoticeCard.classList.remove("hidden");
      el.driveNoticeText.textContent = st.message;
    } else {
      el.driveNoticeCard.classList.add("hidden");
    }
  } catch {}
}

el.btnMountDrive.addEventListener("click", async () => {
  try {
    const st = await apiJson("/api/drive/mount", {
      method: "POST",
      body: JSON.stringify({ drive: "S:", open_explorer: true }),
    });
    showToast(`Mounted virtual drive at ${st.mountpoint}\\`);
    refreshDriveStatus();
  } catch (err) {
    showToast(err.message);
    refreshDriveStatus();
  }
});

el.btnUnmountDrive.addEventListener("click", async () => {
  try {
    await apiJson("/api/drive/unmount", { method: "POST" });
    showToast("Unmounted virtual drive");
    refreshDriveStatus();
  } catch (err) {
    showToast(`Unmount error: ${err.message}`);
  }
});

async function refreshVirtualFolders() {
  refreshDriveStatus();
  try {
    const folders = await apiJson("/api/vfolders");
    if (!folders.length) {
      el.vfoldersList.innerHTML = `<div class="empty-state compact">No saved collections yet. Create one above to browse it here or on <strong>S:\\</strong>.</div>`;
      return;
    }
    el.vfoldersList.innerHTML = "";
    for (const vf of folders) {
      const card = document.createElement("div");
      card.className = "root-card";

      const info = document.createElement("div");
      const nameEl = document.createElement("div");
      nameEl.className = "root-path";
      nameEl.textContent = `S:\\${vf.name}\\`;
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
refreshStatusAndRoots();
