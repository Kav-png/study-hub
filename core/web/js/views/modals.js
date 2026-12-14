/* Cmd+K Quick Search Modal and Gemini Settings Sheet Modal */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage, formatUsd, formatNum } from "../api.js";
import { getConceptHubs } from "../domain.js";
import {
  escapeHtml,
  showToast,
  FALLBACK_GEMINI_MODELS,
  PINNED_MODEL_RE,
  isSupportedTextModel,
  sortGeminiModels,
  getModelCostInfo,
  costTierPillHtml,
} from "../components/ui.js";
import { openSheetModal, closeSheetModal } from "../components/modal.js";
import { appHooks, renderSidebar } from "../features/shell.js";

export function renderSearchResults(query) {
  const q = query.trim().toLowerCase();
  const results = [];

  for (const p of state.studyNotes?.paths || []) {
    if (!q || `${p.title} ${p.summary || ""}`.toLowerCase().includes(q)) {
      results.push({
        icon: "book-marked",
        title: `lp${p.index}: ${p.title}`,
        sub: "study notes · essential concepts & diagrams",
        href: `#study-notes/${p.id}`,
      });
    }
    if (q) {
      for (const m of p.modules || []) {
        for (const c of m.essential_concepts || []) {
          if (`${c.topic || ""} ${c.layman || ""} ${(c.must_know || []).join(" ")}`.toLowerCase().includes(q)) {
            results.push({
              icon: "book-marked",
              title: c.topic || m.title,
              sub: `study note · ${m.title}`,
              href: `#study-notes/${p.id}/sn-${m.module_id}`,
            });
          }
        }
      }
    }
  }
  for (const c of getConceptHubs()) {
    if (!q || c.label.includes(q)) {
      results.push({ icon: "share-2", title: `#${c.label}`, sub: "concept hub · open in graph", href: `#graph/${c.id}` });
    }
  }
  for (const o of state.curriculum?.objectives || []) {
    if (!q || `${o.title} ${o.domain_title} ${o.skills.join(" ")}`.toLowerCase().includes(q)) {
      results.push({ icon: "target", title: o.title, sub: `objective · ${o.domain_title} (${o.domain_weight_label})`, href: `#objective/${o.id}` });
    }
  }
  for (const m of state.curriculum?.modules || []) {
    if (!q || `${m.title} ${m.learning_path_title}`.toLowerCase().includes(q)) {
      results.push({ icon: m.icon, title: `${String(m.index).padStart(2, "0")}. ${m.title}`, sub: `module · ${m.learning_path_title}`, href: `#module/${m.id}` });
    }
    if (q) {
      for (const u of m.units) {
        if (`${u.title} ${u.search_text}`.toLowerCase().includes(q)) {
          results.push({ icon: "file-text", title: u.title, sub: `unit ${u.index} · ${m.title}`, href: `#module/${m.id}/${u.id}` });
        }
      }
    }
  }

  const box = document.getElementById("searchResults");
  const slice = results.slice(0, 28);
  if (!slice.length) {
    box.innerHTML = `<div style="padding:18px;text-align:center;color:var(--text-muted);font-size:13px;">no matches for "${escapeHtml(query)}".</div>`;
    return;
  }
  box.innerHTML = slice
    .map(
      (r) => `
      <a href="${r.href}" class="search-result-item" data-search-hit>
        <div>
          <div class="inline-icon-row" style="font-size:13px;font-weight:500;">${lucide(r.icon, 13)}<span>${escapeHtml(r.title)}</span></div>
          <div class="search-result-sub">${escapeHtml(r.sub)}</div>
        </div>
        <span style="color:var(--text-muted);">${lucide("corner-down-left", 12)}</span>
      </a>`
    )
    .join("");

  box.querySelectorAll("[data-search-hit]").forEach((a) => {
    a.addEventListener("click", () => document.getElementById("searchModal")?.classList.add("hidden"));
  });
}

export function openSearchModal() {
  const modal = document.getElementById("searchModal");
  modal?.classList.remove("hidden");
  const input = document.getElementById("searchInput");
  if (!input) return;
  input.value = "";
  renderSearchResults("");
  setTimeout(() => input.focus(), 20);
}

export function wireSearchModal() {
  document.getElementById("searchInput")?.addEventListener("input", (e) => renderSearchResults(e.target.value));
}

export async function openSettingsModal() {
  const cfg = state.config || {};
  const uTot = state.usage?.totals;
  const usageNote = uTot
    ? ` · <a href="#usage" id="settingsUsageLink">${uTot.requests} reqs · ${formatNum(uTot.total_tokens)} tok · est. ${escapeHtml(formatUsd(uTot.cost_usd))}</a>`
    : "";
  const keyMask = cfg.masked_key || cfg.key_preview || "***";

  const statusHtml = cfg.has_api_key
    ? `<span style="color:var(--green);display:inline-flex;">${lucide("check-circle-2", 14)}</span> <span><strong>connected</strong> (${escapeHtml(keyMask)} via <code>${escapeHtml(cfg.key_source)}</code>)${usageNote}</span>`
    : `<span style="color:var(--amber);display:inline-flex;">${lucide("alert-triangle", 14)}</span> <span><strong>not configured</strong> — add a key below or set <code>GEMINI_API_KEY</code>.${usageNote}</span>`;

  function syncCostBar(configObj) {
    const select = document.getElementById("geminiModelSelect");
    const bar = document.getElementById("geminiModelCostBar");
    if (!select || !bar) return;
    const info = getModelCostInfo(select.value || configObj?.model || "gemini-3.8-flash", configObj);
    bar.innerHTML = `
      <span class="inline-icon-row">${costTierPillHtml(info.cost_tier, { prefix: "cost" })}${info.recommended ? `<span class="weight-tag">recommended default</span>` : ""}</span>
      <span>est. $${Number(info.input).toFixed(2)} in · $${Number(info.output).toFixed(2)} out / 1m tok</span>`;
  }

  function populateModels(configObj, { preserveSelection = false } = {}) {
    const select = document.getElementById("geminiModelSelect");
    if (!select) return;
    const prevVal = select.value;
    const serverList = (configObj.available_models || configObj.allowed_models || []).filter(isSupportedTextModel);
    const rawList =
      configObj.live_models_fetched && serverList.length >= 3
        ? serverList
        : [...serverList, ...FALLBACK_GEMINI_MODELS];
    const active = configObj.model || "gemini-3.8-flash";
    const models = sortGeminiModels([active, ...rawList], active);

    const renderOpt = (m) => {
      const info = getModelCostInfo(m, configObj);
      const rec = m === "gemini-3.8-flash" ? " · recommended" : "";
      return `<option value="${escapeHtml(m)}">${escapeHtml(m)} — cost: ${escapeHtml(info.cost_tier)}${rec}</option>`;
    };

    const standard = models.filter((m) => !PINNED_MODEL_RE.test(m));
    const snapshots = models.filter((m) => PINNED_MODEL_RE.test(m));
    if (standard.length && snapshots.length) {
      select.innerHTML =
        `<optgroup label="standard models">${standard.map(renderOpt).join("")}</optgroup>` +
        `<optgroup label="preview & pinned snapshots">${snapshots.map(renderOpt).join("")}</optgroup>`;
    } else {
      select.innerHTML = models.map(renderOpt).join("");
    }

    select.value = preserveSelection && prevVal && models.includes(prevVal) ? prevVal : active;
    const countEl = document.getElementById("geminiModelCount");
    if (countEl) {
      countEl.textContent = `${models.length} models${configObj.live_models_fetched ? " · live" : ""}`;
    }
    syncCostBar(configObj);
  }

  openSheetModal({
    icon: "settings",
    title: "gemini api settings",
    cardClass: "settings-modal-card",
    bodyHtml: `
      <p class="muted-text">
        connect your gemini api key for live mcq generation, flashcards, interactive coaching, and <strong>/100</strong> grading.
        stored locally in <code>data/config.json</code> (gitignored) or via <code>GEMINI_API_KEY</code>.
      </p>
      <div id="settingsStatusBanner" class="settings-status">${statusHtml}</div>
      <label class="form-label" for="geminiKeyInput">gemini api key</label>
      <input id="geminiKeyInput" class="text-input raw-case" type="password" placeholder="aiza... (leave blank to keep current key)" autocomplete="off" />

      <div class="form-label-row">
        <label class="form-label" for="geminiModelSelect">gemini model</label>
        <div class="inline-icon-row">
          <span id="geminiModelCount" class="weight-tag"></span>
          <button id="refreshModelsBtn" type="button" class="btn btn-sm btn-ghost" style="padding:2px 7px;font-size:11.5px;">${lucide("rotate-ccw", 11)} refresh models</button>
        </div>
      </div>
      <select id="geminiModelSelect" class="text-input raw-case"></select>
      <div id="geminiModelCostBar" class="model-cost-bar"></div>

      <div class="modal-actions">
        <button id="clearApiKeyBtn" type="button" class="btn btn-ghost">clear key</button>
        <button id="testApiKeyBtn" type="button" class="btn">test connection</button>
        <div class="spacer"></div>
        <button type="button" class="btn btn-ghost" data-close-modal="sheetModal">cancel</button>
        <button id="saveSettingsBtn" type="button" class="btn btn-primary">save</button>
      </div>`,
    onMount() {
      populateModels(cfg);

      document.getElementById("geminiModelSelect")?.addEventListener("change", () => syncCostBar(state.config || cfg));
      document.getElementById("settingsUsageLink")?.addEventListener("click", closeSheetModal);

      document.getElementById("refreshModelsBtn")?.addEventListener("click", async () => {
        const btn = document.getElementById("refreshModelsBtn");
        const keyVal = document.getElementById("geminiKeyInput").value.trim();
        btn.disabled = true;
        try {
          if (keyVal) {
            state.config = await api("/api/config", { method: "PUT", body: JSON.stringify({ api_key: keyVal }) });
            document.getElementById("geminiKeyInput").value = "";
          }
          state.config = await api("/api/config?fetch_models=1&refresh_models=1");
          populateModels(state.config, { preserveSelection: true });
          showToast(state.config.live_models_fetched ? `loaded ${state.config.available_models.length} models` : "showing built-in model catalog");
        } catch (err) {
          showToast(err.message);
        } finally {
          btn.disabled = false;
        }
      });

      document.getElementById("saveSettingsBtn")?.addEventListener("click", async () => {
        const keyVal = document.getElementById("geminiKeyInput").value.trim();
        const model = document.getElementById("geminiModelSelect").value;
        const body = { model, ...(keyVal ? { api_key: keyVal } : {}) };
        state.config = await api("/api/config", { method: "PUT", body: JSON.stringify(body) });
        closeSheetModal();
        appHooks.renderAll();
        showToast("gemini settings saved");
      });

      document.getElementById("clearApiKeyBtn")?.addEventListener("click", async () => {
        state.config = await api("/api/config", { method: "PUT", body: JSON.stringify({ api_key: "" }) });
        openSettingsModal();
        appHooks.renderAll();
        showToast("saved key cleared");
      });

      document.getElementById("testApiKeyBtn")?.addEventListener("click", async () => {
        const btn = document.getElementById("testApiKeyBtn");
        const banner = document.getElementById("settingsStatusBanner");
        const keyVal = document.getElementById("geminiKeyInput").value.trim();
        const model = document.getElementById("geminiModelSelect").value;
        if (keyVal || model !== state.config.model) {
          const body = { model, ...(keyVal ? { api_key: keyVal } : {}) };
          state.config = await api("/api/config", { method: "PUT", body: JSON.stringify(body) });
          document.getElementById("geminiKeyInput").value = "";
          appHooks.renderAll();
        }
        btn.disabled = true;
        btn.textContent = "testing…";
        try {
          const res = await api("/api/gemini/test", { method: "POST", body: JSON.stringify({}) });
          await refreshUsage(renderSidebar);
          banner.innerHTML = `<span style="color:var(--green);display:inline-flex;">${lucide("check-circle-2", 14)}</span> <span><strong>verified</strong> — <code>${escapeHtml(res.model)}</code> (${escapeHtml(res.reply)})</span>`;
          showToast("connection verified");
        } catch (err) {
          await refreshUsage(renderSidebar);
          banner.innerHTML = `<span style="color:var(--red);display:inline-flex;">${lucide("x-circle", 14)}</span> <span><strong>failed:</strong> ${escapeHtml(err.message)}</span>`;
          showToast(err.message);
        } finally {
          btn.disabled = false;
          btn.textContent = "test connection";
        }
      });
    },
  });

  if (cfg.has_api_key) {
    try {
      state.config = await api("/api/config?fetch_models=1");
      populateModels(state.config, { preserveSelection: true });
    } catch (_) {}
  }
}
