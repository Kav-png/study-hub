/* Practice & Mastery Studio (MCQs, 3D Flashcards, Gemini Coach) + Notes autosave */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, renderSimpleMarkdown, showToast, scorePillHtml, fillClass, renderFilterTabs } from "../components/ui.js";
import { getMcqsForItem, renderMcqList } from "../components/mcq.js";
import { getFlashcardsForItem, renderFlipCard, renderRatingButtons } from "../components/flashcard.js";
import { renderEvalCardHtml } from "../components/evalCard.js";
import { renderMath } from "../math.js";
import { renderFlashcardDraftPanelHtml, renderFlashcardManageListHtml, wireFlashcardReview } from "./flashcardReview.js";
import { appHooks, renderSidebar } from "./shell.js";

export function wireNotesAutosave(itemId) {
  const ta = document.getElementById("personalNotesInput");
  if (!ta) return;
  let timer = null;
  ta.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      state.progress = await api("/api/progress/note", {
        method: "POST",
        body: JSON.stringify({ item_id: itemId, note: ta.value }),
      });
    }, 450);
  });
}

function renderMcqTabHtml(itemId, item) {
  const mcqs = getMcqsForItem(itemId, item);
  const sels = state.mcqSelections[itemId] || {};
  const answeredCount = mcqs.filter((q) => sels[q.key] !== undefined).length;

  return `
    <div class="mcq-toolbar">
      <span style="font-size:12.5px;color:var(--text-secondary);">
        <strong style="color:var(--text-primary);">${mcqs.length}</strong> questions · ${answeredCount} answered
      </span>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <a href="#module/${escapeHtml(itemId)}/sec-sources" class="btn btn-sm btn-ghost">${lucide("file-text", 12)} upload notes &amp; options</a>
        <button type="button" id="genMcqsBtn" class="btn btn-sm btn-primary">${lucide("sparkles", 12)} add 6 mcqs</button>
        <button type="button" id="resetMcqBtn" class="btn btn-sm btn-ghost">${lucide("rotate-ccw", 12)} reset</button>
      </div>
    </div>

    ${renderMcqList({
      questions: mcqs,
      selections: sels,
      revealed: state.mcqRevealed[itemId] || {},
      pickAttr: "data-mcq-pick",
      revealAttr: "data-reveal-mcq",
      emptyHtml: `<div class="chat-empty">no mcqs yet — click <strong>generate 6 mcqs</strong> with gemini.</div>`,
    })}

    ${
      mcqs.length
        ? `
          <div class="mcq-submit-bar">
            <span style="font-size:12px;color:var(--text-muted);">scores out of 100 and updates your readiness dashboard.</span>
            <button type="button" id="submitMcqQuizBtn" class="btn btn-success">${lucide("trophy", 13)} check & score (/100)</button>
          </div>`
        : ""
    }`;
}

function renderFlashcardsTabHtml(itemId, item) {
  const allCards = getFlashcardsForItem(itemId, item);
  const statuses = state.progress.flashcard_status || {};
  const masteredCount = allCards.filter((c) => statuses[c.id] === "mastered").length;
  const reviewCount = allCards.filter((c) => statuses[c.id] === "review").length;
  const pendingDrafts = state.fcDrafts?.[itemId]?.cards?.length || 0;
  const showDraftPanel = Boolean(state.fcDraftPanelOpen?.[itemId] || pendingDrafts);

  const filtered = allCards.filter((c) => {
    if (state.fcFilter === "mastered") return statuses[c.id] === "mastered";
    if (state.fcFilter === "review") return statuses[c.id] === "review";
    return true;
  });

  if (state.fcIndex >= filtered.length) state.fcIndex = 0;
  const card = filtered[state.fcIndex] || null;
  const cardStatus = card ? statuses[card.id] || "unseen" : "unseen";
  const isCustomCard = card && card.source !== "essential";
  const pct = allCards.length ? Math.round((masteredCount / allCards.length) * 100) : 0;

  return `
    <div class="fc-toolbar">
      ${renderFilterTabs(
        [
          { id: "all", label: `all (${allCards.length})` },
          { id: "review", label: `review (${reviewCount})` },
          { id: "mastered", label: `mastered (${masteredCount})` },
        ],
        state.fcFilter,
        "data-fc-filter"
      )}
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <button type="button" class="btn btn-sm ${state.fcView === "deck" ? "btn-primary" : "btn-ghost"}" data-fc-view="deck">
          ${lucide("rectangle-horizontal", 12)} <span>flip deck</span>
        </button>
        <button type="button" class="btn btn-sm ${state.fcView === "list" ? "btn-primary" : "btn-ghost"}" data-fc-view="list">
          ${lucide("list-checks", 12)} <span>manage (${allCards.length})</span>
        </button>
        <button type="button" id="shuffleFcBtn" class="btn btn-sm">${lucide("shuffle", 12)} shuffle</button>
        <button type="button" id="openFcDraftBtn" class="btn btn-sm btn-primary">
          ${lucide("sparkles", 12)} <span>${pendingDrafts ? `review drafts (${pendingDrafts})` : showDraftPanel ? "hide draft panel" : "draft cards (review)"}</span>
        </button>
      </div>
    </div>

    ${showDraftPanel ? renderFlashcardDraftPanelHtml(itemId, item) : ""}

    <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--text-muted);">
      <span>mastered: ${masteredCount}/${allCards.length} (${pct}%)</span>
      <span>${state.fcView === "list" ? "edit, rate, or remove saved cards below" : "click or space to flip · arrows to navigate"}</span>
    </div>
    <div class="progress-bar" style="margin:6px 0 12px;">
      <div class="progress-fill ${fillClass(pct)}" style="width:${pct}%"></div>
    </div>

    ${
      state.fcView === "list"
        ? renderFlashcardManageListHtml(itemId, item)
        : !card
        ? `<div class="chat-empty">no cards in this filter yet — click <strong>draft cards (review)</strong> above or switch to <strong>manage</strong> to add one.</div>`
        : `
          ${renderFlipCard({
            card,
            flipped: state.fcFlipped,
            status: cardStatus,
            counterLabel: `${state.fcIndex + 1} / ${filtered.length}`,
            elId: "flashcardEl",
          })}
          <div class="fc-controls">
            <div style="display:flex;gap:8px;align-items:center;">
              <button type="button" id="fcPrevBtn" class="btn btn-sm">${lucide("arrow-left", 12)} prev</button>
              <span style="font-size:12px;color:var(--text-muted);min-width:52px;text-align:center;">${state.fcIndex + 1} / ${filtered.length}</span>
              <button type="button" id="fcNextBtn" class="btn btn-sm">next ${lucide("arrow-right", 12)}</button>
              ${
                isCustomCard
                  ? `<button type="button" id="fcDelCurrentBtn" data-fc-del-id="${escapeHtml(card.id)}" class="btn btn-sm btn-ghost" style="color:var(--red);" title="remove this curated card">${lucide("trash-2", 12)}</button>`
                  : ""
              }
            </div>
            ${renderRatingButtons({ reviewId: "fcReviewBtn", gotItId: "fcMasteredBtn" })}
          </div>`
    }`;
}

export function renderAssessmentStudioHtml(itemId, item, kind) {
  const assessment = state.progress.assessments?.[itemId] || null;
  const chat = state.progress.chats?.[itemId] || [];
  const hasKey = Boolean(state.config?.has_api_key);
  const mcqs = getMcqsForItem(itemId, item);
  const cards = getFlashcardsForItem(itemId, item);

  return `
    <section id="assessment-studio" class="assessment-studio">
      <div class="studio-header">
        <h2>${lucide("sparkles", 17)} practice & mastery studio</h2>
        <div style="display:flex;align-items:center;gap:8px;">
          <span style="font-size:12px;color:var(--text-muted);">score:</span>
          ${scorePillHtml(assessment?.score)}
        </div>
      </div>

      <div class="studio-tabs">
        <button type="button" class="studio-tab ${state.studioTab === "mcq" ? "active" : ""}" data-studio-tab="mcq">
          ${lucide("list-checks", 13)} multiple choice (${mcqs.length})
        </button>
        <button type="button" class="studio-tab ${state.studioTab === "flashcards" ? "active" : ""}" data-studio-tab="flashcards">
          ${lucide("rectangle-horizontal", 13)} flashcards (${cards.length})
        </button>
        <button type="button" class="studio-tab ${state.studioTab === "coach" ? "active" : ""}" data-studio-tab="coach">
          ${lucide("bot", 13)} gemini coach
        </button>
      </div>

      <div id="studioTabMcq" class="${state.studioTab === "mcq" ? "" : "hidden"}">${renderMcqTabHtml(itemId, item)}</div>
      <div id="studioTabFlashcards" class="${state.studioTab === "flashcards" ? "" : "hidden"}">${renderFlashcardsTabHtml(itemId, item)}</div>

      <div id="studioTabCoach" class="${state.studioTab === "coach" ? "" : "hidden"}">
        ${
          !hasKey
            ? `
            <div class="notion-callout callout-warning" style="margin-top:0;">
              <div class="callout-icon">${lucide("key-round", 15)}</div>
              <div class="callout-body">
                <div class="callout-title">gemini api key not set</div>
                <p>configure your key to chat and auto-grade here, or copy the prompt below for gemini web.</p>
                <button type="button" class="btn btn-sm btn-primary" id="inlineOpenSettingsBtn">configure key</button>
              </div>
            </div>`
            : ""
        }
        <div id="chatBox" class="chat-box">
          ${
            chat.length
              ? chat
                  .map((turn) =>
                    turn.role === "user"
                      ? `<div class="chat-turn-row is-user"><div class="chat-msg chat-msg-user">${escapeHtml(turn.text).replace(/\n/g, "<br/>")}</div></div>`
                      : `<div class="chat-turn-row is-model"><div class="chat-msg chat-msg-model chat-md">${renderSimpleMarkdown(turn.text)}</div></div>`
                  )
                  .join("")
              : `<div class="chat-empty">click <strong>start interactive review</strong> for one-on-one coaching on this ${kind}.</div>`
          }
        </div>

        <div class="chat-input-row">
          <textarea id="chatInput" class="chat-input" placeholder="reply to gemini… (enter to send)"></textarea>
          <button type="button" id="sendChatBtn" class="btn btn-primary chat-send-icon-btn" aria-label="send" title="send">${lucide("send", 15)}</button>
        </div>

        <div class="chat-toolbar">
          <div style="display:flex;gap:6px;">
            <button type="button" id="startReviewBtn" class="btn btn-sm">${lucide("target", 12)} start review</button>
            <button type="button" id="clearChatBtn" class="btn btn-sm btn-ghost">${lucide("rotate-ccw", 12)} reset</button>
          </div>
          <button type="button" id="gradeNowBtn" class="btn btn-success btn-sm">${lucide("trophy", 13)} grade chat (/100)</button>
        </div>

        <div class="coach-divider">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
            <span style="font-size:12.5px;font-weight:600;">copy prompt for gemini web & import score</span>
            <div style="display:flex;gap:6px;">
              <button type="button" id="copyPromptBtn" class="btn btn-sm">${lucide("copy", 12)} copy prompt</button>
              <a href="https://gemini.google.com/app" target="_blank" rel="noopener" class="btn btn-sm btn-ghost">gemini web ${lucide("external-link", 11)}</a>
            </div>
          </div>
          <textarea id="geminiPromptPreview" class="prompt-preview" readonly>${escapeHtml(item.gemini_prompt)}</textarea>

          <div style="margin-top:12px;">
            <textarea id="pasteFeedbackInput" class="paste-feedback-box" placeholder='paste gemini json output here, e.g. { "score": 88, "summary": "...", "strengths": [...], "gaps": [...] }'></textarea>
            <button type="button" id="importFeedbackBtn" class="btn btn-sm btn-success">${lucide("download", 12)} import feedback & score</button>
          </div>

          <div class="manual-score-row">
            <span style="font-size:12.5px;color:var(--text-secondary);">manual score:</span>
            <input type="number" id="manualScoreInput" min="0" max="100" value="${assessment?.score ?? 80}" class="text-input raw-case" style="width:76px;" />
            <input type="text" id="manualSummaryInput" placeholder="feedback note (optional)" class="text-input" style="flex:1;min-width:160px;" value="${escapeHtml(assessment?.summary || "")}" />
            <button type="button" id="saveManualScoreBtn" class="btn btn-sm">save</button>
          </div>
        </div>
      </div>

      <div id="evalResultContainer">${renderEvalCardHtml(assessment)}</div>
    </section>`;
}

export function wireAssessmentStudio(itemId, item) {
  function rerenderStudioOnly() {
    const studioEl = document.getElementById("assessment-studio");
    if (!studioEl) return appHooks.renderAll();
    const kind = state.route.view === "objective" ? "objective" : "module";
    const tmp = document.createElement("div");
    tmp.innerHTML = renderAssessmentStudioHtml(itemId, item, kind);
    const nextEl = tmp.firstElementChild;
    studioEl.replaceWith(nextEl);
    wireAssessmentStudio(itemId, item);
    renderMath(nextEl);
  }

  document.querySelectorAll("[data-studio-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.studioTab = btn.getAttribute("data-studio-tab");
      document.querySelectorAll("[data-studio-tab]").forEach((b) => b.classList.toggle("active", b === btn));
      document.getElementById("studioTabMcq").classList.toggle("hidden", state.studioTab !== "mcq");
      document.getElementById("studioTabFlashcards").classList.toggle("hidden", state.studioTab !== "flashcards");
      document.getElementById("studioTabCoach").classList.toggle("hidden", state.studioTab !== "coach");
    });
  });

  // MCQ interactions
  document.querySelectorAll("[data-mcq-pick]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.mcqSelections[itemId] = state.mcqSelections[itemId] || {};
      state.mcqSelections[itemId][btn.getAttribute("data-mcq-pick")] = Number(btn.getAttribute("data-choice-idx"));
      rerenderStudioOnly();
    });
  });

  document.querySelectorAll("[data-reveal-mcq]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.mcqRevealed[itemId] = state.mcqRevealed[itemId] || {};
      state.mcqRevealed[itemId][btn.getAttribute("data-reveal-mcq")] = true;
      rerenderStudioOnly();
    });
  });

  document.getElementById("resetMcqBtn")?.addEventListener("click", () => {
    state.mcqSelections[itemId] = {};
    state.mcqRevealed[itemId] = {};
    rerenderStudioOnly();
    showToast("quiz reset");
  });

  document.getElementById("genMcqsBtn")?.addEventListener("click", async () => {
    if (state.busyGen) return;
    state.busyGen = true;
    const btn = document.getElementById("genMcqsBtn");
    btn.disabled = true;
    btn.textContent = "generating…";
    try {
      const res = await api("/api/gemini/generate-practice", {
        method: "POST",
        body: JSON.stringify({ item_id: itemId, mode: "mcq", count: 6, replace: false }),
      });
      state.progress = res.progress;
      refreshUsage(renderSidebar);
      rerenderStudioOnly();
      showToast(`added ${res.added.length} exam mcqs on top`);
    } catch (err) {
      showToast(err.message);
      const b = document.getElementById("genMcqsBtn");
      if (b) {
        b.disabled = false;
        b.innerHTML = `${lucide("sparkles", 12)} add 6 mcqs`;
      }
    } finally {
      state.busyGen = false;
    }
  });

  document.getElementById("submitMcqQuizBtn")?.addEventListener("click", async () => {
    const mcqs = getMcqsForItem(itemId, item);
    const sels = state.mcqSelections[itemId] || {};
    const answered = mcqs.filter((q) => sels[q.key] !== undefined);
    if (!answered.length) return showToast("select at least one answer first");

    const needsGeminiGrading = answered.some((q) => q.correct_index === null);
    const btn = document.getElementById("submitMcqQuizBtn");
    btn.disabled = true;

    try {
      if (needsGeminiGrading) {
        btn.textContent = "grading…";
        const res = await api("/api/gemini/grade-mcqs", {
          method: "POST",
          body: JSON.stringify({
            item_id: itemId,
            responses: answered.map((q) => ({
              q_index: q.q_index,
              is_official: q.is_official,
              question: q.question,
              choices: q.choices,
              selected_index: sels[q.key],
            })),
          }),
        });
        state.progress = res.progress;
        refreshUsage(renderSidebar);
        state.mcqRevealed[itemId] = state.mcqRevealed[itemId] || {};
        for (const q of answered) state.mcqRevealed[itemId][q.key] = true;
        renderSidebar();
        rerenderStudioOnly();
        showToast(`scored ${res.correct}/${res.total} (${res.score}/100)`);
      } else {
        let correct = 0;
        const strengths = [];
        const gaps = [];
        state.mcqRevealed[itemId] = state.mcqRevealed[itemId] || {};
        for (const q of answered) {
          state.mcqRevealed[itemId][q.key] = true;
          if (sels[q.key] === q.correct_index) {
            correct += 1;
            strengths.push(q.question.slice(0, 90));
          } else {
            gaps.push(`${q.question.slice(0, 80)} — correct: ${q.choices[q.correct_index]}`);
          }
        }
        const score = Math.round((correct / answered.length) * 100);
        const res = await api("/api/progress/assessment", {
          method: "POST",
          body: JSON.stringify({
            item_id: itemId,
            score,
            summary: `scored ${correct} of ${answered.length} (${score}/100) on multiple-choice quiz.`,
            strengths: strengths.slice(0, 4),
            gaps: gaps.slice(0, 4),
            next_steps: gaps.length ? ["review the explanations and retry missed questions"] : ["solid score — ready for next topic"],
            source: "mcq_quiz",
          }),
        });
        state.progress = res.progress;
        renderSidebar();
        rerenderStudioOnly();
        showToast(`scored ${correct}/${answered.length} (${score}/100)`);
      }
    } catch (err) {
      showToast(err.message);
      const b = document.getElementById("submitMcqQuizBtn");
      if (b) {
        b.disabled = false;
        b.innerHTML = `${lucide("trophy", 13)} check & score (/100)`;
      }
    }
  });

  // Flashcard interactions
  function getFilteredCards() {
    const statuses = state.progress.flashcard_status || {};
    return getFlashcardsForItem(itemId, item).filter((c) => {
      if (state.fcFilter === "mastered") return statuses[c.id] === "mastered";
      if (state.fcFilter === "review") return statuses[c.id] === "review";
      return true;
    });
  }

  document.getElementById("flashcardEl")?.addEventListener("click", () => {
    state.fcFlipped = !state.fcFlipped;
    document.getElementById("flashcardEl")?.classList.toggle("flipped", state.fcFlipped);
  });

  const stepCard = (delta) => {
    const list = getFilteredCards();
    if (!list.length) return;
    state.fcIndex = (state.fcIndex + delta + list.length) % list.length;
    state.fcFlipped = false;
    rerenderStudioOnly();
  };
  document.getElementById("fcPrevBtn")?.addEventListener("click", () => stepCard(-1));
  document.getElementById("fcNextBtn")?.addEventListener("click", () => stepCard(1));

  async function rateCurrentCard(status) {
    const list = getFilteredCards();
    const card = list[state.fcIndex];
    if (!card) return;
    state.progress = await api("/api/progress/flashcard-status", {
      method: "POST",
      body: JSON.stringify({ card_id: card.id, item_id: itemId, status }),
    });
    renderSidebar();
    const nextList = getFilteredCards();
    state.fcFlipped = false;
    state.fcIndex = nextList.length ? (state.fcIndex + 1) % nextList.length : 0;
    rerenderStudioOnly();
  }

  document.getElementById("fcMasteredBtn")?.addEventListener("click", () => rateCurrentCard("mastered"));
  document.getElementById("fcReviewBtn")?.addEventListener("click", () => rateCurrentCard("review"));

  document.querySelectorAll("[data-fc-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.fcFilter = btn.getAttribute("data-fc-filter");
      state.fcIndex = 0;
      state.fcFlipped = false;
      rerenderStudioOnly();
    });
  });

  document.getElementById("shuffleFcBtn")?.addEventListener("click", () => {
    const ids = getFlashcardsForItem(itemId, item).map((c) => c.id);
    for (let i = ids.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [ids[i], ids[j]] = [ids[j], ids[i]];
    }
    state.fcShuffleOrder[itemId] = ids;
    state.fcIndex = 0;
    state.fcFlipped = false;
    rerenderStudioOnly();
    showToast("deck shuffled");
  });

  document.getElementById("openFcDraftBtn")?.addEventListener("click", () => {
    const hasDrafts = Boolean(state.fcDrafts?.[itemId]?.cards?.length);
    if (!hasDrafts) state.fcDraftPanelOpen[itemId] = !state.fcDraftPanelOpen[itemId];
    else state.fcDraftPanelOpen[itemId] = true;
    rerenderStudioOnly();
  });

  document.querySelectorAll("[data-fc-view]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.fcView = btn.getAttribute("data-fc-view") || "deck";
      rerenderStudioOnly();
    });
  });

  document.getElementById("fcDelCurrentBtn")?.addEventListener("click", async (ev) => {
    const id = ev.currentTarget.getAttribute("data-fc-del-id");
    if (!id) return;
    try {
      const res = await api("/api/progress/flashcard-delete", {
        method: "POST",
        body: JSON.stringify({ item_id: itemId, id }),
      });
      state.progress = res.progress;
      state.fcFlipped = false;
      renderSidebar();
      rerenderStudioOnly();
      showToast("deleted flashcard");
    } catch (err) {
      showToast(err.message || "failed to delete flashcard");
    }
  });

  const studioRoot = document.getElementById("assessment-studio");
  if (studioRoot) {
    wireFlashcardReview(studioRoot, itemId, item, { onDeckChanged: rerenderStudioOnly });
  }

  // Coach interactions
  document.getElementById("inlineOpenSettingsBtn")?.addEventListener("click", () => appHooks.openSettings());
  const chatBox = document.getElementById("chatBox");
  if (chatBox) chatBox.scrollTop = chatBox.scrollHeight;

  async function sendChat(msg, reset = false) {
    if (state.busyChat) return;
    state.busyChat = true;
    const sendBtn = document.getElementById("sendChatBtn");
    const startBtn = document.getElementById("startReviewBtn");
    sendBtn.disabled = true;
    startBtn.disabled = true;
    sendBtn.textContent = "thinking…";
    try {
      const res = await api("/api/gemini/chat", {
        method: "POST",
        body: JSON.stringify({ item_id: itemId, message: msg, reset }),
      });
      state.progress.chats[itemId] = res.chat_history;
      refreshUsage(renderSidebar);
      rerenderStudioOnly();
      const cb = document.getElementById("chatBox");
      if (cb) cb.scrollTop = cb.scrollHeight;
    } catch (err) {
      showToast(err.message);
    } finally {
      state.busyChat = false;
      const sb = document.getElementById("sendChatBtn");
      const st = document.getElementById("startReviewBtn");
      if (sb) {
        sb.disabled = false;
        sb.innerHTML = `${lucide("send", 13)} send`;
      }
      if (st) st.disabled = false;
    }
  }

  document.getElementById("startReviewBtn")?.addEventListener("click", () => sendChat("", false));
  document.getElementById("sendChatBtn")?.addEventListener("click", () => {
    const input = document.getElementById("chatInput");
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    sendChat(text, false);
  });
  document.getElementById("chatInput")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      document.getElementById("sendChatBtn")?.click();
    }
  });
  document.getElementById("clearChatBtn")?.addEventListener("click", async () => {
    state.progress = await api("/api/progress/chat-clear", {
      method: "POST",
      body: JSON.stringify({ item_id: itemId }),
    });
    rerenderStudioOnly();
    showToast("chat cleared");
  });
  document.getElementById("gradeNowBtn")?.addEventListener("click", async () => {
    if (state.busyGrade) return;
    state.busyGrade = true;
    const btn = document.getElementById("gradeNowBtn");
    btn.disabled = true;
    btn.textContent = "grading…";
    try {
      const res = await api("/api/gemini/grade", { method: "POST", body: JSON.stringify({ item_id: itemId }) });
      state.progress = res.progress;
      refreshUsage(renderSidebar);
      renderSidebar();
      rerenderStudioOnly();
      showToast(`graded: ${res.assessment.score}/100`);
    } catch (err) {
      showToast(err.message);
    } finally {
      state.busyGrade = false;
      const b = document.getElementById("gradeNowBtn");
      if (b) {
        b.disabled = false;
        b.innerHTML = `${lucide("trophy", 13)} grade chat (/100)`;
      }
    }
  });

  document.getElementById("copyPromptBtn")?.addEventListener("click", async () => {
    await navigator.clipboard.writeText(item.gemini_prompt);
    showToast("prompt copied");
  });

  document.getElementById("importFeedbackBtn")?.addEventListener("click", async () => {
    const raw = document.getElementById("pasteFeedbackInput").value.trim();
    if (!raw) return showToast("paste feedback first");
    try {
      const res = await api("/api/import-feedback", {
        method: "POST",
        body: JSON.stringify({ item_id: itemId, raw_text: raw }),
      });
      state.progress = res.progress;
      renderSidebar();
      rerenderStudioOnly();
      showToast(`imported: ${res.assessment.score}/100`);
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("saveManualScoreBtn")?.addEventListener("click", async () => {
    const score = Number(document.getElementById("manualScoreInput").value);
    const summary = document.getElementById("manualSummaryInput").value.trim();
    if (Number.isNaN(score) || score < 0 || score > 100) return showToast("score must be 0–100");
    const res = await api("/api/progress/assessment", {
      method: "POST",
      body: JSON.stringify({ item_id: itemId, score, summary, source: "manual" }),
    });
    state.progress = res.progress;
    renderSidebar();
    rerenderStudioOnly();
    showToast(`saved: ${res.assessment.score}/100`);
  });
}
