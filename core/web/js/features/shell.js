/* App shell: router helpers, topbar, resizable sidebar, breadcrumbs & hook registry */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { downloadJson, formatUsd } from "../api.js";
import { computeReadiness, getItemDecay, getUnitDecay, getRecapSummary, decayPillHtml } from "../domain.js";
import { escapeHtml, showToast, fillClass } from "../components/ui.js";

export const appHooks = {
  renderAll: () => {},
  handleRouteChange: () => {},
  openSettings: () => {},
  openSearch: () => {},
  openQuickChat: () => {},
};

export function registerAppHooks(hooks) {
  Object.assign(appHooks, hooks);
}

export function parseHash() {
  const parts = (location.hash || "#dashboard").replace(/^#/, "").split("/").filter(Boolean);
  const view = parts[0] || "dashboard";
  if (["dashboard", "recap", "skills", "deadlines", "calendar", "error-log", "usage"].includes(view)) return { view, id: null, anchor: null };
  if (view === "graph") return { view: "graph", id: parts[1] || null, anchor: null };
  if (view === "study-notes") return { view, id: parts[1] || null, anchor: parts[2] || null };
  if ((view === "objective" || view === "module") && parts[1]) {
    return { view, id: parts[1], anchor: parts[2] || null };
  }
  return { view: "dashboard", id: null, anchor: null };
}

export function navigate(hash) {
  if (location.hash === hash) appHooks.handleRouteChange();
  else location.hash = hash;
}

export function renderTopbarConfig() {
  const hasKey = Boolean(state.config?.has_api_key);
  const cls = hasKey ? "dot-green" : "dot-amber";
  const dot = document.getElementById("sidebarApiDot");
  if (dot) dot.className = `status-dot ${cls}`;
  const lbl = document.getElementById("sidebarApiLabel");
  if (lbl) {
    lbl.textContent = hasKey
      ? `gemini (${(state.config.model || "").replace("gemini-", "")})`
      : "connect gemini";
  }
  const syncBtn = document.getElementById("cloudSyncBtn");
  const syncLbl = document.getElementById("cloudSyncLabel");
  if (syncBtn && syncLbl) {
    syncBtn.classList.toggle("hidden", !state.config?.is_local);
    syncLbl.textContent = state.config?.cloud_connected ? "sync progress" : "connect & sync";
  }
}

export function renderSidebar() {
  if (!state.curriculum || !state.progress) return;
  const { domains, objectives, learning_paths, modules } = state.curriculum;
  const readUnits = state.progress.read_units || {};
  const readiness = computeReadiness();

  document.getElementById("miniReadinessScore").textContent =
    readiness.scoredCheckpoints > 0 ? `${readiness.overallWeighted}/100` : "—/100";
  const miniFill = document.getElementById("miniReadinessFill");
  miniFill.style.width = `${readiness.overallWeighted}%`;
  miniFill.className = `mini-bar-fill ${fillClass(readiness.scoredCheckpoints ? readiness.overallWeighted : null)}`;

  const objById = Object.fromEntries(objectives.map((o) => [o.id, o]));
  const modById = Object.fromEntries(modules.map((m) => [m.id, m]));
  const usageCost = state.usage?.totals?.cost_usd || 0;
  const usageReqs = state.usage?.totals?.requests || 0;

  const studyPaths = state.studyNotes?.paths || [];
  const totalSnCards = studyPaths.reduce(
    (sum, p) => sum + (p.modules || []).reduce((ms, m) => ms + (m.flashcards?.length || 0), 0),
    0
  );

  const openErrors = (state.progress?.error_log || []).filter((e) => !e.resolved).length;
  const recapSum = getRecapSummary();
  const recapDueTotal = recapSum.dueCount + recapSum.fadingCount;
  const topLinks = [
    ["dashboard", "layout-dashboard", "dashboard", ""],
    ["recap", "rotate-ccw", "recap", recapDueTotal > 0 ? `<span class="weight-tag">${recapDueTotal} due</span>` : ""],
    ...(studyPaths.length
      ? [["study-notes", "book-marked", "study notes", totalSnCards ? `<span class="weight-tag">${totalSnCards} cards</span>` : ""]]
      : []),
    ["deadlines", "clock", "deadlines", state.subject?.exam_date ? `<span class="weight-tag">${escapeHtml(state.subject.exam_date.slice(5))}</span>` : ""],
    ["calendar", "calendar", "calendar", ""],
    ["error-log", "alert-triangle", "error log", openErrors > 0 ? `<span class="weight-tag">${openErrors}</span>` : ""],
    ["graph", "share-2", "knowledge graph", ""],
    ["skills", "clipboard-list", "skills measured", ""],
    ["usage", "activity", "api & usage", usageReqs > 0 ? `<span class="weight-tag">${escapeHtml(formatUsd(usageCost))}</span>` : ""],
  ];

  let html = topLinks
    .map(
      ([v, icon, label, extra]) => `
      <a href="#${v}" class="nav-item ${state.route.view === v ? "active" : ""}">
        ${lucide(icon, 14)}<span class="nav-item-text">${label}</span>${extra}
      </a>`
    )
    .join("");

  html += `<div class="nav-section-label">exam objectives</div>`;
  for (const d of domains) {
    html += `
      <div class="nav-group ${state.openGroups.has(d.id) ? "open" : ""}" data-group="${d.id}">
        <div class="nav-group-header" data-toggle-group="${d.id}">
          <span class="nav-caret">${lucide("chevron-right", 12)}</span>
          ${lucide(d.icon, 13)}
          <span class="nav-item-text">${escapeHtml(d.code)}: ${escapeHtml(d.title)}</span>
          <span class="weight-tag">${escapeHtml(d.weight_label)}</span>
        </div>
        <div class="nav-group-children">
          ${d.objective_ids
            .map((oid) => {
              const o = objById[oid];
              if (!o) return "";
              const active = state.route.view === "objective" && state.route.id === o.id;
              return `
                <a href="#objective/${o.id}" class="nav-item ${active ? "active" : ""}" title="${escapeHtml(o.title)}">
                  ${lucide("target", 13)}
                  <span class="nav-item-text">${escapeHtml(o.title)}</span>
                  ${decayPillHtml(getItemDecay(o.id))}
                </a>`;
            })
            .join("")}
        </div>
      </div>`;
  }

  html += `<div class="nav-section-label">learning paths</div>`;
  for (const lp of learning_paths) {
    html += `
      <div class="nav-group ${state.openGroups.has(lp.id) ? "open" : ""}" data-group="${lp.id}">
        <div class="nav-group-header" data-toggle-group="${lp.id}" title="${escapeHtml(lp.title)}">
          <span class="nav-caret">${lucide("chevron-right", 12)}</span>
          ${lucide("book-open", 13)}
          <span class="nav-item-text">lp${lp.index}: ${escapeHtml(lp.title)}</span>
        </div>
        <div class="nav-group-children">
          ${lp.module_ids
            .map((mid) => {
              const m = modById[mid];
              if (!m) return "";
              const active = state.route.view === "module" && state.route.id === m.id;
              return `
                <div class="nav-mod-wrap ${state.openModules.has(m.id) ? "open" : ""}">
                  <div class="nav-mod-row">
                    <button type="button" class="nav-mod-toggle" data-toggle-mod="${m.id}" title="toggle units">
                      <span class="nav-caret">${lucide("chevron-right", 11)}</span>
                    </button>
                    <a href="#module/${m.id}" class="nav-item ${active ? "active" : ""}" title="${escapeHtml(m.title)}${m.estimated_time ? ` (${escapeHtml(m.estimated_time)})` : ""}">
                      ${lucide(m.icon, 13)}
                      <span class="nav-item-text">${String(m.index).padStart(2, "0")}. ${escapeHtml(m.title)}</span>
                      ${m.estimated_time ? `<span class="weight-tag">${escapeHtml(m.estimated_time)}</span>` : ""}
                      ${decayPillHtml(getItemDecay(m.id))}
                    </a>
                  </div>
                  <div class="nav-unit-list">
                    ${m.units
                      .map((u) => {
                        const uDec = getUnitDecay(u.id);
                        return `
                          <a href="#module/${m.id}/${u.id}" class="nav-unit-link ${readUnits[u.id] ? "read" : ""}" title="${escapeHtml(u.title)}">
                            <span class="unit-dot"></span>
                            <span class="nav-item-text">${u.index}. ${escapeHtml(u.title)}</span>
                            ${uDec.effective !== null ? decayPillHtml(uDec) : ""}
                          </a>`;
                      })
                      .join("")}
                    <a href="#module/${m.id}/assessment-studio" class="nav-unit-link" style="color:var(--accent);">
                      ${lucide("sparkles", 11)}<span class="nav-item-text">mcqs & flashcards</span>
                    </a>
                  </div>
                </div>`;
            })
            .join("")}
        </div>
      </div>`;
  }

  const nav = document.getElementById("sidebarNav");
  nav.innerHTML = html;

  nav.querySelectorAll("[data-toggle-group]").forEach((el) => {
    el.addEventListener("click", () => {
      const gid = el.getAttribute("data-toggle-group");
      state.openGroups.has(gid) ? state.openGroups.delete(gid) : state.openGroups.add(gid);
      renderSidebar();
    });
  });

  nav.querySelectorAll("[data-toggle-mod]").forEach((el) => {
    el.addEventListener("click", () => {
      const mid = el.getAttribute("data-toggle-mod");
      state.openModules.has(mid) ? state.openModules.delete(mid) : state.openModules.add(mid);
      renderSidebar();
    });
  });
}

export function renderBreadcrumbs() {
  const bc = document.getElementById("breadcrumbs");
  const { view, id } = state.route;
  const short = escapeHtml(state.subject?.short_name || state.slug || "workspace");
  const hubPrefix = `<a href="/" title="all workspaces">hub</a> <span>/</span> `;
  const simple = {
    dashboard: ["layout-dashboard", "dashboard", false],
    recap: ["rotate-ccw", "recap", true],
    deadlines: ["clock", "deadlines", true],
    calendar: ["calendar", "calendar", true],
    "error-log": ["alert-triangle", "error log", true],
    graph: ["share-2", "knowledge graph", true],
    skills: ["clipboard-list", "skills measured", true],
    usage: ["activity", "api & usage", true],
  };
  if (simple[view]) {
    const [icon, label, hasHome] = simple[view];
    bc.innerHTML = `${hubPrefix}${hasHome ? `<a href="#dashboard">${short}</a> <span>/</span> ` : ""}<span class="crumb-current">${lucide(icon, 13)} ${label}</span>`;
    return;
  }
  if (view === "study-notes") {
    const paths = state.studyNotes?.paths || [];
    const active = id === "all-flashcards" ? null : paths.find((p) => p.id === id) || paths[0];
    const tail =
      id === "all-flashcards"
        ? ` <span>/</span> <span class="crumb-current">all flashcards</span>`
        : active
        ? ` <span>/</span> <span class="crumb-current">lp${escapeHtml(String(active.index))}: ${escapeHtml(active.title)}</span>`
        : "";
    bc.innerHTML = `${hubPrefix}<a href="#dashboard">${short}</a> <span>/</span> <a href="#study-notes">${lucide("book-marked", 13)} study notes</a>${tail}`;
    return;
  }
  if (view === "objective") {
    const obj = state.curriculum.objectives.find((o) => o.id === id);
    if (obj) bc.innerHTML = `${hubPrefix}<a href="#dashboard">${short}</a> <span>/</span> <a href="#skills">skills</a> <span>/</span> <span class="crumb-current">${lucide("target", 13)} ${escapeHtml(obj.title)}</span>`;
  } else if (view === "module") {
    const mod = state.curriculum.modules.find((m) => m.id === id);
    if (mod) bc.innerHTML = `${hubPrefix}<a href="#dashboard">${short}</a> <span>/</span> <span class="crumb-current">${lucide(mod.icon, 13)} ${String(mod.index).padStart(2, "0")}. ${escapeHtml(mod.title)}</span>`;
  }
}

export function wireShellControls() {
  const sidebar = document.getElementById("sidebar");
  const expandBtn = document.getElementById("expandSidebarBtn");
  const resizer = document.getElementById("sidebarResizer");
  const backdrop = document.getElementById("sidebarBackdrop");
  const drawerMq = window.matchMedia("(max-width: 900px)");
  const isDrawerMode = () => drawerMq.matches;

  function setSidebarOpen(open) {
    const drawer = isDrawerMode();
    sidebar.classList.toggle("collapsed", !open);
    expandBtn.classList.toggle("hidden", open && !drawer);
    backdrop?.classList.toggle("hidden", !(open && drawer));
    document.body.classList.toggle("drawer-open", open && drawer);
  }

  function closeDrawerIfMobile() {
    if (isDrawerMode()) setSidebarOpen(false);
  }

  document.getElementById("homeBtn").addEventListener("click", () => {
    navigate("#dashboard");
    closeDrawerIfMobile();
  });
  document.getElementById("sidebarReadinessMini").addEventListener("click", () => {
    navigate("#dashboard");
    closeDrawerIfMobile();
  });

  const savedW = Number(localStorage.getItem("dp750_sidebar_width"));
  if (savedW >= 220 && savedW <= 480) {
    document.documentElement.style.setProperty("--sidebar-width", `${savedW}px`);
  }

  // Start collapsed on phone & iPad portrait so content gets the full screen
  if (isDrawerMode()) {
    setSidebarOpen(false);
  }

  drawerMq.addEventListener("change", (e) => {
    if (e.matches) {
      setSidebarOpen(false);
    } else {
      backdrop?.classList.add("hidden");
      document.body.classList.remove("drawer-open");
      setSidebarOpen(true);
    }
  });

  if (resizer) {
    let dragging = false;
    resizer.addEventListener("pointerdown", (e) => {
      if (isDrawerMode()) return;
      e.preventDefault();
      dragging = true;
      sidebar.classList.add("resizing");
      resizer.classList.add("dragging");
      document.body.style.cursor = "col-resize";
    });
    window.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const nextW = Math.max(220, Math.min(480, Math.round(e.clientX)));
      document.documentElement.style.setProperty("--sidebar-width", `${nextW}px`);
    });
    window.addEventListener("pointerup", () => {
      if (!dragging) return;
      dragging = false;
      sidebar.classList.remove("resizing");
      resizer.classList.remove("dragging");
      document.body.style.cursor = "";
      const curW = parseInt(getComputedStyle(sidebar).width, 10);
      if (curW >= 220 && curW <= 480) localStorage.setItem("dp750_sidebar_width", String(curW));
    });
  }

  document.getElementById("collapseSidebarBtn").addEventListener("click", () => setSidebarOpen(false));
  expandBtn.addEventListener("click", () => setSidebarOpen(true));
  backdrop?.addEventListener("click", () => setSidebarOpen(false));

  document.getElementById("sidebarNav")?.addEventListener("click", (e) => {
    if (e.target.closest("a.nav-item, a.nav-unit-link")) {
      closeDrawerIfMobile();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && isDrawerMode() && !sidebar.classList.contains("collapsed")) {
      setSidebarOpen(false);
    }
  });

  document.getElementById("openSearchBtn").addEventListener("click", () => {
    closeDrawerIfMobile();
    appHooks.openSearch();
  });
  document.getElementById("openSettingsBtnSidebar").addEventListener("click", () => {
    closeDrawerIfMobile();
    appHooks.openSettings();
  });
  document.getElementById("cloudSyncBtn")?.addEventListener("click", async () => {
    const cfg = state.config || {};
    const startCloudLogin = () => {
      const cloudUrl = (cfg.cloud_url || "").replace(/\/$/, "");
      if (!cloudUrl) {
        showToast("set STUDY_HUB_CLOUD_URL in .env.local or settings to sync", "error");
        return;
      }
      const cb = `${location.origin}/api/cloud/callback?next=${encodeURIComponent(location.pathname + location.hash)}`;
      location.href = `${cloudUrl}/auth/sync-link?redirect=${encodeURIComponent(cb)}`;
    };
    if (!cfg.cloud_connected) {
      startCloudLogin();
      return;
    }
    const syncBtn = document.getElementById("cloudSyncBtn");
    const syncLbl = document.getElementById("cloudSyncLabel");
    if (syncBtn) syncBtn.disabled = true;
    if (syncLbl) syncLbl.textContent = "syncing…";
    try {
      const res = await api("/api/cloud/sync", { method: "POST" });
      if (res?.progress) state.progress = res.progress;
      appHooks.renderAll();
      const topUnits = Math.max(res.local_units || 0, res.cloud_units || 0);
      showToast(`synced (${res.winner} won: ${topUnits} units)`);
    } catch (err) {
      if (err.needs_login || /sign in/i.test(err.message)) {
        startCloudLogin();
      } else {
        showToast(err.message);
      }
    } finally {
      if (syncBtn) syncBtn.disabled = false;
      if (syncLbl) syncLbl.textContent = state.config?.cloud_connected ? "sync progress" : "connect & sync";
    }
  });
  document.getElementById("exportProgressBtn").addEventListener("click", () => {
    downloadJson(`${state.slug || "study"}_progress.json`, state.progress);
    showToast("exported progress json");
  });
  document.getElementById("openQuickChatBtn")?.addEventListener("click", () => {
    closeMobileSidebar();
    appHooks.openQuickChat();
  });
  document.getElementById("topbarQuickChatBtn")?.addEventListener("click", () => {
    appHooks.openQuickChat();
  });
}
