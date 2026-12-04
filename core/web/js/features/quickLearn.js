/* Gemini Quick Learn cheat sheets (per unit, module topic, or exam objective) */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { renderMath } from "../math.js";
import { renderSidebar } from "./shell.js";

export function renderQuickLearnSheetHtml(scope, targetId, moduleId) {
  const ql = state.progress.quick_learns?.[targetId];
  const isBusy = state.busyQuickLearn.has(targetId);
  const isOpen = state.quickLearnOpen.has(targetId);

  if (isBusy) {
    return `
      <div class="ql-sheet">
        <div class="inline-icon-row" style="font-size:13px;color:var(--text-secondary);">
          ${lucide("sparkles", 14)} <span>generating quick learn summary & main concepts with gemini…</span>
        </div>
      </div>`;
  }
  if (!ql || !isOpen) return "";

  const scopeLabel = scope === "unit" ? "unit quick learn" : scope === "objective" ? "objective quick learn" : "topic quick learn";
  const tsShort = (ql.ts || "").replace("T", " ").replace("Z", "").slice(0, 16);

  return `
    <div class="ql-sheet">
      <div class="ql-top">
        <div class="inline-icon-row" style="gap:8px;">
          <span style="color:var(--accent);display:inline-flex;">${lucide("sparkles", 14)}</span>
          <strong style="font-size:13px;">${scopeLabel}</strong>
          <code style="font-size:11px;">${escapeHtml(ql.model || "")}</code>
          <span class="weight-tag">${escapeHtml(tsShort)}</span>
        </div>
        <div style="display:flex;gap:6px;align-items:center;">
          <button type="button" class="btn btn-sm btn-ghost" data-ql-regen="${escapeHtml(targetId)}" data-ql-scope="${escapeHtml(scope)}" data-ql-mod="${escapeHtml(moduleId || "")}">
            ${lucide("rotate-ccw", 12)} regenerate
          </button>
          <button type="button" class="icon-btn" style="width:24px;height:24px;" data-ql-close="${escapeHtml(targetId)}" title="hide">
            ${lucide("x", 13)}
          </button>
        </div>
      </div>

      ${ql.tldr ? `<p class="ql-tldr">${escapeHtml(ql.tldr)}</p>` : ""}

      ${
        ql.main_concepts?.length
          ? `
            <div class="ql-section-title">${lucide("book-open", 12)} main concepts (${ql.main_concepts.length})</div>
            <div class="ql-concepts">
              ${ql.main_concepts
                .map(
                  (c) => `
                  <div class="ql-concept-item">
                    <div class="ql-concept-term">${escapeHtml(c.term)}</div>
                    <div class="ql-concept-desc">${escapeHtml(c.explanation)}</div>
                    ${c.exam_tip ? `<div class="ql-concept-tip">exam tip: ${escapeHtml(c.exam_tip)}</div>` : ""}
                  </div>`
                )
                .join("")}
            </div>`
          : ""
      }

      ${
        ql.key_commands?.length
          ? `
            <div class="ql-section-title">${lucide("cpu", 12)} key syntax & rules</div>
            <div class="ql-cmd-list">
              ${ql.key_commands
                .map(
                  (k) => `
                  <div class="ql-cmd-row">
                    <span class="ql-cmd-label">${escapeHtml(k.label)}</span>
                    <code class="ql-cmd-code">${escapeHtml(k.snippet)}</code>
                  </div>`
                )
                .join("")}
            </div>`
          : ""
      }

      ${
        ql.exam_traps?.length
          ? `
            <div class="ql-section-title" style="color:var(--amber);">${lucide("alert-triangle", 12)} common traps</div>
            <ul class="ql-traps">${ql.exam_traps.map((t) => `<li>${escapeHtml(t)}</li>`).join("")}</ul>`
          : ""
      }

      ${
        ql.memory_hooks?.length
          ? `
            <div class="ql-section-title" style="color:var(--green);">${lucide("check-circle-2", 12)} rapid recall hooks</div>
            <ul class="ql-hooks">${ql.memory_hooks.map((h) => `<li>${escapeHtml(h)}</li>`).join("")}</ul>`
          : ""
      }
    </div>`;
}

export function wireQuickLearnInContainer(container) {
  function refreshHost(targetId) {
    const host = container.querySelector(`[data-ql-host="${targetId}"]`);
    if (!host) return;
    const scope = host.getAttribute("data-ql-scope") || "unit";
    const modId = host.getAttribute("data-ql-mod") || "";
    host.innerHTML = renderQuickLearnSheetHtml(scope, targetId, modId);
    renderMath(host);

    const trig = container.querySelector(`[data-ql-trigger][data-ql-id="${targetId}"] span`);
    if (trig) {
      const hasSaved = Boolean(state.progress.quick_learns?.[targetId]);
      const isOpen = state.quickLearnOpen.has(targetId);
      trig.textContent = hasSaved
        ? isOpen
          ? scope === "unit" ? "hide summary" : "hide quick learn"
          : "quick learn"
        : scope === "unit"
        ? "quick learn"
        : scope === "objective"
        ? "quick learn summary"
        : "quick learn topic";
    }

    host.querySelector(`[data-ql-close="${targetId}"]`)?.addEventListener("click", () => {
      state.quickLearnOpen.delete(targetId);
      refreshHost(targetId);
    });
    host.querySelector(`[data-ql-regen="${targetId}"]`)?.addEventListener("click", () => {
      generateQuickLearn(scope, targetId, modId);
    });
  }

  async function generateQuickLearn(scope, targetId, moduleId) {
    if (state.busyQuickLearn.has(targetId)) return;
    state.busyQuickLearn.add(targetId);
    state.quickLearnOpen.add(targetId);
    refreshHost(targetId);
    try {
      const res = await api("/api/gemini/quick-learn", {
        method: "POST",
        body: JSON.stringify({ scope, target_id: targetId, module_id: moduleId }),
      });
      state.progress = res.progress;
      refreshUsage(renderSidebar);
      showToast("quick learn summary generated");
    } catch (err) {
      showToast(err.message);
      if (!state.progress.quick_learns?.[targetId]) state.quickLearnOpen.delete(targetId);
    } finally {
      state.busyQuickLearn.delete(targetId);
      refreshHost(targetId);
    }
  }

  container.querySelectorAll("[data-ql-trigger]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const scope = btn.getAttribute("data-ql-trigger");
      const targetId = btn.getAttribute("data-ql-id");
      const modId = btn.getAttribute("data-ql-mod") || "";
      if (state.progress.quick_learns?.[targetId]) {
        state.quickLearnOpen.has(targetId) ? state.quickLearnOpen.delete(targetId) : state.quickLearnOpen.add(targetId);
        refreshHost(targetId);
      } else {
        generateQuickLearn(scope, targetId, modId);
      }
    });
  });

  container.querySelectorAll("[data-ql-host]").forEach((host) => {
    const tid = host.getAttribute("data-ql-host");
    if (state.quickLearnOpen.has(tid)) refreshHost(tid);
  });
}
