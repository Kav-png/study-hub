/* Floating text-selection bar: Explain Simply (Gemini) + Make Flashcard */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { openSheetModal, closeSheetModal } from "../components/modal.js";
import { openAskThreadModal } from "../components/askThread.js";
import { addTextHighlight, openCreateFlashcardModal } from "./highlights.js";
import { renderSidebar } from "./shell.js";
import { readSelection } from "./readAloud.js";

async function openExplainSelectionModal(selCtx, differentAnalogy = false) {
  const quotePreview =
    selCtx.selectedText.length > 220 ? selCtx.selectedText.slice(0, 220) + "…" : selCtx.selectedText;

  openSheetModal({
    icon: "sparkles",
    title: "explain simply",
    cardClass: "explain-modal-card",
    bodyHtml: `
      <div class="explain-quote">"${escapeHtml(quotePreview)}"</div>
      <div class="inline-icon-row" style="font-size:13px;color:var(--text-secondary);padding:16px 0;">
        ${lucide("sparkles", 15)} <span>breaking this down in plain english with a visual example…</span>
      </div>`,
  });

  try {
    const res = await api("/api/gemini/explain", {
      method: "POST",
      body: JSON.stringify({
        selected_text: selCtx.selectedText,
        module_id: selCtx.itemId || "",
        module_title: selCtx.moduleTitle || "",
        unit_title: selCtx.tag || "",
        surrounding_context: selCtx.surrounding || "",
        different_analogy: differentAnalogy,
      }),
    });
    refreshUsage(renderSidebar);
    const ex = res.explanation || {};

    openSheetModal({
      icon: "sparkles",
      title: ex.title || "explain simply",
      cardClass: "explain-modal-card",
      bodyHtml: `
        <div class="explain-quote">"${escapeHtml(quotePreview)}"</div>

        <div class="explain-block">
          <div class="explain-label">${lucide("info", 12)} in plain english</div>
          <p class="explain-text">${escapeHtml(ex.laymans_terms || "")}</p>
        </div>

        <div class="explain-block">
          <div class="explain-label" style="color:var(--accent);">${lucide("eye", 12)} easy to visualise</div>
          <div class="explain-analogy-box">${escapeHtml(ex.visual_analogy || "")}</div>
        </div>

        ${
          ex.applied_example || ex.databricks_example
            ? `
              <div class="explain-block">
                <div class="explain-label">${lucide("cpu", 12)} ${escapeHtml(state.subject?.example_label || "in practice")}</div>
                <div class="explain-code-box">${escapeHtml(ex.applied_example || ex.databricks_example)}</div>
              </div>`
            : ""
        }

        ${
          ex.takeaway
            ? `
              <div class="explain-block" style="margin-bottom:4px;">
                <div class="explain-label" style="color:var(--green);">${lucide("check-circle-2", 12)} one-line takeaway</div>
                <div class="explain-takeaway">${escapeHtml(ex.takeaway)}</div>
              </div>`
            : ""
        }

        <div class="modal-actions">
          <button type="button" id="explainAnotherAnalogyBtn" class="btn btn-sm btn-ghost">${lucide("rotate-ccw", 12)} another analogy</button>
          ${selCtx.itemId ? `<button type="button" id="explainSaveFcBtn" class="btn btn-sm">${lucide("plus", 12)} save as flashcard</button>` : ""}
          <div class="spacer"></div>
          <code style="font-size:11px;color:var(--text-muted);">${escapeHtml(ex.model || "")}</code>
          <button type="button" class="btn btn-sm btn-primary" data-close-modal="sheetModal">done</button>
        </div>`,
      onMount() {
        document.getElementById("explainAnotherAnalogyBtn")?.addEventListener("click", () => {
          openExplainSelectionModal(selCtx, true);
        });
        document.getElementById("explainSaveFcBtn")?.addEventListener("click", () => {
          closeSheetModal();
          const backCombined = [ex.laymans_terms, ex.visual_analogy ? `analogy: ${ex.visual_analogy}` : ""]
            .filter(Boolean)
            .join("\n\n");
          openCreateFlashcardModal({
            itemId: selCtx.itemId,
            unitIndex: selCtx.unitIndex,
            tag: selCtx.tag,
            matchType: "snippet",
            matchKey: selCtx.matchKey,
            front: `explain: ${ex.title || selCtx.tag}`,
            back: backCombined,
          });
        });
      },
    });
  } catch (err) {
    refreshUsage(renderSidebar);
    openSheetModal({
      icon: "sparkles",
      title: "explain simply",
      cardClass: "explain-modal-card",
      bodyHtml: `
        <div class="explain-quote">"${escapeHtml(quotePreview)}"</div>
        <div class="notion-callout callout-warning">
          <div class="callout-icon">${lucide("alert-triangle", 15)}</div>
          <div class="callout-body">
            <div class="callout-title">could not explain selection</div>
            <p>${escapeHtml(err.message)}</p>
          </div>
        </div>`,
    });
  }
}

export function wireSelectionCoach() {
  const selBar = document.getElementById("selectionBar");
  const selExplainBtn = document.getElementById("selectionExplainBtn");
  const selHighlightBtn = document.getElementById("selectionHighlightBtn");
  const selAskBtn = document.getElementById("selectionAskBtn");
  const selSpeakBtn = document.getElementById("selectionSpeakBtn");
  const selAiFcBtn = document.getElementById("selectionAiFcBtn");
  if (!selBar || !selExplainBtn) return;

  let pendingSelection = null;
  let selTimer = null;
  let scrollRaf = 0;

  function hideSelectionBar() {
    pendingSelection = null;
    selBar.classList.add("hidden");
  }

  function positionDesktopBar(sel, canSaveCard) {
    const rect = sel.getRangeAt(0).getBoundingClientRect();
    if (rect.bottom < 48 || rect.top > window.innerHeight - 20) {
      selBar.classList.add("hidden");
      return false;
    }
    const barW = Math.min(canSaveCard ? 470 : 290, window.innerWidth - 24);
    selBar.style.top = `${Math.max(54, rect.top - 48)}px`;
    selBar.style.left = `${Math.max(12, Math.min(window.innerWidth - barW - 12, rect.left + rect.width / 2 - barW / 2))}px`;
    return true;
  }

  function syncSelectionBar() {
    if (!["module", "objective", "skills"].includes(state.route.view)) {
      return hideSelectionBar();
    }
    const sel = window.getSelection();
    const text = sel ? sel.toString().trim() : "";
    if (!sel || sel.isCollapsed || !sel.rangeCount || text.length < 4) {
      return hideSelectionBar();
    }
    const anchorNode = sel.anchorNode?.nodeType === 3 ? sel.anchorNode.parentElement : sel.anchorNode;
    if (anchorNode?.closest?.(".modal-overlay, .selection-bar, textarea, input")) {
      return hideSelectionBar();
    }
    if (!anchorNode?.closest?.(".md-body, .skills-checklist, .ql-sheet, .mcq-stem, .mcq-explanation, .vid-note-panel")) {
      return hideSelectionBar();
    }

    const unitSec = anchorNode?.closest?.("section.unit-section");
    const blockEl = anchorNode?.closest?.("p, li, div, section");
    const currentItem =
      state.route.view === "module"
        ? state.curriculum?.modules?.find((m) => m.id === state.route.id)
        : state.route.view === "objective"
        ? state.curriculum?.objectives?.find((o) => o.id === state.route.id)
        : null;

    const unitTitle = unitSec?.getAttribute("data-unit-title") || currentItem?.title || state.subject?.short_name || "study";
    const unitIndex = unitSec ? Number(unitSec.getAttribute("data-unit-index")) : null;

    const blockText = (blockEl?.textContent || "").trim();
    const selPos = blockText ? blockText.toLowerCase().indexOf(text.toLowerCase()) : -1;
    const prefix = selPos > 0 ? blockText.slice(Math.max(0, selPos - 40), selPos) : "";
    const suffix = selPos >= 0 ? blockText.slice(selPos + text.length, selPos + text.length + 40) : "";

    pendingSelection = {
      selectedText: text,
      anchorEl: blockEl || anchorNode,
      surrounding: blockText.slice(0, 1400),
      prefix,
      suffix,
      moduleTitle: currentItem?.title || state.subject?.title || "study guide",
      itemId: state.route.view === "module" || state.route.view === "objective" ? state.route.id : "",
      unitId: unitSec?.id || "",
      unitIndex,
      tag: unitTitle,
      matchType: "snippet",
      matchKey: text.slice(0, 60).toLowerCase(),
      front: `explain: ${text.slice(0, 72)}${text.length > 72 ? "…" : ""}`,
      back: text.slice(0, 420),
    };

    const canSaveCard = Boolean(pendingSelection.itemId);
    selAiFcBtn?.classList.toggle("hidden", !canSaveCard);
    selBar.querySelectorAll("[data-fc-sep]").forEach((sep) => sep.classList.toggle("hidden", !canSaveCard));

    const isCoarsePointer = window.matchMedia?.("(pointer: coarse)")?.matches;
    if (isCoarsePointer) {
      selBar.classList.add("selection-bar-docked");
      selBar.style.top = "";
      selBar.style.left = "";
      const ttsDock = document.getElementById("ttsDock");
      const ttsVisible = ttsDock && !ttsDock.classList.contains("hidden");
      selBar.style.bottom = ttsVisible ? `${ttsDock.offsetHeight + 24}px` : "";
    } else {
      selBar.classList.remove("selection-bar-docked");
      selBar.style.bottom = "";
      if (!positionDesktopBar(sel, canSaveCard)) return;
    }
    selBar.classList.remove("hidden");
  }

  const repositionOnScroll = () => {
    scrollRaf = 0;
    if (!pendingSelection || selBar.classList.contains("selection-bar-docked")) return;
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) return hideSelectionBar();
    if (positionDesktopBar(sel, Boolean(pendingSelection.itemId))) {
      selBar.classList.remove("hidden");
    }
  };

  const scheduleReposition = () => {
    if (!pendingSelection || selBar.classList.contains("selection-bar-docked")) return;
    if (!scrollRaf) scrollRaf = requestAnimationFrame(repositionOnScroll);
  };

  document.getElementById("contentLayout")?.addEventListener("scroll", scheduleReposition, { passive: true });
  window.addEventListener("resize", scheduleReposition, { passive: true });

  document.addEventListener("mouseup", () => {
    clearTimeout(selTimer);
    syncSelectionBar();
  });

  document.addEventListener("selectionchange", () => {
    clearTimeout(selTimer);
    selTimer = setTimeout(syncSelectionBar, 140);
  });

  function bindActionButton(btn, handler) {
    if (!btn) return;
    const run = () => {
      if (!pendingSelection) return;
      const ctx = { ...pendingSelection };
      pendingSelection = null;
      clearTimeout(selTimer);
      selBar.classList.add("hidden");
      window.getSelection()?.removeAllRanges();
      handler(ctx);
    };
    btn.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      run();
    });
    btn.addEventListener("click", (e) => {
      if (e.detail === 0) run();
    });
  }

  bindActionButton(selExplainBtn, (ctx) => openExplainSelectionModal(ctx, false));
  bindActionButton(selHighlightBtn, (ctx) => {
    addTextHighlight({
      moduleId: ctx.itemId || "general",
      unitId: ctx.unitId || "",
      unitTitle: ctx.tag || "",
      unitIndex: ctx.unitIndex,
      text: ctx.selectedText,
      context: ctx.surrounding || "",
      prefix: ctx.prefix || "",
      suffix: ctx.suffix || "",
    }).catch((err) => showToast(err.message || "could not highlight"));
  });
  bindActionButton(selAskBtn, (ctx) => {
    openAskThreadModal({
      selCtx: ctx,
      onUpdated: () => renderSidebar(),
      onConvertToFlashcard: (fcCtx) => openCreateFlashcardModal(fcCtx),
    });
  });
  bindActionButton(selSpeakBtn, (ctx) => {
    readSelection(ctx.selectedText, ctx.anchorEl, ctx.tag || "selection");
  });
  bindActionButton(selAiFcBtn, (ctx) => openCreateFlashcardModal({ ...ctx, autoGenerate: true }));
}
