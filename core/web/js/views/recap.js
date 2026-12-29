/* Active-Recall Recap View: pick topics -> easy Kaplan-style MCQs -> decaying recall score -> AI reteach */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api } from "../api.js";
import { renderMath } from "../math.js";
import {
  escapeHtml,
  showToast,
  renderPageHeader,
  renderStatsStrip,
  renderSimpleMarkdown,
  scoreClass,
} from "../components/ui.js";
import { getTopicRecapDecay, getRecapSummary, formatDaysAgo } from "../domain.js";
import { renderSidebar } from "../features/shell.js";
import { cleanupTocDock } from "../features/tocDock.js";

const LETTERS = ["A", "B", "C", "D"];

const viewState = {
  phase: "setup", // "setup" | "quiz" | "debrief"
  selectedIds: new Set(),
  filter: "all", // "all" | "due" | "studied" | "untested"
  search: "",
  count: 8,
  focus: "balanced", // "balanced" | "missed"
  loadingQuiz: false,
  questions: [],
  qIndex: 0,
  answers: [], // { question_idx, picked_index, correct }
  submitting: false,
  updates: {}, // topic_id -> { old_effective, new_score, round_correct, round_total, stability_days }
  reteachLoading: false,
  reteachError: "",
  reteachData: null,
  lastResults: [],
  keyHandler: null,
};

function detachQuizKeys() {
  if (viewState.keyHandler) {
    window.removeEventListener("keydown", viewState.keyHandler);
    viewState.keyHandler = null;
  }
}

function isModuleStudied(mod) {
  const readUnits = state.progress?.read_units || {};
  const units = mod.units || [];
  return units.some((u) => readUnits[u.id]);
}

function moduleMetaCount(mod) {
  let loCount = 0;
  for (const u of mod.units || []) loCount += (u.lo_items || []).length;
  return { unitCount: (mod.units || []).length, loCount };
}

function angleBadgeHtml(angle) {
  const a = String(angle || "definition").toLowerCase();
  const map = {
    definition: "recap-angle-def",
    comparison: "recap-angle-cmp",
    "direction / formula": "recap-angle-frm",
    "example / scenario": "recap-angle-ex",
    "cause & effect": "recap-angle-ce",
    "exam trap": "recap-angle-trap",
  };
  return `<span class="recap-angle-badge ${map[a] || "recap-angle-def"}">${escapeHtml(a)}</span>`;
}

function stateChipHtml(rec) {
  if (rec.effective === null) {
    return `<span class="recap-state-chip state-new">new</span>`;
  }
  if (rec.state === "due" || rec.effective < 60) {
    return `<span class="recap-state-chip state-due">${lucide("alert-triangle", 10)} due</span>`;
  }
  if (rec.state === "fading" || rec.effective < 80) {
    return `<span class="recap-state-chip state-fading">${lucide("clock", 10)} fading</span>`;
  }
  return `<span class="recap-state-chip state-fresh">${lucide("check-circle-2", 10)} fresh</span>`;
}

function recapScorePillHtml(rec) {
  if (rec.effective === null) {
    return `<span class="score-pill score-none" title="not recapped yet">—</span>`;
  }
  const tip =
    rec.decay > 0
      ? `decayed from ${rec.base} (-${rec.decay}) · last recapped ${formatDaysAgo(rec.daysSince)} · stability ${rec.stability}d`
      : `fresh (${rec.effective}/100) · last recapped ${formatDaysAgo(rec.daysSince)} · stability ${rec.stability}d`;
  return `<span class="score-pill ${scoreClass(rec.effective)}" title="${escapeHtml(tip)}">${rec.effective}${rec.decay >= 5 ? "↓" : ""}</span>`;
}

function getWeakestDueIds(limit = 3) {
  const modules = state.curriculum?.modules || [];
  const scored = modules
    .map((m) => ({ m, r: getTopicRecapDecay(m.id), studied: isModuleStudied(m) }))
    .filter((x) => x.r.effective !== null)
    .sort((a, b) => (a.r.effective - b.r.effective) || (b.r.decay - a.r.decay));
  if (scored.length) return scored.slice(0, limit).map((x) => x.m.id);

  const studied = modules.filter((m) => isModuleStudied(m));
  if (studied.length) return studied.slice(0, limit).map((m) => m.id);
  return modules.slice(0, limit).map((m) => m.id);
}

async function startRecapSession({ focusBullets = null, focusOverride = null } = {}) {
  const ids = Array.from(viewState.selectedIds);
  if (!ids.length) {
    showToast("pick at least one topic first");
    return;
  }
  if (!state.config?.has_api_key) {
    showToast("connect your gemini api key in settings first");
    return;
  }
  viewState.loadingQuiz = true;
  viewState.reteachData = null;
  viewState.reteachError = "";
  viewState.updates = {};
  viewState.lastResults = [];
  renderRecapPage();

  try {
    const count = focusBullets?.length
      ? Math.max(4, Math.min(10, focusBullets.length + 2))
      : viewState.count;
    const resp = await api("/api/gemini/recap-generate", {
      method: "POST",
      body: {
        topic_ids: ids,
        count,
        focus: focusOverride || viewState.focus,
        focus_bullets: focusBullets || undefined,
      },
    });
    const qs = resp.questions || [];
    if (!qs.length) throw new Error("no questions returned");
    viewState.questions = qs;
    viewState.qIndex = 0;
    viewState.answers = [];
    viewState.phase = "quiz";
    showToast(`ready: ${qs.length} easy recall questions`);
  } catch (err) {
    showToast(err.message || "failed to generate recap");
  } finally {
    viewState.loadingQuiz = false;
    renderRecapPage();
  }
}

async function finishQuizRound() {
  if (viewState.submitting) return;
  viewState.submitting = true;
  const results = viewState.questions.map((q, idx) => {
    const ans = viewState.answers[idx];
    const pickedIdx = ans ? ans.picked_index : -1;
    return {
      topic_id: q.topic_id,
      topic_title: q.topic_title,
      bullet: q.bullet,
      angle: q.angle,
      question: q.question,
      picked_index: pickedIdx,
      picked_text: pickedIdx >= 0 ? q.options[pickedIdx] || "" : "(skipped)",
      correct_index: q.correct_index,
      correct_text: q.options[q.correct_index] || "",
      correct: Boolean(ans?.correct),
    };
  });
  viewState.lastResults = results;
  detachQuizKeys();

  try {
    const submitResp = await api("/api/progress/recap/submit", {
      method: "POST",
      body: { results },
    });
    if (submitResp.progress) state.progress = submitResp.progress;
    viewState.updates = submitResp.updates || {};
    renderSidebar();
  } catch (err) {
    showToast(`score save error: ${err.message}`);
  } finally {
    viewState.submitting = false;
  }

  viewState.phase = "debrief";
  viewState.reteachLoading = true;
  viewState.reteachError = "";
  viewState.reteachData = null;
  renderRecapPage();

  try {
    const rt = await api("/api/gemini/recap-reteach", {
      method: "POST",
      body: { results },
    });
    viewState.reteachData = rt;
  } catch (err) {
    viewState.reteachError = err.message || "could not load reteach summary";
  } finally {
    viewState.reteachLoading = false;
    if (viewState.phase === "debrief") renderRecapPage();
  }
}

function renderSetupPhase(page) {
  const modules = state.curriculum?.modules || [];
  const lps = state.curriculum?.learning_paths || [];
  const modById = Object.fromEntries(modules.map((m) => [m.id, m]));
  const sum = getRecapSummary();

  const q = viewState.search.trim().toLowerCase();
  const matchesFilter = (m) => {
    const r = getTopicRecapDecay(m.id);
    const studied = isModuleStudied(m);
    if (q) {
      const hay = `${m.index} ${m.code || ""} ${m.title}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    if (viewState.filter === "due") {
      return r.effective !== null && (r.state === "due" || r.state === "fading" || r.effective < 80);
    }
    if (viewState.filter === "studied") return studied;
    if (viewState.filter === "untested") return r.effective === null;
    return true;
  };

  const selectedCount = viewState.selectedIds.size;
  const selectedNames = Array.from(viewState.selectedIds)
    .map((id) => modById[id])
    .filter(Boolean)
    .slice(0, 3)
    .map((m) => `${String(m.index).padStart(2, "0")}. ${m.title}`);

  const statsHtml = renderStatsStrip([
    {
      label: "avg recall",
      value: sum.avgEffective !== null ? `${sum.avgEffective}` : "—",
      sub: sum.recappedCount ? "ebbinghaus decayed" : "start your first recap",
      cls: sum.avgEffective !== null ? scoreClass(sum.avgEffective) : "",
    },
    {
      label: "due / fading",
      value: `${sum.dueCount + sum.fadingCount}`,
      sub: `${sum.dueCount} due · ${sum.fadingCount} fading`,
      cls: sum.dueCount > 0 ? "score-low" : sum.fadingCount > 0 ? "score-mid" : "score-high",
    },
    {
      label: "recapped",
      value: `${sum.recappedCount}/${sum.totalTopics}`,
      sub: `${sum.freshCount} fresh`,
    },
    {
      label: "recall reps",
      value: `${sum.totalQuestions}`,
      sub: "easy kaplan-style qs",
    },
  ]);

  const groupsHtml = lps
    .map((lp) => {
      const lpMods = (lp.module_ids || [])
        .map((id) => modById[id])
        .filter(Boolean)
        .filter(matchesFilter);
      if (!lpMods.length) return "";
      return `
        <section class="recap-group">
          <div class="recap-group-header">
            <span class="inline-icon-row">${lucide("book-open", 13)}<strong>${escapeHtml(lp.title)}</strong></span>
            <button type="button" class="btn btn-sm btn-ghost" data-recap-select-lp="${escapeHtml(lp.id)}">toggle book</button>
          </div>
          <div class="recap-topic-grid">
            ${lpMods
              .map((m) => {
                const r = getTopicRecapDecay(m.id);
                const selected = viewState.selectedIds.has(m.id);
                const studied = isModuleStudied(m);
                const { loCount } = moduleMetaCount(m);
                const subText =
                  r.effective !== null
                    ? `${formatDaysAgo(r.daysSince)} · stab ${r.stability}d${r.missedBulletsCount ? ` · ${r.missedBulletsCount} missed` : ""}`
                    : `${loCount ? `${loCount} los` : `${m.unit_count || 0} units`}${studied ? " · studied" : ""}`;
                return `
                  <button type="button" class="recap-topic-card ${selected ? "selected" : ""} ${r.effective !== null && (r.state === "due" || r.effective < 60) ? "is-due" : ""}" data-recap-toggle="${escapeHtml(m.id)}">
                    <div class="recap-card-top">
                      <span class="recap-check">${selected ? lucide("check-circle-2", 15) : lucide("square", 15)}</span>
                      <span class="recap-ch-num">${String(m.index).padStart(2, "0")}</span>
                      <span class="spacer"></span>
                      ${recapScorePillHtml(r)}
                    </div>
                    <div class="recap-card-title raw-case">${escapeHtml(m.title)}</div>
                    <div class="recap-card-meta">
                      ${stateChipHtml(r)}
                      <span class="recap-meta-text">${escapeHtml(subText)}</span>
                    </div>
                  </button>`;
              })
              .join("")}
          </div>
        </section>`;
    })
    .join("");

  // Fallback if curriculum has no learning_paths
  const fallbackHtml = !groupsHtml
    ? `<div class="chat-empty" style="padding:20px;">no topics match this filter.</div>`
    : groupsHtml;

  page.innerHTML = `
    ${renderPageHeader({
      icon: "rotate-ccw",
      title: "active recall recap",
      subtitle: "pick a couple topics for easy kaplan-style recall questions across different angles — then get a personalized reteach and track your decaying recall score.",
    })}

    ${statsHtml}

    <div class="recap-launch-bar ${selectedCount ? "has-selection" : ""}">
      <div class="recap-launch-info">
        <div class="recap-launch-count">
          ${selectedCount ? `<strong>${selectedCount}</strong> topic${selectedCount === 1 ? "" : "s"} selected` : "select 1–5 topics below to start a recall round"}
        </div>
        ${
          selectedCount
            ? `<div class="recap-launch-names raw-case">${escapeHtml(selectedNames.join(" · "))}${selectedCount > 3 ? ` +${selectedCount - 3} more` : ""}</div>`
            : ""
        }
      </div>
      <div class="recap-launch-controls">
        <select id="recapCountSelect" class="text-input recap-select" title="questions per round">
          ${[5, 8, 10, 12]
            .map((n) => `<option value="${n}" ${viewState.count === n ? "selected" : ""}>${n} qs</option>`)
            .join("")}
        </select>
        <select id="recapFocusSelect" class="text-input recap-select" title="question focus">
          <option value="balanced" ${viewState.focus === "balanced" ? "selected" : ""}>all angles</option>
          <option value="missed" ${viewState.focus === "missed" ? "selected" : ""}>missed first</option>
        </select>
        <button type="button" id="recapStartBtn" class="btn btn-primary" ${!selectedCount || viewState.loadingQuiz ? "disabled" : ""}>
          ${lucide(viewState.loadingQuiz ? "clock" : "sparkles", 14)}
          <span>${viewState.loadingQuiz ? "building quiz…" : "start recall recap"}</span>
        </button>
      </div>
    </div>

    <div class="recap-toolbar">
      <div class="recap-search-wrap">
        ${lucide("search", 13)}
        <input id="recapSearchInput" class="recap-search-input" type="text" placeholder="filter topics or chapters…" value="${escapeHtml(viewState.search)}" />
      </div>
      <div class="recap-filter-pills">
        ${[
          ["all", "all"],
          ["due", `due / low (${sum.dueCount + sum.fadingCount})`],
          ["studied", "studied"],
          ["untested", "new"],
        ]
          .map(
            ([id, lbl]) =>
              `<button type="button" class="filter-tab ${viewState.filter === id ? "active" : ""}" data-recap-filter="${id}">${escapeHtml(lbl)}</button>`
          )
          .join("")}
      </div>
      <div class="recap-quick-actions">
        <button type="button" class="btn btn-sm btn-ghost" id="recapPickWeakBtn">${lucide("target", 12)} pick 3 due/weakest</button>
        <button type="button" class="btn btn-sm btn-ghost" id="recapPickStudiedBtn">${lucide("book-marked", 12)} pick studied</button>
        ${selectedCount ? `<button type="button" class="btn btn-sm btn-ghost" id="recapClearSelBtn">clear</button>` : ""}
      </div>
    </div>

    <div class="recap-groups-wrap">${fallbackHtml}</div>
  `;

  page.querySelectorAll("[data-recap-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-recap-toggle");
      if (!id) return;
      if (viewState.selectedIds.has(id)) viewState.selectedIds.delete(id);
      else viewState.selectedIds.add(id);
      renderRecapPage();
    });
  });

  page.querySelectorAll("[data-recap-select-lp]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const lpId = btn.getAttribute("data-recap-select-lp");
      const lp = lps.find((x) => x.id === lpId);
      if (!lp) return;
      const visibleIds = (lp.module_ids || []).filter((id) => modById[id] && matchesFilter(modById[id]));
      const allSelected = visibleIds.length > 0 && visibleIds.every((id) => viewState.selectedIds.has(id));
      for (const id of visibleIds) {
        if (allSelected) viewState.selectedIds.delete(id);
        else viewState.selectedIds.add(id);
      }
      renderRecapPage();
    });
  });

  page.querySelectorAll("[data-recap-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      viewState.filter = btn.getAttribute("data-recap-filter") || "all";
      renderRecapPage();
    });
  });

  page.querySelector("#recapSearchInput")?.addEventListener("input", (e) => {
    viewState.search = e.target.value || "";
    const pos = e.target.selectionStart;
    renderRecapPage();
    const inp = document.getElementById("recapSearchInput");
    if (inp) {
      inp.focus();
      try { inp.setSelectionRange(pos, pos); } catch (_) {}
    }
  });

  page.querySelector("#recapCountSelect")?.addEventListener("change", (e) => {
    viewState.count = Number(e.target.value) || 8;
  });
  page.querySelector("#recapFocusSelect")?.addEventListener("change", (e) => {
    viewState.focus = e.target.value || "balanced";
  });

  page.querySelector("#recapPickWeakBtn")?.addEventListener("click", () => {
    viewState.selectedIds = new Set(getWeakestDueIds(3));
    renderRecapPage();
  });
  page.querySelector("#recapPickStudiedBtn")?.addEventListener("click", () => {
    const studied = modules.filter((m) => isModuleStudied(m)).slice(0, 5).map((m) => m.id);
    if (!studied.length) {
      showToast("no studied modules marked read yet");
      return;
    }
    viewState.selectedIds = new Set(studied);
    renderRecapPage();
  });
  page.querySelector("#recapClearSelBtn")?.addEventListener("click", () => {
    viewState.selectedIds.clear();
    renderRecapPage();
  });
  page.querySelector("#recapStartBtn")?.addEventListener("click", () => startRecapSession());
}

function renderQuizPhase(page) {
  const total = viewState.questions.length;
  const idx = Math.max(0, Math.min(total - 1, viewState.qIndex));
  const q = viewState.questions[idx];
  const ans = viewState.answers[idx];
  const answered = Boolean(ans);
  const correctSoFar = viewState.answers.filter((a) => a && a.correct).length;
  const answeredCount = viewState.answers.filter(Boolean).length;
  const pct = Math.round(((idx + (answered ? 1 : 0)) * 100) / Math.max(1, total));
  const isLast = idx >= total - 1;

  page.innerHTML = `
    <div class="recap-quiz-topbar">
      <button type="button" class="btn btn-sm btn-ghost" id="recapExitQuizBtn">${lucide("arrow-left", 13)} back to topics</button>
      <div class="recap-progress-wrap">
        <div class="recap-progress-meta">
          <span>question <strong>${idx + 1}</strong> of ${total}</span>
          <span>${correctSoFar}/${answeredCount} right</span>
        </div>
        <div class="recap-progress-track"><div class="recap-progress-fill" style="width:${pct}%"></div></div>
      </div>
    </div>

    <div class="recap-quiz-card">
      <div class="recap-quiz-badges">
        <span class="tag-chip raw-case">${escapeHtml(q.topic_title)}</span>
        ${angleBadgeHtml(q.angle)}
      </div>
      ${q.bullet ? `<div class="recap-bullet-cue raw-case">${lucide("target", 12)} <span>${escapeHtml(q.bullet)}</span></div>` : ""}
      <div class="recap-question-stem chat-md">${renderSimpleMarkdown(q.question)}</div>

      <div class="recap-options">
        ${q.options
          .map((opt, oi) => {
            let cls = "recap-option";
            if (answered) {
              if (oi === q.correct_index) cls += " is-correct";
              else if (oi === ans.picked_index && !ans.correct) cls += " is-wrong";
              else cls += " is-dim";
            }
            return `
              <button type="button" class="${cls}" data-recap-opt="${oi}" ${answered ? "disabled" : ""}>
                <span class="recap-opt-key">${LETTERS[oi] || oi + 1}</span>
                <span class="recap-opt-text chat-md">${renderSimpleMarkdown(opt)}</span>
                ${
                  answered && oi === q.correct_index
                    ? `<span class="recap-opt-mark">${lucide("check-circle-2", 16)}</span>`
                    : answered && oi === ans.picked_index && !ans.correct
                    ? `<span class="recap-opt-mark">${lucide("x-circle", 16)}</span>`
                    : ""
                }
              </button>`;
          })
          .join("")}
      </div>

      ${
        answered
          ? `
            <div class="recap-feedback ${ans.correct ? "is-correct" : "is-wrong"}">
              <div class="recap-feedback-head">
                ${lucide(ans.correct ? "check-circle-2" : "alert-triangle", 15)}
                <strong>${ans.correct ? "nailed it" : `missed — answer is ${LETTERS[q.correct_index] || ""}`}</strong>
              </div>
              ${q.explanation ? `<div class="recap-feedback-exp chat-md">${renderSimpleMarkdown(q.explanation)}</div>` : ""}
              ${
                q.reteach
                  ? `<div class="recap-feedback-reteach chat-md"><div class="recap-mini-label">quick reteach</div>${renderSimpleMarkdown(q.reteach)}</div>`
                  : ""
              }
            </div>
            <div class="recap-quiz-nav">
              <span class="muted-text" style="font-size:12px;">press enter or arrow right</span>
              <button type="button" id="recapNextBtn" class="btn btn-primary" ${viewState.submitting ? "disabled" : ""}>
                <span>${isLast ? (viewState.submitting ? "saving score…" : "see score & reteach") : "next question"}</span>
                ${lucide(isLast ? "sparkles" : "arrow-right", 14)}
              </button>
            </div>`
          : `<div class="recap-quiz-hint">tip: press 1–4 or A–D to answer</div>`
      }
    </div>
  `;

  renderMath(page);

  page.querySelector("#recapExitQuizBtn")?.addEventListener("click", () => {
    detachQuizKeys();
    viewState.phase = "setup";
    renderRecapPage();
  });

  page.querySelectorAll("[data-recap-opt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (viewState.answers[idx]) return;
      const oi = Number(btn.getAttribute("data-recap-opt"));
      viewState.answers[idx] = {
        question_idx: idx,
        picked_index: oi,
        correct: oi === q.correct_index,
      };
      renderRecapPage();
    });
  });

  page.querySelector("#recapNextBtn")?.addEventListener("click", () => {
    if (isLast) finishQuizRound();
    else {
      viewState.qIndex += 1;
      renderRecapPage();
    }
  });

  detachQuizKeys();
  viewState.keyHandler = (e) => {
    if (viewState.phase !== "quiz") return;
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
    const key = e.key.toLowerCase();
    if (!viewState.answers[idx]) {
      const idxMap = { "1": 0, "2": 1, "3": 2, "4": 3, a: 0, b: 1, c: 2, d: 3 };
      if (key in idxMap) {
        e.preventDefault();
        const oi = idxMap[key];
        if (oi < q.options.length) {
          viewState.answers[idx] = { question_idx: idx, picked_index: oi, correct: oi === q.correct_index };
          renderRecapPage();
        }
      }
    } else if (key === "enter" || key === "arrowright") {
      e.preventDefault();
      if (isLast) finishQuizRound();
      else {
        viewState.qIndex += 1;
        renderRecapPage();
      }
    }
  };
  window.addEventListener("keydown", viewState.keyHandler);
}

function renderDebriefPhase(page) {
  const results = viewState.lastResults || [];
  const total = results.length;
  const correct = results.filter((r) => r.correct).length;
  const pct = total ? Math.round((correct * 100) / total) : 0;
  const missed = results.filter((r) => !r.correct);
  const modById = Object.fromEntries((state.curriculum?.modules || []).map((m) => [m.id, m]));

  const topicCardsHtml = Object.entries(viewState.updates || {})
    .map(([tid, u]) => {
      const m = modById[tid];
      const title = m ? `${String(m.index).padStart(2, "0")}. ${m.title}` : tid;
      const oldTxt = u.old_effective !== null && u.old_effective !== undefined ? `${u.old_effective}` : "new";
      const delta =
        u.old_effective !== null && u.old_effective !== undefined ? u.new_score - u.old_effective : null;
      const deltaTxt =
        delta === null ? "" : delta >= 0 ? `<span class="recap-delta up">+${delta}</span>` : `<span class="recap-delta down">${delta}</span>`;
      return `
        <div class="recap-update-card">
          <div class="recap-update-title raw-case">${escapeHtml(title)}</div>
          <div class="recap-update-row">
            <span class="recap-update-scores">${oldTxt} ${lucide("arrow-right", 11)} <strong class="${scoreClass(u.new_score)}">${u.new_score}</strong> ${deltaTxt}</span>
            <span class="muted-text" style="font-size:11.5px;">${u.round_correct}/${u.round_total} · stab ${u.stability_days}d</span>
          </div>
        </div>`;
    })
    .join("");

  let reteachHtml = "";
  if (viewState.reteachLoading) {
    reteachHtml = `
      <div class="recap-reteach-loading">
        ${lucide("sparkles", 15)}
        <span>building your personalized reteach from fresh angles…</span>
      </div>`;
  } else if (viewState.reteachError) {
    reteachHtml = `
      <div class="notion-callout callout-warning">
        <div class="callout-icon">${lucide("alert-triangle", 15)}</div>
        <div class="callout-body">
          <div class="callout-title">reteach unavailable</div>
          <p>${escapeHtml(viewState.reteachError)}</p>
        </div>
      </div>`;
  } else if (viewState.reteachData) {
    const rt = viewState.reteachData;
    const missedBlocks = (rt.missed_reteach || [])
      .map(
        (m) => `
          <div class="recap-rt-card is-missed">
            <div class="recap-rt-head">
              <span class="tag-chip raw-case">${escapeHtml(m.topic_title || "")}</span>
              ${m.new_angle ? `<span class="recap-angle-badge recap-angle-ex">new angle: ${escapeHtml(m.new_angle)}</span>` : ""}
            </div>
            <div class="recap-rt-bullet raw-case">${escapeHtml(m.bullet || "")}</div>
            <div class="recap-rt-body chat-md">${renderSimpleMarkdown(m.explanation || "")}</div>
            ${m.memory_hook ? `<div class="recap-rt-hook chat-md"><strong>memory hook:</strong> ${renderSimpleMarkdown(m.memory_hook)}</div>` : ""}
            ${m.quick_check ? `<div class="recap-rt-check chat-md"><strong>rule to keep:</strong> ${renderSimpleMarkdown(m.quick_check)}</div>` : ""}
          </div>`
      )
      .join("");

    const rightBlocks = (rt.right_reinforce || [])
      .map(
        (r) => `
          <div class="recap-rt-card is-right">
            <div class="recap-rt-bullet raw-case">${lucide("check-circle-2", 13)} <span>${escapeHtml(r.bullet || "")}</span></div>
            <div class="recap-rt-body chat-md">${renderSimpleMarkdown(r.takeaway || "")}</div>
            ${r.next_trap ? `<div class="recap-rt-trap chat-md"><strong>watch the trap:</strong> ${renderSimpleMarkdown(r.next_trap)}</div>` : ""}
          </div>`
      )
      .join("");

    const crossBlocks = (rt.cross_connections || []).length
      ? `<div class="recap-rt-section">
          <h4>${lucide("share-2", 13)} connecting the dots</h4>
          <ul class="recap-cross-list">
            ${rt.cross_connections.map((c) => `<li class="chat-md">${renderSimpleMarkdown(c)}</li>`).join("")}
          </ul>
        </div>`
      : "";

    reteachHtml = `
      ${rt.summary ? `<div class="recap-rt-summary chat-md">${renderSimpleMarkdown(rt.summary)}</div>` : ""}
      ${
        missedBlocks
          ? `<div class="recap-rt-section">
              <h4>${lucide("alert-triangle", 13)} reteaching what you missed</h4>
              <div class="recap-rt-list">${missedBlocks}</div>
            </div>`
          : ""
      }
      ${
        rightBlocks
          ? `<div class="recap-rt-section">
              <h4>${lucide("check-circle-2", 13)} what you nailed + next trap to watch</h4>
              <div class="recap-rt-list">${rightBlocks}</div>
            </div>`
          : ""
      }
      ${crossBlocks}
    `;
  }

  page.innerHTML = `
    <div class="recap-debrief-hero">
      <div class="recap-score-badge ${scoreClass(pct)}">${pct}%</div>
      <div class="recap-debrief-copy">
        <h2>${pct >= 80 ? "solid recall!" : pct >= 60 ? "getting warmer" : "good diagnostic round"}</h2>
        <p class="muted-text" style="margin:0;">${correct}/${total} right · ${missed.length} missed · decaying recall scores updated</p>
      </div>
      <div class="recap-debrief-actions">
        ${
          missed.length
            ? `<button type="button" id="recapDrillMissedBtn" class="btn btn-primary" ${viewState.loadingQuiz ? "disabled" : ""}>${lucide("target", 13)} drill missed (new angle)</button>`
            : ""
        }
        <button type="button" id="recapRunAgainBtn" class="btn ${missed.length ? "btn-ghost" : "btn-primary"}" ${viewState.loadingQuiz ? "disabled" : ""}>${lucide("rotate-ccw", 13)} another round</button>
        <button type="button" id="recapPickWeakAfterBtn" class="btn btn-ghost">${lucide("list", 13)} pick topics</button>
      </div>
    </div>

    ${topicCardsHtml ? `<div class="recap-updates-grid">${topicCardsHtml}</div>` : ""}

    <section class="recap-reteach-wrap">
      <div class="recap-reteach-title">${lucide("sparkles", 14)} personalized reteach</div>
      ${reteachHtml}
    </section>
  `;

  renderMath(page);

  page.querySelector("#recapDrillMissedBtn")?.addEventListener("click", () => {
    const focusBullets = missed.map((m) => ({
      topic_id: m.topic_id,
      bullet: m.bullet,
      angle: m.angle,
    }));
    viewState.selectedIds = new Set(missed.map((m) => m.topic_id).filter(Boolean));
    startRecapSession({ focusBullets, focusOverride: "missed" });
  });

  page.querySelector("#recapRunAgainBtn")?.addEventListener("click", () => {
    startRecapSession();
  });

  page.querySelector("#recapPickWeakAfterBtn")?.addEventListener("click", () => {
    viewState.phase = "setup";
    renderRecapPage();
  });
}

export function renderRecapPage() {
  cleanupTocDock();
  document.getElementById("tocRail")?.classList.add("hidden");
  const page = document.getElementById("pageContainer");
  page.className = "page-container";

  if (viewState.phase === "quiz" && viewState.questions.length) {
    renderQuizPhase(page);
  } else if (viewState.phase === "debrief") {
    renderDebriefPhase(page);
  } else {
    detachQuizKeys();
    viewState.phase = "setup";
    renderSetupPhase(page);
  }
}
