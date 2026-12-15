/* User Source Material Upload/Paste & Flexible Custom Question Generator */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { renderSidebar } from "./shell.js";

const genPrefs = {
  count: 6,
  style: "exam_mix",
  difficulty: "mixed",
  source_scope: "all",
  replace: false,
  focus_prompt: "",
  include_error_log: false,
};

function fmtChars(n) {
  const num = Number(n || 0);
  return num >= 1000 ? `${(num / 1000).toFixed(1)}k chars` : `${num} chars`;
}

function isTextFile(file) {
  const name = (file?.name || "").toLowerCase();
  const type = (file?.type || "").toLowerCase();
  return (
    type.startsWith("text/") ||
    type === "application/json" ||
    /\.(txt|md|markdown|csv|tsv|json|html|htm|xml|ya?ml)$/.test(name)
  );
}

function readFileAsText(file) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result || ""));
    fr.onerror = () => reject(new Error("failed to read file"));
    fr.readAsText(file);
  });
}

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result || ""));
    fr.onerror = () => reject(new Error("failed to read file"));
    fr.readAsDataURL(file);
  });
}

export function renderSourceMaterialsHtml(itemId, item) {
  const sources = Array.isArray(state.progress?.source_materials?.[itemId])
    ? state.progress.source_materials[itemId]
    : [];
  const enabledCount = sources.filter((s) => s.enabled !== false).length;
  const enabledChars = sources.filter((s) => s.enabled !== false).reduce((sum, s) => sum + Number(s.char_count || 0), 0);
  const existingMcqCount = (item?.quiz_questions?.length || 0) + (state.progress?.custom_mcqs?.[itemId]?.length || 0);

  return `
    <section class="src-card">
      <div class="src-head">
        <div>
          <h3 class="src-title">${lucide("file-text", 15)} my study material &amp; custom questions</h3>
          <p class="muted-text" style="margin:2px 0 0;font-size:12px;">
            upload notes, pdfs, or paste excerpts here, then generate exam-style questions stacked on top of existing ones (${existingMcqCount} active).
          </p>
        </div>
        <span class="weight-tag">${enabledCount}/${sources.length} active · ${fmtChars(enabledChars)}</span>
      </div>

      <div class="src-upload-row">
        <label class="btn btn-sm" for="srcFileInput_${escapeHtml(itemId)}" title="upload .pdf, .txt, .md, .csv, .json, or image">
          ${lucide("download", 12)} <span>upload file (pdf / txt / md / image)</span>
        </label>
        <input id="srcFileInput_${escapeHtml(itemId)}" data-src-file="${escapeHtml(itemId)}" class="hidden" type="file" accept=".pdf,.txt,.md,.markdown,.csv,.tsv,.json,.html,.htm,.png,.jpg,.jpeg,.webp" />
        <button type="button" class="btn btn-sm btn-ghost" data-src-paste-toggle="${escapeHtml(itemId)}">
          ${lucide("pencil", 12)} <span>paste text / notes</span>
        </button>
        <span id="srcUploadStatus_${escapeHtml(itemId)}" class="muted-text" style="font-size:11.5px;"></span>
      </div>

      <form class="src-paste-form ${sources.length ? "hidden" : ""}" data-src-paste-form="${escapeHtml(itemId)}">
        <input class="text-input raw-case" type="text" data-src-title-input="${escapeHtml(itemId)}" placeholder="note title (e.g. garp chapter excerpts, schweser summary)" maxlength="120" />
        <textarea class="notes-textarea raw-case" data-src-content-input="${escapeHtml(itemId)}" rows="4" placeholder="paste reading excerpts, formulas, worked examples, or your own notes here (up to 40,000 chars)..."></textarea>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="submit" class="btn btn-sm btn-primary">${lucide("plus", 12)} save material</button>
        </div>
      </form>

      ${
        sources.length
          ? `<div class="src-list">
              ${sources
                .map(
                  (s) => `
                  <div class="src-item ${s.enabled === false ? "is-disabled" : ""}">
                    <div class="src-item-head">
                      <label class="inline-icon-row" style="cursor:pointer;min-width:0;flex:1;">
                        <input type="checkbox" data-src-toggle="${escapeHtml(s.id)}" ${s.enabled === false ? "" : "checked"} />
                        <strong class="raw-case" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(s.title || "notes")}</strong>
                      </label>
                      <div class="inline-icon-row" style="gap:6px;flex-shrink:0;">
                        <span class="weight-tag">${escapeHtml(s.kind || "text")} · ${fmtChars(s.char_count)}</span>
                        <button type="button" class="icon-btn" data-src-del="${escapeHtml(s.id)}" title="delete source">${lucide("trash-2", 13)}</button>
                      </div>
                    </div>
                    <details class="src-preview-fold">
                      <summary>preview / edit (${escapeHtml(String(s.ts || "").slice(0, 10))})</summary>
                      <div class="src-edit-box">
                        <input class="text-input raw-case" type="text" data-src-edit-title="${escapeHtml(s.id)}" value="${escapeHtml(s.title || "")}" maxlength="120" />
                        <textarea class="notes-textarea raw-case" rows="5" data-src-edit-body="${escapeHtml(s.id)}">${escapeHtml(s.content || "")}</textarea>
                        <div style="display:flex;justify-content:flex-end;">
                          <button type="button" class="btn btn-sm" data-src-save="${escapeHtml(s.id)}">save edits</button>
                        </div>
                      </div>
                    </details>
                  </div>`
                )
                .join("")}
            </div>`
          : ""
      }

      <div class="src-gen-bar">
        <div class="src-gen-grid">
          <label class="src-field">
            <span>questions</span>
            <select class="text-input" data-gen-opt="count">
              ${[3, 5, 6, 10, 12]
                .map((n) => `<option value="${n}" ${genPrefs.count === n ? "selected" : ""}>${n} questions</option>`)
                .join("")}
            </select>
          </label>
          <label class="src-field">
            <span>question style</span>
            <select class="text-input" data-gen-opt="style">
              <option value="exam_mix" ${genPrefs.style === "exam_mix" ? "selected" : ""}>exam mix (quant + traps)</option>
              <option value="calculation" ${genPrefs.style === "calculation" ? "selected" : ""}>calculation + calculator</option>
              <option value="conceptual" ${genPrefs.style === "conceptual" ? "selected" : ""}>conceptual &amp; traps</option>
              <option value="formulas" ${genPrefs.style === "formulas" ? "selected" : ""}>formulas &amp; sensitivities</option>
            </select>
          </label>
          <label class="src-field">
            <span>difficulty</span>
            <select class="text-input" data-gen-opt="difficulty">
              <option value="mixed" ${genPrefs.difficulty === "mixed" ? "selected" : ""}>mixed</option>
              <option value="foundation" ${genPrefs.difficulty === "foundation" ? "selected" : ""}>foundation</option>
              <option value="applied" ${genPrefs.difficulty === "applied" ? "selected" : ""}>applied</option>
              <option value="exam-hard" ${genPrefs.difficulty === "exam-hard" ? "selected" : ""}>exam-hard</option>
            </select>
          </label>
          <label class="src-field">
            <span>use source</span>
            <select class="text-input" data-gen-opt="source_scope">
              <option value="all" ${genPrefs.source_scope === "all" ? "selected" : ""}>my notes + LOs</option>
              <option value="sources_only" ${genPrefs.source_scope === "sources_only" ? "selected" : ""}>my notes only</option>
              <option value="curriculum_only" ${genPrefs.source_scope === "curriculum_only" ? "selected" : ""}>LOs only</option>
            </select>
          </label>
          <label class="src-field">
            <span>stack mode</span>
            <select class="text-input" data-gen-opt="replace">
              <option value="append" ${!genPrefs.replace ? "selected" : ""}>add on top</option>
              <option value="replace" ${genPrefs.replace ? "selected" : ""}>replace existing</option>
            </select>
          </label>
        </div>

        <div class="src-gen-foot">
          <input class="text-input raw-case" type="text" data-gen-focus placeholder="optional custom focus (e.g. test put-call parity traps or binomial steps)" maxlength="400" value="${escapeHtml(genPrefs.focus_prompt)}" />
          <label class="inline-icon-row" style="font-size:12px;color:var(--text-secondary);cursor:pointer;white-space:nowrap;">
            <input type="checkbox" data-gen-errlog ${genPrefs.include_error_log ? "checked" : ""} />
            <span>probe error log</span>
          </label>
          <button type="button" class="btn btn-sm" data-src-draft-fc="${escapeHtml(itemId)}" title="draft flashcards from your uploaded notes and checklists for review">
            ${lucide("rectangle-horizontal", 12)} <span>draft flashcards</span>
          </button>
          <button type="button" class="btn btn-sm btn-primary" data-src-generate="${escapeHtml(itemId)}">
            ${lucide("sparkles", 12)} <span>generate questions</span>
          </button>
        </div>
      </div>
    </section>
  `;
}

export function wireSourceMaterials(container, itemId, item, { onQuestionsGenerated, onOpenFlashcardDraft } = {}) {
  const host = container.querySelector(`[data-sources-host="${CSS.escape(itemId)}"]`);
  if (!host) return;

  const rerender = () => {
    host.innerHTML = renderSourceMaterialsHtml(itemId, item);
    wireSourceMaterials(container, itemId, item, { onQuestionsGenerated, onOpenFlashcardDraft });
  };

  host.querySelector(`[data-src-paste-toggle="${CSS.escape(itemId)}"]`)?.addEventListener("click", () => {
    host.querySelector(`[data-src-paste-form="${CSS.escape(itemId)}"]`)?.classList.toggle("hidden");
  });

  host.querySelector(`[data-src-file="${CSS.escape(itemId)}"]`)?.addEventListener("change", async (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const statusEl = host.querySelector(`[data-src-upload-status]`) || document.getElementById(`srcUploadStatus_${itemId}`);
    if (statusEl) {
      statusEl.textContent = isTextFile(file) ? `saving ${file.name}…` : `extracting ${file.name} with gemini…`;
    }
    try {
      let payload;
      if (isTextFile(file)) {
        const text = await readFileAsText(file);
        payload = {
          item_id: itemId,
          kind: "file",
          filename: file.name,
          mime_type: file.type || "text/plain",
          title: file.name,
          content: text,
        };
      } else {
        const dataUrl = await readFileAsDataUrl(file);
        payload = {
          item_id: itemId,
          kind: "file",
          filename: file.name,
          mime_type: file.type || "",
          title: file.name,
          data_base64: dataUrl,
        };
      }
      const res = await api("/api/progress/source-add", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      state.progress = res.progress;
      refreshUsage(renderSidebar);
      rerender();
      showToast(`added ${file.name}`);
    } catch (err) {
      showToast(err.message || "upload failed");
      if (statusEl) statusEl.textContent = "";
    }
  });

  host.querySelector(`[data-src-paste-form="${CSS.escape(itemId)}"]`)?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const title = host.querySelector(`[data-src-title-input="${CSS.escape(itemId)}"]`)?.value.trim() || "";
    const content = host.querySelector(`[data-src-content-input="${CSS.escape(itemId)}"]`)?.value.trim() || "";
    if (!content) {
      showToast("paste some study text first");
      return;
    }
    try {
      const res = await api("/api/progress/source-add", {
        method: "POST",
        body: JSON.stringify({ item_id: itemId, kind: "text", title, content }),
      });
      state.progress = res.progress;
      rerender();
      showToast("saved study material");
    } catch (err) {
      showToast(err.message || "failed to save material");
    }
  });

  host.querySelectorAll("[data-src-toggle]").forEach((cb) => {
    cb.addEventListener("change", async () => {
      const id = cb.getAttribute("data-src-toggle");
      try {
        const res = await api("/api/progress/source-toggle", {
          method: "POST",
          body: JSON.stringify({ item_id: itemId, id, enabled: cb.checked }),
        });
        state.progress = res.progress;
        rerender();
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  host.querySelectorAll("[data-src-save]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-src-save");
      const title = host.querySelector(`[data-src-edit-title="${CSS.escape(id)}"]`)?.value.trim() || "";
      const content = host.querySelector(`[data-src-edit-body="${CSS.escape(id)}"]`)?.value.trim() || "";
      try {
        const res = await api("/api/progress/source-update", {
          method: "POST",
          body: JSON.stringify({ item_id: itemId, id, title, content }),
        });
        state.progress = res.progress;
        rerender();
        showToast("updated study material");
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  host.querySelectorAll("[data-src-del]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-src-del");
      try {
        const res = await api("/api/progress/source-delete", {
          method: "POST",
          body: JSON.stringify({ item_id: itemId, id }),
        });
        state.progress = res.progress;
        rerender();
        showToast("removed study material");
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  host.querySelectorAll("[data-gen-opt]").forEach((sel) => {
    sel.addEventListener("change", () => {
      const key = sel.getAttribute("data-gen-opt");
      if (key === "count") genPrefs.count = Number(sel.value) || 6;
      else if (key === "replace") genPrefs.replace = sel.value === "replace";
      else genPrefs[key] = sel.value;
    });
  });

  host.querySelector("[data-gen-focus]")?.addEventListener("input", (ev) => {
    genPrefs.focus_prompt = ev.target.value;
  });

  host.querySelector("[data-gen-errlog]")?.addEventListener("change", (ev) => {
    genPrefs.include_error_log = Boolean(ev.target.checked);
  });

  host.querySelector(`[data-src-draft-fc="${CSS.escape(itemId)}"]`)?.addEventListener("click", () => {
    const enabledCount = (state.progress?.source_materials?.[itemId] || []).filter((s) => s.enabled !== false).length;
    state.fcDraftPrefs.source_scope = enabledCount ? "checklist_and_notes" : "checklist_only";
    if (typeof onOpenFlashcardDraft === "function") onOpenFlashcardDraft();
  });

  host.querySelector(`[data-src-generate="${CSS.escape(itemId)}"]`)?.addEventListener("click", async (ev) => {
    if (state.busyGen) return;
    const btn = ev.currentTarget;
    state.busyGen = true;
    btn.disabled = true;
    btn.textContent = "generating…";
    try {
      const res = await api("/api/gemini/generate-practice", {
        method: "POST",
        body: JSON.stringify({
          item_id: itemId,
          mode: "mcq",
          count: genPrefs.count,
          style: genPrefs.style,
          difficulty: genPrefs.difficulty,
          source_scope: genPrefs.source_scope,
          replace: genPrefs.replace,
          focus_prompt: genPrefs.focus_prompt,
          include_error_log: genPrefs.include_error_log,
        }),
      });
      state.progress = res.progress;
      state.studioTab = "mcq";
      refreshUsage(renderSidebar);
      rerender();
      if (typeof onQuestionsGenerated === "function") onQuestionsGenerated(res);
      document.getElementById("assessment-studio")?.scrollIntoView({ behavior: "smooth", block: "start" });
      showToast(
        genPrefs.replace
          ? `generated ${res.added.length} fresh questions`
          : `added ${res.added.length} questions on top of existing set`
      );
    } catch (err) {
      showToast(err.message || "failed to generate questions");
      rerender();
    } finally {
      state.busyGen = false;
    }
  });
}
