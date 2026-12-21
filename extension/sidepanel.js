const DEFAULT_SERVER = "http://127.0.0.1:8750";

const state = {
  serverUrl: DEFAULT_SERVER,
  subjects: [],
  slug: "frm-part1",
  modules: [],
  moduleId: "",
  surrounding: "",
  pageTitle: "",
  pageUrl: "",
  saved: [],
};

const el = (id) => document.getElementById(id);

function cleanBaseUrl(raw) {
  return String(raw || DEFAULT_SERVER).trim().replace(/\/+$/, "") || DEFAULT_SERVER;
}

function setStatus(message, kind = "") {
  const banner = el("status-banner");
  if (!message) {
    banner.textContent = "";
    banner.className = "status hidden";
    return;
  }
  banner.textContent = message;
  banner.className = `status ${kind}`.trim();
}

function setConnDot(ok) {
  const dot = el("conn-dot");
  dot.className = ok ? "dot ok" : "dot err";
}

function updateOpenHubLink() {
  const link = el("open-hub-link");
  link.href = `${state.serverUrl}/${encodeURIComponent(state.slug)}`;
}

async function apiJson(path, options = {}) {
  const url = `${state.serverUrl}${path}`;
  const resp = await fetch(url, {
    ...options,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });
  let data = {};
  try {
    data = await resp.json();
  } catch {
    data = {};
  }
  if (!resp.ok) {
    if (resp.status === 401) {
      throw new Error("not signed in — click 'open hub' to sign in, then reconnect");
    }
    throw new Error(data.error || `http ${resp.status}`);
  }
  return data;
}

async function loadSubjects() {
  try {
    const data = await apiJson("/api/subjects");
    state.subjects = Array.isArray(data.subjects) ? data.subjects : [];
    setConnDot(true);

    const sel = el("subject-select");
    sel.innerHTML = "";
    for (const s of state.subjects) {
      const opt = document.createElement("option");
      opt.value = s.slug;
      opt.textContent = s.short_name || s.title || s.slug;
      sel.appendChild(opt);
    }

    if (!state.subjects.some((s) => s.slug === state.slug) && state.subjects[0]) {
      state.slug = state.subjects[0].slug;
    }
    sel.value = state.slug;
    updateOpenHubLink();
    await loadModules(state.slug);
    setStatus("");
  } catch (err) {
    setConnDot(false);
    setStatus(`cannot reach study hub at ${state.serverUrl}: ${err.message}`, "err");
  }
}

async function loadModules(slug) {
  const sel = el("module-select");
  sel.innerHTML = "";
  try {
    const cur = await apiJson(`/api/${encodeURIComponent(slug)}/curriculum`);
    state.modules = Array.isArray(cur.modules) ? cur.modules : [];
    for (const m of state.modules) {
      const opt = document.createElement("option");
      opt.value = m.id;
      opt.textContent = m.title || m.id;
      sel.appendChild(opt);
    }
    const stored = await chrome.storage.local.get([`lastModule:${slug}`]);
    const preferred = stored[`lastModule:${slug}`];
    if (preferred && state.modules.some((m) => m.id === preferred)) {
      state.moduleId = preferred;
    } else if (state.modules[0]) {
      state.moduleId = state.modules[0].id;
    } else {
      state.moduleId = "";
    }
    sel.value = state.moduleId;
  } catch (err) {
    setStatus(`failed to load chapters: ${err.message}`, "err");
  }
}

function renderSavedList() {
  const list = el("saved-list");
  el("saved-count").textContent = String(state.saved.length);
  if (!state.saved.length) {
    list.innerHTML = '<li class="empty">no cards saved yet</li>';
    return;
  }
  list.innerHTML = "";
  for (const item of state.saved) {
    const li = document.createElement("li");
    li.className = "saved-item";
    const q = document.createElement("div");
    q.className = "q";
    q.textContent = item.front;
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = `${item.slug} · ${item.moduleTitle || item.moduleId} · ${item.tag}`;
    li.append(q, meta);
    list.appendChild(li);
  }
}

function applyCapturedSelection(payload) {
  const text = (payload?.text || "").trim();
  if (!text) return false;
  el("selected-text").value = text.slice(0, 1800);
  state.surrounding = (payload.surrounding || "").slice(0, 1200);
  state.pageTitle = payload.pageTitle || "";
  state.pageUrl = payload.pageUrl || "";
  el("source-meta").textContent = state.pageTitle
    ? `from: ${state.pageTitle}`
    : `${text.length} chars captured`;
  return true;
}

async function grabSelectionFromActiveTab() {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id) {
      setStatus("no active browser tab found", "err");
      return;
    }
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id, allFrames: true },
      func: () => {
        const sel = window.getSelection();
        const text = sel ? sel.toString().trim() : "";
        if (!text) return null;
        let surrounding = "";
        try {
          const node = sel.anchorNode;
          const container =
            node?.nodeType === Node.ELEMENT_NODE
              ? node
              : node?.parentElement || document.body;
          surrounding = (container?.innerText || "").trim().slice(0, 1200);
        } catch {
          surrounding = "";
        }
        return {
          text: text.slice(0, 1800),
          surrounding,
          pageTitle: document.title || "",
          pageUrl: location.href || "",
        };
      },
    });
    const hit = (results || []).map((r) => r.result).find((x) => x && x.text);
    if (!hit) {
      setStatus("highlight some text on the page first, then click grab selection.", "err");
      return;
    }
    applyCapturedSelection(hit);
    setStatus("selection captured", "ok");
  } catch (err) {
    setStatus(`could not read tab selection: ${err.message}`, "err");
  }
}

function getSelectedModuleObj() {
  return state.modules.find((m) => m.id === state.moduleId) || null;
}

async function draftFlashcard() {
  const selectedText = el("selected-text").value.trim();
  if (!selectedText) {
    setStatus("grab or paste a concept first", "err");
    return;
  }
  const mod = getSelectedModuleObj();
  const btn = el("draft-btn");
  btn.disabled = true;
  el("model-badge").textContent = "drafting...";
  setStatus("");
  try {
    const data = await apiJson(`/api/${encodeURIComponent(state.slug)}/gemini/flashcard`, {
      method: "POST",
      body: JSON.stringify({
        selected_text: selectedText,
        module_id: state.moduleId,
        module_title: mod?.title || "",
        unit_title: state.pageTitle || "",
        surrounding_context: state.surrounding || "",
      }),
    });
    const card = data.flashcard || {};
    el("card-front").value = card.front || "";
    el("card-back").value = card.back || "";
    el("card-tag").value = card.tag || "concept";
    el("model-badge").textContent = card.cost_tier || card.model || "draft ready";
    setStatus("flashcard drafted — edit if needed and save", "ok");
  } catch (err) {
    el("model-badge").textContent = "error";
    setStatus(`draft failed: ${err.message}`, "err");
  } finally {
    btn.disabled = false;
  }
}

async function saveFlashcard() {
  const front = el("card-front").value.trim();
  const back = el("card-back").value.trim();
  const tag = el("card-tag").value.trim() || "custom";
  if (!state.moduleId) {
    setStatus("select a chapter / module first", "err");
    return;
  }
  if (!front || !back) {
    setStatus("front and back are both required", "err");
    return;
  }
  const btn = el("save-card-btn");
  btn.disabled = true;
  try {
    await apiJson(`/api/${encodeURIComponent(state.slug)}/progress/flashcard-add`, {
      method: "POST",
      body: JSON.stringify({
        item_id: state.moduleId,
        front,
        back,
        tag,
        match_type: "snippet",
        match_key: front.toLowerCase().slice(0, 140),
      }),
    });
    const mod = getSelectedModuleObj();
    state.saved.unshift({
      front,
      tag,
      slug: state.slug,
      moduleId: state.moduleId,
      moduleTitle: mod?.title || "",
    });
    state.saved = state.saved.slice(0, 20);
    renderSavedList();
    el("card-front").value = "";
    el("card-back").value = "";
    el("card-tag").value = "";
    el("model-badge").textContent = "saved";
    setStatus("saved to study hub deck", "ok");
  } catch (err) {
    setStatus(`save failed: ${err.message}`, "err");
  } finally {
    btn.disabled = false;
  }
}

async function consumePendingSelection() {
  const { pendingSelection } = await chrome.storage.local.get(["pendingSelection"]);
  if (pendingSelection?.text) {
    applyCapturedSelection(pendingSelection);
    await chrome.storage.local.remove("pendingSelection");
    setStatus("selection sent from page", "ok");
  }
}

async function init() {
  const stored = await chrome.storage.local.get(["serverUrl", "lastSlug"]);
  state.serverUrl = cleanBaseUrl(stored.serverUrl || DEFAULT_SERVER);
  if (stored.lastSlug) state.slug = stored.lastSlug;
  el("server-url").value = state.serverUrl;

  el("toggle-settings").addEventListener("click", () => {
    el("settings-panel").classList.toggle("hidden");
  });

  el("save-settings").addEventListener("click", async () => {
    state.serverUrl = cleanBaseUrl(el("server-url").value);
    el("server-url").value = state.serverUrl;
    await chrome.storage.local.set({ serverUrl: state.serverUrl });
    el("settings-panel").classList.add("hidden");
    await loadSubjects();
  });

  el("subject-select").addEventListener("change", async (e) => {
    state.slug = e.target.value;
    await chrome.storage.local.set({ lastSlug: state.slug });
    updateOpenHubLink();
    await loadModules(state.slug);
  });

  el("module-select").addEventListener("change", async (e) => {
    state.moduleId = e.target.value;
    await chrome.storage.local.set({ [`lastModule:${state.slug}`]: state.moduleId });
  });

  el("grab-btn").addEventListener("click", grabSelectionFromActiveTab);
  el("draft-btn").addEventListener("click", draftFlashcard);
  el("save-card-btn").addEventListener("click", saveFlashcard);
  el("clear-card-btn").addEventListener("click", () => {
    el("card-front").value = "";
    el("card-back").value = "";
    el("card-tag").value = "";
    el("model-badge").textContent = "ready";
    setStatus("");
  });

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === "local" && changes.pendingSelection?.newValue) {
      applyCapturedSelection(changes.pendingSelection.newValue);
      chrome.storage.local.remove("pendingSelection");
      setStatus("selection sent from page", "ok");
    }
  });

  await loadSubjects();
  await consumePendingSelection();
}

init();
