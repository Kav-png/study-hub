/* Main Combined Module Learning-Objective Checklist, Priority Question Generator & Bullet-Decay Scorer */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage, formatClock } from "../api.js";
import {
  getItemDecay,
  getModuleChecklistData,
  decayPillHtml,
  decayStatusBadgeHtml,
  scoreBreakdownBadgeHtml,
  formatDaysAgo,
} from "../domain.js";
import { escapeHtml, showToast, renderFilterTabs } from "../components/ui.js";
import { formatInlineCode } from "../components/flashcard.js";
import { renderMcqList } from "../components/mcq.js";
import { renderMath } from "../math.js";
import { renderSidebar } from "./shell.js";

function bulletStatusPillHtml(pt) {
  const ret = pt.retention || {};
  const st = pt.status || "untested";
  if (st === "incorrect") {
    return `<span class="mc-status-pill is-incorrect">incorrect${pt.wrong_count > 1 ? ` · ${pt.wrong_count}x` : ""}</span>`;
  }
  if (st === "correct") {
    const eff = ret.effective ?? 100;
    const dec = ret.decay ?? 0;
    const cls = dec === 0 && (ret.daysSince || 0) <= 1.5 ? "is-fresh" : dec <= 10 ? "is-good" : dec <= 22 ? "is-fading" : "is-due";
    return `<span class="mc-status-pill ${cls}" title="stability ${ret.stability || 4}d · ${formatDaysAgo(ret.daysSince || 0)}">${eff}%${dec >= 5 ? ` (-${dec})` : ""}</span>`;
  }
  return `<span class="mc-status-pill is-untested">untested</span>`;
}

function getMcTimer(modId) {
  const key = `mc:${modId}`;
  if (!state.unitQuizTimers[key]) {
    state.unitQuizTimers[key] = {
      running: false,
      paused: false,
      elapsedSec: 0,
      lastMarkSec: 0,
      qSeconds: {},
      intervalId: null,
    };
  }
  return state.unitQuizTimers[key];
}

function stopMcTimer(modId, reset = false) {
  const t = state.unitQuizTimers[`mc:${modId}`];
  if (!t) return;
  if (t.intervalId) {
    clearInterval(t.intervalId);
    t.intervalId = null;
  }
  t.running = false;
  if (reset) {
    t.paused = false;
    t.elapsedSec = 0;
    t.lastMarkSec = 0;
    t.qSeconds = {};
  }
}

function startMcTimer(modId, targetTotalSec) {
  const t = getMcTimer(modId);
  if (t.running) return;
  t.running = true;
  t.paused = false;
  t.intervalId = setInterval(() => {
    t.elapsedSec += 1;
    const pill = document.querySelector(`[data-mc-timer-pill="${CSS.escape(modId)}"]`);
    if (!pill) return;
    const txt = pill.querySelector("[data-timer-text]");
    if (txt) txt.textContent = `${formatClock(t.elapsedSec)} / ${formatClock(targetTotalSec)}`;
    pill.classList.remove("pace-fast", "pace-slow", "pace-over");
    if (t.elapsedSec > targetTotalSec * 1.5) pill.classList.add("pace-over");
    else if (t.elapsedSec > targetTotalSec) pill.classList.add("pace-slow");
    else if (t.elapsedSec > 0) pill.classList.add("pace-fast");
  }, 1000);
}

export function renderModuleChecklistHtml(mod) {
  const mid = mod.id;
  const { points, stats, unitsBuilt, eligibleUnits } = getModuleChecklistData(mod);
  const cq = state.progress?.checklist_quizzes?.[mid] || {};
  const activeQs = cq.active_questions || [];
  const history = cq.history || [];
  const isBuilding = state.busyModChecklist?.has(mid);
  const isGen = state.busyModChecklistGen?.has(mid);
  const isListOpen = state.modChecklistOpen?.has(mid);
  const isQuizOpen = state.modChecklistQuizOpen?.has(mid) || activeQs.length > 0;
  const timer = getMcTimer(mid);
  const targetTotalSec = Math.max(1, activeQs.length) * state.unitQuizTargetSec;
  const lastScoring = state.modChecklistLastScore?.[mid] || null;
  const perQStats = Object.fromEntries((lastScoring?.per_question || []).map((p) => [p.q_id, p]));

  const pctFresh = stats.total ? (stats.freshCount / stats.total) * 100 : 0;
  const pctDecayed = stats.total ? (stats.decayedCount / stats.total) * 100 : 0;
  const pctWrong = stats.total ? (stats.incorrectCount / stats.total) * 100 : 0;

  const filteredPts = points.filter((pt) => {
    if (state.modChecklistUnitFilter !== "all" && pt.unit_id !== state.modChecklistUnitFilter) return false;
    if (state.modChecklistFilter === "untested") return pt.status === "untested";
    if (state.modChecklistFilter === "incorrect") return pt.status === "incorrect";
    if (state.modChecklistFilter === "fading") return pt.status === "correct" && (pt.retention?.decay || 0) >= 5;
    if (state.modChecklistFilter === "fresh") return pt.status === "correct" && (pt.retention?.decay || 0) < 5;
    return true;
  });

  const mappedQs = activeQs.map((q) => ({
    ...q,
    key: q.id,
    difficulty: q.difficulty || "applied",
    concept_tag: q.concept_tag || q.unit_title || mod.title,
    elapsedSec: timer.qSeconds[q.id] || 0,
  }));

  const modeTabs = renderFilterTabs(
    [
      { id: "replace", label: "replace old" },
      { id: "append", label: "append" },
    ],
    state.modChecklistMode || "replace",
    "data-mc-mode",
    `data-mc-mid="${escapeHtml(mid)}"`
  );

  const timerCls =
    timer.elapsedSec > targetTotalSec * 1.5
      ? "pace-over"
      : timer.elapsedSec > targetTotalSec
      ? "pace-slow"
      : timer.running
      ? "pace-fast"
      : "";

  const unitGroups = [];
  if (isListOpen && filteredPts.length) {
    const byUid = new Map();
    for (const pt of filteredPts) {
      if (!byUid.has(pt.unit_id)) {
        byUid.set(pt.unit_id, { unit_id: pt.unit_id, unit_index: pt.unit_index, unit_title: pt.unit_title, items: [] });
      }
      byUid.get(pt.unit_id).items.push(pt);
    }
    unitGroups.push(...byUid.values());
  }

  return `
    <section class="mc-card">
      <div class="mc-head">
        <div class="mc-head-left">
          <div class="inline-icon-row" style="gap:8px;flex-wrap:wrap;">
            <span class="mc-title-icon">${lucide("list-checks", 15)}</span>
            <h2 class="mc-title">master learning-objective checklist</h2>
            <span class="weight-tag">${unitsBuilt}/${eligibleUnits} units distilled</span>
            ${stats.total ? `<span class="mc-cov-pill">covered ${stats.coveredPct}% (${stats.coveredCount}/${stats.total} pts)</span>` : ""}
            ${stats.effective !== null ? decayPillHtml(stats) : ""}
            ${stats.decay > 0 ? `<span class="decay-tag ${stats.state === "due" ? "state-due" : "state-fading"}">-${stats.decay} decay</span>` : ""}
          </div>
          <p class="muted-text" style="margin:4px 0 0;">
            combines every unit's testable objective bullets. questions sweep untested points first, then missed points, then faded correct points — score decays automatically with bullet retention.
          </p>
        </div>
        <div class="mc-head-actions">
          <button type="button" class="btn btn-sm" data-mc-build="${escapeHtml(mid)}" ${isBuilding ? "disabled" : ""} title="extract exhaustive learning-objective bullets for any units missing a checklist">
            ${lucide("layers", 12)} <span>${isBuilding ? "building checklists…" : unitsBuilt < eligibleUnits ? `build checklists (${eligibleUnits - unitsBuilt} left)` : "checklists ready"}</span>
          </button>
          ${
            unitsBuilt > 0
              ? `<button type="button" class="btn btn-sm btn-ghost" data-mc-rebuild="${escapeHtml(mid)}" ${isBuilding ? "disabled" : ""} title="regenerate all unit checklists from scratch">${lucide("rotate-ccw", 12)}</button>`
              : ""
          }
          ${
            stats.total
              ? `<button type="button" class="btn btn-sm" data-mc-toggle-list="${escapeHtml(mid)}">
                  ${lucide("eye", 12)} <span>${isListOpen ? "hide bullets" : `view bullets (${stats.total})`}</span>
                </button>`
              : ""
          }
        </div>
      </div>

      ${
        stats.total
          ? `
            <div class="mc-seg-wrap">
              <div class="mc-seg-bar" title="${stats.freshCount} fresh · ${stats.decayedCount} fading · ${stats.incorrectCount} incorrect · ${stats.untestedCount} untested">
                <span class="mc-seg-fresh" style="width:${pctFresh.toFixed(1)}%"></span>
                <span class="mc-seg-fading" style="width:${pctDecayed.toFixed(1)}%"></span>
                <span class="mc-seg-incorrect" style="width:${pctWrong.toFixed(1)}%"></span>
              </div>
              <div class="mc-stat-chips">
                <span class="mc-chip is-untested">untested: ${stats.untestedCount}</span>
                <span class="mc-chip is-incorrect">incorrect: ${stats.incorrectCount}</span>
                <span class="mc-chip is-fading">fading/due: ${stats.decayedCount}</span>
                <span class="mc-chip is-fresh">fresh: ${stats.freshCount}</span>
              </div>
            </div>`
          : ""
      }

      <div class="mc-gen-bar">
        <div class="inline-icon-row" style="gap:8px;flex-wrap:wrap;">
          <select class="text-input raw-case" style="width:auto;padding:4px 8px;font-size:12px;" data-mc-count="${escapeHtml(mid)}" title="questions to generate">
            ${[
              ["5", "5 questions"],
              ["6", "6 questions"],
              ["8", "8 questions"],
              ["12", "12 questions"],
              ["all", "all left (up to 15)"],
            ]
              .map(([val, lbl]) => `<option value="${val}" ${String(state.modChecklistCount) === val ? "selected" : ""}>${lbl}</option>`)
              .join("")}
          </select>
          <select class="text-input raw-case" style="width:auto;padding:4px 8px;font-size:12px;" data-mc-focus="${escapeHtml(mid)}" title="which checklist points to prioritize">
            ${[
              ["auto", "priority: untested -> incorrect -> decayed"],
              ["untested", "focus: untested points left"],
              ["incorrect", "focus: incorrect points"],
              ["decayed", "focus: decayed correct points"],
            ]
              .map(([val, lbl]) => `<option value="${val}" ${state.modChecklistFocus === val ? "selected" : ""}>${lbl}</option>`)
              .join("")}
          </select>
          ${modeTabs}
        </div>
        <div class="inline-icon-row" style="gap:6px;flex-wrap:wrap;">
          <button type="button" class="btn btn-sm" data-mc-fc-draft="${escapeHtml(mid)}" title="draft active-recall flashcards from this checklist and review before saving">
            ${lucide("rectangle-horizontal", 12)} <span>draft flashcards</span>
          </button>
          <button type="button" class="btn btn-sm btn-primary" data-mc-gen="${escapeHtml(mid)}" ${isGen || isBuilding ? "disabled" : ""}>
            ${lucide("sparkles", 12)} <span>${isGen ? "generating…" : activeQs.length ? "new checklist questions" : "generate checklist questions"}</span>
          </button>
        </div>
      </div>

      ${
        isListOpen && stats.total
          ? `
            <div class="mc-list-drawer">
              <div class="mc-list-filters">
                ${renderFilterTabs(
                  [
                    { id: "all", label: `all (${stats.total})` },
                    { id: "untested", label: `untested (${stats.untestedCount})` },
                    { id: "incorrect", label: `incorrect (${stats.incorrectCount})` },
                    { id: "fading", label: `fading (${stats.decayedCount})` },
                    { id: "fresh", label: `fresh (${stats.freshCount})` },
                  ],
                  state.modChecklistFilter,
                  "data-mc-filter",
                  `data-mc-mid="${escapeHtml(mid)}"`
                )}
                <select class="text-input raw-case" style="width:auto;padding:4px 8px;font-size:12px;" data-mc-unit-filter="${escapeHtml(mid)}">
                  <option value="all" ${state.modChecklistUnitFilter === "all" ? "selected" : ""}>all units</option>
                  ${(mod.units || [])
                    .filter((u) => state.progress?.unit_checklists?.[u.id]?.points?.length)
                    .map((u) => `<option value="${escapeHtml(u.id)}" ${state.modChecklistUnitFilter === u.id ? "selected" : ""}>u${u.index}. ${escapeHtml(u.title)}</option>`)
                    .join("")}
                </select>
              </div>
              ${
                !unitGroups.length
                  ? `<div class="chat-empty" style="padding:12px;">no bullets match this filter.</div>`
                  : `<div class="mc-unit-groups">
                      ${unitGroups
                        .map(
                          (grp) => `
                          <div class="mc-unit-group">
                            <div class="mc-unit-group-title">
                              <a href="#module/${escapeHtml(mid)}/${escapeHtml(grp.unit_id)}">unit ${escapeHtml(String(grp.unit_index || ""))}: ${escapeHtml(grp.unit_title || "")}</a>
                            </div>
                            <ul class="mc-bullet-list">
                              ${grp.items
                                .map(
                                  (pt) => `
                                  <li class="mc-bullet-row">
                                    <div class="mc-bullet-badges">
                                      ${bulletStatusPillHtml(pt)}
                                      ${pt.right_count || pt.wrong_count ? `<span class="weight-tag">${pt.right_count || 0} ok · ${pt.wrong_count || 0} err</span>` : ""}
                                    </div>
                                    <div class="mc-bullet-copy">
                                      <span class="mc-bullet-text">${formatInlineCode(pt.text || "")}</span>
                                      ${pt.objective ? `<span class="mc-bullet-obj">${escapeHtml(pt.objective)}</span>` : ""}
                                    </div>
                                  </li>`
                                )
                                .join("")}
                            </ul>
                          </div>`
                        )
                        .join("")}
                    </div>`
              }
            </div>`
          : ""
      }

      ${
        isQuizOpen && activeQs.length
          ? `
            <div class="mc-quiz-wrap">
              <div class="unit-quiz-controls">
                <div class="inline-icon-row" style="gap:8px;flex-wrap:wrap;">
                  <strong style="font-size:12.5px;">active checklist quiz (${activeQs.length})</strong>
                  <button type="button" class="btn btn-sm ${state.unitQuizTimed ? "" : "btn-ghost"}" data-mc-timer-toggle="${escapeHtml(mid)}">
                    ${lucide("clock", 12)} <span>timer: ${state.unitQuizTimed ? "90s/q" : "off"}</span>
                  </button>
                </div>
                <div class="inline-icon-row" style="gap:6px;flex-wrap:wrap;">
                  ${
                    state.unitQuizTimed
                      ? `
                        <span class="unit-timer-pill ${timerCls}" data-mc-timer-pill="${escapeHtml(mid)}">
                          ${lucide("clock", 12)}
                          <span data-timer-text>${formatClock(timer.elapsedSec)} / ${formatClock(targetTotalSec)}</span>
                        </span>
                        <button type="button" class="btn btn-sm btn-ghost" data-mc-playpause="${escapeHtml(mid)}">
                          ${lucide(timer.running ? "pause" : "play", 12)}
                        </button>`
                      : ""
                  }
                  <button type="button" class="btn btn-sm btn-ghost" style="color:var(--red);" data-mc-clear="${escapeHtml(mid)}" title="clear current questions (keeps bullet mastery & no-repeat memory)">
                    ${lucide("trash-2", 12)} clear quiz
                  </button>
                </div>
              </div>

              ${renderMcqList({
                questions: mappedQs,
                selections: state.modChecklistSelections?.[mid] || {},
                revealed: state.modChecklistRevealed?.[mid] || {},
                pickAttr: "data-mc-pick",
                uid: mid,
                revealAttr: "",
                deleteAttr: "data-mc-del-q",
                perQStats,
              })}

              <div class="mcq-submit-bar">
                <span style="font-size:12px;color:var(--text-muted);">
                  ${
                    lastScoring
                      ? `quiz ${lastScoring.score}/100 (${lastScoring.correct}/${lastScoring.total} right) · checklist retention now ${stats.effective ?? 0}/100 (covered ${stats.coveredPct}%)`
                      : "submitting updates each tested bullet's right/incorrect state and refreshes decay."
                  }
                </span>
                <div style="display:flex;gap:8px;flex-wrap:wrap;">
                  <button type="button" class="btn btn-sm btn-ghost" data-mc-retake="${escapeHtml(mid)}">${lucide("rotate-ccw", 12)} retake</button>
                  <button type="button" class="btn btn-sm btn-success" data-mc-submit="${escapeHtml(mid)}">${lucide("trophy", 13)} check & score (/100)</button>
                </div>
              </div>
            </div>`
          : ""
      }

      ${
        history.length
          ? `<div class="mc-foot-row">
              <span class="weight-tag">${history.filter((h) => h.type === "attempt").length} checklist attempts · ${history.filter((h) => h.type === "generated").length} batches</span>
              <button type="button" class="btn btn-sm btn-ghost" style="font-size:11px;color:var(--text-muted);" data-mc-reset-mem="${escapeHtml(mid)}">reset all bullet mastery</button>
            </div>`
          : ""
      }
    </section>`;
}

export function wireModuleChecklist(page, mod, { onUpdated, onDraftFlashcards } = {}) {
  const mid = mod.id;
  const host = page.querySelector(`[data-mod-checklist-host="${CSS.escape(mid)}"]`);
  if (!host) return;

  const refresh = () => {
    host.innerHTML = renderModuleChecklistHtml(mod);
    renderMath(host);
    wireModuleChecklist(page, mod, { onUpdated, onDraftFlashcards });
  };

  host.querySelector(`[data-mc-fc-draft="${CSS.escape(mid)}"]`)?.addEventListener("click", () => {
    if (typeof onDraftFlashcards === "function") onDraftFlashcards(mid);
  });

  const syncModuleHeader = () => {
    const scoreSlot = document.getElementById("moduleScoreSlot");
    if (scoreSlot) {
      const dec = getItemDecay(mid);
      scoreSlot.innerHTML = `${decayPillHtml(dec)}${scoreBreakdownBadgeHtml(dec)}${decayStatusBadgeHtml(dec)}`;
    }
    renderSidebar();
    if (typeof onUpdated === "function") onUpdated();
  };

  async function buildAll(force = false) {
    if (state.busyModChecklist.has(mid)) return;
    state.busyModChecklist.add(mid);
    refresh();
    try {
      const res = await api("/api/gemini/module-checklist", {
        method: "POST",
        body: JSON.stringify({ module_id: mid, force }),
      });
      state.progress = res.progress;
      state.modChecklistOpen.add(mid);
      refreshUsage(renderSidebar);
      syncModuleHeader();
      showToast(
        res.built_units
          ? `built checklists for ${res.built_units} units (${res.total_points} total points)`
          : `all ${res.eligible_units} unit checklists ready (${res.total_points} points)`
      );
    } catch (err) {
      showToast(err.message);
    } finally {
      state.busyModChecklist.delete(mid);
      refresh();
    }
  }

  host.querySelector(`[data-mc-build="${CSS.escape(mid)}"]`)?.addEventListener("click", () => buildAll(false));
  host.querySelector(`[data-mc-rebuild="${CSS.escape(mid)}"]`)?.addEventListener("click", () => buildAll(true));

  host.querySelector(`[data-mc-toggle-list="${CSS.escape(mid)}"]`)?.addEventListener("click", () => {
    if (state.modChecklistOpen.has(mid)) state.modChecklistOpen.delete(mid);
    else state.modChecklistOpen.add(mid);
    refresh();
  });

  host.querySelector(`[data-mc-count="${CSS.escape(mid)}"]`)?.addEventListener("change", (e) => {
    state.modChecklistCount = e.target.value === "all" ? "all" : Number(e.target.value) || 6;
  });
  host.querySelector(`[data-mc-focus="${CSS.escape(mid)}"]`)?.addEventListener("change", (e) => {
    state.modChecklistFocus = e.target.value || "auto";
  });
  host.querySelector(`[data-mc-unit-filter="${CSS.escape(mid)}"]`)?.addEventListener("change", (e) => {
    state.modChecklistUnitFilter = e.target.value || "all";
    refresh();
  });

  host.querySelectorAll(`[data-mc-mode][data-mc-mid="${CSS.escape(mid)}"]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      state.modChecklistMode = btn.getAttribute("data-mc-mode") || "replace";
      refresh();
    });
  });

  host.querySelectorAll(`[data-mc-filter][data-mc-mid="${CSS.escape(mid)}"]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      state.modChecklistFilter = btn.getAttribute("data-mc-filter") || "all";
      refresh();
    });
  });

  host.querySelector(`[data-mc-gen="${CSS.escape(mid)}"]`)?.addEventListener("click", async () => {
    if (state.busyModChecklistGen.has(mid)) return;
    state.busyModChecklistGen.add(mid);
    refresh();
    try {
      const { unitsBuilt } = getModuleChecklistData(mod);
      if (unitsBuilt === 0) {
        const buildRes = await api("/api/gemini/module-checklist", {
          method: "POST",
          body: JSON.stringify({ module_id: mid, force: false }),
        });
        state.progress = buildRes.progress;
      }
      const res = await api("/api/gemini/generate-checklist-mcqs", {
        method: "POST",
        body: JSON.stringify({
          module_id: mid,
          count: state.modChecklistCount,
          mode: state.modChecklistMode,
          focus: state.modChecklistFocus,
        }),
      });
      state.progress = res.progress;
      state.modChecklistSelections[mid] = {};
      state.modChecklistRevealed[mid] = {};
      delete state.modChecklistLastScore[mid];
      state.modChecklistQuizOpen.add(mid);
      stopMcTimer(mid, true);
      if (state.unitQuizTimed) {
        const qs = res.checklist_quiz?.active_questions || [];
        startMcTimer(mid, Math.max(1, qs.length) * state.unitQuizTargetSec);
      }
      refreshUsage(renderSidebar);
      syncModuleHeader();
      showToast(`generated ${res.added.length} checklist questions`);
    } catch (err) {
      showToast(err.message);
    } finally {
      state.busyModChecklistGen.delete(mid);
      refresh();
    }
  });

  host.querySelector(`[data-mc-timer-toggle="${CSS.escape(mid)}"]`)?.addEventListener("click", () => {
    state.unitQuizTimed = !state.unitQuizTimed;
    if (!state.unitQuizTimed) stopMcTimer(mid, false);
    refresh();
  });

  host.querySelector(`[data-mc-playpause="${CSS.escape(mid)}"]`)?.addEventListener("click", () => {
    const t = getMcTimer(mid);
    const qs = state.progress?.checklist_quizzes?.[mid]?.active_questions || [];
    if (t.running) {
      stopMcTimer(mid, false);
      t.paused = true;
    } else {
      startMcTimer(mid, Math.max(1, qs.length) * state.unitQuizTargetSec);
    }
    refresh();
  });

  host.querySelectorAll(`[data-mc-pick][data-uq-uid="${CSS.escape(mid)}"]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      const qId = btn.getAttribute("data-mc-pick");
      const choiceIdx = Number(btn.getAttribute("data-choice-idx"));
      const qs = state.progress?.checklist_quizzes?.[mid]?.active_questions || [];
      const timer = getMcTimer(mid);
      if (state.unitQuizTimed && !timer.running && !timer.paused) {
        startMcTimer(mid, Math.max(1, qs.length) * state.unitQuizTargetSec);
      }
      if (!timer.qSeconds[qId]) {
        timer.qSeconds[qId] = Math.max(2, timer.elapsedSec - timer.lastMarkSec);
        timer.lastMarkSec = timer.elapsedSec;
      }
      state.modChecklistSelections[mid] = state.modChecklistSelections[mid] || {};
      state.modChecklistSelections[mid][qId] = choiceIdx;
      refresh();
    });
  });

  host.querySelectorAll(`[data-mc-del-q][data-uq-uid="${CSS.escape(mid)}"]`).forEach((btn) => {
    btn.addEventListener("click", async () => {
      const qId = btn.getAttribute("data-mc-del-q");
      const res = await api("/api/progress/checklist-quiz/clear", {
        method: "POST",
        body: JSON.stringify({ module_id: mid, question_id: qId }),
      });
      state.progress = res.progress;
      delete state.modChecklistSelections[mid]?.[qId];
      delete state.modChecklistRevealed[mid]?.[qId];
      refresh();
      showToast("question removed");
    });
  });

  host.querySelector(`[data-mc-clear="${CSS.escape(mid)}"]`)?.addEventListener("click", async () => {
    stopMcTimer(mid, true);
    const res = await api("/api/progress/checklist-quiz/clear", {
      method: "POST",
      body: JSON.stringify({ module_id: mid }),
    });
    state.progress = res.progress;
    state.modChecklistSelections[mid] = {};
    state.modChecklistRevealed[mid] = {};
    delete state.modChecklistLastScore[mid];
    state.modChecklistQuizOpen.delete(mid);
    refresh();
    showToast("checklist quiz cleared");
  });

  host.querySelector(`[data-mc-reset-mem="${CSS.escape(mid)}"]`)?.addEventListener("click", async () => {
    stopMcTimer(mid, true);
    const res = await api("/api/progress/checklist-quiz/clear", {
      method: "POST",
      body: JSON.stringify({ module_id: mid, reset_memory: true }),
    });
    state.progress = res.progress;
    state.modChecklistSelections[mid] = {};
    state.modChecklistRevealed[mid] = {};
    delete state.modChecklistLastScore[mid];
    syncModuleHeader();
    refresh();
    showToast("reset all checklist mastery for this module");
  });

  host.querySelector(`[data-mc-retake="${CSS.escape(mid)}"]`)?.addEventListener("click", () => {
    state.modChecklistSelections[mid] = {};
    state.modChecklistRevealed[mid] = {};
    delete state.modChecklistLastScore[mid];
    stopMcTimer(mid, true);
    if (state.unitQuizTimed) {
      const qs = state.progress?.checklist_quizzes?.[mid]?.active_questions || [];
      startMcTimer(mid, Math.max(1, qs.length) * state.unitQuizTargetSec);
    }
    refresh();
  });

  host.querySelector(`[data-mc-submit="${CSS.escape(mid)}"]`)?.addEventListener("click", async () => {
    const qs = state.progress?.checklist_quizzes?.[mid]?.active_questions || [];
    const sels = state.modChecklistSelections?.[mid] || {};
    const answered = qs.filter((q) => sels[q.id] !== undefined);
    if (!answered.length) return showToast("select at least one answer first");

    const timer = getMcTimer(mid);
    stopMcTimer(mid, false);
    const fallbackPerQ = Math.max(5, Math.round((timer.elapsedSec || state.unitQuizTargetSec) / answered.length));
    const attempts = answered.map((q) => ({
      q_id: q.id,
      point_id: q.point_id || "",
      unit_id: q.unit_id || "",
      concept_tag: q.concept_tag || mod.title,
      is_correct: sels[q.id] === q.correct_index,
      seconds: timer.qSeconds[q.id] || fallbackPerQ,
    }));

    try {
      const res = await api("/api/progress/checklist-quiz/submit", {
        method: "POST",
        body: JSON.stringify({
          module_id: mid,
          attempts,
          timed: state.unitQuizTimed,
          target_sec: state.unitQuizTargetSec,
        }),
      });
      state.progress = res.progress;
      state.modChecklistLastScore[mid] = res.scoring;
      state.modChecklistRevealed[mid] = state.modChecklistRevealed[mid] || {};
      for (const q of answered) state.modChecklistRevealed[mid][q.id] = true;
      syncModuleHeader();
      refresh();
      const { stats } = getModuleChecklistData(mod);
      showToast(`scored ${res.scoring.score}/100 · checklist coverage ${stats.coveredPct}% · retention ${stats.effective ?? 0}/100`);
    } catch (err) {
      showToast(err.message);
    }
  });
}
