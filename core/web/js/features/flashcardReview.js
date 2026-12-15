/* Human-in-the-Loop Flashcard Drafting, Review Queue & Deck Curation */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { formatInlineCode, getFlashcardsForItem } from "../components/flashcard.js";
import { renderMath } from "../math.js";
import { renderSidebar } from "./shell.js";

function typeLabel(cardType) {
  const t = String(cardType || "concept").toLowerCase();
  if (t === "formula") return "formula";
  if (t === "trap") return "exam trap";
  if (t === "compare") return "compare";
  return "concept";
}

function getDraftBatch(itemId) {
  return state.fcDrafts[itemId] || null;
}

export function renderFlashcardDraftPanelHtml(itemId, item) {
  const prefs = state.fcDraftPrefs;
  const batch = getDraftBatch(itemId);
  const sources = Array.isArray(state.progress?.source_materials?.[itemId])
    ? state.progress.source_materials[itemId].filter((s) => s.enabled !== false)
    : [];
  const clPtsCount = (item?.units || []).reduce(
    (sum, u) => sum + ((state.progress?.unit_checklists?.[u.id]?.points || []).length),
    0
  );
  const loCount = (item?.units || []).reduce(
    (sum, u) => sum + ((u.lo_items || []).length),
    0
  );
  const errCount = (state.progress?.error_log || []).filter(
    (e) => e.module_id === itemId && !e.resolved
  ).length;
  const draftCards = batch?.cards || [];
  const keptCount = draftCards.filter((c) => c.keep !== false).length;

  return `
    <div class="fc-draft-panel" data-fc-draft-root="${escapeHtml(itemId)}">
      <div class="fc-draft-head">
        <div>
          <h3 class="fc-draft-title">${lucide("sparkles", 14)} draft flashcards for review</h3>
          <p class="muted-text" style="margin:2px 0 0;font-size:12px;">
            uses ${clPtsCount ? `${clPtsCount} checklist bullets` : `${loCount} learning objectives`}${sources.length ? ` + ${sources.length} uploaded note${sources.length > 1 ? "s" : ""}` : ""}${errCount ? ` + ${errCount} error-log rule${errCount > 1 ? "s" : ""}` : ""}. review and trim before anything enters your deck.
          </p>
        </div>
        <button type="button" class="btn btn-sm btn-ghost" data-fc-draft-close="${escapeHtml(itemId)}" title="hide generator">${lucide("x", 13)}</button>
      </div>

      <div class="fc-draft-grid">
        <label class="src-field">
          <span>cards to draft</span>
          <select class="text-input" data-fc-pref="count">
            ${[6, 8, 12, 16, 20]
              .map((n) => `<option value="${n}" ${prefs.count === n ? "selected" : ""}>${n} cards</option>`)
              .join("")}
          </select>
        </label>
        <label class="src-field">
          <span>source material</span>
          <select class="text-input" data-fc-pref="source_scope">
            <option value="checklist_and_notes" ${prefs.source_scope === "checklist_and_notes" ? "selected" : ""}>checklist + my notes</option>
            <option value="checklist_only" ${prefs.source_scope === "checklist_only" ? "selected" : ""}>checklist / LOs only</option>
            <option value="notes_only" ${prefs.source_scope === "notes_only" ? "selected" : ""}>my notes only</option>
          </select>
        </label>
        <label class="src-field">
          <span>card style</span>
          <select class="text-input" data-fc-pref="style">
            <option value="high_yield" ${prefs.style === "high_yield" ? "selected" : ""}>high-yield exam mix</option>
            <option value="checklist_coverage" ${prefs.style === "checklist_coverage" ? "selected" : ""}>checklist sweep</option>
            <option value="formulas" ${prefs.style === "formulas" ? "selected" : ""}>formulas &amp; mechanics</option>
            <option value="traps" ${prefs.style === "traps" ? "selected" : ""}>exam traps &amp; compare</option>
          </select>
        </label>
        <label class="src-field">
          <span>checklist priority</span>
          <select class="text-input" data-fc-pref="checklist_focus">
            <option value="all" ${prefs.checklist_focus === "all" ? "selected" : ""}>all bullets / LOs</option>
            <option value="untested_and_weak" ${prefs.checklist_focus === "untested_and_weak" ? "selected" : ""}>untested &amp; weak only</option>
          </select>
        </label>
      </div>

      <div class="fc-draft-foot">
        <input class="text-input raw-case" type="text" data-fc-pref-focus placeholder="optional focus (e.g. only Bayes calculations, ignore basic axioms)" maxlength="400" value="${escapeHtml(prefs.focus_prompt || "")}" />
        <label class="inline-icon-row" style="font-size:12px;color:var(--text-secondary);cursor:pointer;white-space:nowrap;">
          <input type="checkbox" data-fc-pref-errlog ${prefs.include_error_log ? "checked" : ""} />
          <span>include error log</span>
        </label>
        <button type="button" class="btn btn-sm btn-primary" data-fc-run-draft="${escapeHtml(itemId)}" ${state.busyFcDraft ? "disabled" : ""}>
          ${lucide("sparkles", 12)} <span>${state.busyFcDraft ? "drafting…" : draftCards.length ? "draft fresh batch" : "draft cards for review"}</span>
        </button>
      </div>

      ${
        draftCards.length
          ? `
          <div class="fc-review-box">
            <div class="fc-review-head">
              <div>
                <strong>review before adding · ${keptCount} of ${draftCards.length} selected</strong>
                <div class="muted-text" style="font-size:11.5px;margin-top:2px;">
                  nothing is saved yet — uncheck or drop weak cards, edit wording if needed, then approve the rest.
                  ${batch?.meta?.skipped_duplicates ? ` (${batch.meta.skipped_duplicates} duplicate fronts auto-skipped.)` : ""}
                </div>
              </div>
              <div class="inline-icon-row" style="gap:6px;flex-wrap:wrap;">
                <button type="button" class="btn btn-sm btn-ghost" data-fc-draft-keepall="${escapeHtml(itemId)}">keep all</button>
                <button type="button" class="btn btn-sm btn-ghost" data-fc-draft-dropall="${escapeHtml(itemId)}">drop all</button>
                <button type="button" class="btn btn-sm btn-ghost" style="color:var(--red);" data-fc-draft-discard="${escapeHtml(itemId)}">discard batch</button>
                <button type="button" class="btn btn-sm btn-success" data-fc-draft-commit="${escapeHtml(itemId)}" ${keptCount === 0 ? "disabled" : ""}>
                  ${lucide("check-circle-2", 12)} <span>approve &amp; add ${keptCount} card${keptCount === 1 ? "" : "s"}</span>
                </button>
              </div>
            </div>

            <div class="fc-draft-list">
              ${draftCards
                .map((d, idx) => {
                  const kept = d.keep !== false;
                  return `
                    <article class="fc-draft-card ${kept ? "" : "is-rejected"}" data-fc-draft-idx="${idx}">
                      <div class="fc-draft-card-top">
                        <label class="inline-icon-row" style="cursor:pointer;font-size:12px;">
                          <input type="checkbox" data-fc-draft-keep="${idx}" ${kept ? "checked" : ""} />
                          <span style="font-weight:600;color:${kept ? "var(--text-primary)" : "var(--text-muted)"};">${kept ? "keep" : "dropped"}</span>
                        </label>
                        <div class="inline-icon-row" style="gap:6px;flex-wrap:wrap;min-width:0;">
                          <span class="tag-chip">${escapeHtml(typeLabel(d.card_type))}</span>
                          <span class="tag-chip raw-case">${escapeHtml(d.tag || "concept")}</span>
                          ${d.source_ref ? `<span class="fc-draft-source raw-case">${escapeHtml(d.source_ref)}</span>` : ""}
                          <button type="button" class="btn btn-sm btn-ghost" data-fc-draft-toggle="${idx}" title="${kept ? "remove from batch" : "restore card"}">
                            ${lucide(kept ? "trash-2" : "rotate-ccw", 12)} <span>${kept ? "drop" : "restore"}</span>
                          </button>
                        </div>
                      </div>

                      <div class="fc-draft-qa">
                        <div class="fc-draft-q raw-case"><span class="fc-draft-side">Q</span><div>${formatInlineCode(d.front)}</div></div>
                        <div class="fc-draft-a raw-case"><span class="fc-draft-side">A</span><div>${formatInlineCode(d.back)}</div></div>
                      </div>

                      <details class="src-preview-fold">
                        <summary>edit card wording before adding</summary>
                        <div class="src-edit-box">
                          <div style="display:grid;grid-template-columns:1fr 140px;gap:8px;">
                            <input class="text-input raw-case" type="text" data-fc-draft-edit-tag="${idx}" value="${escapeHtml(d.tag || "")}" placeholder="subtopic tag" maxlength="60" />
                            <select class="text-input" data-fc-draft-edit-type="${idx}">
                              ${["concept", "formula", "trap", "compare"]
                                .map((t) => `<option value="${t}" ${d.card_type === t ? "selected" : ""}>${typeLabel(t)}</option>`)
                                .join("")}
                            </select>
                          </div>
                          <textarea class="notes-textarea raw-case" rows="2" data-fc-draft-edit-front="${idx}" placeholder="front prompt">${escapeHtml(d.front || "")}</textarea>
                          <textarea class="notes-textarea raw-case" rows="3" data-fc-draft-edit-back="${idx}" placeholder="back answer">${escapeHtml(d.back || "")}</textarea>
                        </div>
                      </details>
                    </article>`;
                })
                .join("")}
            </div>
          </div>`
          : ""
      }
    </div>`;
}

export function renderFlashcardManageListHtml(itemId, item) {
  const allCards = getFlashcardsForItem(itemId, item);
  const statuses = state.progress?.flashcard_status || {};

  return `
    <div class="fc-manage-wrap" data-fc-manage-root="${escapeHtml(itemId)}">
      <details class="fc-add-manual">
        <summary>${lucide("plus", 12)} add a flashcard manually</summary>
        <form class="src-paste-form" data-fc-manual-form="${escapeHtml(itemId)}">
          <div style="display:grid;grid-template-columns:1fr 160px;gap:8px;">
            <input class="text-input raw-case" type="text" data-fc-manual-front placeholder="front prompt / question (supports LaTeX $...$)" maxlength="600" required />
            <input class="text-input raw-case" type="text" data-fc-manual-tag placeholder="tag (optional)" maxlength="60" />
          </div>
          <textarea class="notes-textarea raw-case" rows="3" data-fc-manual-back placeholder="concise answer / formula / trap rule..." maxlength="1500" required></textarea>
          <div style="display:flex;justify-content:flex-end;">
            <button type="submit" class="btn btn-sm btn-primary">${lucide("plus", 12)} save card to deck</button>
          </div>
        </form>
      </details>

      ${
        !allCards.length
          ? `<div class="chat-empty">no flashcards saved yet — click <strong>draft cards (review)</strong> to generate from checklists &amp; notes.</div>`
          : `<div class="sn-fc-list">
              ${allCards
                .map((c, idx) => {
                  const st = statuses[c.id] || "unseen";
                  const isCustom = c.source !== "essential";
                  return `
                    <div class="sn-fc-list-item ${st === "mastered" ? "is-mastered" : ""}">
                      <div class="sn-fc-list-meta">
                        <div class="inline-icon-row" style="gap:6px;flex-wrap:wrap;">
                          <span class="tag-chip raw-case">${escapeHtml(c.tag || "concept")}</span>
                          ${c.card_type ? `<span class="tag-chip">${escapeHtml(typeLabel(c.card_type))}</span>` : ""}
                          <span class="weight-tag">${isCustom ? "curated" : "essential"} · #${idx + 1}</span>
                          ${c.source_ref ? `<span class="fc-draft-source raw-case">${escapeHtml(c.source_ref)}</span>` : ""}
                        </div>
                        <div class="inline-icon-row" style="gap:4px;">
                          <button type="button" class="btn btn-sm ${st === "review" ? "btn-primary" : "btn-ghost"}" data-fc-list-rate="${escapeHtml(c.id)}" data-fc-rate-val="review" title="mark needs review">
                            ${lucide("rotate-ccw", 11)}
                          </button>
                          <button type="button" class="btn btn-sm ${st === "mastered" ? "btn-success" : "btn-ghost"}" data-fc-list-rate="${escapeHtml(c.id)}" data-fc-rate-val="mastered" title="mark got it">
                            ${lucide("check-circle-2", 11)}
                          </button>
                          ${
                            isCustom
                              ? `<button type="button" class="icon-btn" data-fc-del="${escapeHtml(c.id)}" title="delete flashcard">${lucide("trash-2", 13)}</button>`
                              : ""
                          }
                        </div>
                      </div>
                      <div class="sn-fc-list-q raw-case">${formatInlineCode(c.front)}</div>
                      <div class="sn-fc-list-a raw-case">${formatInlineCode(c.back)}</div>
                      ${
                        isCustom
                          ? `<details class="src-preview-fold" style="margin-top:6px;">
                              <summary>edit card</summary>
                              <div class="src-edit-box">
                                <input class="text-input raw-case" type="text" data-fc-edit-tag="${escapeHtml(c.id)}" value="${escapeHtml(c.tag || "")}" maxlength="60" placeholder="tag" />
                                <textarea class="notes-textarea raw-case" rows="2" data-fc-edit-front="${escapeHtml(c.id)}">${escapeHtml(c.front || "")}</textarea>
                                <textarea class="notes-textarea raw-case" rows="3" data-fc-edit-back="${escapeHtml(c.id)}">${escapeHtml(c.back || "")}</textarea>
                                <div style="display:flex;justify-content:flex-end;">
                                  <button type="button" class="btn btn-sm" data-fc-save-edit="${escapeHtml(c.id)}">save changes</button>
                                </div>
                              </div>
                            </details>`
                          : ""
                      }
                    </div>`;
                })
                .join("")}
            </div>`
      }
    </div>`;
}

export function wireFlashcardReview(container, itemId, item, { onDeckChanged } = {}) {
  const notify = () => {
    if (typeof onDeckChanged === "function") onDeckChanged();
  };

  container.querySelector(`[data-fc-draft-close="${CSS.escape(itemId)}"]`)?.addEventListener("click", () => {
    state.fcDraftPanelOpen[itemId] = false;
    notify();
  });

  container.querySelectorAll("[data-fc-pref]").forEach((sel) => {
    sel.addEventListener("change", () => {
      const k = sel.getAttribute("data-fc-pref");
      state.fcDraftPrefs[k] = k === "count" ? Number(sel.value) || 8 : sel.value;
    });
  });

  container.querySelector("[data-fc-pref-focus]")?.addEventListener("input", (ev) => {
    state.fcDraftPrefs.focus_prompt = ev.target.value;
  });

  container.querySelector("[data-fc-pref-errlog]")?.addEventListener("change", (ev) => {
    state.fcDraftPrefs.include_error_log = Boolean(ev.target.checked);
  });

  container.querySelector(`[data-fc-run-draft="${CSS.escape(itemId)}"]`)?.addEventListener("click", async () => {
    if (state.busyFcDraft) return;
    state.busyFcDraft = true;
    notify();
    try {
      const p = state.fcDraftPrefs;
      const res = await api("/api/gemini/draft-flashcards", {
        method: "POST",
        body: JSON.stringify({
          item_id: itemId,
          count: p.count,
          style: p.style,
          source_scope: p.source_scope,
          checklist_focus: p.checklist_focus,
          include_error_log: p.include_error_log,
          focus_prompt: p.focus_prompt,
        }),
      });
      state.fcDrafts[itemId] = {
        cards: (res.drafts || []).map((c) => ({ ...c, keep: true })),
        meta: res.meta || {},
      };
      state.fcDraftPanelOpen[itemId] = true;
      refreshUsage(renderSidebar);
      showToast(`drafted ${res.drafts.length} flashcards for your review`);
    } catch (err) {
      showToast(err.message || "failed to draft flashcards");
    } finally {
      state.busyFcDraft = false;
      notify();
    }
  });

  const batch = getDraftBatch(itemId);
  if (batch?.cards?.length) {
    const syncReviewHead = () => {
      const kept = batch.cards.filter((c) => c.keep !== false).length;
      const commitBtn = container.querySelector(`[data-fc-draft-commit="${CSS.escape(itemId)}"]`);
      if (commitBtn) {
        commitBtn.disabled = kept === 0;
        const lbl = commitBtn.querySelector("span");
        if (lbl) lbl.textContent = `approve & add ${kept} card${kept === 1 ? "" : "s"}`;
      }
      const headStrong = container.querySelector(".fc-review-head strong");
      if (headStrong) headStrong.textContent = `review before adding · ${kept} of ${batch.cards.length} selected`;
    };

    container.querySelectorAll("[data-fc-draft-keep]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const idx = Number(cb.getAttribute("data-fc-draft-keep"));
        if (!batch.cards[idx]) return;
        batch.cards[idx].keep = cb.checked;
        notify();
      });
    });

    container.querySelectorAll("[data-fc-draft-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.getAttribute("data-fc-draft-toggle"));
        if (!batch.cards[idx]) return;
        batch.cards[idx].keep = batch.cards[idx].keep === false;
        notify();
      });
    });

    container.querySelectorAll("[data-fc-draft-edit-tag]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const idx = Number(inp.getAttribute("data-fc-draft-edit-tag"));
        if (batch.cards[idx]) batch.cards[idx].tag = inp.value;
      });
    });
    container.querySelectorAll("[data-fc-draft-edit-type]").forEach((sel) => {
      sel.addEventListener("change", () => {
        const idx = Number(sel.getAttribute("data-fc-draft-edit-type"));
        if (batch.cards[idx]) batch.cards[idx].card_type = sel.value;
      });
    });
    container.querySelectorAll("[data-fc-draft-edit-front]").forEach((ta) => {
      ta.addEventListener("input", () => {
        const idx = Number(ta.getAttribute("data-fc-draft-edit-front"));
        if (batch.cards[idx]) {
          batch.cards[idx].front = ta.value;
          const cardEl = ta.closest("[data-fc-draft-idx]")?.querySelector(".fc-draft-q div");
          if (cardEl) {
            cardEl.innerHTML = formatInlineCode(ta.value);
            renderMath(cardEl);
          }
        }
      });
    });
    container.querySelectorAll("[data-fc-draft-edit-back]").forEach((ta) => {
      ta.addEventListener("input", () => {
        const idx = Number(ta.getAttribute("data-fc-draft-edit-back"));
        if (batch.cards[idx]) {
          batch.cards[idx].back = ta.value;
          const cardEl = ta.closest("[data-fc-draft-idx]")?.querySelector(".fc-draft-a div");
          if (cardEl) {
            cardEl.innerHTML = formatInlineCode(ta.value);
            renderMath(cardEl);
          }
        }
      });
    });

    container.querySelector(`[data-fc-draft-keepall="${CSS.escape(itemId)}"]`)?.addEventListener("click", () => {
      batch.cards.forEach((c) => { c.keep = true; });
      syncReviewHead();
      notify();
    });
    container.querySelector(`[data-fc-draft-dropall="${CSS.escape(itemId)}"]`)?.addEventListener("click", () => {
      batch.cards.forEach((c) => { c.keep = false; });
      syncReviewHead();
      notify();
    });
    container.querySelector(`[data-fc-draft-discard="${CSS.escape(itemId)}"]`)?.addEventListener("click", () => {
      delete state.fcDrafts[itemId];
      notify();
      showToast("discarded draft batch — deck unchanged");
    });

    container.querySelector(`[data-fc-draft-commit="${CSS.escape(itemId)}"]`)?.addEventListener("click", async (ev) => {
      const selected = batch.cards
        .filter((c) => c.keep !== false && String(c.front || "").trim() && String(c.back || "").trim())
        .map((c) => ({
          front: String(c.front).trim(),
          back: String(c.back).trim(),
          tag: String(c.tag || "curated").trim(),
          card_type: c.card_type || "concept",
          source_ref: c.source_ref || "",
        }));
      if (!selected.length) return showToast("select at least one valid card first");
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const res = await api("/api/progress/flashcards-commit", {
          method: "POST",
          body: JSON.stringify({ item_id: itemId, cards: selected, replace: false }),
        });
        state.progress = res.progress;
        delete state.fcDrafts[itemId];
        state.fcDraftPanelOpen[itemId] = false;
        state.fcFilter = "all";
        const deckTotal = getFlashcardsForItem(itemId, item).length;
        state.fcIndex = Math.max(0, deckTotal - (res.added?.length || 0));
        state.fcFlipped = false;
        renderSidebar();
        notify();
        showToast(`approved & added ${res.count} flashcards to deck`);
      } catch (err) {
        btn.disabled = false;
        showToast(err.message || "failed to save flashcards");
      }
    });
  }

  container.querySelector(`[data-fc-manual-form="${CSS.escape(itemId)}"]`)?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const front = container.querySelector("[data-fc-manual-front]")?.value.trim() || "";
    const back = container.querySelector("[data-fc-manual-back]")?.value.trim() || "";
    const tag = container.querySelector("[data-fc-manual-tag]")?.value.trim() || "custom";
    if (!front || !back) return showToast("enter both front and back");
    try {
      const res = await api("/api/progress/flashcard-add", {
        method: "POST",
        body: JSON.stringify({ item_id: itemId, front, back, tag }),
      });
      state.progress = res.progress;
      renderSidebar();
      notify();
      showToast("added card to deck");
    } catch (err) {
      showToast(err.message || "failed to add card");
    }
  });

  container.querySelectorAll("[data-fc-save-edit]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-fc-save-edit");
      const front = container.querySelector(`[data-fc-edit-front="${CSS.escape(id)}"]`)?.value.trim() || "";
      const back = container.querySelector(`[data-fc-edit-back="${CSS.escape(id)}"]`)?.value.trim() || "";
      const tag = container.querySelector(`[data-fc-edit-tag="${CSS.escape(id)}"]`)?.value.trim() || "curated";
      try {
        const res = await api("/api/progress/flashcard-update", {
          method: "POST",
          body: JSON.stringify({ item_id: itemId, id, front, back, tag }),
        });
        state.progress = res.progress;
        notify();
        showToast("updated flashcard");
      } catch (err) {
        showToast(err.message || "failed to update flashcard");
      }
    });
  });

  container.querySelectorAll("[data-fc-del]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-fc-del");
      try {
        const res = await api("/api/progress/flashcard-delete", {
          method: "POST",
          body: JSON.stringify({ item_id: itemId, id }),
        });
        state.progress = res.progress;
        renderSidebar();
        notify();
        showToast("deleted flashcard");
      } catch (err) {
        showToast(err.message || "failed to delete flashcard");
      }
    });
  });

  container.querySelectorAll("[data-fc-list-rate]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const cardId = btn.getAttribute("data-fc-list-rate");
      const status = btn.getAttribute("data-fc-rate-val");
      state.progress = await api("/api/progress/flashcard-status", {
        method: "POST",
        body: JSON.stringify({ card_id: cardId, item_id: itemId, status }),
      });
      renderSidebar();
      notify();
    });
  });
}
