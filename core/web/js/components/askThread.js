/* Reusable multi-turn Ask Conversation Thread modal (used by hover selection "ask" & API & Usage history) */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, renderSimpleMarkdown, showToast } from "./ui.js";
import { openSheetModal, closeSheetModal } from "./modal.js";
import { renderMath } from "../math.js";

const STARTER_CHIPS = [
  "what does this mean in simple terms?",
  "walk me through an example",
  "why does this matter for exams?",
];

export function openAskThreadModal({
  conversation = null,
  selCtx = null,
  freeChat = false,
  onUpdated = null,
  onConvertToFlashcard = null,
} = {}) {
  let activeConv = conversation ? { ...conversation, turns: [...(conversation.turns || [])] } : null;
  let busy = false;

  const isFree = Boolean(freeChat || activeConv?.free_chat || (!activeConv && !selCtx?.selectedText));
  const subjectSlug = activeConv?.subject && activeConv.subject !== "free chat" ? activeConv.subject : state.slug || "dp-750";
  const selectedText = isFree ? "" : activeConv?.selected_text || selCtx?.selectedText || "";
  const quotePreview = selectedText.length > 240 ? selectedText.slice(0, 240) + "…" : selectedText;
  const itemId = isFree ? "" : activeConv?.item_id || selCtx?.itemId || "";
  const moduleTitle = isFree ? "" : activeConv?.module_title || selCtx?.moduleTitle || "";
  const unitTitle = isFree ? "" : activeConv?.unit_title || selCtx?.tag || "";
  const unitIndex = isFree ? null : activeConv?.unit_index ?? selCtx?.unitIndex ?? null;

  function renderThread() {
    const turns = activeConv?.turns || [];
    const metaLabel = isFree ? "" : [activeConv?.subject_name || subjectSlug, moduleTitle, unitTitle].filter(Boolean).join(" · ");

    openSheetModal({
      icon: "bot",
      title: isFree ? "quick chat" : activeConv ? "ask conversation" : "ask about selection",
      cardClass: "explain-modal-card ask-modal-card",
      bodyHtml: `
        ${metaLabel ? `<div class="ask-meta-row"><span class="weight-tag">${escapeHtml(metaLabel)}</span>${activeConv?.model ? `<code style="font-size:11px;color:var(--text-muted);">${escapeHtml(activeConv.model)}</code>` : ""}</div>` : ""}
        ${quotePreview ? `<div class="explain-quote">"${escapeHtml(quotePreview)}"</div>` : ""}

        <div class="ask-thread-box" id="askThreadBox">
          ${
            turns.length
              ? turns
                  .map((t, idx) => {
                    const isUser = t.role === "user";
                    if (isUser) {
                      return `<div class="chat-turn-row is-user"><div class="chat-msg chat-msg-user">${escapeHtml(t.text).replace(/\n/g, "<br/>")}</div></div>`;
                    }
                    const fcBtn =
                      itemId && typeof onConvertToFlashcard === "function"
                        ? `<div class="chat-msg-actions"><button type="button" class="btn btn-sm btn-ghost ask-turn-fc-btn" data-ask-turn-fc="${idx}" title="turn this Q&A into a flashcard">${lucide("plus", 11)} to flashcard</button></div>`
                        : "";
                    return `<div class="chat-turn-row is-model"><div class="chat-msg chat-msg-model chat-md">${renderSimpleMarkdown(t.text)}</div>${fcBtn}</div>`;
                  })
                  .join("")
              : isFree
              ? `<div class="ask-starter-wrap"><div class="muted-text">fresh chat with no page context attached — ask anything.</div></div>`
              : `<div class="ask-starter-wrap">
                  <div class="muted-text" style="margin-bottom:8px;">ask anything about this passage — follow-ups are saved automatically in <strong>api &amp; usage</strong>.</div>
                  <div class="ask-starter-chips">
                    ${STARTER_CHIPS.map((c) => `<button type="button" class="tag-chip ask-chip-btn" data-ask-chip="${escapeHtml(c)}">${escapeHtml(c)}</button>`).join("")}
                  </div>
                </div>`
          }
          ${busy ? `<div class="chat-turn-row is-model"><div class="chat-msg chat-msg-model chat-typing-bubble"><span></span><span></span><span></span></div></div>` : ""}
        </div>

        <div class="ask-input-row">
          <textarea id="askQuestionInput" class="chat-input" rows="2" placeholder="${turns.length ? "ask a follow-up… (enter to send)" : isFree ? "message gemini… (enter to send)" : "ask what this means, why it works, or for an example… (enter to send)"}" ${busy ? "disabled" : ""}></textarea>
          <button type="button" id="askSendBtn" class="btn btn-primary chat-send-icon-btn" aria-label="send" title="send" ${busy ? "disabled" : ""}>${lucide("send", 15)}</button>
        </div>

        <div class="modal-actions">
          ${
            turns.length >= 2 && itemId && typeof onConvertToFlashcard === "function"
              ? `<button type="button" id="askThreadToFcBtn" class="btn btn-sm">${lucide("plus", 12)} convert thread to flashcard</button>`
              : ""
          }
          <div class="spacer"></div>
          <button type="button" class="btn btn-sm btn-ghost" data-close-modal="sheetModal">close</button>
        </div>
      `,
      onMount(bodyEl) {
        const box = document.getElementById("askThreadBox");
        if (box) {
          renderMath(box);
          box.scrollTop = box.scrollHeight;
        }
        const input = document.getElementById("askQuestionInput");
        if (!busy) input?.focus();

        const sendQuestion = async (qText) => {
          const q = (qText ?? input?.value ?? "").trim();
          if (!q || busy) return;
          busy = true;
          const prevTurns = activeConv?.turns ? [...activeConv.turns] : [];
          if (!activeConv) {
            activeConv = {
              id: "",
              subject: subjectSlug,
              item_id: itemId,
              module_title: moduleTitle,
              unit_title: unitTitle,
              unit_index: unitIndex,
              selected_text: selectedText,
              turns: [{ role: "user", text: q }],
            };
          } else {
            activeConv.turns = [...prevTurns, { role: "user", text: q }];
          }
          renderThread();

          try {
            const endpoint = `/api/${encodeURIComponent(subjectSlug)}/gemini/ask`;
            const res = await api(endpoint, {
              method: "POST",
              body: JSON.stringify({
                conversation_id: activeConv.id || "",
                free_chat: isFree,
                question: q,
                selected_text: selectedText,
                module_id: itemId,
                module_title: moduleTitle,
                unit_title: unitTitle,
                unit_index: unitIndex,
                surrounding_context: isFree ? "" : selCtx?.surrounding || activeConv.surrounding_context || "",
              }),
            });
            activeConv = res.conversation;
            busy = false;
            refreshUsage(onUpdated);
            if (typeof onUpdated === "function") onUpdated(activeConv);
            renderThread();
          } catch (err) {
            busy = false;
            if (activeConv) activeConv.turns = prevTurns;
            refreshUsage(onUpdated);
            showToast(err.message);
            renderThread();
          }
        };

        document.getElementById("askSendBtn")?.addEventListener("click", () => sendQuestion());
        input?.addEventListener("keydown", (e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendQuestion();
          }
        });
        bodyEl.querySelectorAll("[data-ask-chip]").forEach((btn) => {
          btn.addEventListener("click", () => sendQuestion(btn.getAttribute("data-ask-chip")));
        });

        const launchFc = (front, back) => {
          closeSheetModal();
          onConvertToFlashcard({
            itemId,
            subject: subjectSlug,
            unitIndex,
            tag: unitTitle || moduleTitle || "ask note",
            matchType: "snippet",
            matchKey: selectedText.slice(0, 60).toLowerCase(),
            front,
            back,
          });
        };

        bodyEl.querySelectorAll("[data-ask-turn-fc]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const idx = Number(btn.getAttribute("data-ask-turn-fc"));
            const ans = activeConv?.turns?.[idx]?.text || "";
            const q = activeConv?.turns?.[idx - 1]?.text || `explain: ${selectedText.slice(0, 64)}`;
            launchFc(q.slice(0, 140), ans.slice(0, 750));
          });
        });

        document.getElementById("askThreadToFcBtn")?.addEventListener("click", () => {
          const ts = activeConv?.turns || [];
          const firstQ = ts.find((t) => t.role === "user")?.text || `explain: ${selectedText.slice(0, 64)}`;
          const replies = ts.filter((t) => t.role === "model").map((t) => t.text).join("\n\n");
          launchFc(firstQ.slice(0, 140), replies.slice(0, 900));
        });
      },
    });
  }

  renderThread();
}
