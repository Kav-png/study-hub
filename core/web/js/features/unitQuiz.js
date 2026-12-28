/* Per-unit adaptive non-repeating quiz, learning-objective checklist coverage, 90s/q pace timer & attempt history */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage, formatClock } from "../api.js";
import {
  computeBulletRetention,
  getItemDecay,
  getUnitDecay,
  getUnitChecklistStats,
  decayPillHtml,
  decayStatusBadgeHtml,
  scoreBreakdownBadgeHtml,
  formatDaysAgo,
} from "../domain.js";
import { escapeHtml, showToast, scorePillHtml, renderFilterTabs } from "../components/ui.js";
import { formatInlineCode } from "../components/flashcard.js";
import { renderMcqList } from "../components/mcq.js";
import { renderMath } from "../math.js";
import { renderSidebar } from "./shell.js";
import {
  getUnitChallengeState,
  recordUnitChallengeAttempt,
  resumeAndScrollToNotes,
} from "./unitChallenge.js";

function getUnitTimer(unitId) {
  if (!state.unitQuizTimers[unitId]) {
    state.unitQuizTimers[unitId] = {
      running: false,
      paused: false,
      elapsedSec: 0,
      lastMarkSec: 0,
      qSeconds: {},
      intervalId: null,
    };
  }
  return state.unitQuizTimers[unitId];
}

export function stopUnitTimer(unitId, reset = false) {
  const t = state.unitQuizTimers[unitId];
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

export function stopAllUnitTimers() {
  for (const uid of Object.keys(state.unitQuizTimers)) stopUnitTimer(uid, false);
}

function startUnitTimer(unitId, targetTotalSec) {
  const t = getUnitTimer(unitId);
  if (t.running) return;
  t.running = true;
  t.paused = false;
  t.intervalId = setInterval(() => {
    t.elapsedSec += 1;
    const pill = document.querySelector(`[data-unit-timer-pill="${unitId}"]`);
    if (!pill) return;
    const txt = pill.querySelector("[data-timer-text]");
    if (txt) txt.textContent = `${formatClock(t.elapsedSec)} / ${formatClock(targetTotalSec)}`;
    pill.classList.remove("pace-fast", "pace-slow", "pace-over");
    if (t.elapsedSec > targetTotalSec * 1.5) pill.classList.add("pace-over");
    else if (t.elapsedSec > targetTotalSec) pill.classList.add("pace-slow");
    else if (t.elapsedSec > 0) pill.classList.add("pace-fast");
  }, 1000);
}

function renderUnitBulletPillHtml(pt) {
  const ret = computeBulletRetention(pt);
  const st = pt.status || "untested";
  if (st === "incorrect") {
    return `<span class="mc-status-pill is-incorrect">incorrect${pt.wrong_count > 1 ? ` · ${pt.wrong_count}x` : ""}</span>`;
  }
  if (st === "correct") {
    const cls = ret.decay === 0 && ret.daysSince <= 1.5 ? "is-fresh" : ret.decay <= 10 ? "is-good" : ret.decay <= 22 ? "is-fading" : "is-due";
    return `<span class="mc-status-pill ${cls}" title="stability ${ret.stability}d · ${formatDaysAgo(ret.daysSince)}">${ret.effective}%${ret.decay >= 5 ? ` (-${ret.decay})` : ""}</span>`;
  }
  return `<span class="mc-status-pill is-untested">untested</span>`;
}

export function renderUnitQuizHtml(mod, unit) {
  const uid = unit.id;
  const uq = state.progress.unit_quizzes?.[uid] || {};
  const qs = uq.active_questions || [];
  const history = uq.history || [];
  const retiredCount = (uq.retired_stems || []).length;
  const isOpen = state.unitQuizOpen.has(uid);
  const isGen = state.busyUnitGen.has(uid);
  const isBuildingCl = state.busyUnitChecklist?.has(uid);
  const isClOpen = state.unitChecklistOpen?.has(uid);
  const cl = state.progress.unit_checklists?.[uid] || null;
  const clPts = cl?.points || [];
  const clStats = getUnitChecklistStats(uid);
  const clFilter = state.unitChecklistFilter?.[uid] || "all";

  const timer = getUnitTimer(uid);
  const targetTotalSec = Math.max(1, qs.length) * state.unitQuizTargetSec;
  const lastScoring = state.unitQuizLastScore[uid] || null;
  const perQStats = Object.fromEntries((lastScoring?.per_question || []).map((p) => [p.q_id, p]));

  const unitDec = getUnitDecay(uid);
  const latestPace = uq.latest_avg_sec ? `${uq.latest_avg_sec}s/q` : "";
  const timerCls =
    timer.elapsedSec > targetTotalSec * 1.5
      ? "pace-over"
      : timer.elapsedSec > targetTotalSec
      ? "pace-slow"
      : timer.running
      ? "pace-fast"
      : "";

  const mappedQs = qs.map((q) => ({
    ...q,
    key: q.id,
    difficulty: q.difficulty || "applied",
    concept_tag: q.concept_tag || unit.title,
    elapsedSec: timer.qSeconds[q.id] || 0,
  }));

  const modeTabs = renderFilterTabs(
    [
      { id: "replace", label: "replace old" },
      { id: "append", label: "append" },
    ],
    state.unitQuizMode,
    "data-uq-mode",
    `data-uq-uid="${escapeHtml(uid)}"`
  );

  const filteredPts = clPts.filter((pt) => {
    const ret = computeBulletRetention(pt);
    if (clFilter === "untested") return pt.status === "untested";
    if (clFilter === "incorrect") return pt.status === "incorrect";
    if (clFilter === "fading") return pt.status === "correct" && ret.decay >= 5;
    if (clFilter === "fresh") return pt.status === "correct" && ret.decay < 5;
    return true;
  });

  return `
    <div class="unit-quiz-bar">
      <div class="inline-icon-row" style="gap:8px;flex-wrap:wrap;">
        <button type="button" class="btn btn-sm" data-uq-toggle="${uid}">
          ${lucide("list-checks", 13)}<span>unit quiz${qs.length ? ` (${qs.length})` : ""}</span>
        </button>
        ${
          clStats.total
            ? `<span class="mc-cov-pill" title="${clStats.untestedCount} untested · ${clStats.incorrectCount} incorrect · ${clStats.decayedCount} fading · ${clStats.freshCount} fresh">covered ${clStats.coveredPct}% (${clStats.coveredCount}/${clStats.total})</span>`
            : ""
        }
        ${clStats.incorrectCount ? `<span class="mc-chip is-incorrect">${clStats.incorrectCount} wrong</span>` : ""}
        ${clStats.decayedCount ? `<span class="mc-chip is-fading">${clStats.decayedCount} fading</span>` : ""}
        ${unitDec.effective !== null ? decayPillHtml(unitDec) : ""}
        ${unitDec.decay > 0 ? `<span class="decay-tag ${unitDec.state === "due" ? "state-due" : "state-fading"}">-${unitDec.decay} (${formatDaysAgo(unitDec.daysSince)})</span>` : ""}
        ${latestPace ? `<span class="weight-tag">${escapeHtml(latestPace)}</span>` : ""}
        ${history.length ? `<span class="weight-tag">${history.filter((h) => h.type === "generated").length} gen · ${history.filter((h) => h.type === "attempt").length} attempts</span>` : ""}
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
        <button type="button" class="btn btn-sm btn-ghost" data-uq-cl-build="${uid}" ${isBuildingCl ? "disabled" : ""} title="extract exhaustive learning-objective bullets for this unit">
          ${lucide("layers", 12)}<span>${isBuildingCl ? "distilling…" : clStats.total ? `checklist (${clStats.total})` : "build checklist"}</span>
        </button>
        <button type="button" class="btn btn-sm btn-primary" data-uq-gen="${uid}" ${isGen ? "disabled" : ""}>
          ${lucide("sparkles", 12)}<span>${isGen ? "generating…" : qs.length ? "new questions" : "generate unit questions"}</span>
        </button>
      </div>
    </div>

    ${
      isOpen
        ? `
          <div class="unit-quiz-body">
            ${
              clStats.total
                ? `
                  <div class="uq-checklist-box">
                    <div class="uq-cl-head">
                      <div class="inline-icon-row" style="gap:8px;flex-wrap:wrap;">
                        <strong style="font-size:12.5px;">unit learning-objective checklist</strong>
                        <span class="mc-cov-pill">covered ${clStats.coveredPct}% (${clStats.coveredCount}/${clStats.total} pts)</span>
                        <span class="mc-chip is-untested">left: ${clStats.untestedCount}</span>
                        <span class="mc-chip is-incorrect">wrong: ${clStats.incorrectCount}</span>
                        <span class="mc-chip is-fading">fading: ${clStats.decayedCount}</span>
                      </div>
                      <div class="inline-icon-row" style="gap:6px;">
                        <button type="button" class="btn btn-sm btn-ghost" data-uq-cl-rebuild="${uid}" ${isBuildingCl ? "disabled" : ""} title="rebuild checklist points">${lucide("rotate-ccw", 11)}</button>
                        <button type="button" class="btn btn-sm btn-ghost" data-uq-cl-toggle="${uid}">
                          ${lucide(isClOpen ? "chevron-down" : "chevron-right", 12)} <span>${isClOpen ? "hide points" : "show points"}</span>
                        </button>
                      </div>
                    </div>
                    ${
                      isClOpen
                        ? `
                          <div style="margin-top:8px;">
                            ${renderFilterTabs(
                              [
                                { id: "all", label: `all (${clStats.total})` },
                                { id: "untested", label: `untested (${clStats.untestedCount})` },
                                { id: "incorrect", label: `wrong (${clStats.incorrectCount})` },
                                { id: "fading", label: `fading (${clStats.decayedCount})` },
                                { id: "fresh", label: `fresh (${clStats.freshCount})` },
                              ],
                              clFilter,
                              "data-uq-cl-filter",
                              `data-uq-uid="${escapeHtml(uid)}"`
                            )}
                            <ul class="mc-bullet-list" style="margin-top:8px;">
                              ${
                                filteredPts.length
                                  ? filteredPts
                                      .map(
                                        (pt) => `
                                        <li class="mc-bullet-row">
                                          <div class="mc-bullet-badges">
                                            ${renderUnitBulletPillHtml(pt)}
                                            ${pt.right_count || pt.wrong_count ? `<span class="weight-tag">${pt.right_count || 0} ok · ${pt.wrong_count || 0} err</span>` : ""}
                                          </div>
                                          <div class="mc-bullet-copy">
                                            <span class="mc-bullet-text">${formatInlineCode(pt.text || "")}</span>
                                            ${pt.objective ? `<span class="mc-bullet-obj">${escapeHtml(pt.objective)}</span>` : ""}
                                          </div>
                                        </li>`
                                      )
                                      .join("")
                                  : `<li class="muted-text" style="list-style:none;padding:6px 0;">no points match this filter.</li>`
                              }
                            </ul>
                          </div>`
                        : ""
                    }
                  </div>`
                : ""
            }

            <div class="unit-quiz-controls">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <select class="text-input raw-case" style="width:auto;padding:4px 8px;font-size:12px;" data-uq-diff="${uid}" title="question difficulty">
                  ${[
                    ["easy", "easy recall (learn)"],
                    ["kaplan", "kaplan-style"],
                    ["balanced", "balanced (applied)"],
                    ["exam-hard", "exam-hard"],
                  ]
                    .map(([v, l]) => `<option value="${v}" ${state.unitQuizDifficulty === v ? "selected" : ""}>${l}</option>`)
                    .join("")}
                </select>
                <select class="text-input raw-case" style="width:auto;padding:4px 8px;font-size:12px;" data-uq-count="${uid}" title="questions per batch">
                  ${[
                    ["3", "3 questions"],
                    ["5", "5 questions"],
                    ["8", "8 questions"],
                    ["all", state.unitQuizDifficulty === "easy" ? "entire unit (up to 20)" : "all left (up to 12)"],
                  ]
                    .map(([v, l]) => `<option value="${v}" ${String(state.unitQuizCount) === v ? "selected" : ""}>${l}</option>`)
                    .join("")}
                </select>
                <select class="text-input raw-case" style="width:auto;padding:4px 8px;font-size:12px;" data-uq-focus="${uid}" title="which checklist points to prioritize">
                  ${[
                    ["auto", "priority: left -> wrong -> decayed"],
                    ["untested", "focus: untested left"],
                    ["incorrect", "focus: incorrect"],
                    ["decayed", "focus: decayed correct"],
                  ]
                    .map(([v, l]) => `<option value="${v}" ${state.unitQuizFocus === v ? "selected" : ""}>${l}</option>`)
                    .join("")}
                </select>
                ${modeTabs}
                <button type="button" class="btn btn-sm ${state.unitQuizTimed ? "" : "btn-ghost"}" data-uq-timer-toggle="${uid}" title="target pace: ${state.unitQuizTargetSec}s per question">
                  ${lucide("clock", 12)} <span>timer: ${state.unitQuizTimed ? `${state.unitQuizTargetSec}s/q` : "off"}</span>
                </button>
              </div>
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                ${
                  qs.length && state.unitQuizTimed
                    ? `
                      <span class="unit-timer-pill ${timerCls}" data-unit-timer-pill="${uid}">
                        ${lucide("clock", 12)}
                        <span data-timer-text>${formatClock(timer.elapsedSec)} / ${formatClock(targetTotalSec)}</span>
                      </span>
                      <button type="button" class="btn btn-sm btn-ghost" data-uq-playpause="${uid}" title="${timer.running ? "pause timer" : "start timer"}">
                        ${lucide(timer.running ? "pause" : "play", 12)}
                      </button>`
                    : ""
                }
                ${
                  qs.length
                    ? `<button type="button" class="btn btn-sm btn-ghost" style="color:var(--red);" data-uq-clear="${uid}" title="remove current questions (keeps no-repeat memory)">${lucide("trash-2", 12)} remove past</button>`
                    : ""
                }
              </div>
            </div>

            ${renderMcqList({
              questions: mappedQs,
              selections: state.unitQuizSelections[uid] || {},
              revealed: state.unitQuizRevealed[uid] || {},
              pickAttr: "data-uq-pick",
              uid,
              revealAttr: "",
              deleteAttr: "data-uq-del-q",
              perQStats,
              emptyHtml: `<div class="chat-empty" style="padding:14px;">no active questions on this unit yet. click <strong>generate unit questions</strong> to distill all testable points and sweep every remaining concept${retiredCount ? ` (${retiredCount} retired stems remembered to prevent repeats)` : ""}.</div>`,
            })}

            ${
              qs.length
                ? `
                  <div class="mcq-submit-bar">
                    <span style="font-size:12px;color:var(--text-muted);">
                      ${
                        lastScoring
                          ? `scored ${lastScoring.score}/100 (accuracy ${lastScoring.correct}/${lastScoring.total} = ${lastScoring.accuracy_score}% · avg ${lastScoring.avg_sec}s/q${lastScoring.pace_delta ? ` · ${lastScoring.pace_delta > 0 ? "+" : ""}${lastScoring.pace_delta} pace` : ""})`
                          : state.unitQuizTimed
                          ? `exam pace (${state.unitQuizTargetSec}s/q): fast (+5% bonus), on pace (full), slow (-8%), over pace (-18%).`
                          : "untimed mode: scored on pure accuracy."
                      }
                    </span>
                    <div style="display:flex;gap:8px;flex-wrap:wrap;">
                      ${
                        lastScoring && getUnitChallengeState(uid)
                          ? `<button type="button" class="btn btn-sm" data-uq-resume-notes="${uid}" title="scroll back to unit notes and resume reading timer">${lucide("play", 12)} resume timer &amp; review notes</button>`
                          : ""
                      }
                      <button type="button" class="btn btn-sm btn-ghost" data-uq-retake="${uid}">${lucide("rotate-ccw", 12)} retake</button>
                      <button type="button" class="btn btn-sm btn-success" data-uq-submit="${uid}">${lucide("trophy", 13)} check & score (/100)</button>
                    </div>
                  </div>`
                : ""
            }

            ${
              history.length
                ? `
                  <div class="unit-history-box">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                      <strong style="color:var(--text-primary);">unit history (${history.length})</strong>
                      <button type="button" class="btn btn-sm btn-ghost" style="font-size:11px;color:var(--text-muted);" data-uq-reset-mem="${uid}" title="clear retired stems and checklist mastery">reset no-repeat memory</button>
                    </div>
                    ${history
                      .slice(0, 8)
                      .map((h) => {
                        const ts = (h.ts || "").replace("T", " ").replace("Z", "").slice(0, 16);
                        if (h.type === "generated") {
                          const diffs = Object.entries(h.difficulties || {}).map(([k, v]) => `${v} ${k}`).join(", ");
                          const modeTag = h.difficulty === "easy" ? "easy recall · " : h.difficulty === "kaplan" ? "kaplan-style · " : "";
                          return `<div class="unit-history-item"><span>${lucide("sparkles", 11)} generated <strong>${h.count} questions</strong> (${escapeHtml(modeTag + (diffs || "applied"))}) · <code>${escapeHtml(h.model || "")}</code></span><span class="weight-tag">${escapeHtml(ts)}</span></div>`;
                        }
                        const deltaTxt = h.pace_delta ? ` (${h.pace_delta > 0 ? "+" : ""}${h.pace_delta} pace)` : "";
                        return `<div class="unit-history-item"><span>${lucide("trophy", 11)} scored ${scorePillHtml(h.score)} · accuracy ${h.correct}/${h.total} (${h.accuracy_score}%) · avg ${h.avg_sec}s/q${escapeHtml(deltaTxt)}</span><span class="weight-tag">${escapeHtml(ts)}</span></div>`;
                      })
                      .join("")}
                  </div>`
                : ""
            }
            <div style="display:flex;justify-content:flex-end;margin-top:10px;">
              <button type="button" class="btn btn-sm btn-ghost" data-uq-toggle="${uid}">${lucide("x", 12)} close unit questions</button>
            </div>
          </div>`
        : ""
    }`;
}

function wireSingleUnitQuiz(host, mod, unit, { onChecklistUpdated } = {}) {
  const uid = unit.id;
  const refresh = () => {
    host.innerHTML = renderUnitQuizHtml(mod, unit);
    renderMath(host);
    wireSingleUnitQuiz(host, mod, unit, { onChecklistUpdated });
  };
  const syncParent = () => {
    renderSidebar();
    const scoreSlot = document.getElementById("moduleScoreSlot");
    if (scoreSlot) {
      const dec = getItemDecay(mod.id);
      scoreSlot.innerHTML = `${decayPillHtml(dec)}${scoreBreakdownBadgeHtml(dec)}${decayStatusBadgeHtml(dec)}`;
    }
    if (typeof onChecklistUpdated === "function") onChecklistUpdated();
  };
  const resetLocalState = () => {
    state.unitQuizSelections[uid] = {};
    state.unitQuizRevealed[uid] = {};
    delete state.unitQuizLastScore[uid];
  };

  async function buildUnitChecklist(force = false) {
    if (state.busyUnitChecklist.has(uid)) return;
    state.busyUnitChecklist.add(uid);
    state.unitQuizOpen.add(uid);
    state.unitChecklistOpen.add(uid);
    refresh();
    try {
      const res = await api("/api/gemini/unit-checklist", {
        method: "POST",
        body: JSON.stringify({ module_id: mod.id, unit_id: uid, force }),
      });
      state.progress = res.progress;
      refreshUsage(renderSidebar);
      syncParent();
      showToast(`distilled ${res.checklist?.points?.length || 0} learning-objective points`);
    } catch (err) {
      showToast(err.message);
    } finally {
      state.busyUnitChecklist.delete(uid);
      refresh();
    }
  }

  host.querySelector(`[data-uq-cl-build="${uid}"]`)?.addEventListener("click", () => {
    if (state.progress?.unit_checklists?.[uid]?.points?.length) {
      state.unitQuizOpen.add(uid);
      state.unitChecklistOpen.add(uid);
      refresh();
    } else {
      buildUnitChecklist(false);
    }
  });
  host.querySelector(`[data-uq-cl-rebuild="${uid}"]`)?.addEventListener("click", () => buildUnitChecklist(true));
  host.querySelector(`[data-uq-cl-toggle="${uid}"]`)?.addEventListener("click", () => {
    if (state.unitChecklistOpen.has(uid)) state.unitChecklistOpen.delete(uid);
    else state.unitChecklistOpen.add(uid);
    refresh();
  });
  host.querySelectorAll(`[data-uq-cl-filter][data-uq-uid="${uid}"]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      state.unitChecklistFilter[uid] = btn.getAttribute("data-uq-cl-filter") || "all";
      refresh();
    });
  });

  host.querySelectorAll(`[data-uq-toggle="${uid}"]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      if (state.unitQuizOpen.has(uid)) {
        state.unitQuizOpen.delete(uid);
        stopUnitTimer(uid, false);
      } else {
        state.unitQuizOpen.add(uid);
      }
      refresh();
    });
  });

  host.querySelector(`[data-uq-diff="${uid}"]`)?.addEventListener("change", (e) => {
    state.unitQuizDifficulty = e.target.value || "balanced";
    if (state.unitQuizDifficulty === "easy") {
      state.unitQuizCount = "all";
    }
    refresh();
  });
  host.querySelector(`[data-uq-count="${uid}"]`)?.addEventListener("change", (e) => {
    state.unitQuizCount = e.target.value === "all" ? "all" : Number(e.target.value) || 5;
  });
  host.querySelector(`[data-uq-focus="${uid}"]`)?.addEventListener("change", (e) => {
    state.unitQuizFocus = e.target.value || "auto";
  });

  host.querySelectorAll(`[data-uq-mode][data-uq-uid="${uid}"]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      state.unitQuizMode = btn.getAttribute("data-uq-mode");
      refresh();
    });
  });

  host.querySelector(`[data-uq-timer-toggle="${uid}"]`)?.addEventListener("click", () => {
    state.unitQuizTimed = !state.unitQuizTimed;
    if (!state.unitQuizTimed) stopUnitTimer(uid, false);
    refresh();
  });

  host.querySelector(`[data-uq-playpause="${uid}"]`)?.addEventListener("click", () => {
    const t = getUnitTimer(uid);
    const qs = state.progress.unit_quizzes?.[uid]?.active_questions || [];
    if (t.running) {
      stopUnitTimer(uid, false);
      t.paused = true;
    } else {
      startUnitTimer(uid, Math.max(1, qs.length) * state.unitQuizTargetSec);
    }
    refresh();
  });

  const runGenerate = async ({ difficulty = state.unitQuizDifficulty, count = state.unitQuizCount, mode = state.unitQuizMode, focus = state.unitQuizFocus } = {}) => {
    if (state.busyUnitGen.has(uid)) return;
    state.busyUnitGen.add(uid);
    state.unitQuizOpen.add(uid);
    refresh();
    try {
      const res = await api("/api/gemini/generate-unit-mcqs", {
        method: "POST",
        body: JSON.stringify({
          module_id: mod.id,
          unit_id: uid,
          count,
          mode,
          focus,
          difficulty,
        }),
      });
      state.progress = res.progress;
      resetLocalState();
      stopUnitTimer(uid, true);
      if (state.unitQuizTimed && difficulty !== "easy") {
        const qs = res.unit_quiz?.active_questions || [];
        startUnitTimer(uid, Math.max(1, qs.length) * state.unitQuizTargetSec);
      }
      refreshUsage(renderSidebar);
      syncParent();
      const label = difficulty === "easy" ? "easy recall questions" : difficulty === "kaplan" ? "kaplan-style questions" : "unit questions";
      showToast(`generated ${res.added.length} ${label}${res.skipped_duplicates ? ` (${res.skipped_duplicates} dupes filtered)` : ""}`);
    } catch (err) {
      showToast(err.message);
    } finally {
      state.busyUnitGen.delete(uid);
      refresh();
    }
  };

  host.querySelector(`[data-uq-gen="${uid}"]`)?.addEventListener("click", () => runGenerate());

  const unitSection = host.closest(".unit-section");
  const easyBtn = unitSection?.querySelector(`[data-unit-easy-qs="${CSS.escape(uid)}"]`);
  if (easyBtn && !easyBtn.dataset.easyBound) {
    easyBtn.dataset.easyBound = "1";
    easyBtn.addEventListener("click", () => {
      state.unitQuizDifficulty = "easy";
      state.unitQuizCount = "all";
      state.unitQuizMode = "replace";
      state.unitQuizOpen.add(uid);
      host.scrollIntoView({ behavior: "smooth", block: "start" });
      runGenerate({ difficulty: "easy", count: "all", mode: "replace", focus: "auto" });
    });
  }

  host.querySelectorAll(`[data-uq-pick][data-uq-uid="${uid}"]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      const qId = btn.getAttribute("data-uq-pick");
      const choiceIdx = Number(btn.getAttribute("data-choice-idx"));
      const qs = state.progress.unit_quizzes?.[uid]?.active_questions || [];
      const timer = getUnitTimer(uid);
      if (state.unitQuizTimed && !timer.running && !timer.paused) {
        startUnitTimer(uid, Math.max(1, qs.length) * state.unitQuizTargetSec);
      }
      if (!timer.qSeconds[qId]) {
        timer.qSeconds[qId] = Math.max(2, timer.elapsedSec - timer.lastMarkSec);
        timer.lastMarkSec = timer.elapsedSec;
      }
      state.unitQuizSelections[uid] = state.unitQuizSelections[uid] || {};
      state.unitQuizSelections[uid][qId] = choiceIdx;
      refresh();
    });
  });

  host.querySelectorAll(`[data-uq-del-q][data-uq-uid="${uid}"]`).forEach((btn) => {
    btn.addEventListener("click", async () => {
      const qId = btn.getAttribute("data-uq-del-q");
      const res = await api("/api/progress/unit-quiz/clear", {
        method: "POST",
        body: JSON.stringify({ unit_id: uid, question_id: qId }),
      });
      state.progress = res.progress;
      delete state.unitQuizSelections[uid]?.[qId];
      delete state.unitQuizRevealed[uid]?.[qId];
      refresh();
      showToast("question removed (won't repeat)");
    });
  });

  host.querySelector(`[data-uq-clear="${uid}"]`)?.addEventListener("click", async () => {
    stopUnitTimer(uid, true);
    const res = await api("/api/progress/unit-quiz/clear", { method: "POST", body: JSON.stringify({ unit_id: uid }) });
    state.progress = res.progress;
    resetLocalState();
    refresh();
    showToast("past questions cleared (no-repeat memory kept)");
  });

  host.querySelector(`[data-uq-reset-mem="${uid}"]`)?.addEventListener("click", async () => {
    stopUnitTimer(uid, true);
    const res = await api("/api/progress/unit-quiz/clear", { method: "POST", body: JSON.stringify({ unit_id: uid, reset_memory: true }) });
    state.progress = res.progress;
    resetLocalState();
    syncParent();
    refresh();
    showToast("unit quiz & checklist mastery reset");
  });

  host.querySelector(`[data-uq-retake="${uid}"]`)?.addEventListener("click", () => {
    resetLocalState();
    stopUnitTimer(uid, true);
    if (state.unitQuizTimed) {
      const qs = state.progress.unit_quizzes?.[uid]?.active_questions || [];
      startUnitTimer(uid, Math.max(1, qs.length) * state.unitQuizTargetSec);
    }
    refresh();
  });

  host.querySelector(`[data-uq-resume-notes="${uid}"]`)?.addEventListener("click", () => {
    resumeAndScrollToNotes(uid);
  });

  host.querySelector(`[data-uq-submit="${uid}"]`)?.addEventListener("click", async () => {
    const qs = state.progress.unit_quizzes?.[uid]?.active_questions || [];
    const sels = state.unitQuizSelections[uid] || {};
    const answered = qs.filter((q) => sels[q.id] !== undefined);
    if (!answered.length) return showToast("select at least one answer first");

    const timer = getUnitTimer(uid);
    stopUnitTimer(uid, false);
    const fallbackPerQ = Math.max(5, Math.round((timer.elapsedSec || state.unitQuizTargetSec) / answered.length));
    const attempts = answered.map((q) => ({
      q_id: q.id,
      point_id: q.point_id || "",
      unit_id: q.unit_id || uid,
      concept_tag: q.concept_tag || unit.title,
      is_correct: sels[q.id] === q.correct_index,
      seconds: timer.qSeconds[q.id] || fallbackPerQ,
    }));

    try {
      const res = await api("/api/progress/unit-quiz/submit", {
        method: "POST",
        body: JSON.stringify({ unit_id: uid, module_id: mod.id, attempts, timed: state.unitQuizTimed, target_sec: state.unitQuizTargetSec }),
      });
      state.progress = res.progress;
      state.unitQuizLastScore[uid] = res.scoring;
      state.unitQuizRevealed[uid] = state.unitQuizRevealed[uid] || {};
      for (const q of answered) state.unitQuizRevealed[uid][q.id] = true;
      syncParent();
      const submitBtn = host.querySelector(`[data-uq-submit="${uid}"]`);
      await recordUnitChallengeAttempt(uid, res.scoring.score, { originEl: submitBtn });
      refresh();
      const st = getUnitChecklistStats(uid);
      const covMsg = st.total ? ` · covered ${st.coveredPct}%` : "";
      showToast(`unit scored ${res.scoring.score}/100 (${res.scoring.correct}/${res.scoring.total}${covMsg})`);
    } catch (err) {
      showToast(err.message);
    }
  });
}

export function wireAllUnitQuizzes(page, mod, { onChecklistUpdated } = {}) {
  for (const unit of mod.units) {
    const host = page.querySelector(`[data-unit-quiz-host="${unit.id}"]`);
    if (host) wireSingleUnitQuiz(host, mod, unit, { onChecklistUpdated });
  }
}
