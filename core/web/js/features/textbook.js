/* On-demand Gemini Textbook Chapter generator (derivations, intuition, worked examples & slide/video refs) */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { renderMath } from "../math.js";
import { renderSidebar } from "./shell.js";

export function renderTextbookSheetHtml(unitId, modId) {
  const tb = state.progress?.textbooks?.[unitId];
  const isBusy = state.busyTextbook?.has(unitId);
  const isOpen = state.textbookOpen?.has(unitId);

  if (isBusy) {
    return `
      <div class="ql-sheet tb-sheet">
        <div class="inline-icon-row" style="font-size:13px;color:var(--text-secondary);">
          ${lucide("book-open", 15)} <span>synthesizing textbook chapter with derivations, worked examples & slide/video references…</span>
        </div>
      </div>`;
  }
  if (!tb || !isOpen) return "";

  return `
    <div class="ql-sheet tb-sheet">
      <div class="ql-header">
        <div class="inline-icon-row">
          ${lucide("book-open", 15)}
          <span class="ql-title">textbook notes</span>
          <span class="weight-tag">${escapeHtml(tb.model || "gemini")}</span>
        </div>
        <div class="inline-icon-row" style="gap:6px;">
          <button type="button" class="btn btn-sm btn-ghost" data-tb-regen="${escapeHtml(unitId)}" data-tb-mod="${escapeHtml(modId)}">
            ${lucide("rotate-ccw", 12)} regenerate
          </button>
          <button type="button" class="btn btn-sm btn-ghost" data-tb-close="${escapeHtml(unitId)}">
            ${lucide("x", 12)} hide
          </button>
        </div>
      </div>

      ${tb.intuition ? `<div class="tb-section"><div class="ql-section-title">${lucide("compass", 12)} intuition & big picture</div><p class="ql-tldr">${escapeHtml(tb.intuition)}</p></div>` : ""}

      ${
        tb.definitions?.length
          ? `<div class="tb-section">
              <div class="ql-section-title">${lucide("bookmark", 12)} key definitions & theorems</div>
              <div class="ql-concepts">
                ${tb.definitions
                  .map(
                    (d) => `
                    <div class="ql-concept-card">
                      <div class="ql-concept-term">${escapeHtml(d.name || "")}</div>
                      ${d.formula ? `<div class="tb-formula-block">${escapeHtml(d.formula)}</div>` : ""}
                      <div class="ql-concept-exp">${escapeHtml(d.explanation || "")}</div>
                      ${d.ref ? `<div class="ql-concept-tip">ref: ${escapeHtml(d.ref)}</div>` : ""}
                    </div>`
                  )
                  .join("")}
              </div>
            </div>`
          : ""
      }

      ${
        tb.sections?.length
          ? `<div class="tb-section">
              <div class="ql-section-title">${lucide("layers", 12)} step-by-step walkthrough</div>
              ${tb.sections
                .map(
                  (sec) => `
                  <div class="tb-walk-card">
                    <div class="tb-walk-head">
                      <strong>${escapeHtml(sec.heading || "")}</strong>
                      ${sec.ref ? `<span class="weight-tag">${escapeHtml(sec.ref)}</span>` : ""}
                    </div>
                    <p class="tb-walk-body">${escapeHtml(sec.body || "")}</p>
                    ${sec.formula ? `<div class="tb-formula-block">${escapeHtml(sec.formula)}</div>` : ""}
                  </div>`
                )
                .join("")}
            </div>`
          : ""
      }

      ${
        tb.worked_examples?.length
          ? `<div class="tb-section">
              <div class="ql-section-title" style="color:var(--green);">${lucide("pencil", 12)} worked examples</div>
              ${tb.worked_examples
                .map(
                  (ex, i) => `
                  <div class="tb-example-card">
                    <div class="tb-ex-q"><strong>example ${i + 1}:</strong> ${escapeHtml(ex.problem || "")}</div>
                    <ol class="tb-ex-steps">
                      ${(ex.steps || []).map((st) => `<li>${escapeHtml(st)}</li>`).join("")}
                    </ol>
                    ${ex.answer ? `<div class="tb-ex-ans"><strong>result:</strong> ${escapeHtml(ex.answer)}</div>` : ""}
                  </div>`
                )
                .join("")}
            </div>`
          : ""
      }

      ${
        tb.pitfalls?.length
          ? `<div class="tb-section">
              <div class="ql-section-title" style="color:var(--amber);">${lucide("alert-triangle", 12)} common pitfalls & takeaways</div>
              <ul class="ql-list">${tb.pitfalls.map((p) => `<li>${escapeHtml(p)}</li>`).join("")}</ul>
            </div>`
          : ""
      }
    </div>`;
}

function rerenderTextbookHost(unitId, modId) {
  const host = document.querySelector(`[data-tb-host="${CSS.escape(unitId)}"]`);
  if (!host) return;
  host.innerHTML = renderTextbookSheetHtml(unitId, modId);
  renderMath(host);
  wireTextbookButtons(host);

  const btn = document.querySelector(`[data-tb-trigger="${CSS.escape(unitId)}"]`);
  if (btn) {
    const has = Boolean(state.progress?.textbooks?.[unitId]);
    const open = state.textbookOpen?.has(unitId);
    const span = btn.querySelector(".ai-menu-title") || btn.querySelector("span");
    if (span) span.textContent = has ? (open ? "hide textbook" : "textbook notes") : "textbook notes";
    btn.classList.toggle("is-active", open);
    if (has && btn.classList.contains("ai-menu-item") && !btn.querySelector(".ai-menu-dot")) {
      btn.insertAdjacentHTML("beforeend", '<span class="ai-menu-dot" title="saved"></span>');
    }
    const trigger = btn.closest(".ai-menu-wrap")?.querySelector(".ai-menu-trigger");
    if (trigger) {
      const snOpen = Boolean(state.studyNoteOpen?.[`unit:${unitId}`]);
      trigger.classList.toggle("btn-primary", Boolean(open || snOpen));
    }
  }
}

async function generateTextbook(unitId, modId) {
  if (!state.busyTextbook) state.busyTextbook = new Set();
  if (!state.textbookOpen) state.textbookOpen = new Set();
  if (state.busyTextbook.has(unitId)) return;

  state.busyTextbook.add(unitId);
  state.textbookOpen.add(unitId);
  rerenderTextbookHost(unitId, modId);

  try {
    const res = await api("/api/gemini/textbook", {
      method: "POST",
      body: JSON.stringify({ unit_id: unitId, module_id: modId }),
    });
    state.progress = res.progress;
    refreshUsage(renderSidebar);
    showToast("textbook chapter ready");
  } catch (err) {
    refreshUsage(renderSidebar);
    showToast(err.message);
  } finally {
    state.busyTextbook.delete(unitId);
    rerenderTextbookHost(unitId, modId);
  }
}

function wireTextbookButtons(container) {
  container.querySelectorAll("[data-tb-regen]").forEach((btn) => {
    btn.addEventListener("click", () => {
      generateTextbook(btn.getAttribute("data-tb-regen"), btn.getAttribute("data-tb-mod") || "");
    });
  });
  container.querySelectorAll("[data-tb-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const uid = btn.getAttribute("data-tb-close");
      state.textbookOpen?.delete(uid);
      rerenderTextbookHost(uid, "");
    });
  });
}

export function wireTextbookInContainer(container) {
  if (!state.busyTextbook) state.busyTextbook = new Set();
  if (!state.textbookOpen) state.textbookOpen = new Set();
  wireTextbookButtons(container);

  container.querySelectorAll("[data-tb-trigger]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const uid = btn.getAttribute("data-tb-trigger");
      const mid = btn.getAttribute("data-tb-mod") || "";
      if (state.progress?.textbooks?.[uid]) {
        if (state.textbookOpen.has(uid)) state.textbookOpen.delete(uid);
        else state.textbookOpen.add(uid);
        rerenderTextbookHost(uid, mid);
      } else {
        generateTextbook(uid, mid);
      }
    });
  });
}
