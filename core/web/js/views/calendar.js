/* Calendar view: accurate daily-due grid (plan + deadlines + recall + google events), google tasks & sync */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, getActiveSlug } from "../api.js";
import { getItemDecay } from "../domain.js";
import { escapeHtml, showToast, renderPageHeader } from "../components/ui.js";
import { renderSidebar } from "../features/shell.js";
import { startStudySession } from "../features/studyTimer.js";
import { cleanupTocDock } from "../features/tocDock.js";
import { localIsoDate, dueLabel } from "./deadlines.js";

const view = { month: null, selected: null, data: null, loading: false, error: "", studyTime: "09:00", horizonDays: 60 };

function tzInfo() {
  const off = -new Date().getTimezoneOffset();
  const sign = off >= 0 ? "+" : "-";
  const hh = String(Math.floor(Math.abs(off) / 60)).padStart(2, "0");
  const mm = String(Math.abs(off) % 60).padStart(2, "0");
  return { tz: Intl.DateTimeFormat().resolvedOptions().timeZone || "", offset: `${sign}${hh}:${mm}` };
}

function monthStart(iso) {
  return `${iso.slice(0, 7)}-01`;
}
function shiftMonth(iso, delta) {
  const d = new Date(`${iso}T12:00:00`);
  d.setMonth(d.getMonth() + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`;
}
function gridDays(monthIso) {
  const first = new Date(`${monthIso}T12:00:00`);
  const start = new Date(first);
  start.setDate(1 - first.getDay());
  return Array.from({ length: 42 }, (_, i) => {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  });
}

function shortModLabel(mod, note = "") {
  if (!mod) return "study module";
  const prefix = mod.code ? `${mod.code}: ` : `${String(mod.index).padStart(2, "0")}. `;
  const base = mod.code ? `${mod.code} ${(mod.title || "").replace(/^\[[^\]]+\]\s*/, "")}` : mod.title || mod.id;
  const dayMatch = String(note || "").match(/^day (\d+) of (\d+)/i);
  const suffix = dayMatch ? ` (d${dayMatch[1]}/${dayMatch[2]})` : "";
  return `${base.slice(0, 22)}${suffix}` || prefix;
}

function collectItems(todayStr) {
  const map = {};
  const add = (date, item) => {
    if (!date) return;
    (map[date] ||= []).push(item);
  };
  const plan = state.progress?.study_plan;
  const readUnits = state.progress?.read_units || {};
  const modById = Object.fromEntries((state.curriculum?.modules || []).map((m) => [m.id, m]));

  for (const d of plan?.days || []) {
    const mIds = d.module_ids || [];
    if (d.kind === "exam") {
      add(d.date, { type: "exam", title: `exam: ${state.subject?.short_name || state.slug}`, sub: d.note || "exam day" });
    } else if (mIds.length) {
      for (const mid of mIds) {
        const mod = modById[mid];
        const units = mod?.units || [];
        const readCount = units.filter((u) => readUnits[u.id]).length;
        const done = units.length > 0 && readCount === units.length;
        const nextUnit = units.find((u) => !readUnits[u.id]) || units[0];
        const fullTitle = mod ? `${String(mod.index).padStart(2, "0")}. ${mod.title}` : mid;
        add(d.date, {
          type: "plan",
          title: shortModLabel(mod, d.note),
          fullTitle,
          sub: `${d.note ? `${d.note} · ` : ""}${readCount}/${units.length} units`,
          moduleId: mid,
          href: nextUnit ? `#module/${mid}/${nextUnit.id}` : `#module/${mid}`,
          done,
        });
      }
    } else {
      const wd = new Date(`${d.date}T12:00:00`).getDay();
      const revTitle = wd === 6 ? "sat error-log" : wd === 0 ? "sun spaced review" : "review day";
      add(d.date, { type: "review", title: revTitle, sub: d.note || "flashcards, unit quizzes & weak spots" });
    }
  }

  for (const dl of state.progress?.deadlines || []) {
    add(dl.date, {
      type: "deadline",
      id: dl.id,
      title: dl.title,
      sub: [dl.time || "", dl.note || ""].filter(Boolean).join(" · "),
      done: Boolean(dl.done),
    });
  }

  const dueRecall = [
    ...(state.curriculum?.modules || []).map((m) => ({
      title: `${String(m.index).padStart(2, "0")}. ${m.title}`,
      href: `#module/${m.id}/assessment-studio`,
      dec: getItemDecay(m.id),
    })),
    ...(state.curriculum?.objectives || []).map((o) => ({
      title: o.title,
      href: `#objective/${o.id}/assessment-studio`,
      dec: getItemDecay(o.id),
    })),
  ].filter((x) => x.dec.effective !== null && (x.dec.decay >= 5 || x.dec.daysSince >= 2.5));
  if (dueRecall.length) {
    add(todayStr, {
      type: "review",
      title: `${dueRecall.length} fading topic${dueRecall.length > 1 ? "s" : ""}`,
      sub: `due for active recall: ${dueRecall.slice(0, 3).map((x) => x.title).join(", ")}`,
      href: dueRecall[0].href,
    });
  }

  for (const e of view.data?.events || []) {
    if (e.study_hub) continue;
    add(e.date, { type: "event", title: e.title, sub: e.all_day ? "all day" : String(e.start).slice(11, 16), link: e.link });
  }
  for (const t of view.data?.tasks || []) if (t.due) add(t.due, { type: "task", title: t.title, done: t.done });
  return map;
}

function setupCard(st) {
  return `
    <div class="cal-card">
      <h3 class="cal-card-title">${lucide("plug", 14)} connect google calendar</h3>
      <p class="muted-text" style="font-size:12.5px;line-height:1.55;">
        one-time setup so the hub can push every daily study block, review day, and milestone directly to google calendar &amp; tasks. or click <strong>download .ics</strong> above anytime.
      </p>
      <ol class="cal-steps">
        <li>open google cloud console, create or pick a project, and enable the <strong>google calendar api</strong> and <strong>google tasks api</strong>.</li>
        <li>apis and services, oauth consent screen: set user type external, add yourself as a test user.</li>
        <li>credentials, create oauth client id, type <strong>web application</strong>. add this authorized redirect uri:
          <div class="cal-copy"><code>${escapeHtml(st.redirect_uri)}</code><button type="button" class="btn btn-sm" id="calCopyUri">copy</button></div>
        </li>
        <li>paste the client id and secret below.</li>
      </ol>
      <div class="cal-form">
        <input id="calClientId" class="text-input raw-case" type="text" placeholder="client id" autocomplete="off" />
        <input id="calClientSecret" class="text-input raw-case" type="password" placeholder="client secret" autocomplete="off" />
        <button type="button" id="calSaveCreds" class="btn btn-sm btn-primary">${lucide("lock", 12)} save</button>
      </div>
      ${st.configured ? `<p class="muted-text" style="font-size:12px;margin-top:8px;">saved client ${escapeHtml(st.client_id_preview)}. connect above.</p>` : ""}
    </div>`;
}

function phoneCard() {
  return `
    <div class="cal-card">
      <h3 class="cal-card-title">${lucide("bell", 14)} get reminded on your phone</h3>
      <ol class="cal-steps">
        <li>click <strong>sync daily plan</strong> whenever you finish chapters early or skip a day so today's queue stays exact.</li>
        <li>press <strong>push to google calendar</strong> (or import the <strong>.ics</strong> file) to load every daily block with exact chapter titles, key LOs, and built-in notifications.</li>
        <li>add the google calendar &amp; tasks widgets to your phone lock/home screen so what is due today is always visible.</li>
      </ol>
    </div>`;
}

function renderGrid(items, todayStr) {
  const days = gridDays(view.month);
  const monthLabel = new Date(`${view.month}T12:00:00`).toLocaleDateString("en-US", { month: "long", year: "numeric" }).toLowerCase();
  const head = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"].map((d) => `<div class="cal-dow">${d}</div>`).join("");
  const cells = days
    .map((iso) => {
      const list = items[iso] || [];
      const out = iso.slice(0, 7) !== view.month.slice(0, 7);
      const chips = list.slice(0, 3).map((it) => `<div class="cal-chip cal-${it.type} ${it.done ? "is-done" : ""}">${escapeHtml(it.title)}</div>`).join("");
      const more = list.length > 3 ? `<div class="cal-more">+${list.length - 3} more</div>` : "";
      return `<button type="button" class="cal-cell ${out ? "is-out" : ""} ${iso === todayStr ? "is-today" : ""} ${iso === view.selected ? "is-selected" : ""}" data-cal-day="${iso}">
        <span class="cal-num">${Number(iso.slice(8))}</span>${chips}${more}</button>`;
    })
    .join("");
  return `
    <div class="cal-nav">
      <button type="button" class="btn btn-sm btn-ghost" id="calPrev">${lucide("arrow-left", 12)}</button>
      <strong class="cal-month">${escapeHtml(monthLabel)}</strong>
      <button type="button" class="btn btn-sm btn-ghost" id="calNext">${lucide("arrow-right", 12)}</button>
      <button type="button" class="btn btn-sm" id="calToday">today</button>
    </div>
    <div class="cal-grid">${head}${cells}</div>
    <div class="cal-legend">
      <span class="cal-chip cal-plan">study</span><span class="cal-chip cal-review">review</span><span class="cal-chip cal-deadline">due</span>
      <span class="cal-chip cal-exam">exam</span><span class="cal-chip cal-event">google event</span><span class="cal-chip cal-task">task</span>
    </div>`;
}

function renderDayDetail(items) {
  const list = items[view.selected] || [];
  const dailyStudyMin = Number(state.subject?.daily_study_minutes || 0);
  return `
    <div class="cal-card">
      <h3 class="cal-card-title">${lucide("calendar", 14)} due on ${escapeHtml(view.selected)}</h3>
      ${
        list.length
          ? list
              .map((it) => {
                const displayTitle = it.fullTitle || it.title;
                const titleHtml = it.link
                  ? `<a href="${escapeHtml(it.link)}" target="_blank" rel="noopener">${escapeHtml(displayTitle)}</a>`
                  : it.href
                  ? `<a href="${escapeHtml(it.href)}">${escapeHtml(displayTitle)}</a>`
                  : escapeHtml(displayTitle);
                const actionHtml =
                  it.type === "plan" && it.href && !it.done && dailyStudyMin > 0
                    ? `<button type="button" class="btn btn-sm btn-primary" data-cal-start="${escapeHtml(it.moduleId || "")}" data-cal-start-title="${escapeHtml(displayTitle)}" data-cal-start-href="${escapeHtml(it.href)}">${lucide("play", 11)} start ${Math.round(dailyStudyMin / 60) || dailyStudyMin}${dailyStudyMin >= 60 ? "h" : "m"}</button>`
                    : it.type === "deadline" && it.id
                    ? `<button type="button" class="dl-check" data-cal-dl-toggle="${escapeHtml(it.id)}" title="mark ${it.done ? "not done" : "done"}">${lucide(it.done ? "check-circle-2" : "square", 16)}</button>`
                    : "";
                return `
                  <div class="cal-row">
                    <span class="cal-chip cal-${it.type}">${it.type}</span>
                    <div style="flex:1;min-width:0;">
                      <div class="cal-row-title ${it.done ? "is-done" : ""}">${titleHtml}</div>
                      ${it.sub ? `<div class="muted-text" style="font-size:11.5px;">${escapeHtml(it.sub)}</div>` : ""}
                    </div>
                    ${actionHtml ? `<div class="cal-row-actions">${actionHtml}</div>` : ""}
                  </div>`;
              })
              .join("")
          : `<div class="muted-text" style="font-size:12.5px;">nothing due on this day.</div>`
      }
    </div>`;
}

function renderTasks(todayStr) {
  const tasks = view.data?.tasks || [];
  const open = tasks.filter((t) => !t.done);
  const done = tasks.filter((t) => t.done);
  const row = (t) => {
    const lab = t.due && !t.done ? dueLabel(t.due, todayStr) : null;
    return `<div class="cal-task-row ${t.done ? "is-done" : ""}">
      <button type="button" class="dl-check" data-task-toggle="${escapeHtml(t.id)}">${lucide(t.done ? "check-circle-2" : "square", 17)}</button>
      <div class="dl-item-copy"><div class="dl-item-title">${escapeHtml(t.title)}</div>${t.due ? `<div class="dl-item-meta">${escapeHtml(t.due)}</div>` : ""}</div>
      ${lab ? `<span class="dl-urg ${lab.cls}">${escapeHtml(lab.text)}</span>` : ""}
      <button type="button" class="icon-btn" data-task-del="${escapeHtml(t.id)}" title="delete">${lucide("trash-2", 14)}</button>
    </div>`;
  };
  return `
    <div class="cal-card">
      <h3 class="cal-card-title">${lucide("list-checks", 14)} to-do (google tasks)</h3>
      <div class="dl-add-row">
        <input id="calTaskTitle" class="text-input raw-case" type="text" placeholder="add a task" maxlength="200" />
        <input id="calTaskDue" class="text-input dl-date-input" type="date" />
        <button type="button" id="calTaskAdd" class="btn btn-sm btn-primary">${lucide("plus", 12)}</button>
      </div>
      ${open.length ? open.map(row).join("") : `<div class="muted-text" style="font-size:12.5px;">no open tasks.</div>`}
      ${done.length ? `<details class="dl-done-fold"><summary>${done.length} completed</summary>${done.map(row).join("")}</details>` : ""}
    </div>`;
}

export function renderCalendarPage() {
  view.data = null;
  view.error = "";
  return drawCalendar();
}

async function drawCalendar() {
  cleanupTocDock();
  document.getElementById("tocRail")?.classList.add("hidden");
  const page = document.getElementById("pageContainer");
  page.className = "page-container";
  const todayStr = localIsoDate(0);
  view.month ||= monthStart(todayStr);
  view.selected ||= todayStr;

  // Auto-build study plan on first visit so Calendar always shows what is due every day
  const existingPlan = state.progress?.study_plan;
  if ((!existingPlan || !Array.isArray(existingPlan.days) || !existingPlan.days.length) && state.subject?.exam_date) {
    try {
      const res = await api("/api/plan/rebuild", {
        method: "POST",
        body: JSON.stringify({
          exam_date: state.subject.exam_date,
          daily_target: Number(state.subject.daily_target || 1),
          today: todayStr,
        }),
      });
      state.progress = res.progress;
      renderSidebar();
    } catch (err) {
      view.error = err.message;
    }
  }

  let st;
  try {
    st = await api("/api/gcal/status");
  } catch (err) {
    st = { configured: false, connected: false, redirect_uri: "", client_id_preview: "" };
    view.error = err.message;
  }

  if (st.connected && !view.data && !view.loading) {
    view.loading = true;
    try {
      view.data = await api("/api/cal/overview", { method: "POST", body: JSON.stringify({ tz_offset: tzInfo().offset }) });
      view.error = "";
    } catch (err) {
      view.error = err.message;
      if (err.message.includes("reconnect") || err.message.includes("connect google")) st.connected = false;
    }
    view.loading = false;
  }

  const items = collectItems(todayStr);
  const nextPath = encodeURIComponent(`${location.pathname}#calendar`);
  const lastPush = state.progress?.gcal_last_pushed_at || "";
  const planUpdated = state.progress?.study_plan?.updated_at || "";
  const syncStale = Boolean(lastPush && planUpdated && planUpdated > lastPush);
  const icsHref = `/api/${encodeURIComponent(getActiveSlug())}/cal/export.ics?study_time=${encodeURIComponent(view.studyTime)}&tz=${encodeURIComponent(tzInfo().tz)}&horizon_days=${view.horizonDays}`;

  page.innerHTML = `
    ${renderPageHeader({
      icon: "calendar",
      title: "calendar",
      subtitle: st.connected
        ? "daily schedule & deadlines synced with google calendar and google tasks"
        : "daily schedule & what is due every day — sync to google calendar or export .ics anytime",
    })}
    ${view.error ? `<div class="dl-behind-banner">${lucide("alert-triangle", 15)}<span>${escapeHtml(view.error)}</span></div>` : ""}

    <div class="cal-toolbar">
      <button type="button" class="btn btn-sm" id="calSyncPlanBtn" title="rebuild daily schedule from today's unread chapters">${lucide("rotate-ccw", 12)} sync daily plan</button>
      <label class="muted-text" style="font-size:12px;">time <input id="calStudyTime" class="text-input dl-date-input" type="time" value="${escapeHtml(view.studyTime)}" /></label>
      <label class="muted-text" style="font-size:12px;">window
        <select id="calHorizonSelect" class="text-input" style="width:auto;">
          <option value="30" ${view.horizonDays === 30 ? "selected" : ""}>next 30 days</option>
          <option value="60" ${view.horizonDays === 60 ? "selected" : ""}>next 60 days</option>
          <option value="0" ${view.horizonDays === 0 ? "selected" : ""}>full plan to exam</option>
        </select>
      </label>
      <a class="btn btn-sm" id="calExportIcsBtn" href="${icsHref}" download="${escapeHtml(getActiveSlug())}-study-calendar.ics">${lucide("download", 12)} download .ics</a>
      ${
        st.connected
          ? `<button type="button" class="btn btn-sm btn-primary" id="calPush">${lucide("bell", 12)} push to google calendar</button>
             <button type="button" class="btn btn-sm" id="calRefresh">${lucide("rotate-ccw", 12)} refresh</button>
             <button type="button" class="btn btn-sm btn-ghost" id="calDisconnect">disconnect</button>`
          : st.configured
            ? `<a class="btn btn-sm btn-primary" href="/api/gcal/connect?next=${nextPath}">${lucide("plug", 12)} connect google calendar</a>`
            : ""
      }
      ${
        st.connected && lastPush
          ? `<span class="cal-sync-status ${syncStale ? "is-stale" : ""}">${syncStale ? "plan updated — push to sync" : `synced ${escapeHtml(lastPush.slice(0, 16).replace("T", " "))}`}</span>`
          : ""
      }
    </div>

    <div class="cal-layout">
      <div>${renderGrid(items, todayStr)}</div>
      <div class="cal-side">
        ${renderDayDetail(items)}
        ${st.connected ? renderTasks(todayStr) : ""}
      </div>
    </div>
    <div class="cal-bottom">
      ${st.connected ? "" : setupCard(st)}
      ${phoneCard()}
    </div>
  `;

  const rerender = () => drawCalendar();
  const refresh = async () => {
    view.data = null;
    await rerender();
  };
  page.querySelectorAll("[data-cal-day]").forEach((b) => b.addEventListener("click", () => ((view.selected = b.dataset.calDay), rerender())));
  document.getElementById("calPrev")?.addEventListener("click", () => ((view.month = shiftMonth(view.month, -1)), rerender()));
  document.getElementById("calNext")?.addEventListener("click", () => ((view.month = shiftMonth(view.month, 1)), rerender()));
  document.getElementById("calToday")?.addEventListener("click", () => ((view.month = monthStart(todayStr)), (view.selected = todayStr), rerender()));
  document.getElementById("calRefresh")?.addEventListener("click", refresh);
  document.getElementById("calCopyUri")?.addEventListener("click", () => navigator.clipboard?.writeText(st.redirect_uri).then(() => showToast("redirect uri copied")));

  document.getElementById("calStudyTime")?.addEventListener("change", (ev) => {
    view.studyTime = ev.target.value || "09:00";
    rerender();
  });
  document.getElementById("calHorizonSelect")?.addEventListener("change", (ev) => {
    view.horizonDays = Number(ev.target.value || 0);
    rerender();
  });

  document.getElementById("calSyncPlanBtn")?.addEventListener("click", async () => {
    try {
      const res = await api("/api/plan/rebuild", {
        method: "POST",
        body: JSON.stringify({
          exam_date: state.progress?.study_plan?.exam_date || state.subject?.exam_date || "",
          daily_target: Number(state.progress?.study_plan?.daily_target || state.subject?.daily_target || 1),
          today: todayStr,
        }),
      });
      state.progress = res.progress;
      renderSidebar();
      showToast("daily study plan synced from unread chapters");
      rerender();
    } catch (err) {
      showToast(err.message);
    }
  });

  page.querySelectorAll("[data-cal-start]").forEach((btn) => {
    btn.addEventListener("click", () => {
      startStudySession({
        moduleId: btn.getAttribute("data-cal-start") || "",
        moduleTitle: btn.getAttribute("data-cal-start-title") || "",
        href: btn.getAttribute("data-cal-start-href") || "",
      });
    });
  });

  page.querySelectorAll("[data-cal-dl-toggle]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        const res = await api("/api/plan/deadline-toggle", {
          method: "POST",
          body: JSON.stringify({ id: btn.getAttribute("data-cal-dl-toggle") }),
        });
        state.progress = res.progress;
        rerender();
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  document.getElementById("calSaveCreds")?.addEventListener("click", async () => {
    try {
      await api("/api/gcal/credentials", {
        method: "POST",
        body: JSON.stringify({ client_id: document.getElementById("calClientId").value, client_secret: document.getElementById("calClientSecret").value }),
      });
      showToast("credentials saved");
      rerender();
    } catch (err) {
      showToast(err.message);
    }
  });
  document.getElementById("calDisconnect")?.addEventListener("click", async () => {
    await api("/api/gcal/disconnect", { method: "POST", body: "{}" }).catch((e) => showToast(e.message));
    view.data = null;
    rerender();
  });
  document.getElementById("calPush")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    view.studyTime = document.getElementById("calStudyTime")?.value || "09:00";
    btn.disabled = true;
    btn.textContent = "pushing...";
    try {
      const r = await api("/api/cal/push-plan", {
        method: "POST",
        body: JSON.stringify({ tz: tzInfo().tz, study_time: view.studyTime, horizon_days: view.horizonDays, rebuild_first: false }),
      });
      if (r.progress) state.progress = r.progress;
      showToast(`google calendar synced: ${r.created} new, ${r.updated} updated, ${r.unchanged ?? 0} unchanged, ${r.removed} removed`);
      await refresh();
    } catch (err) {
      showToast(err.message);
      btn.disabled = false;
      btn.innerHTML = `${lucide("bell", 12)} push to google calendar`;
    }
  });

  const taskCall = async (path, payload) => {
    try {
      await api(path, { method: "POST", body: JSON.stringify(payload) });
      await refresh();
    } catch (err) {
      showToast(err.message);
    }
  };
  const addTask = () => {
    const title = document.getElementById("calTaskTitle")?.value.trim();
    if (!title) return showToast("enter a task");
    taskCall("/api/cal/task-add", { title, due: document.getElementById("calTaskDue")?.value || "" });
  };
  document.getElementById("calTaskAdd")?.addEventListener("click", addTask);
  document.getElementById("calTaskTitle")?.addEventListener("keydown", (e) => e.key === "Enter" && addTask());
  page.querySelectorAll("[data-task-toggle]").forEach((b) =>
    b.addEventListener("click", () => {
      const t = (view.data?.tasks || []).find((x) => x.id === b.dataset.taskToggle);
      taskCall("/api/cal/task-toggle", { id: b.dataset.taskToggle, done: !t?.done });
    })
  );
  page.querySelectorAll("[data-task-del]").forEach((b) => b.addEventListener("click", () => taskCall("/api/cal/task-delete", { id: b.dataset.taskDel })));
}
