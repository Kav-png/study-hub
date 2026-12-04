/* Shared flashcard deck resolver, 3D flip card renderer, and recall rating controls */

import { state } from "../state.js";
import { lucide } from "../icons.js";
import { escapeHtml } from "./ui.js";

export function getFlashcardsForItem(itemId, item) {
  let cards = [...(state.progress.custom_flashcards?.[itemId] || [])];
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
            <div class="fc-front-text">${escapeHtml(card.front)}</div>
          </div>
          <div class="fc-face-foot">${lucide("eye", 12)} click to flip</div>
        </div>

        <div class="fc-face fc-back">
          <div class="fc-face-top">
            <span class="tag-chip" style="color:var(--accent);">answer</span>
            <span class="weight-tag">${escapeHtml(counterLabel || card.tag || "")}</span>
          </div>
          <div class="fc-face-body">
            <div class="fc-back-text">${escapeHtml(card.back)}</div>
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
