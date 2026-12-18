/* Dashboard View: Weighted Readiness, Start Next, Due for Recall, Domains & Checkpoints */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { recordReread, exportPrintablePdf } from "../api.js";
import { computeReadiness, findNextStudyTarget, getItemDecay, decayPillHtml } from "../domain.js";
import {
  escapeHtml,
  showToast,
  fillClass,
  renderPageHeader,
  renderStatsStrip,
  renderFilterTabs,
  renderDataTable,
} from "../components/ui.js";
import { appHooks } from "../features/shell.js";
import { startStudySession, getTodayStudyStats } from "../features/studyTimer.js";
import { wireNotebookLmTriggers } from "../features/notebooklm.js";
import { renderMath } from "../math.js";

function todayIsoLocal() {
  const d = new Date();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

function findPlannedTodayTarget(nextTarget) {
  const planDays = state.progress?.study_plan?.days || [];
  const today = todayIsoLocal();
  const todayEntry = planDays.find((d) => d.date === today);
  const readUnits = state.progress?.read_units || {};
  const modules = state.curriculum?.modules || [];
  const modById = Object.fromEntries(modules.map((m) => [m.id, m]));
  if (todayEntry?.module_ids?.length) {
    for (const mid of todayEntry.module_ids) {
      const m = modById[mid];
      if (!m) continue;
      const unreadUnit = (m.units || []).find((u) => !readUnits[u.id]) || m.units?.[0];
      if (unreadUnit) {
        return {
          moduleId: m.id,
          moduleTitle: `${String(m.index).padStart(2, "0")}. ${m.title}`,
          href: `#module/${m.id}/${unreadUnit.id}`,
          note: todayEntry.note || "",
        };
      }
    }
  }
  if (nextTarget?.kind === "unit" && nextTarget.mod) {
    return {
      moduleId: nextTarget.mod.id,
      moduleTitle: `${String(nextTarget.mod.index).padStart(2, "0")}. ${nextTarget.mod.title}`,
      href: nextTarget.href,
      note: todayEntry?.kind === "review" ? todayEntry.note : "",
    };
  }
  return {
    moduleId: "",
    moduleTitle: nextTarget?.title || "review session",
    href: nextTarget?.href || "#error-log",
    note: todayEntry?.note || "",
  };
}

export function renderDashboard() {
  const r = computeReadiness();
  const { objectives, modules } = state.curriculum;
  const readUnits = state.progress.read_units || {};

  const allRows = [
    ...objectives.map((o) => {
      const doneSkills = o.skills.filter((_, i) => state.progress.checked_skills?.[`${o.id}::${i}`]).length;
      const dec = getItemDecay(o.id);
      return {
        type: "objective",
        id: o.id,
        href: `#objective/${o.id}`,
        title: o.title,
        icon: "target",
        domainCode: r.domainStats.find((d) => d.id === o.domain_id)?.code || "",
        weight: o.domain_weight_label,
        progressLabel: `${doneSkills}/${o.skills.length} skills`,
        score: dec.effective,
        dec,
      };
    }),
    ...modules.map((m) => {
      const doneUnits = m.units.filter((u) => readUnits[u.id]).length;
      const dom = r.domainStats.find((d) => d.id === m.domain_id);
      const dec = getItemDecay(m.id);
      return {
        type: "module",
        id: m.id,
        href: `#module/${m.id}`,
        title: `${String(m.index).padStart(2, "0")}. ${m.title}`,
        icon: m.icon,
        domainCode: dom?.code || "",
        weight: dom?.weight_label || "",
        progressLabel: `${doneUnits}/${m.units.length} units`,
        score: dec.effective,
        dec,
      };
    }),
  ];

  const dueForRecall = allRows
    .filter((row) => row.dec.effective !== null && (row.dec.decay >= 5 || row.dec.daysSince >= 2.5))
    .sort((a, b) => b.dec.decay - a.dec.decay || b.dec.daysSince - a.dec.daysSince);

  const filtered = allRows.filter((row) => {
    if (state.dashboardFilter === "objectives") return row.type === "objective";
    if (state.dashboardFilter === "modules") return row.type === "module";
    if (state.dashboardFilter === "due") return row.dec.effective !== null && (row.dec.decay >= 5 || row.dec.daysSince >= 2.5);
    if (state.dashboardFilter === "needs") return row.score === null || row.score < 75;
    return true;
  });

  const masteredCards = Object.values(state.progress.flashcard_status || {}).filter((v) => v === "mastered").length;
  const nextTarget = findNextStudyTarget();
  const dailyTargetMin = Number(state.subject?.daily_study_minutes || 0);
  const studyStats = getTodayStudyStats();
  const sessionTarget = findPlannedTodayTarget(nextTarget);
  const timerStateRaw = (() => {
    try {
      return JSON.parse(localStorage.getItem(`study_hub_timer_${state.slug}`) || "null");
    } catch {
      return null;
    }
  })();
  const timerActive = Boolean(timerStateRaw?.running || Number(timerStateRaw?.elapsedSec || 0) > 0);
  const streakMetaHtml =
    dailyTargetMin > 0
      ? `<div class="dash-session-meta">
           <span>today: <strong>${studyStats.todayMinutes}/${dailyTargetMin} min</strong></span>
           <span>streak: <strong>${studyStats.streakDays}d</strong></span>
           <span>logged: <strong>${(studyStats.totalMinutes / 60).toFixed(1)}h</strong></span>
         </div>`
      : "";

  const startSessionBtnHtml =
    dailyTargetMin > 0
      ? `<button type="button" id="startTodaySessionBtn" class="btn btn-sm btn-primary">${lucide("play", 12)} ${timerActive ? "resume 2h session" : `start today's ${Math.round(dailyTargetMin / 60) || dailyTargetMin}${dailyTargetMin >= 60 ? "h" : "m"} session`}</button>`
      : "";

  const nextHtml = !nextTarget
    ? `<div class="start-next-panel"><div class="start-next-meta">all modules completed — review the knowledge graph.</div>${streakMetaHtml}<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">${startSessionBtnHtml}<a href="#error-log" class="btn btn-sm btn-ghost">${lucide("alert-triangle", 12)} error log</a></div></div>`
    : nextTarget.kind === "unit"
    ? `
      <div class="start-next-panel">
        <div>
          <div class="inline-icon-row" style="font-size:12px;font-weight:600;color:var(--accent);margin-bottom:6px;">
            ${lucide("play", 13)} <span>start next</span>
          </div>
          <div class="start-next-title">${escapeHtml(nextTarget.unit.title)}</div>
          <div class="start-next-meta">module ${String(nextTarget.mod.index).padStart(2, "0")}: ${escapeHtml(nextTarget.mod.title)} · unit ${nextTarget.unit.index} of ${nextTarget.totalUnits}</div>
          <div class="progress-bar" style="margin:10px 0 4px;">
            <div class="progress-fill fill-accent" style="width:${Math.round((nextTarget.readCount / Math.max(1, nextTarget.totalUnits)) * 100)}%"></div>
          </div>
          <div style="font-size:11.5px;color:var(--text-muted);">${nextTarget.readCount}/${nextTarget.totalUnits} units read in this module</div>
          ${streakMetaHtml}
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:4px;">
          ${startSessionBtnHtml}
          <a href="${nextTarget.href}" class="btn btn-sm ${dailyTargetMin > 0 ? "" : "btn-primary"}">${lucide("book-open", 12)} ${nextTarget.cta} ${lucide("arrow-right", 12)}</a>
          <a href="#module/${nextTarget.mod.id}/assessment-studio" class="btn btn-sm btn-ghost">mcqs & flashcards</a>
          ${dailyTargetMin > 0 ? `<a href="#error-log" class="btn btn-sm btn-ghost">${lucide("alert-triangle", 12)} error log</a>` : ""}
        </div>
      </div>`
    : `
      <div class="start-next-panel">
        <div>
          <div class="inline-icon-row" style="font-size:12px;font-weight:600;color:var(--accent);margin-bottom:6px;">
            ${lucide("play", 13)} <span>start next</span>
          </div>
          <div class="start-next-title">${escapeHtml(nextTarget.title)}</div>
          <div class="start-next-meta">${escapeHtml(nextTarget.sub)} · all reading done</div>
          ${streakMetaHtml}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px;">
          ${startSessionBtnHtml}
          <a href="${nextTarget.href}" class="btn btn-sm ${dailyTargetMin > 0 ? "" : "btn-primary"}">${lucide("list-checks", 12)} ${nextTarget.cta} ${lucide("arrow-right", 12)}</a>
        </div>
      </div>`;

  const recallHtml = dueForRecall.length
    ? `
      <div class="recall-queue">
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <div class="inline-icon-row" style="font-size:12px;font-weight:600;color:var(--amber);">
              ${lucide("clock", 13)} <span>due for active recall (${dueForRecall.length})</span>
            </div>
            <span style="font-size:11.5px;color:var(--text-muted);">fading scores</span>
          </div>
          <div class="recall-queue-list">
            ${dueForRecall
              .slice(0, 4)
              .map(
                (row) => `
                <div class="recall-row">
                  <div class="inline-icon-row" style="min-width:0;flex:1;">
                    ${decayPillHtml(row.dec)}
                    <a href="${row.href}" style="color:var(--text-primary);font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(row.title)}</a>
                  </div>
                  <div style="display:flex;gap:4px;flex-shrink:0;">
                    <button type="button" class="btn btn-sm btn-ghost" data-quick-reread="${row.id}" title="log re-read">${lucide("book-open", 11)}</button>
                    <a href="${row.href}/assessment-studio" class="btn btn-sm">recall ${lucide("arrow-right", 11)}</a>
                  </div>
                </div>`
              )
              .join("")}
          </div>
        </div>
      </div>`
    : `
      <div class="recall-queue all-fresh">
        <div>
          <div class="inline-icon-row" style="font-size:12px;font-weight:600;color:var(--green);margin-bottom:6px;">
            ${lucide("check-circle-2", 13)} <span>active recall queue</span>
          </div>
          <div style="font-size:14px;font-weight:500;color:var(--text-primary);margin-bottom:4px;">all caught up</div>
          <div style="font-size:12.5px;color:var(--text-secondary);">
            no scored topics are fading right now. as scores age past 24 hours, topics due for review will automatically queue here.
          </div>
        </div>
        <div style="margin-top:10px;">
          <a href="#graph" class="btn btn-sm btn-ghost">${lucide("share-2", 12)} explore knowledge graph</a>
        </div>
      </div>`;

  const denom = (n) => `<span style="font-size:14px;color:var(--text-muted);font-weight:500;">/${n}</span>`;

  const sub = state.subject || {};
  const dCount = state.curriculum.domains?.length || 0;
  const oCount = state.curriculum.objectives?.length || 0;
  const mCount = state.curriculum.modules?.length || 0;
  const page = document.getElementById("pageContainer");
  page.innerHTML = `
    ${renderPageHeader({
      icon: "layout-dashboard",
      title: sub.readiness_title || `${sub.short_name || state.slug} readiness`,
      subtitle: `${sub.subtitle || "modular learning workspace"} — ${dCount} domains, ${oCount} objectives, ${mCount} modules, and an interactive knowledge graph.`,
    })}

    <div class="inline-icon-row" style="gap:8px;margin-bottom:14px;flex-wrap:wrap;">
      ${
        state.studyNotes?.paths?.length
          ? `<a href="#study-notes" class="btn btn-sm btn-primary">${lucide("book-marked", 12)} <span>study notes &amp; flashcards</span></a>`
          : ""
      }
      <button type="button" id="exportFullCoursePdfBtn" class="btn btn-sm" title="export all modules &amp; units as a single pdf for offline reading">
        ${lucide("download", 12)} <span>download all ${escapeHtml(sub.short_name || state.slug)} pdf</span>
      </button>
      <a href="#deadlines" class="btn btn-sm btn-ghost">${lucide("clock", 12)} <span>deadlines</span></a>
    </div>

    ${renderStatsStrip([
      {
        label: "weighted readiness",
        valueHtml: `${r.overallWeighted}${denom(100)}`,
        color: r.overallWeighted >= 70 ? "var(--green)" : "var(--text-primary)",
        sub: r.attemptedAvg !== null ? `scored avg: ${r.attemptedAvg}/100` : "pass target: 70/100",
      },
      { label: "scored checkpoints", valueHtml: `${r.scoredCheckpoints}${denom(r.totalCheckpoints)}`, sub: `${oCount} objectives · ${mCount} modules` },
      { label: "units read", valueHtml: `${r.unitsRead}${denom(r.totalUnits)}`, sub: `${Math.round((r.unitsRead / Math.max(1, r.totalUnits)) * 100)}% completed` },
      { label: "flashcards mastered", valueHtml: `${masteredCards}`, sub: `${r.skillsChecked}/${r.totalSkills} skills checked` },
    ])}

    <div class="dash-action-grid">${nextHtml}${recallHtml}</div>

    <div class="section-header-row" style="margin-top:8px;">
      <h2>${lucide("target", 16)} weighted exam domains</h2>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button type="button" class="btn btn-sm" data-nlm-export="course" data-nlm-title="${escapeHtml(sub.title || state.slug)}" title="export all modules as a notebooklm .zip source bundle">${lucide("book-marked", 13)} notebooklm pack</button>
        <a href="#graph" class="btn btn-sm btn-primary">${lucide("share-2", 13)} open knowledge graph</a>
        <a href="#skills" class="btn btn-sm">skills measured ${lucide("arrow-right", 12)}</a>
      </div>
    </div>

    <div class="domain-list">
      ${r.domainStats
        .map(
          (d) => `
          <div class="domain-block">
            <div class="domain-card-top">
              <div class="domain-card-title">${lucide(d.icon, 15)} ${escapeHtml(d.title)}</div>
              <span class="domain-weight-badge">${escapeHtml(d.weight_label)}</span>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--text-muted);">
              <span>score: <strong style="color:var(--text-primary);">${d.score !== null ? `${d.score}/100` : "—"}</strong></span>
              <span>${d.unitsDone}/${d.totalUnits} units read</span>
            </div>
            <div class="progress-bar"><div class="progress-fill ${fillClass(d.score)}" style="width:${d.score ?? 0}%"></div></div>
            <div class="domain-links-list">
              ${d.objectives
                .map(
                  (o) => `
                  <a href="#objective/${o.id}" class="domain-mini-link">
                    <span class="inline-icon-row">${lucide("target", 12)}<span>${escapeHtml(o.title)}</span></span>
                    ${decayPillHtml(getItemDecay(o.id))}
                  </a>`
                )
                .join("")}
              ${d.modules
                .map(
                  (m) => `
                  <a href="#module/${m.id}" class="domain-mini-link" style="color:var(--text-secondary);">
                    <span class="inline-icon-row">${lucide(m.icon, 12)}<span>${String(m.index).padStart(2, "0")}. ${escapeHtml(m.title)}</span></span>
                    ${decayPillHtml(getItemDecay(m.id))}
                  </a>`
                )
                .join("")}
            </div>
          </div>`
        )
        .join("")}
    </div>

    <div class="section-header-row">
      <h2>${lucide("list-checks", 16)} all mastery checkpoints</h2>
      ${renderFilterTabs(
        [
          { id: "all", label: `all (${allRows.length})` },
          { id: "due", label: `due for recall (${dueForRecall.length})` },
          { id: "objectives", label: "objectives" },
          { id: "modules", label: "modules" },
          { id: "needs", label: "needs review" },
        ],
        state.dashboardFilter,
        "data-dash-filter"
      )}
    </div>

    ${renderDataTable({
      headers: ["checkpoint", "type", "domain", "progress", "live score", ""],
      emptyText: "no checkpoints match this filter.",
      rowsHtml: filtered.map(
        (row) => `
        <tr>
          <td><a href="${row.href}" class="inline-icon-row" style="color:var(--text-primary);font-weight:500;">${lucide(row.icon, 13)}<span>${escapeHtml(row.title)}</span></a></td>
          <td style="color:var(--text-muted);font-size:12px;">${row.type}</td>
          <td style="color:var(--text-muted);font-size:12px;">${escapeHtml(row.domainCode)} · ${escapeHtml(row.weight)}</td>
          <td style="color:var(--text-secondary);font-size:12px;">${row.progressLabel}</td>
          <td>${decayPillHtml(row.dec)}${row.dec.decay > 0 ? `<span class="weight-tag" style="margin-left:4px;">was ${row.dec.base}</span>` : ""}</td>
          <td style="text-align:right;"><a href="${row.href}/assessment-studio" class="btn btn-sm btn-ghost">practice ${lucide("arrow-right", 12)}</a></td>
        </tr>`
      ),
    })}
  `;

  page.querySelectorAll("[data-dash-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.dashboardFilter = btn.getAttribute("data-dash-filter");
      renderDashboard();
    });
  });

  page.querySelectorAll("[data-quick-reread]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await recordReread(btn.getAttribute("data-quick-reread"));
      appHooks.renderAll();
      showToast("re-read recorded — retention refreshed");
    });
  });

  document.getElementById("startTodaySessionBtn")?.addEventListener("click", () => {
    startStudySession(sessionTarget);
  });

  document.getElementById("tocRail").classList.add("hidden");
  wireNotebookLmTriggers(page);

  document.getElementById("exportFullCoursePdfBtn")?.addEventListener("click", () => {
    document.getElementById("fullCoursePrintRoot")?.remove();
    const root = document.createElement("div");
    root.id = "fullCoursePrintRoot";
    const modsHtml = (state.curriculum?.modules || [])
      .map((m) => {
        const unitsHtml = (m.units || [])
          .filter((u) => !u.is_quiz)
          .map((u) => {
            const secHtml = u.sections?.length
              ? u.sections
                  .map((sec) => `${sec.title ? `<h3>${escapeHtml(sec.title)}</h3>` : ""}${sec.html ? `<div class="md-body">${sec.html}</div>` : ""}`)
                  .join("")
              : `<div class="md-body">${u.html || ""}</div>`;
            return `<section class="unit-section"><div class="unit-header"><div><span class="unit-badge">unit ${u.index}</span><h2 class="unit-header-title">${escapeHtml(u.title)}</h2></div></div>${secHtml}</section>`;
          })
          .join("");
        return `<article class="full-print-mod"><h1>${String(m.index).padStart(2, "0")}. ${escapeHtml(m.title)}</h1>${unitsHtml}</article>`;
      })
      .join("");
    root.innerHTML = modsHtml;
    renderMath(root);
    const fullHtml = root.innerHTML;
    root.remove();
    exportPrintablePdf({
      title: `${sub.title || state.slug} — full course notes`,
      htmlBody: fullHtml,
      filename: `${state.slug || "course"}-full-notes.pdf`,
      onDesktopPrint: () => {
        document.body.appendChild(root);
        document.body.classList.add("print-full-course");
        const cleanup = () => {
          document.body.classList.remove("print-full-course");
          root.remove();
          window.removeEventListener("afterprint", cleanup);
        };
        window.addEventListener("afterprint", cleanup);
        window.print();
        setTimeout(cleanup, 2000);
      },
    });
  });
}
