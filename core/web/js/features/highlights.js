/* Inline flashcard reading highlights + Quick Flip & Create Flashcard sheet modals */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, getActiveSlug, refreshUsage } from "../api.js";
import { escapeHtml, showToast, costTierPillHtml } from "../components/ui.js";
import { openSheetModal, closeSheetModal } from "../components/modal.js";
import { getFlashcardsForItem, renderFlipCard, renderRatingButtons } from "../components/flashcard.js";
import { appHooks, renderSidebar } from "./shell.js";

export function openQuickFlashcardModal(card, modId, mod) {
  let flipped = false;

  function renderModalCard() {
    const status = state.progress.flashcard_status?.[card.id] || "unseen";
    const bodyHtml = `
      ${renderFlipCard({ card, flipped, status, elId: "quickFcEl", minHeight: "200px" })}
      <div class="modal-actions" style="margin-top:12px;">
        <button type="button" id="quickFcOpenDeckBtn" class="btn btn-sm btn-ghost">${lucide("arrow-down", 12)} open in deck</button>
        <div class="spacer"></div>
        ${renderRatingButtons({ reviewId: "quickFcReviewBtn", gotItId: "quickFcGotItBtn" })}
      </div>`;

    openSheetModal({
      icon: "rectangle-horizontal",
      title: `flashcard · ${card.tag || "concept"}`,
      cardClass: "quick-fc-modal-card",
      bodyHtml,
      onMount() {
        document.getElementById("quickFcEl")?.addEventListener("click", () => {
          flipped = !flipped;
          document.getElementById("quickFcEl")?.classList.toggle("flipped", flipped);
        });

        async function setStatus(nextStatus) {
          const res = await api("/api/progress/flashcard-status", {
            method: "POST",
            body: JSON.stringify({ card_id: card.id, item_id: modId, status: nextStatus }),
          });
          state.progress = res;
          renderSidebar();
          renderModalCard();
          showToast(nextStatus === "mastered" ? "marked mastered (+recall)" : "flagged for review");
        }

        document.getElementById("quickFcGotItBtn")?.addEventListener("click", () => setStatus("mastered"));
        document.getElementById("quickFcReviewBtn")?.addEventListener("click", () => setStatus("review"));
        document.getElementById("quickFcOpenDeckBtn")?.addEventListener("click", () => {
          closeSheetModal();
          const allCards = getFlashcardsForItem(modId, mod);
          const idx = allCards.findIndex((c) => c.id === card.id);
          state.studioTab = "flashcards";
          state.fcFilter = "all";
          state.fcIndex = idx >= 0 ? idx : 0;
          state.fcFlipped = false;
          appHooks.renderAll();
          document.getElementById("assessment-studio")?.scrollIntoView({ behavior: "smooth", block: "start" });
        });
      },
    });
  }

  renderModalCard();
}

export function openCreateFlashcardModal(opts) {
  state.pendingNewFc = { ...opts };
  const autoGen = Boolean(opts.autoGenerate);
  const sourceText = opts.selectedText || opts.back || opts.front || "";

  openSheetModal({
    icon: autoGen ? "sparkles" : "plus",
    title: autoGen ? "ai flashcard" : "create flashcard from reading",
    cardClass: "quick-fc-modal-card",
    bodyHtml: `
      <div id="aiFcStatusRow" class="inline-icon-row muted-text" style="font-size:12px;margin-bottom:8px;${autoGen ? "" : "display:none;"}">
        ${lucide("sparkles", 12)} <span>drafting flashcard with very-low-cost model…</span>
      </div>
      <label class="form-label" for="newFcFront">front (question / concept)</label>
      <input id="newFcFront" class="text-input" type="text" placeholder="what is…" value="${escapeHtml(autoGen ? "" : opts.front || "")}" ${autoGen ? "disabled" : ""} />
      <label class="form-label" for="newFcBack">back (answer)</label>
      <textarea id="newFcBack" class="notes-textarea" style="min-height:110px;" placeholder="key explanation or syntax…" ${autoGen ? "disabled" : ""}>${escapeHtml(autoGen ? "" : opts.back || "")}</textarea>
      <div class="modal-actions">
        ${sourceText ? `<button id="aiDraftFcBtn" type="button" class="btn btn-sm btn-ghost" title="draft sharp Q&A with a very-low-cost Gemini model">${lucide("sparkles", 12)} ai draft</button>` : ""}
        <div class="spacer"></div>
        <button type="button" class="btn btn-ghost" data-close-modal="sheetModal">cancel</button>
        <button id="saveNewFcBtn" type="button" class="btn btn-primary" ${autoGen ? "disabled" : ""}>save & highlight</button>
      </div>`,
    onMount() {
      const frontEl = document.getElementById("newFcFront");
      const backEl = document.getElementById("newFcBack");
      const statusEl = document.getElementById("aiFcStatusRow");
      const aiBtn = document.getElementById("aiDraftFcBtn");
      const saveBtn = document.getElementById("saveNewFcBtn");

      async function runAiDraft() {
        const cur = state.pendingNewFc;
        if (!cur) return;
        const textToUse = (cur.selectedText || backEl?.value || cur.back || frontEl?.value || "").trim();
        if (!textToUse) return showToast("no text to draft from");

        if (statusEl) {
          statusEl.style.display = "inline-flex";
          statusEl.innerHTML = `${lucide("sparkles", 12)} <span>drafting with very-low-cost model…</span>`;
        }
        if (frontEl) frontEl.disabled = true;
        if (backEl) backEl.disabled = true;
        if (aiBtn) aiBtn.disabled = true;
        if (saveBtn) saveBtn.disabled = true;

        try {
          const targetSlug = cur.subject || getActiveSlug();
          const endpoint =
            targetSlug === getActiveSlug()
              ? "/api/gemini/flashcard"
              : `/api/${encodeURIComponent(targetSlug)}/gemini/flashcard`;
          const res = await api(endpoint, {
            method: "POST",
            body: JSON.stringify({
              selected_text: textToUse,
              module_id: cur.itemId || "",
              module_title: cur.moduleTitle || "",
              unit_title: cur.tag || "",
              surrounding_context: cur.surrounding || "",
            }),
          });
          const fc = res.flashcard || {};
          if (frontEl) frontEl.value = fc.front || cur.front || "";
          if (backEl) backEl.value = fc.back || cur.back || "";
          if (fc.tag && state.pendingNewFc) state.pendingNewFc.tag = fc.tag;
          if (statusEl) {
            statusEl.innerHTML = `${lucide("check-circle-2", 12)} <span>drafted with <code>${escapeHtml(fc.model || "flash-lite")}</code></span> ${costTierPillHtml(fc.cost_tier || "very low")}`;
          }
          refreshUsage(renderSidebar);
        } catch (err) {
          refreshUsage(renderSidebar);
          if (frontEl && !frontEl.value) frontEl.value = cur.front || "";
          if (backEl && !backEl.value) backEl.value = cur.back || "";
          if (statusEl) {
            statusEl.innerHTML = `${lucide("alert-triangle", 12)} <span style="color:var(--amber);">${escapeHtml(err.message)}</span>`;
          }
          showToast(err.message);
        } finally {
          if (frontEl) frontEl.disabled = false;
          if (backEl) backEl.disabled = false;
          if (aiBtn) aiBtn.disabled = false;
          if (saveBtn) saveBtn.disabled = false;
          frontEl?.focus();
        }
      }

      aiBtn?.addEventListener("click", runAiDraft);
      if (autoGen) {
        runAiDraft();
      } else {
        setTimeout(() => frontEl?.focus(), 20);
      }

      saveBtn?.addEventListener("click", async () => {
        const front = frontEl.value.trim();
        const back = backEl.value.trim();
        if (!front || !back) return showToast("enter both front and back text");
        const cur = state.pendingNewFc;
        if (!cur) return;
        const targetSlug = cur.subject || getActiveSlug();
        const endpoint =
          targetSlug === getActiveSlug()
            ? "/api/progress/flashcard-add"
            : `/api/${encodeURIComponent(targetSlug)}/progress/flashcard-add`;
        const res = await api(endpoint, {
          method: "POST",
          body: JSON.stringify({
            item_id: cur.itemId || "general",
            front,
            back,
            tag: cur.tag || "custom",
            unit_index: cur.unitIndex ?? null,
            match_type: cur.matchType || "snippet",
            match_key: cur.matchKey || "",
          }),
        });
        if (targetSlug === getActiveSlug()) {
          state.progress = res.progress;
        }
        state.pendingNewFc = null;
        closeSheetModal();
        if (targetSlug === getActiveSlug()) {
          showToast("flashcard saved");
        } else {
          showToast(`flashcard saved to ${targetSlug}`);
        }
      });
    },
  });
}

/* --- User Text Highlights (CSS Custom Highlight API + Context Viewer Modal) --- */

export function findTextRangeInRoot(root, query, prefix = "", suffix = "") {
  if (!root || !query) return null;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const parent = node.parentElement;
      if (!parent || parent.closest("script, style, .katex-mathml, .selection-bar")) {
        return NodeFilter.FILTER_REJECT;
      }
      return node.nodeValue ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
    },
  });
  const nodes = [];
  let full = "";
  let cur;
  while ((cur = walker.nextNode())) {
    nodes.push({ node: cur, start: full.length, len: cur.nodeValue.length });
    full += cur.nodeValue;
  }
  if (!full) return null;
  const fullLower = full.toLowerCase();
  const queryLower = query.toLowerCase();
  const prefixLower = prefix.toLowerCase();
  const suffixLower = suffix.toLowerCase();

  let idx = -1;
  let matchLen = query.length;
  if (prefixLower || suffixLower) {
    const composite = `${prefixLower}${queryLower}${suffixLower}`;
    const cIdx = fullLower.indexOf(composite);
    if (cIdx !== -1) idx = cIdx + prefixLower.length;
  }
  if (idx === -1) idx = fullLower.indexOf(queryLower);
  if (idx === -1) {
    // Whitespace-normalized fallback for multi-element selections
    const normMap = [];
    let normFull = "";
    let prevWs = false;
    for (let i = 0; i < fullLower.length; i += 1) {
      const ch = fullLower[i];
      if (/\s/.test(ch)) {
        if (!prevWs && normFull.length) {
          normFull += " ";
          normMap.push(i);
        }
        prevWs = true;
      } else {
        normFull += ch;
        normMap.push(i);
        prevWs = false;
      }
    }
    const normQuery = queryLower.replace(/\s+/g, " ").trim();
    const nIdx = normQuery.length >= 4 ? normFull.indexOf(normQuery) : -1;
    if (nIdx !== -1) {
      idx = normMap[nIdx];
      const endNorm = Math.min(normMap.length - 1, nIdx + normQuery.length - 1);
      matchLen = normMap[endNorm] - idx + 1;
    }
  }
  if (idx === -1) return null;

  const endIdx = Math.min(full.length, idx + matchLen);
  const startEntry = nodes.find((n) => idx >= n.start && idx < n.start + n.len);
  const endEntry = nodes.find((n) => endIdx > n.start && endIdx <= n.start + n.len);
  if (!startEntry || !endEntry) return null;

  const range = document.createRange();
  range.setStart(startEntry.node, idx - startEntry.start);
  range.setEnd(endEntry.node, endIdx - endEntry.start);
  return range;
}

export function syncHighlightCounts(page, mod) {
  const items = state.progress?.text_highlights?.[mod.id] || [];
  const topBtn = document.getElementById("openHighlightsBtn");
  if (topBtn) {
    topBtn.classList.toggle("btn-primary", items.length > 0);
    const span = topBtn.querySelector("span");
    if (span) span.textContent = `highlights (${items.length})`;
  }
  page?.querySelectorAll("[data-unit-hl-btn]").forEach((btn) => {
    const uid = btn.getAttribute("data-unit-hl-btn");
    const count = items.filter((h) => h.unit_id === uid).length;
    btn.classList.toggle("hidden", count === 0);
    const span = btn.querySelector("span");
    if (span) span.textContent = `${count} ${count === 1 ? "highlight" : "highlights"}`;
  });
}

export function applyModuleTextHighlights(page, mod) {
  if (!page || !mod) return;
  const items = state.progress?.text_highlights?.[mod.id] || [];
  syncHighlightCounts(page, mod);

  if (typeof CSS === "undefined" || !CSS.highlights || typeof Highlight === "undefined") return;
  const ranges = [];
  for (const hl of items) {
    const unitSec = hl.unit_id ? page.querySelector(`section.unit-section#${CSS.escape(hl.unit_id)}`) : null;
    const root = unitSec || page;
    const r = findTextRangeInRoot(root, hl.text, hl.prefix || "", hl.suffix || "");
    if (r) ranges.push(r);
  }
  if (ranges.length) {
    CSS.highlights.set("user-hl", new Highlight(...ranges));
  } else {
    CSS.highlights.delete("user-hl");
  }
}

export async function addTextHighlight({ moduleId, unitId, unitTitle, unitIndex, text, context, prefix, suffix }) {
  const modId = moduleId || "general";
  const res = await api("/api/progress/highlight-add", {
    method: "POST",
    body: JSON.stringify({
      module_id: modId,
      unit_id: unitId || "",
      unit_title: unitTitle || "",
      unit_index: unitIndex ?? null,
      text,
      context: context || "",
      prefix: prefix || "",
      suffix: suffix || "",
    }),
  });
  state.progress = res.progress;
  const mod = state.curriculum?.modules?.find((m) => m.id === modId);
  const page = document.getElementById("pageContainer");
  if (mod && page && state.route.view === "module") {
    applyModuleTextHighlights(page, mod);
  }
  showToast("text highlighted");
  return res.highlight;
}

function renderContextWithMark(context, text) {
  const ctx = String(context || "").trim();
  const q = String(text || "").trim();
  if (!ctx) return "";
  const idx = q ? ctx.toLowerCase().indexOf(q.toLowerCase()) : -1;
  if (idx === -1) return escapeHtml(ctx);
  return `${escapeHtml(ctx.slice(0, idx))}<mark class="hl-inline-mark">${escapeHtml(ctx.slice(idx, idx + q.length))}</mark>${escapeHtml(ctx.slice(idx + q.length))}`;
}

export function openHighlightsModal(mod, { filterUnitId = "" } = {}) {
  let activeUnitId = filterUnitId;

  function renderBody() {
    const allItems = state.progress?.text_highlights?.[mod.id] || [];
    const unitBuckets = [];
    const seenUnits = new Set();
    allItems.forEach((h) => {
      const uid = h.unit_id || "other";
      if (!seenUnits.has(uid)) {
        seenUnits.add(uid);
        unitBuckets.push({
          id: uid,
          label: h.unit_index ? `unit ${h.unit_index}: ${h.unit_title || ""}` : h.unit_title || "module",
          count: allItems.filter((x) => (x.unit_id || "other") === uid).length,
        });
      }
    });

    const visible = activeUnitId
      ? allItems.filter((h) => (h.unit_id || "other") === activeUnitId)
      : allItems;

    const filtersHtml =
      allItems.length > 0
        ? `<div class="hl-filter-row">
            <button type="button" class="btn btn-sm ${!activeUnitId ? "btn-primary" : "btn-ghost"}" data-hl-filter="">all (${allItems.length})</button>
            ${unitBuckets
              .map(
                (b) =>
                  `<button type="button" class="btn btn-sm ${activeUnitId === b.id ? "btn-primary" : "btn-ghost"}" data-hl-filter="${escapeHtml(b.id)}">${escapeHtml(b.label)} (${b.count})</button>`
              )
              .join("")}
          </div>`
        : "";

    const listHtml = visible.length
      ? `<div class="hl-list">
          ${visible
            .slice()
            .reverse()
            .map((h) => {
              const ts = (h.ts || "").replace("T", " ").replace("Z", "").slice(0, 16);
              const unitLabel = h.unit_index ? `unit ${h.unit_index} · ${h.unit_title || ""}` : h.unit_title || mod.title;
              return `
                <div class="hl-item-card" data-hl-card="${escapeHtml(h.id)}">
                  <div class="hl-item-head">
                    <span class="weight-tag">${escapeHtml(unitLabel)}</span>
                    <div class="inline-icon-row" style="gap:4px;">
                      <span class="weight-tag">${escapeHtml(ts)}</span>
                      <button type="button" class="btn btn-sm btn-ghost" data-hl-jump="${escapeHtml(h.id)}" title="jump to highlight">${lucide("arrow-down", 11)} jump</button>
                      <button type="button" class="btn btn-sm btn-ghost" data-hl-del="${escapeHtml(h.id)}" title="remove highlight">${lucide("trash-2", 11)}</button>
                    </div>
                  </div>
                  <div class="hl-quote-box">${escapeHtml(h.text)}</div>
                  ${
                    h.context && h.context.trim() !== h.text.trim()
                      ? `<div class="hl-context-box"><span class="hl-context-label">context block</span><p>${renderContextWithMark(h.context, h.text)}</p></div>`
                      : ""
                  }
                </div>`;
            })
            .join("")}
        </div>`
      : `<div class="chat-empty" style="padding:20px;">no highlighted text yet. select any passage on the page and tap <strong>highlight</strong> to save it with its surrounding context block.</div>`;

    openSheetModal({
      icon: "bookmark",
      title: `highlighted text · ${mod.title}`,
      cardClass: "explain-modal-card",
      bodyHtml: `${filtersHtml}${listHtml}`,
      onMount() {
        document.querySelectorAll("[data-hl-filter]").forEach((btn) => {
          btn.addEventListener("click", () => {
            activeUnitId = btn.getAttribute("data-hl-filter") || "";
            renderBody();
          });
        });

        document.querySelectorAll("[data-hl-del]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const hlId = btn.getAttribute("data-hl-del");
            const res = await api("/api/progress/highlight-delete", {
              method: "POST",
              body: JSON.stringify({ module_id: mod.id, highlight_id: hlId }),
            });
            state.progress = res.progress;
            const page = document.getElementById("pageContainer");
            if (page) applyModuleTextHighlights(page, mod);
            renderBody();
            showToast("highlight removed");
          });
        });

        document.querySelectorAll("[data-hl-jump]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const hlId = btn.getAttribute("data-hl-jump");
            const item = (state.progress?.text_highlights?.[mod.id] || []).find((x) => x.id === hlId);
            closeSheetModal();
            if (!item) return;
            const page = document.getElementById("pageContainer");
            const unitSec = item.unit_id ? page?.querySelector(`section.unit-section#${CSS.escape(item.unit_id)}`) : null;
            const r = findTextRangeInRoot(unitSec || page, item.text, item.prefix || "", item.suffix || "");
            if (r) {
              const targetEl = r.startContainer.nodeType === 3 ? r.startContainer.parentElement : r.startContainer;
              targetEl?.scrollIntoView({ behavior: "smooth", block: "center" });
              targetEl?.classList.add("hl-jump-pulse");
              setTimeout(() => targetEl?.classList.remove("hl-jump-pulse"), 1400);
            } else if (unitSec) {
              unitSec.scrollIntoView({ behavior: "smooth", block: "start" });
            }
          });
        });
      },
    });
  }

  renderBody();
}
