/* Entrypoint: bootstrap shell, router, global keyboard shortcuts & views */

import { lucide, hydrateIcons } from "./icons.js";
import { state } from "./state.js";
import { api, getActiveSlug } from "./api.js";
import { escapeHtml } from "./components/ui.js";
import { closeAllModals, wireModalGlobals } from "./components/modal.js";
import { openAskThreadModal } from "./components/askThread.js";
import {
  registerAppHooks,
  parseHash,
  renderTopbarConfig,
  renderSidebar,
  renderBreadcrumbs,
  wireShellControls,
} from "./features/shell.js";
import { stopAllUnitTimers } from "./features/unitQuiz.js";
import { wireSelectionCoach } from "./features/selectionCoach.js";
import { stopReadAloud } from "./features/readAloud.js";
import { cleanupTocDock } from "./features/tocDock.js";
import { wireSfxToggle } from "./features/celebration.js";
import { initStudyTimer } from "./features/studyTimer.js";
import { renderDashboard } from "./views/dashboard.js";
import { renderGraphView } from "./views/graph.js";
import { renderSkillsOverview } from "./views/skills.js";
import { renderDeadlinesPage } from "./views/deadlines.js";
import { renderCalendarPage } from "./views/calendar.js";
import { renderErrorLogPage } from "./views/errorLog.js";
import { renderRecapPage } from "./views/recap.js";
import { renderUsagePage } from "./views/usage.js";
import { renderObjectivePage } from "./views/objective.js";
import { renderModulePage } from "./views/module.js";
import { renderStudyNotesPage } from "./views/studyNotes.js";
import { openSearchModal, wireSearchModal, openSettingsModal } from "./views/modals.js";

function renderAll() {
  renderTopbarConfig();
  renderSidebar();
  renderBreadcrumbs();
  const { view, id } = state.route;
  if (view === "dashboard") renderDashboard();
  else if (view === "recap") renderRecapPage();
  else if (view === "deadlines") renderDeadlinesPage();
  else if (view === "calendar") renderCalendarPage();
  else if (view === "error-log") renderErrorLogPage();
  else if (view === "graph") renderGraphView();
  else if (view === "skills") renderSkillsOverview();
  else if (view === "usage") renderUsagePage();
  else if (view === "objective") renderObjectivePage(id);
  else if (view === "module") renderModulePage(id);
  else if (view === "study-notes") renderStudyNotesPage(id, state.route.anchor);
}

function handleRouteChange() {
  if (state.graphCleanup) {
    state.graphCleanup();
    state.graphCleanup = null;
  }
  stopAllUnitTimers();
  stopReadAloud();
  cleanupTocDock();

  const prevId = state.route.id;
  state.route = parseHash();
  if (state.route.id !== prevId) {
    state.fcIndex = 0;
    state.fcFlipped = false;
    state.fcFilter = "all";
    state.snFcIndex = 0;
    state.snFcFlipped = false;
    state.snFcModule = "all";
  }

  if (state.route.view === "objective") {
    const obj = state.curriculum.objectives.find((o) => o.id === state.route.id);
    if (obj) state.openGroups.add(obj.domain_id);
  } else if (state.route.view === "module") {
    const mod = state.curriculum.modules.find((m) => m.id === state.route.id);
    if (mod) {
      const lp = state.curriculum.learning_paths.find((l) => l.module_ids.includes(mod.id));
      if (lp) state.openGroups.add(lp.id);
      state.openModules.add(mod.id);
    }
  } else if (state.route.view === "graph" && state.route.id) {
    state.graphSelectedId = state.route.id;
  }

  renderAll();
  const scroller = document.getElementById("contentLayout");
  if (state.route.anchor && !(state.route.view === "study-notes" && state.route.anchor === "flashcards")) {
    requestAnimationFrame(() => {
      document.getElementById(state.route.anchor)?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  } else if (scroller && state.route.view !== "graph") {
    scroller.scrollTop = 0;
  }
}

function wireGlobalShortcuts() {
  window.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openSearchModal();
    } else if ((e.metaKey || e.ctrlKey) && e.key === "/") {
      e.preventDefault();
      openAskThreadModal({ freeChat: true, onUpdated: () => renderSidebar() });
    } else if (e.key === "Escape") {
      closeAllModals();
      if (state.graphLinkFromId) {
        state.graphLinkFromId = null;
        document.getElementById("graphLinkBanner")?.classList.add("hidden");
      }
    } else if (
      state.route.view === "study-notes" &&
      document.getElementById("snFlashcardEl") &&
      !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)
    ) {
      if (e.code === "Space") {
        e.preventDefault();
        document.getElementById("snFlashcardEl").click();
      } else if (e.key === "ArrowRight") {
        document.getElementById("snFcNextBtn")?.click();
      } else if (e.key === "ArrowLeft") {
        document.getElementById("snFcPrevBtn")?.click();
      }
    } else if (
      state.studioTab === "flashcards" &&
      state.route.view !== "graph" &&
      !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)
    ) {
      if (e.code === "Space" && document.getElementById("flashcardEl")) {
        e.preventDefault();
        document.getElementById("flashcardEl").click();
      } else if (e.key === "ArrowRight") {
        document.getElementById("fcNextBtn")?.click();
      } else if (e.key === "ArrowLeft") {
        document.getElementById("fcPrevBtn")?.click();
      }
    }
  });
  window.addEventListener("hashchange", handleRouteChange);
}

function syncEnvBadges() {
  const cfg = state.config;
  if (!cfg) return;
  const verEl = document.getElementById("workspaceVersionTag");
  if (verEl && cfg.version) verEl.textContent = `v${cfg.version}`;
  const localEl = document.getElementById("workspaceLocalBadge");
  if (localEl) localEl.classList.toggle("hidden", !cfg.is_local);
  const baseTitle = state.subject?.title || "study hub";
  document.title = cfg.is_local ? `[local] ${baseTitle}` : baseTitle;
}

function applySubjectTheme(subject) {
  if (!subject) return;
  document.title = state.config?.is_local ? `[local] ${subject.title || "study hub"}` : (subject.title || "study hub");
  const brandTitle = document.getElementById("workspaceBrandTitle");
  if (brandTitle) brandTitle.textContent = subject.title || subject.short_name || "study hub";
  const brandIcon = document.getElementById("workspaceBrandIcon");
  if (brandIcon && subject.icon) brandIcon.innerHTML = lucide(subject.icon, 15);
  if (subject.pace_target_sec) state.unitQuizTargetSec = Number(subject.pace_target_sec) || 90;
  if (subject.accent && /^#[0-9a-fA-F]{6}$/.test(subject.accent)) {
    const hex = subject.accent.slice(1);
    const r = parseInt(hex.slice(0, 2), 16);
    const g = parseInt(hex.slice(2, 4), 16);
    const b = parseInt(hex.slice(4, 6), 16);
    document.documentElement.style.setProperty("--accent", subject.accent);
    document.documentElement.style.setProperty("--accent-soft", `rgba(${r}, ${g}, ${b}, 0.14)`);
  }
}

async function bootstrap() {
  hydrateIcons(document);
  state.slug = getActiveSlug();
  registerAppHooks({
    renderAll,
    handleRouteChange,
    openSettings: openSettingsModal,
    openSearch: openSearchModal,
    openQuickChat: () => openAskThreadModal({ freeChat: true, onUpdated: () => renderSidebar() }),
  });
  wireModalGlobals();
  wireShellControls();
  wireSfxToggle();
  wireSearchModal();
  wireSelectionCoach();
  wireGlobalShortcuts();

  try {
    const [subject, curriculum, studyNotes, progress, config, usage] = await Promise.all([
      api("/api/subject"),
      api("/api/curriculum"),
      api("/api/study-notes").catch(() => ({ paths: [] })),
      api("/api/progress"),
      api("/api/config"),
      api("/api/usage"),
    ]);
    state.subject = subject;
    state.curriculum = curriculum;
    state.studyNotes = studyNotes?.paths ? studyNotes : { paths: [] };
    state.progress = progress;
    state.config = config;
    state.usage = usage;
    applySubjectTheme(subject);
    syncEnvBadges();
    initStudyTimer();
    if (curriculum.domains?.[0]?.id) state.openGroups.add(curriculum.domains[0].id);
    if (curriculum.learning_paths?.[0]?.id) state.openGroups.add(curriculum.learning_paths[0].id);
    handleRouteChange();
  } catch (err) {
    document.getElementById("pageContainer").innerHTML = `
      <div class="notion-callout callout-warning">
        <div class="callout-icon">${lucide("alert-triangle", 15)}</div>
        <div class="callout-body">
          <div class="callout-title">failed to load workspace</div>
          <p>${escapeHtml(err.message)}</p>
          <p><a href="/">return to all workspaces</a></p>
        </div>
      </div>`;
  }
}

bootstrap();
