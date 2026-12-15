/* Shared MCQ data normalization and card list renderer (Practice Studio + Unit Quiz) */

import { state } from "../state.js";
import { lucide } from "../icons.js";
import { escapeHtml } from "./ui.js";

const CHOICE_LETTERS = ["a", "b", "c", "d", "e"];

export function getMcqsForItem(itemId, item) {
  const officialKeys = state.progress.mcq_keys?.[itemId] || {};
  const official = (item.quiz_questions || []).map((q, idx) => {
    const cached = officialKeys[String(idx)];
    return {
      key: `off-${idx}`,
      q_index: idx,
      is_official: true,
      sourceLabel: "official",
      question: q.question,
      choices: q.choices || [],
      correct_index: cached ? cached.correct_index : null,
      explanation: cached ? cached.explanation : "",
    };
  });
  const generated = (state.progress.custom_mcqs?.[itemId] || []).map((q, idx) => ({
    key: q.id || `gen-${idx}`,
    q_index: official.length + idx,
    is_official: false,
    difficulty: q.difficulty || "",
    sourceLabel: q.from_sources ? `${q.skill || "notes"} · from notes` : q.skill || "gemini",
    question: q.question,
    choices: q.choices || [],
    correct_index: typeof q.correct_index === "number" ? q.correct_index : null,
    explanation: q.explanation || "",
  }));
  return [...official, ...generated];
}

function formatMcqText(raw) {
  const normalized = String(raw || "")
    .replace(/(?<!\\)\$([A-Z][A-Z0-9_]{1,}(?:\s+[A-Z0-9_]{2,})*)\$/g, "`$1`")
    .replace(/\\\(([A-Z][A-Z0-9_]{1,}(?:\s+[A-Z0-9_]{2,})*)\\\)/g, "`$1`");
  const spans = [];
  let s = normalized.replace(/`([^`\n]+)`/g, (_, code) => {
    const idx = spans.length;
    spans.push(`<code>${escapeHtml(code)}</code>`);
    return `@@MCQ_CODE_${idx}@@`;
  });
  s = escapeHtml(s).replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
  return s.replace(/@@MCQ_CODE_(\d+)@@/g, (_, i) => spans[Number(i)] ?? "");
}

function difficultyClass(diff) {
  if (diff === "exam-hard") return "diff-exam-hard";
  if (diff === "foundation") return "diff-foundation";
  return "diff-applied";
}

function priorityLabel(reason) {
  if (reason === "incorrect") return ["retry missed", "is-incorrect"];
  if (reason === "decayed") return ["refresh decayed", "is-decayed"];
  if (reason === "untested") return ["new point", "is-untested"];
  return null;
}

export function renderMcqList({
  questions,
  selections = {},
  revealed = {},
  pickAttr = "data-mcq-pick",
  uid = "",
  revealAttr = "data-reveal-mcq",
  deleteAttr = "",
  perQStats = {},
  emptyHtml = "",
} = {}) {
  const list = questions || [];
  if (!list.length) return emptyHtml;

  const uidAttr = uid ? ` data-uq-uid="${escapeHtml(uid)}"` : "";

  return `
    <div class="mcq-list">
      ${list
        .map((q, idx) => {
          const qKey = q.key ?? q.id ?? `q-${idx}`;
          const chosen = selections[qKey];
          const isRevealed = Boolean(revealed[qKey]);
          const hasKey = typeof q.correct_index === "number";
          const tagText = q.sourceLabel || q.concept_tag || q.tag || "";
          const pq = perQStats[qKey];
          const prio = priorityLabel(q.priority_reason);
          const paceHtml = pq
            ? `<span class="weight-tag">${pq.seconds}s${pq.pace_label ? ` · ${escapeHtml(pq.pace_label)}` : ""}</span>`
            : q.elapsedSec
            ? `<span class="weight-tag">${q.elapsedSec}s</span>`
            : "";

          return `
            <div class="mcq-card">
              <div class="mcq-card-top">
                <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                  ${q.difficulty ? `<span class="diff-badge ${difficultyClass(q.difficulty)}">${escapeHtml(q.difficulty)}</span>` : ""}
                  ${prio ? `<span class="priority-pill ${prio[1]}">${prio[0]}</span>` : ""}
                  ${q.unit_index ? `<span class="weight-tag">u${escapeHtml(String(q.unit_index))}</span>` : ""}
                  ${tagText ? `<span class="tag-chip">${escapeHtml(tagText)}</span>` : ""}
                  ${paceHtml}
                </div>
                <div style="display:flex;gap:6px;align-items:center;">
                  ${
                    hasKey && chosen !== undefined && !isRevealed && revealAttr
                      ? `<button type="button" class="btn btn-sm btn-ghost" ${revealAttr}="${escapeHtml(qKey)}"${uidAttr}>${lucide("eye", 12)} check</button>`
                      : ""
                  }
                  <span class="weight-tag">q${idx + 1}/${list.length}</span>
                  ${
                    deleteAttr
                      ? `<button type="button" class="icon-btn" style="width:24px;height:24px;" ${deleteAttr}="${escapeHtml(qKey)}"${uidAttr} title="remove this question">${lucide("trash-2", 12)}</button>`
                      : ""
                  }
                </div>
              </div>
              <div class="mcq-stem">${idx + 1}. ${formatMcqText(q.question)}</div>
              <div class="mcq-options">
                ${(q.choices || [])
                  .map((choice, ci) => {
                    let cls = "mcq-option";
                    if (isRevealed && hasKey) {
                      if (ci === q.correct_index) cls += " mcq-correct";
                      else if (ci === chosen) cls += " mcq-wrong";
                    } else if (ci === chosen) {
                      cls += " mcq-selected";
                    }
                    return `
                      <button type="button" class="${cls}" ${pickAttr}="${escapeHtml(qKey)}"${uidAttr} data-choice-idx="${ci}">
                        <span class="mcq-letter">${CHOICE_LETTERS[ci] || ci + 1}</span>
                        <span>${formatMcqText(choice)}</span>
                      </button>
                    `;
                  })
                  .join("")}
              </div>
              ${
                isRevealed && q.explanation
                  ? `<div class="mcq-explanation"><strong>explanation:</strong> ${formatMcqText(q.explanation)}</div>`
                  : ""
              }
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}
