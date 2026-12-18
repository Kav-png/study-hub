/* Reusable multi-turn Ask Conversation Thread modal (used by hover selection "ask", quick chat & API & Usage history) */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, renderSimpleMarkdown, showToast } from "./ui.js";
import { openSheetModal, closeSheetModal } from "./modal.js";
import { renderMath } from "../math.js";

const STARTER_CHIPS = [
  "what does this mean in simple terms?",
  "walk me through a concrete example",
  "what's the common exam trap here?",
  "how does this connect to the bigger picture?",
];

const FREE_STARTER_CHIPS = [
  "explain a core concept simply",
  "quiz me on a tricky topic",
  "compare two commonly confused ideas",
  "give me a quick formula or rule cheat sheet",
];

const FOLLOWUP_FALLBACK_CHIPS = [
  "give me a concrete example",
  "test me with a quick question",
  "what's a common mistake here?",
];

function getFollowupChips(turns, activeConv, isFree) {
  if (!turns.length) return isFree ? FREE_STARTER_CHIPS : STARTER_CHIPS;
  const lastModel = [...turns].reverse().find((t) => t.role === "model");
  const dynamic = lastModel?.followups?.length ? lastModel.followups : activeConv?.followups || [];
  if (Array.isArray(dynamic) && dynamic.length) return dynamic.slice(0, 4);
  const asked = new Set(turns.filter((t) => t.role === "user").map((t) => t.text.trim().toLowerCase()));
  return FOLLOWUP_FALLBACK_CHIPS.filter((c) => !asked.has(c.toLowerCase())).slice(0, 3);
}

function autoResizeTextarea(el) {
  if (!el) return;
  el.style.height = "auto";
  el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
}

export function openAskThreadModal({
  conversation = null,
  selCtx = null,
  freeChat = false,
  onUpdated = null,
  onConvertToFlashcard = null,
} = {}) {
  let activeConv = conversation ? { ...conversation, turns: [...(conversation.turns || [])] } : null;
  let busy = false;
  let firstMount = true;

  const isFree = Boolean(freeChat || activeConv?.free_chat || (!activeConv && !selCtx?.selectedText));
  const subjectSlug = activeConv?.subject && activeConv.subject !== "free chat" ? activeConv.subject : state.slug || "dp-750";
  const selectedText = isFree ? "" : activeConv?.selected_text || selCtx?.selectedText || "";
  const quotePreview = selectedText.length > 260 ? selectedText.slice(0, 260) + "…" : selectedText;
  const itemId = isFree ? "" : activeConv?.item_id || selCtx?.itemId || "";
  const moduleTitle = isFree ? "" : activeConv?.module_title || selCtx?.moduleTitle || "";
  const unitTitle = isFree ? "" : activeConv?.unit_title || selCtx?.tag || "";
  const unitIndex = isFree ? null : activeConv?.unit_index ?? selCtx?.unitIndex ?? null;

  function renderThread() {
    const turns = activeConv?.turns || [];
    const metaLabel = isFree ? "" : [activeConv?.subject_name || subjectSlug, moduleTitle, unitTitle].filter(Boolean).join(" · ");
    const followupChips = !busy ? getFollowupChips(turns, activeConv, isFree) : [];
    const animateCls = firstMount ? " ask-animate-in" : "";
    firstMount = false;

    openSheetModal({
      icon: "sparkles",
      title: isFree ? "quick chat" : activeConv ? "ask conversation" : "ask about selection",
      cardClass: `explain-modal-card ask-modal-card${animateCls}`,
      bodyHtml: `
        ${metaLabel ? `<div class="ask-meta-row"><span class="weight-tag">${escapeHtml(metaLabel)}</span>${activeConv?.model ? `<code class="ask-model-pill">${escapeHtml(activeConv.model)}</code>` : ""}</div>` : ""}
        ${quotePreview ? `<div class="explain-quote ask-quote-compact">"${escapeHtml(quotePreview)}"</div>` : ""}

        <div class="ask-thread-box" id="askThreadBox">
          ${
            turns.length
              ? turns
                  .map((t, idx) => {
                    const isUser = t.role === "user";
                    const isLast = idx === turns.length - 1;
                    if (isUser) {
                      return `<div class="chat-turn-row is-user${isLast ? " ask-msg-enter" : ""}"><div class="chat-msg chat-msg-user">${escapeHtml(t.text).replace(/\n/g, "<br/>")}</div></div>`;
                    }
                    const fcBtn =
                      itemId && typeof onConvertToFlashcard === "function"
                        ? `<div class="chat-msg-actions"><button type="button" class="btn btn-sm btn-ghost ask-turn-fc-btn" data-ask-turn-fc="${idx}" title="turn this Q&A into a flashcard">${lucide("plus", 11)} to flashcard</button></div>`
                        : "";
                    return `<div class="chat-turn-row is-model${isLast ? " ask-msg-enter" : ""}"><div class="chat-msg chat-msg-model chat-md">${renderSimpleMarkdown(t.text)}</div>${fcBtn}</div>`;
                  })
                  .join("")
              : `<div class="ask-empty-hero">
                  <div class="ask-empty-orb">${lucide("sparkles", 20)}</div>
                  <div class="ask-empty-title">${isFree ? "ask anything" : "explore this passage"}</div>
                  <div class="ask-empty-sub">${isFree ? "fresh chat with no page context attached — pick a prompt below or type your own." : "ask what this means, why it works, or click a suggested question below."}</div>
                </div>`
          }
          ${
            busy
              ? `<div class="chat-turn-row is-model ask-msg-enter">
                  <div class="chat-msg chat-msg-model chat-typing-bubble ask-thinking-pill">
                    <span class="ask-thinking-dots"><span></span><span></span><span></span></span>
                    <em class="ask-thinking-label">thinking…</em>
                  </div>
                </div>`
              : ""
          }
        </div>

        ${
          followupChips.length
            ? `<div class="ask-followup-bar" id="askFollowupBar">
                <span class="ask-followup-kicker">${turns.length ? "follow-ups" : "try asking"}</span>
                <div class="ask-followup-chips">
                  ${followupChips
                    .map(
                      (c, i) =>
                        `<button type="button" class="ask-followup-chip" style="--chip-i:${i}" data-ask-chip="${escapeHtml(c)}">${lucide("sparkles", 11)}<span>${escapeHtml(c)}</span></button>`
                    )
                    .join("")}
                </div>
              </div>`
            : ""
        }

        <div class="ask-composer-wrap">
          <div class="ask-composer" id="askComposer">
            <textarea id="askQuestionInput" class="ask-composer-input" rows="1" placeholder="${turns.length ? "ask a follow-up…" : isFree ? "ask gemini anything…" : "ask about this passage…"}" ${busy ? "disabled" : ""}></textarea>
            <button type="button" id="askSendBtn" class="ask-send-btn" aria-label="send message" title="send (enter)" disabled>${lucide("arrow-up", 16)}</button>
          </div>
          <div class="ask-composer-foot">
            <span class="ask-composer-hint">enter to send · shift+enter for newline</span>
            <div class="ask-composer-actions">
              ${
                turns.length >= 2 && itemId && typeof onConvertToFlashcard === "function"
                  ? `<button type="button" id="askThreadToFcBtn" class="btn btn-sm btn-ghost">${lucide("plus", 12)} to flashcard</button>`
                  : ""
              }
              <button type="button" class="btn btn-sm btn-ghost" data-close-modal="sheetModal">close</button>
            </div>
          </div>
        </div>
      `,
      onMount(bodyEl) {
        const box = document.getElementById("askThreadBox");
        if (box) {
          renderMath(box);
          box.scrollTop = box.scrollHeight;
        }
        const input = document.getElementById("askQuestionInput");
        const sendBtn = document.getElementById("askSendBtn");
        const syncSendState = () => {
          const hasText = Boolean(input?.value?.trim());
          if (sendBtn) {
            sendBtn.disabled = busy || !hasText;
            sendBtn.classList.toggle("is-ready", !busy && hasText);
          }
          autoResizeTextarea(input);
        };
        syncSendState();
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

        input?.addEventListener("input", syncSendState);
        sendBtn?.addEventListener("click", () => sendQuestion());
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
