/* Deadlines view: auto-rebuilt study plan, custom due dates, full timeline, pace feasibility */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, showToast, renderPageHeader } from "../components/ui.js";
import { renderSidebar } from "../features/shell.js";
import { cleanupTocDock } from "../features/tocDock.js";

export function localIsoDate(offsetDays = 0) {
  const d = new Date();
  d.setHours(12, 0, 0, 0);
  d.setDate(d.getDate() + offsetDays);
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

export function daysBetween(aStr, bStr) {
  if (!aStr || !bStr) return null;
  const a = new Date(`${aStr}T12:00:00Z`).getTime();
  const b = new Date(`${bStr}T12:00:00Z`).getTime();
  return Math.round((b - a) / 86400000);
}

export function dueLabel(dateStr, todayStr = localIsoDate(0)) {
  const n = daysBetween(todayStr, dateStr);
  if (n === null) return { text: "", cls: "" };
  if (n < 0) return { text: `${-n}d overdue`, cls: "dl-urg-over" };
  if (n === 0) return { text: "due today", cls: "dl-urg-today" };
  if (n === 1) return { text: "due tomorrow", cls: "dl-urg-soon" };
  if (n <= 3) return { text: `in ${n} days`, cls: "dl-urg-soon" };
  return { text: `in ${n} days`, cls: "dl-urg-later" };
}

function weekday(dateStr) {
  return new Date(`${dateStr}T12:00:00`).toLocaleDateString("en-US", { weekday: "short" }).toLowerCase();
}

function isModDoneFor(mod, readUnits) {
  const u = mod?.units || [];
  return u.length > 0 && u.every((x) => readUnits[x.id]);
}

function renderModuleRow(mod, readUnits) {
  const units = mod.units || [];
  const doneCount = units.filter((u) => readUnits[u.id]).length;
  const isComplete = units.length > 0 && doneCount === units.length;
  const pct = units.length ? Math.round((doneCount / units.length) * 100) : 0;
  return `
    <a href="#module/${escapeHtml(mod.id)}" class="dl-mod-row ${isComplete ? "is-done" : ""}">
      <span class="dl-mod-check">${isComplete ? lucide("check-circle-2", 15) : lucide(mod.icon || "book-open", 15)}</span>
      <div class="dl-mod-copy">
        <div class="dl-mod-title">${String(mod.index).padStart(2, "0")}. ${escapeHtml(mod.title)}</div>
        <div class="dl-mod-meta">${doneCount}/${units.length} units complete (${pct}%)</div>
      </div>
      <span class="dl-mod-go">${isComplete ? "done" : "study"} ${lucide("arrow-right", 12)}</span>
    </a>`;
}

function renderDeadlineRow(d, todayStr) {
  const lab = d.done ? { text: "done", cls: "dl-urg-done" } : dueLabel(d.date, todayStr);
  return `
    <div class="dl-item ${d.done ? "is-done" : ""}" data-dl-id="${escapeHtml(d.id)}">
      <button type="button" class="dl-check" data-dl-toggle="${escapeHtml(d.id)}" title="mark ${d.done ? "not done" : "done"}">
        ${d.done ? lucide("check-circle-2", 17) : lucide("square", 17)}
      </button>
      <div class="dl-item-copy">
        <div class="dl-item-title">${escapeHtml(d.title)}</div>
        <div class="dl-item-meta">${weekday(d.date)} ${escapeHtml(d.date)}${d.time ? ` at ${escapeHtml(d.time)}` : ""}${d.note ? ` · ${escapeHtml(d.note)}` : ""}</div>
      </div>
      <span class="dl-urg ${lab.cls}">${escapeHtml(lab.text)}</span>
      <button type="button" class="icon-btn" data-dl-del="${escapeHtml(d.id)}" title="delete">${lucide("trash-2", 14)}</button>
    </div>`;
}

export async function renderDeadlinesPage() {
  cleanupTocDock();
  document.getElementById("tocRail")?.classList.add("hidden");
  const page = document.getElementById("pageContainer");
  page.className = "page-container";

  const mods = state.curriculum?.modules || [];
  const modById = Object.fromEntries(mods.map((m) => [m.id, m]));
  const readUnits = state.progress?.read_units || {};
  const isModDone = (mid) => isModDoneFor(modById[mid], readUnits);

  const todayStr = localIsoDate(0);
  const defaultExam = state.subject?.exam_date || "";
  let plan = state.progress?.study_plan;
  const hasPlan = plan && Array.isArray(plan.days) && plan.days.length;
  const examDate = plan?.exam_date || defaultExam;
  const target = Number(plan?.daily_target || state.subject?.daily_target || 2);

  async function rebuild({ delayToday = false, exam = examDate, pace = target, quiet = false } = {}) {
    try {
      const res = await api("/api/plan/rebuild", {
        method: "POST",
        body: JSON.stringify({ exam_date: exam, daily_target: pace, today: todayStr, delay_today: delayToday }),
      });
      state.progress = res.progress;
      if (!quiet) showToast(res.study_plan?.feasible === false ? "plan rebuilt, pace raised to hit the exam" : "plan rebuilt");
      renderSidebar();
      renderDeadlinesPage();
    } catch (err) {
      showToast(err.message);
    }
  }

  if (!hasPlan && examDate) {
    // first visit: build a real plan immediately
    await rebuild({ quiet: true });
    return;
  }
  plan = plan || { days: [], exam_date: examDate, daily_target: target };

  const daysLeft = daysBetween(todayStr, examDate);
  const totalMods = mods.length;
  const completedMods = mods.filter((m) => isModDoneFor(m, readUnits)).length;
  const remainingMods = totalMods - completedMods;
  const remainingUnits = mods.reduce((n, m) => n + (m.units || []).filter((u) => !readUnits[u.id]).length, 0);
  const studyDaysLeft = Math.max(1, (daysLeft ?? 1) - 1);
  const neededPace = remainingMods ? Math.ceil(remainingMods / studyDaysLeft) : 0;
  const onTrack = neededPace <= target;

  const overdueItems = [];
  for (const d of plan.days || []) {
    if (d.date < todayStr) {
      for (const mid of d.module_ids || []) if (modById[mid] && !isModDone(mid)) overdueItems.push({ date: d.date, mod: modById[mid] });
    }
  }
  const planStale = remainingMods > 0 && (plan.days || []).every((d) => !(d.module_ids || []).length || d.date < todayStr);

  const deadlines = (state.progress?.deadlines || []).slice().sort((a, b) => (a.date + (a.time || "")).localeCompare(b.date + (b.time || "")));
  const openDl = deadlines.filter((d) => !d.done);
  const doneDl = deadlines.filter((d) => d.done);
  const nextDl = openDl[0];

  const upcomingDays = (plan.days || []).filter((d) => d.date >= todayStr);
  const dayCard = (d) => {
    const mlist = (d.module_ids || []).map((id) => modById[id]).filter(Boolean);
    const allDone = mlist.length > 0 && mlist.every((m) => isModDoneFor(m, readUnits));
    const isToday = d.date === todayStr;
    const kind = d.kind || (mlist.length ? "study" : "review");
    const lab = isToday ? "today" : daysBetween(todayStr, d.date) === 1 ? "tomorrow" : weekday(d.date);
    return `
      <section class="dl-day-card ${isToday ? "is-today" : ""} ${kind === "exam" ? "is-exam" : ""}">
        <div class="dl-day-head">
          <div>
            <span class="dl-day-badge">${lab} · ${escapeHtml(d.date)}</span>
            ${d.note ? `<span class="weight-tag" style="margin-left:8px;">${escapeHtml(d.note)}</span>` : ""}
          </div>
          <span class="weight-tag">${kind === "exam" ? "exam" : kind === "review" ? "review" : `${mlist.length} ${mlist.length === 1 ? "module" : "modules"}`}</span>
          ${allDone ? `<span class="score-pill score-high">${lucide("check-circle-2", 11)} done</span>` : ""}
        </div>
        ${mlist.length ? `<div class="dl-mod-list">${mlist.map((m) => renderModuleRow(m, readUnits)).join("")}</div>` : ""}
      </section>`;
  };
  const todayCards = upcomingDays.filter((d) => d.date <= localIsoDate(1)).map(dayCard).join("");
  const laterDays = upcomingDays.filter((d) => d.date > localIsoDate(1));

  page.innerHTML = `
    ${renderPageHeader({
      icon: "clock",
      title: "deadlines",
      subtitle: `${escapeHtml(state.subject?.short_name || state.slug)} · exam ${escapeHtml(examDate || "not set")} (${daysLeft !== null ? (daysLeft >= 0 ? `${daysLeft} days left` : "exam date passed") : "set a date"})`,
    })}

    <div class="dl-summary-strip">
      <div class="dl-stat"><span class="dl-stat-label">modules complete</span><strong class="dl-stat-val">${completedMods}/${totalMods}</strong></div>
      <div class="dl-stat"><span class="dl-stat-label">still to read</span><strong class="dl-stat-val">${remainingMods} modules</strong><span class="muted-text" style="font-size:11px;">${remainingUnits} units</span></div>
      <div class="dl-stat">
        <span class="dl-stat-label">your pace</span>
        <div class="inline-icon-row" style="gap:6px;">
          <input id="dlPaceInput" class="text-input dl-inline-input" type="number" min="1" max="10" value="${target}" />
          <span class="muted-text" style="font-size:12px;">modules / day</span>
        </div>
      </div>
      <div class="dl-stat">
        <span class="dl-stat-label">needed to finish</span>
        <strong class="dl-stat-val ${onTrack ? "" : "dl-warn"}">${neededPace}/day</strong>
        <span class="muted-text" style="font-size:11px;">${onTrack ? "you are on track" : "above your pace"}</span>
      </div>
      <div class="dl-stat"><span class="dl-stat-label">exam date</span><input id="dlExamDateInput" class="text-input dl-date-input" type="date" value="${escapeHtml(examDate)}" /></div>
      ${nextDl ? `<div class="dl-stat"><span class="dl-stat-label">next due</span><strong class="dl-stat-val">${escapeHtml(nextDl.title.slice(0, 22))}</strong><span class="dl-urg ${dueLabel(nextDl.date, todayStr).cls}">${escapeHtml(dueLabel(nextDl.date, todayStr).text)}</span></div>` : ""}
    </div>

    ${
      overdueItems.length || planStale
        ? `<div class="dl-behind-banner">
            <div class="inline-icon-row" style="gap:8px;">${lucide("alert-triangle", 15)}
              <span><strong>${overdueItems.length ? `${overdueItems.length} overdue ${overdueItems.length === 1 ? "module" : "modules"}` : "plan is out of date"}</strong>. rebuild to spread what is left across the days before ${escapeHtml(examDate)}.</span>
            </div>
            <button type="button" id="dlRebuildBtn" class="btn btn-sm btn-primary">${lucide("rotate-ccw", 12)} rebuild plan</button>
          </div>`
        : ""
    }
    ${plan.strategy ? `<div class="dl-strategy-note ${plan.feasible === false ? "is-warn" : ""}">${lucide(plan.feasible === false ? "alert-triangle" : "sparkles", 12)} <span>${escapeHtml(plan.strategy)}</span></div>` : ""}

    <h2 class="dl-section-title">${lucide("bell", 14)} due dates</h2>
    <div class="dl-add-row">
      <input id="dlNewTitle" class="text-input" type="text" placeholder="what is due (assignment, quiz, booking...)" maxlength="120" />
      <input id="dlNewDate" class="text-input dl-date-input" type="date" value="${todayStr}" />
      <input id="dlNewTime" class="text-input dl-date-input" type="time" value="" title="optional time" />
      <button type="button" id="dlAddBtn" class="btn btn-sm btn-primary">${lucide("plus", 12)} add</button>
    </div>
    <div class="dl-item-list">
      ${openDl.length ? openDl.map((d) => renderDeadlineRow(d, todayStr)).join("") : `<div class="chat-empty" style="padding:12px;">nothing due. add a due date above, then push it to your phone from the calendar tab.</div>`}
      ${doneDl.length ? `<details class="dl-done-fold"><summary>${doneDl.length} completed</summary>${doneDl.map((d) => renderDeadlineRow(d, todayStr)).join("")}</details>` : ""}
    </div>

    <h2 class="dl-section-title">${lucide("target", 14)} study plan</h2>
    <div class="dl-day-stack">${todayCards || `<div class="chat-empty" style="padding:14px;">no study scheduled for today or tomorrow.</div>`}</div>
    ${
      laterDays.length
        ? `<details class="dl-later" ${laterDays.length <= 6 ? "open" : ""}>
            <summary>${laterDays.length} later ${laterDays.length === 1 ? "day" : "days"} until the exam</summary>
            <div class="dl-day-stack" style="margin-top:12px;">${laterDays.map(dayCard).join("")}</div>
          </details>`
        : ""
    }

    <div class="dl-footer-row">
      <span class="muted-text" style="font-size:12px;">changing pace or exam date rebuilds the plan instantly.</span>
      <div class="inline-icon-row" style="gap:6px;">
        <button type="button" id="dlDelayTodayBtn" class="btn btn-sm btn-ghost" title="push today's unfinished modules to tomorrow">${lucide("rotate-ccw", 12)} skip today</button>
        <button type="button" id="dlGeminiReplanBtn" class="btn btn-sm" title="optional: let gemini reorder by difficulty">${lucide("sparkles", 12)} reorder with gemini</button>
        <a href="#calendar" class="btn btn-sm">${lucide("calendar", 12)} send to calendar</a>
      </div>
    </div>
  `;

  const val = (id) => document.getElementById(id)?.value;
  const currentInputs = () => ({
    exam: val("dlExamDateInput") || examDate,
    pace: Math.max(1, Math.min(10, Number(val("dlPaceInput")) || target)),
  });

  document.getElementById("dlRebuildBtn")?.addEventListener("click", () => rebuild(currentInputs()));
  document.getElementById("dlDelayTodayBtn")?.addEventListener("click", () => rebuild({ ...currentInputs(), delayToday: true }));
  document.getElementById("dlPaceInput")?.addEventListener("change", () => rebuild(currentInputs()));
  document.getElementById("dlExamDateInput")?.addEventListener("change", () => rebuild(currentInputs()));

  document.getElementById("dlGeminiReplanBtn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    btn.textContent = "reordering...";
    const { exam, pace } = currentInputs();
    try {
      const res = await api("/api/gemini/reschedule-plan", {
        method: "POST",
        body: JSON.stringify({ exam_date: exam, daily_target: pace, today: todayStr, delay_today: false }),
      });
      state.progress = res.progress;
      refreshUsage(renderSidebar);
      showToast("plan reordered with gemini");
    } catch (err) {
      showToast(err.message);
    }
    renderDeadlinesPage();
  });

  async function deadlineCall(path, payload) {
    try {
      const res = await api(path, { method: "POST", body: JSON.stringify(payload) });
      state.progress = res.progress;
      renderDeadlinesPage();
    } catch (err) {
      showToast(err.message);
    }
  }
  const addDeadline = () => {
    const title = (val("dlNewTitle") || "").trim();
    if (!title) return showToast("enter what is due");
    deadlineCall("/api/plan/deadline-save", { title, date: val("dlNewDate"), time: val("dlNewTime") || "" });
  };
  document.getElementById("dlAddBtn")?.addEventListener("click", addDeadline);
  document.getElementById("dlNewTitle")?.addEventListener("keydown", (e) => e.key === "Enter" && addDeadline());
  page.querySelectorAll("[data-dl-toggle]").forEach((b) =>
    b.addEventListener("click", () => {
      const d = deadlines.find((x) => x.id === b.dataset.dlToggle);
      deadlineCall("/api/plan/deadline-toggle", { id: b.dataset.dlToggle, done: !d?.done });
    })
  );
  page.querySelectorAll("[data-dl-del]").forEach((b) => b.addEventListener("click", () => deadlineCall("/api/plan/deadline-delete", { id: b.dataset.dlDel })));
}
