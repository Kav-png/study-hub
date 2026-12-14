/* Calendar view: month grid (plan + deadlines + google events), google tasks to-do list, push-to-phone reminders */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api } from "../api.js";
import { escapeHtml, showToast, renderPageHeader } from "../components/ui.js";
import { cleanupTocDock } from "../features/tocDock.js";
import { localIsoDate, dueLabel } from "./deadlines.js";

const view = { month: null, selected: null, data: null, loading: false, error: "", studyTime: "09:00" };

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

function collectItems() {
  const map = {};
  const add = (date, item) => {
    if (!date) return;
    (map[date] ||= []).push(item);
  };
  const plan = state.progress?.study_plan;
  const modById = Object.fromEntries((state.curriculum?.modules || []).map((m) => [m.id, m]));
  for (const d of plan?.days || []) {
    const n = (d.module_ids || []).length;
    if (d.kind === "exam") add(d.date, { type: "exam", title: "exam day" });
    else if (n) add(d.date, { type: "plan", title: `study ${n} module${n > 1 ? "s" : ""}`, sub: d.module_ids.map((id) => modById[id]?.title).filter(Boolean).join(", ") });
    else add(d.date, { type: "review", title: "review day" });
  }
  for (const dl of state.progress?.deadlines || []) add(dl.date, { type: "deadline", title: dl.title, sub: dl.time || "", done: dl.done });
  for (const e of view.data?.events || []) {
    if (e.study_hub) continue; // already shown from the local plan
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
        one-time setup so the hub can read your calendar, write study events, and share your google tasks list. your keys stay on this machine.
      </p>
      <ol class="cal-steps">
        <li>open the google cloud console, create or pick a project, and enable the <strong>google calendar api</strong> and <strong>google tasks api</strong>.</li>
        <li>apis and services, oauth consent screen: set user type external, add yourself as a test user.</li>
        <li>credentials, create oauth client id, type <strong>web application</strong>. add this authorized redirect uri:
          <div class="cal-copy"><code>${escapeHtml(st.redirect_uri)}</code><button type="button" class="btn btn-sm" id="calCopyUri">copy</button></div>
        </li>
        <li>paste the client id and secret below.</li>
      </ol>
      <div class="cal-form">
        <input id="calClientId" class="text-input" type="text" placeholder="client id" autocomplete="off" />
        <input id="calClientSecret" class="text-input" type="password" placeholder="client secret" autocomplete="off" />
        <button type="button" id="calSaveCreds" class="btn btn-sm btn-primary">${lucide("lock", 12)} save</button>
      </div>
      ${st.configured ? `<p class="muted-text" style="font-size:12px;margin-top:8px;">saved client ${escapeHtml(st.client_id_preview)}. connect below.</p>` : ""}
    </div>`;
}

function phoneCard() {
  return `
    <div class="cal-card">
      <h3 class="cal-card-title">${lucide("bell", 14)} get reminded on your phone</h3>
      <ol class="cal-steps">
        <li>install <strong>google calendar</strong> and <strong>google tasks</strong> on your phone and sign in with the same account.</li>
        <li>settings, your account: turn on notifications, and allow notifications at the os level (ios: settings, notifications; android: do not disturb exceptions).</li>
        <li>press <strong>push plan and deadlines</strong> here. each study day and due date becomes an event with built-in alerts: due dates ping 3 days, 1 day, 3 hours and 15 minutes before.</li>
        <li>add the <strong>calendar</strong> and <strong>tasks</strong> widgets to your home or lock screen so today is always visible without opening an app.</li>
        <li>re-push after rebuilding the plan. events update in place and stale days are removed.</li>
      </ol>
      <p class="muted-text" style="font-size:12px;">tip: also set a repeating 8pm calendar event called "check study hub" as a nightly nudge to log progress.</p>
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
  return `
    <div class="cal-card">
      <h3 class="cal-card-title">${lucide("calendar", 14)} ${escapeHtml(view.selected)}</h3>
      ${
        list.length
          ? list.map((it) => `<div class="cal-row"><span class="cal-chip cal-${it.type}">${it.type}</span>
              <div style="flex:1;min-width:0;"><div class="cal-row-title ${it.done ? "is-done" : ""}">${it.link ? `<a href="${escapeHtml(it.link)}" target="_blank" rel="noopener">${escapeHtml(it.title)}</a>` : escapeHtml(it.title)}</div>
              ${it.sub ? `<div class="muted-text" style="font-size:11.5px;">${escapeHtml(it.sub)}</div>` : ""}</div></div>`).join("")
          : `<div class="muted-text" style="font-size:12.5px;">nothing on this day.</div>`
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
        <input id="calTaskTitle" class="text-input" type="text" placeholder="add a task" maxlength="200" />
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

  const items = collectItems();
  const nextPath = encodeURIComponent(`${location.pathname}#calendar`);

  page.innerHTML = `
    ${renderPageHeader({
      icon: "calendar",
      title: "calendar",
      subtitle: st.connected ? "synced with google calendar and google tasks" : "your plan and due dates. connect google to sync with your phone",
    })}
    ${view.error ? `<div class="dl-behind-banner">${lucide("alert-triangle", 15)}<span>${escapeHtml(view.error)}</span></div>` : ""}

    <div class="cal-toolbar">
      ${
        st.connected
          ? `<label class="muted-text" style="font-size:12px;">event time <input id="calStudyTime" class="text-input dl-date-input" type="time" value="${escapeHtml(view.studyTime)}" /></label>
             <button type="button" class="btn btn-sm btn-primary" id="calPush">${lucide("bell", 12)} push plan and deadlines</button>
             <button type="button" class="btn btn-sm" id="calRefresh">${lucide("rotate-ccw", 12)} refresh</button>
             <button type="button" class="btn btn-sm btn-ghost" id="calDisconnect">disconnect</button>`
          : st.configured
            ? `<a class="btn btn-sm btn-primary" href="/api/gcal/connect?next=${nextPath}">${lucide("plug", 12)} connect google calendar</a>`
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
      const r = await api("/api/cal/push-plan", { method: "POST", body: JSON.stringify({ tz: tzInfo().tz, study_time: view.studyTime }) });
      showToast(`calendar updated: ${r.created} new, ${r.updated} updated, ${r.removed} removed`);
      await refresh();
    } catch (err) {
      showToast(err.message);
      btn.disabled = false;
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
