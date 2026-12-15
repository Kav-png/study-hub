/* Shared flashcard deck resolver, 3D flip card renderer, and recall rating controls */

import { state } from "../state.js";
import { lucide } from "../icons.js";
import { escapeHtml } from "./ui.js";

export function formatInlineCode(raw) {
  const spans = [];
  let s = String(raw || "").replace(/`([^`\n]+)`/g, (_, code) => {
    const idx = spans.length;
    spans.push(`<code>${escapeHtml(code)}</code>`);
    return `@@FC_CODE_${idx}@@`;
  });
  s = escapeHtml(s).replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
  return s.replace(/@@FC_CODE_(\d+)@@/g, (_, i) => spans[Number(i)] ?? "");
}

export function getPrecomputedFlashcardsForPath(pathId = null) {
  const paths = state.studyNotes?.paths || [];
  const cards = [];
  for (const p of paths) {
    if (pathId && p.id !== pathId) continue;
    for (const m of p.modules || []) {
      for (const c of m.flashcards || []) {
        if (!c?.id) continue;
        cards.push({
          ...c,
          module_id: m.module_id,
          module_title: m.title,
          module_index: m.index,
          path_id: p.id,
          path_index: p.index,
          source: "essential",
        });
      }
    }
  }
  return cards;
}

export function getPrecomputedFlashcardsForItem(itemId) {
  if (!itemId) return [];
  const paths = state.studyNotes?.paths || [];
  const cards = [];
  for (const p of paths) {
    for (const m of p.modules || []) {
      const matchesMod = m.module_id === itemId;
      const matchesObj = Array.isArray(m.objective_ids) && m.objective_ids.includes(itemId);
      if (!matchesMod && !matchesObj) continue;
      for (const c of m.flashcards || []) {
        if (!c?.id) continue;
        cards.push({
          ...c,
          module_id: m.module_id,
          module_title: m.title,
          module_index: m.index,
          path_id: p.id,
          path_index: p.index,
          source: "essential",
        });
      }
    }
  }
  return cards;
}

export function getAllFlashcardsForPath(pathId = null) {
  const cards = [];
  const seen = new Set();
  for (const c of getPrecomputedFlashcardsForPath(pathId)) {
    if (!c?.id || seen.has(c.id)) continue;
    seen.add(c.id);
    cards.push(c);
  }
  const modById = Object.fromEntries((state.curriculum?.modules || []).map((m) => [m.id, m]));
  const pathById = Object.fromEntries((state.curriculum?.learning_paths || []).map((p) => [p.id, p]));
  const snPathByMod = {};
  for (const sp of state.studyNotes?.paths || []) {
    for (const sm of sp.modules || []) {
      if (sm?.module_id) snPathByMod[sm.module_id] = sp.id;
    }
  }
  const customMap = state.progress?.custom_flashcards || {};
  for (const [itemId, list] of Object.entries(customMap)) {
    const mod = modById[itemId];
    const lpId = snPathByMod[itemId] || mod?.learning_path_id || "";
    const lp = mod ? pathById[mod.learning_path_id] : null;
    if (pathId && lpId !== pathId && lp?.id !== pathId) continue;
    for (const c of list || []) {
      if (!c?.id || seen.has(c.id)) continue;
      seen.add(c.id);
      cards.push({
        ...c,
        module_id: mod?.id || itemId,
        module_title: mod?.title || itemId,
        module_index: mod?.index || 0,
        path_id: lpId || lp?.id || "",
        path_index: lp?.index || 0,
        source: "curated",
      });
    }
  }
  return cards;
}

export function getFlashcardsForItem(itemId, item) {
  const seen = new Set();
  let cards = [];
  for (const c of [...(state.progress.custom_flashcards?.[itemId] || []), ...getPrecomputedFlashcardsForItem(itemId)]) {
    if (!c?.id || seen.has(c.id)) continue;
    seen.add(c.id);
    cards.push(c);
  }
  const order = state.fcShuffleOrder[itemId];
  if (order && order.length) {
    const byId = Object.fromEntries(cards.map((c) => [c.id, c]));
    const ordered = order.map((id) => byId[id]).filter(Boolean);
    const extras = cards.filter((c) => !order.includes(c.id));
    cards = [...ordered, ...extras];
  }
  return cards;
}

export function renderFlipCard({
  card,
  flipped = false,
  status = "unseen",
  counterLabel = "",
  elId = "flashcardEl",
  minHeight = "",
} = {}) {
  if (!card) return "";
  const statusCls = status === "mastered" ? "score-high" : status === "review" ? "score-mid" : "score-none";
  const statusText = status === "mastered" ? "mastered" : status === "review" ? "needs review" : counterLabel || "unseen";
  const styleAttr = minHeight ? ` style="min-height:${escapeHtml(minHeight)};"` : "";

  return `
    <div class="fc-stage">
      <div id="${escapeHtml(elId)}" class="fc-card ${flipped ? "flipped" : ""}"${styleAttr}>
        <div class="fc-face fc-front">
          <div class="fc-face-top">
            <span class="tag-chip">${escapeHtml(card.tag || "concept")}</span>
            <span class="score-pill ${statusCls}">${escapeHtml(statusText)}</span>
          </div>
          <div class="fc-face-body">
            <div class="fc-front-text">${formatInlineCode(card.front)}</div>
          </div>
          <div class="fc-face-foot">${lucide("eye", 12)} click to flip</div>
        </div>

        <div class="fc-face fc-back">
          <div class="fc-face-top">
            <span class="tag-chip" style="color:var(--accent);">answer</span>
            <span class="weight-tag">${escapeHtml(counterLabel || card.tag || "")}</span>
          </div>
          <div class="fc-face-body">
            <div class="fc-back-text">${formatInlineCode(card.back)}</div>
          </div>
          <div class="fc-face-foot">rate your recall below</div>
        </div>
      </div>
    </div>
  `;
}

export function renderRatingButtons({ reviewId = "fcReviewBtn", gotItId = "fcMasteredBtn" } = {}) {
  return `
    <div class="fc-rate-group">
      <button type="button" id="${escapeHtml(reviewId)}" class="btn btn-sm" style="color:var(--amber);">${lucide("rotate-ccw", 12)} needs review</button>
      <button type="button" id="${escapeHtml(gotItId)}" class="btn btn-sm btn-success">${lucide("check-circle-2", 12)} got it</button>
    </div>
  `;
}
