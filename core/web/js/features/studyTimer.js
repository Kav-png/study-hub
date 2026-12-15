/* Persistent Guided Study Session Timer & Streak Tracker (manifest-driven via daily_study_minutes & session_phases) */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { playCompletionChime, celebrateCompletion } from "./celebration.js";
import { appHooks, navigate } from "./shell.js";

let tickIntervalId = null;
let popoverOpen = false;
let outsideClickWired = false;

function localDateIso(offsetDays = 0) {
  const d = new Date();
  d.setHours(12, 0, 0, 0);
  d.setDate(d.getDate() + offsetDays);
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

function storageKey() {
  return `study_hub_timer_${state.slug || "default"}`;
}

function targetMinutes() {
  return Math.max(0, Number(state.subject?.daily_study_minutes || 0));
}

function defaultTimerState() {
  const targetSec = Math.max(60, targetMinutes() * 60);
  return {
    running: false,
    targetSec,
    elapsedSec: 0,
    startedAtMs: null,
    moduleId: "",
    moduleTitle: "",
    loggedForRun: false,
    lastPhaseIdx: 0,
  };
}

function loadTimerState() {
  const def = defaultTimerState();
  try {
    const raw = localStorage.getItem(storageKey());
    if (!raw) return def;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return def;
    return {
      ...def,
      ...parsed,
      targetSec: Number(parsed.targetSec) > 0 ? Number(parsed.targetSec) : def.targetSec,
      elapsedSec: Math.max(0, Number(parsed.elapsedSec || 0)),
      lastPhaseIdx: Math.max(0, Number(parsed.lastPhaseIdx || 0)),
    };
  } catch {
    return def;
  }
}

function saveTimerState(t) {
  try {
    localStorage.setItem(storageKey(), JSON.stringify(t));
  } catch {
    // ignore storage limits
  }
}

function liveElapsedSec(t) {
  if (!t.running || !t.startedAtMs) return Math.min(t.targetSec, Math.max(0, Math.floor(t.elapsedSec || 0)));
  const delta = Math.max(0, Math.floor((Date.now() - t.startedAtMs) / 1000));
  return Math.min(t.targetSec, Math.floor(t.elapsedSec || 0) + delta);
}

function formatHms(sec) {
  const s = Math.max(0, Math.floor(sec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(r).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

function getPhaseSchedule() {
  const raw = Array.isArray(state.subject?.session_phases) ? state.subject.session_phases : [];
  let cursor = 0;
  return raw.map((p, idx) => {
    const sec = Math.max(60, Math.round(Number(p.minutes || 1) * 60));
    const item = {
      idx,
      label: String(p.label || `phase ${idx + 1}`),
      minutes: Math.round(sec / 60),
      cue: String(p.cue || ""),
      startSec: cursor,
      endSec: cursor + sec,
    };
    cursor += sec;
    return item;
  });
}

function activePhaseFor(elapsed, phases) {
  if (!phases.length) return null;
  for (const p of phases) {
    if (elapsed < p.endSec) return p;
  }
  return phases[phases.length - 1];
}

export function getTodayStudyStats() {
  const sessions = Array.isArray(state.progress?.study_sessions) ? state.progress.study_sessions : [];
  const today = localDateIso(0);
  const yesterday = localDateIso(-1);
  const byDate = {};
  let totalMinutes = 0;
  for (const s of sessions) {
    if (!s || !s.date) continue;
    const mins = Math.max(0, Number(s.minutes || 0));
    byDate[s.date] = (byDate[s.date] || 0) + mins;
    totalMinutes += mins;
  }
  const todayMinutes = byDate[today] || 0;
  let streakDays = 0;
  let offset = byDate[today] ? 0 : byDate[yesterday] ? -1 : null;
  if (offset !== null) {
    while (byDate[localDateIso(offset)] > 0) {
      streakDays += 1;
      offset -= 1;
    }
  }
  return {
    todayMinutes,
    targetMinutes: targetMinutes(),
    totalMinutes,
    totalSessions: sessions.length,
    streakDays,
  };
}

async function postSessionLog(minutes, t, note = "") {
  const mins = Math.max(1, Math.min(600, Math.round(minutes)));
  try {
    const res = await api("/api/progress/session-log", {
      method: "POST",
      body: JSON.stringify({
        minutes: mins,
        target_minutes: targetMinutes(),
        date: localDateIso(0),
        module_id: t.moduleId || "",
        module_title: t.moduleTitle || "",
        note,
      }),
    });
    if (res?.progress) state.progress = res.progress;
    appHooks.renderAll();
    return true;
  } catch (err) {
    showToast(err.message || "failed to log study session");
    return false;
  }
}

async function handleTimerCheck() {
  if (targetMinutes() <= 0) return;
  const t = loadTimerState();
  if (!t.running) return;
  const elapsed = liveElapsedSec(t);
  const phases = getPhaseSchedule();
  const phase = activePhaseFor(elapsed, phases);
  if (phase && phase.idx > t.lastPhaseIdx) {
    t.lastPhaseIdx = phase.idx;
    saveTimerState(t);
    playCompletionChime("unit");
    showToast(`${phase.label}: ${phase.cue || `${phase.minutes}m block`}`);
  }
  if (elapsed >= t.targetSec) {
    t.running = false;
    t.elapsedSec = t.targetSec;
    t.startedAtMs = null;
    const shouldLog = !t.loggedForRun;
    t.loggedForRun = true;
    saveTimerState(t);
    stopInterval();
    celebrateCompletion({ level: "topic", message: `${targetMinutes()}m study session complete!` });
    if (shouldLog) {
      await postSessionLog(Math.round(t.targetSec / 60), t, "completed timer");
    }
  }
  renderStudyTimerWidget();
}

function ensureInterval() {
  if (tickIntervalId) return;
  tickIntervalId = setInterval(() => {
    handleTimerCheck();
  }, 1000);
}

function stopInterval() {
  if (tickIntervalId) {
    clearInterval(tickIntervalId);
    tickIntervalId = null;
  }
}

function toggleRun() {
  const t = loadTimerState();
  if (t.running) {
    t.elapsedSec = liveElapsedSec(t);
    t.running = false;
    t.startedAtMs = null;
    saveTimerState(t);
    stopInterval();
  } else {
    if (liveElapsedSec(t) >= t.targetSec) {
      t.elapsedSec = 0;
      t.loggedForRun = false;
      t.lastPhaseIdx = 0;
    }
    t.running = true;
    t.startedAtMs = Date.now();
    saveTimerState(t);
    ensureInterval();
  }
  renderStudyTimerWidget();
}

function resetTimer() {
  stopInterval();
  const prev = loadTimerState();
  const fresh = {
    ...defaultTimerState(),
    moduleId: prev.moduleId || "",
    moduleTitle: prev.moduleTitle || "",
  };
  saveTimerState(fresh);
  renderStudyTimerWidget();
}

function jumpToPhase(phaseIdx) {
  const phases = getPhaseSchedule();
  const p = phases[phaseIdx];
  if (!p) return;
  const t = loadTimerState();
  t.elapsedSec = Math.min(t.targetSec - 1, p.startSec);
  t.lastPhaseIdx = p.idx;
  if (t.running) t.startedAtMs = Date.now();
  saveTimerState(t);
  renderStudyTimerWidget();
}

export function startStudySession({ moduleId = "", moduleTitle = "", href = "" } = {}) {
  if (targetMinutes() <= 0) {
    if (href) navigate(href);
    return;
  }
  const t = loadTimerState();
  const elapsed = liveElapsedSec(t);
  if (elapsed >= t.targetSec) {
    t.elapsedSec = 0;
    t.loggedForRun = false;
    t.lastPhaseIdx = 0;
  }
  if (moduleId) t.moduleId = moduleId;
  if (moduleTitle) t.moduleTitle = moduleTitle;
  if (!t.running) {
    t.running = true;
    t.startedAtMs = Date.now();
  }
  saveTimerState(t);
  ensureInterval();
  renderStudyTimerWidget();
  if (href) navigate(href);
  showToast(moduleTitle ? `2h timer started — ${moduleTitle}` : "2h study timer started");
}

export function renderStudyTimerWidget() {
  const host = document.getElementById("sessionTimerWidget");
  if (!host) return;
  const targetMin = targetMinutes();
  if (targetMin <= 0) {
    host.classList.add("hidden");
    host.innerHTML = "";
    stopInterval();
    return;
  }
  host.classList.remove("hidden");

  const t = loadTimerState();
  const elapsed = liveElapsedSec(t);
  const remaining = Math.max(0, t.targetSec - elapsed);
  const pct = Math.min(100, Math.round((elapsed / Math.max(1, t.targetSec)) * 100));
  const phases = getPhaseSchedule();
  const activePhase = activePhaseFor(elapsed, phases);
  const stats = getTodayStudyStats();

  host.innerHTML = `
    <div class="session-timer-pill ${t.running ? "is-running" : ""}">
      <button type="button" class="session-timer-play" id="timerPlayPauseBtn" title="${t.running ? "pause timer" : "start timer"}">
        ${lucide(t.running ? "pause" : "play", 12)}
      </button>
      <button type="button" class="session-timer-trigger" id="timerTogglePopBtn" title="guided 2h session timer">
        <span class="session-timer-clock">${formatHms(remaining)}</span>
        ${activePhase ? `<span class="session-timer-phase">${escapeHtml(activePhase.label)}</span>` : ""}
        ${lucide("chevron-down", 11)}
      </button>
    </div>
    ${
      popoverOpen
        ? `<div class="session-timer-popover" id="sessionTimerPopover">
            <div class="timer-pop-head">
              <div>
                <div class="timer-pop-title">${lucide("clock", 13)} <span>${targetMin}m guided session</span></div>
                <div class="timer-pop-sub">
                  ${
                    t.moduleId
                      ? `<a href="#module/${escapeHtml(t.moduleId)}">${escapeHtml(t.moduleTitle || t.moduleId)}</a>`
                      : "no chapter pinned — open any chapter or click start on dashboard"
                  }
                </div>
              </div>
              <span class="weight-tag">${stats.todayMinutes}/${targetMin}m today</span>
            </div>
            <div class="progress-bar" style="margin:6px 0;"><div class="progress-fill fill-accent" style="width:${pct}%"></div></div>
            <div class="timer-pop-actions">
              <button type="button" class="btn btn-sm btn-primary" id="timerPopPlayBtn">${lucide(t.running ? "pause" : "play", 12)} ${t.running ? "pause" : elapsed > 0 ? "resume" : "start"}</button>
              <button type="button" class="btn btn-sm" id="timerPopLogBtn" title="save elapsed minutes to today's log">${lucide("check-circle-2", 12)} log ${Math.max(1, Math.round(elapsed / 60))}m</button>
              <button type="button" class="btn btn-sm btn-ghost" id="timerPopResetBtn" title="reset timer">${lucide("rotate-ccw", 12)} reset</button>
            </div>
            ${
              phases.length
                ? `<div class="timer-phase-list">
                    ${phases
                      .map((p) => {
                        const done = elapsed >= p.endSec;
                        const active = activePhase && activePhase.idx === p.idx && !done;
                        return `
                          <button type="button" class="timer-phase-row ${active ? "is-active" : ""} ${done ? "is-done" : ""}" data-timer-phase="${p.idx}">
                            <span class="timer-phase-dot">${done ? lucide("check-circle-2", 12) : `${p.minutes}m`}</span>
                            <span class="timer-phase-copy">
                              <strong>${escapeHtml(p.label)}</strong>
                              ${p.cue ? `<span>${escapeHtml(p.cue)}</span>` : ""}
                            </span>
                          </button>`;
                      })
                      .join("")}
                  </div>`
                : ""
            }
          </div>`
        : ""
    }`;

  document.getElementById("timerPlayPauseBtn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    toggleRun();
  });
  document.getElementById("timerTogglePopBtn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    popoverOpen = !popoverOpen;
    renderStudyTimerWidget();
  });
  document.getElementById("timerPopPlayBtn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    toggleRun();
  });
  document.getElementById("timerPopResetBtn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    resetTimer();
  });
  document.getElementById("timerPopLogBtn")?.addEventListener("click", async (e) => {
    e.stopPropagation();
    const cur = loadTimerState();
    const elSec = liveElapsedSec(cur);
    if (elSec < 60) {
      showToast("run the timer at least 1 minute before logging");
      return;
    }
    const mins = Math.max(1, Math.round(elSec / 60));
    cur.running = false;
    cur.elapsedSec = elSec;
    cur.startedAtMs = null;
    cur.loggedForRun = true;
    saveTimerState(cur);
    stopInterval();
    const ok = await postSessionLog(mins, cur, "manual session log");
    if (ok) {
      showToast(`logged ${mins}m to today's streak`);
      renderStudyTimerWidget();
    }
  });
  host.querySelectorAll("[data-timer-phase]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      jumpToPhase(Number(btn.getAttribute("data-timer-phase")));
    });
  });
}

export function initStudyTimer() {
  if (targetMinutes() <= 0) {
    renderStudyTimerWidget();
    return;
  }
  const t = loadTimerState();
  if (t.running) {
    ensureInterval();
  }
  if (!outsideClickWired) {
    outsideClickWired = true;
    document.addEventListener("click", (e) => {
      if (!popoverOpen) return;
      const widget = document.getElementById("sessionTimerWidget");
      if (widget && !widget.contains(e.target)) {
        popoverOpen = false;
        renderStudyTimerWidget();
      }
    });
  }
  renderStudyTimerWidget();
}
