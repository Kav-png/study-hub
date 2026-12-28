/* Reusable 3-mode AI study bar (summarise, key points, formulas & defs) for videos, individual units & full modules */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage, exportPrintablePdf } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { renderMath } from "../math.js";
import { renderMermaidCardHtml, renderMermaidInContainer } from "../mermaid.js";
import { renderMiniPlotCardHtml, renderMiniPlotsInContainer } from "../components/miniPlot.js";
import { renderSidebar } from "./shell.js";

const STUDY_MODES = [
  ["summary", "file-text", "summarise", "concise thesis & example"],
  ["key_points", "list-checks", "key points", "bulleted takeaways"],
  ["formulas", "sparkles", "formulas & defs", "cheat sheet to memorise"],
];

const STUDY_NOTE_MODES = [
  ["learn_mode", "lightbulb", "learn mode", "plain-english guide & math derivations"],
  ...STUDY_MODES,
  ["bullet_notes", "list", "bullet notes", "all paragraphs as concise bullets"],
  ["exam_notes", "clipboard-list", "exam notes", "low-fluff points & what it is"],
];

function formatStudyText(raw) {
  const normalized = String(raw || "")
    .replace(/(?<!\\)\$([A-Z][A-Z0-9_]{1,}(?:\s+[A-Z0-9_]{2,})*)\$/g, "`$1`")
    .replace(/\\\(([A-Z][A-Z0-9_]{1,}(?:\s+[A-Z0-9_]{2,})*)\\\)/g, "`$1`");
  const spans = [];
  let s = normalized.replace(/`([^`\n]+)`/g, (_, code) => {
    const idx = spans.length;
    spans.push(`<code>${escapeHtml(code)}</code>`);
    return `@@VS_CODE_${idx}@@`;
  });
  s = escapeHtml(s).replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
  return s.replace(/@@VS_CODE_(\d+)@@/g, (_, i) => spans[Number(i)] ?? "");
}

function parseMmSs(ts) {
  const parts = String(ts || "").trim().split(":").map(Number);
  if (parts.some((n) => Number.isNaN(n))) return null;
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  return null;
}

function renderNoteBodyHtml(mode, note, vidId = "") {
  if (mode === "summary") {
    return `
      ${note.headline ? `<div class="vid-note-headline">${formatStudyText(note.headline)}</div>` : ""}
      <p class="vid-note-text">${formatStudyText(note.summary || "")}</p>
      ${note.example ? `<div class="vid-note-example"><strong>example:</strong> ${formatStudyText(note.example)}</div>` : ""}`;
  }
  if (mode === "key_points") {
    return `
      <ul class="vid-kp-list">
        ${(note.points || [])
          .map((pt) => {
            const rawTag = pt.ts || pt.ref || "";
            const sec = pt.ts && vidId ? parseMmSs(pt.ts) : null;
            const tagHtml = rawTag
              ? sec !== null
                ? `<button type="button" class="transcript-ts transcript-seek-btn" data-seek-vid="${escapeHtml(vidId)}" data-seek-sec="${sec}">${escapeHtml(rawTag)}</button>`
                : `<span class="transcript-ts">${escapeHtml(rawTag)}</span>`
              : "";
            return `<li>${tagHtml}<div><strong>${formatStudyText(pt.title || "")}:</strong> ${formatStudyText(pt.detail || "")}</div></li>`;
          })
          .join("")}
      </ul>`;
  }
  if (mode === "bullet_notes") {
    return `
      <div class="bn-sections">
        ${(note.sections || [])
          .map(
            (sec) => `
            <div class="bn-section">
              <div class="bn-heading">${formatStudyText(sec.heading || "")}</div>
              <ul class="bn-list">
                ${(sec.bullets || [])
                  .map(
                    (b) => `
                    <li>
                      <span>${formatStudyText(b.point || "")}</span>
                      ${
                        b.subpoints?.length
                          ? `<ul class="bn-sublist">${b.subpoints.map((sp) => `<li>${formatStudyText(sp)}</li>`).join("")}</ul>`
                          : ""
                      }
                    </li>`
                  )
                  .join("")}
              </ul>
            </div>`
          )
          .join("")}
      </div>`;
  }
  if (mode === "learn_mode") {
    return `
      ${note.big_picture ? `<div class="learn-big-picture"><span class="exam-note-kicker">big picture:</span> ${formatStudyText(note.big_picture)}</div>` : ""}
      <div class="learn-lessons-list">
        ${(note.lessons || [])
          .map(
            (ls, idx) => `
            <div class="learn-lesson-card">
              <div class="learn-lesson-head">
                <span class="learn-lesson-num">${idx + 1}</span>
                <span class="learn-lesson-title">${formatStudyText(ls.bullet || "")}</span>
              </div>
              ${ls.plain_english ? `<p class="learn-lesson-text">${formatStudyText(ls.plain_english)}</p>` : ""}
              ${
                ls.derivation
                  ? `<div class="learn-lesson-deriv"><span class="exam-note-kicker">why / derivation:</span> <div class="learn-deriv-body">${formatStudyText(ls.derivation)}</div></div>`
                  : ""
              }
              ${ls.example ? `<div class="learn-lesson-example"><span class="exam-note-kicker">example:</span> ${formatStudyText(ls.example)}</div>` : ""}
              ${ls.mermaid ? renderMermaidCardHtml({ title: `${ls.bullet || "visual"}`, mermaid: ls.mermaid, caption: "" }) : ""}
              ${
                Array.isArray(ls.desmos_exprs) && ls.desmos_exprs.length
                  ? renderMiniPlotCardHtml({ title: ls.desmos_label || "interactive graph", exprs: ls.desmos_exprs })
                  : ""
              }
              ${ls.memory_hook ? `<div class="learn-lesson-hook">${lucide("lightbulb", 11)} <span>${formatStudyText(ls.memory_hook)}</span></div>` : ""}
            </div>`
          )
          .join("")}
      </div>`;
  }
  if (mode === "exam_notes") {
    return `
      <div class="exam-notes-grid">
        ${(note.sections || [])
          .map(
            (sec) => `
            <div class="exam-note-card">
              <div class="exam-note-topic">${formatStudyText(sec.topic || "")}</div>
              ${sec.what_it_is ? `<div class="exam-note-def"><span class="exam-note-kicker">what it is:</span> ${formatStudyText(sec.what_it_is)}</div>` : ""}
              ${
                sec.points?.length
                  ? `<ul class="exam-note-points">${sec.points.map((pt) => `<li>${formatStudyText(pt)}</li>`).join("")}</ul>`
                  : ""
              }
              ${sec.exam_trap ? `<div class="exam-note-trap"><span class="exam-note-kicker">watch out:</span> ${formatStudyText(sec.exam_trap)}</div>` : ""}
            </div>`
          )
          .join("")}
      </div>`;
  }
  return `
    <div class="vid-formula-grid">
      ${(note.items || [])
        .map(
          (it) => `
          <div class="ql-concept-card">
            <div class="ql-concept-term">${escapeHtml(it.name || "")}</div>
            ${it.formula ? `<div class="tb-formula-block">${escapeHtml(it.formula)}</div>` : ""}
            <div class="ql-concept-exp">${formatStudyText(it.meaning || "")}</div>
            ${it.memory_hook ? `<div class="ql-concept-tip">${formatStudyText(it.memory_hook)}</div>` : ""}
          </div>`
        )
        .join("")}
    </div>`;
}

export function renderVideoStudyBarHtml(videoKey, vidId, modId, unitId, videoTitle) {
  const saved = state.progress?.video_notes?.[videoKey] || {};
  const openMode = state.videoNoteOpen?.[videoKey] || null;
  const busyMode = state.busyVideoNote?.[videoKey] || null;

  const btnsHtml = STUDY_MODES.map(([mode, icon, label]) => {
    const isActive = openMode === mode;
    const isSaved = Boolean(saved[mode]);
    return `
      <button type="button" class="btn btn-sm ${isActive ? "btn-primary" : "btn-ghost"} vid-ai-btn ${isSaved ? "has-saved" : ""}"
        data-vid-ai="${escapeHtml(mode)}" data-vid-key="${escapeHtml(videoKey)}"
        data-vid-el="${escapeHtml(vidId)}" data-vid-mod="${escapeHtml(modId)}"
        data-vid-unit="${escapeHtml(unitId)}" data-vid-title="${escapeHtml(videoTitle)}">
        ${lucide(icon, 11)} <span>${label}</span>
      </button>`;
  }).join("");

  let panelHtml = "";
  if (busyMode) {
    const lbl = STUDY_NOTE_MODES.find((m) => m[0] === busyMode)?.[2] || busyMode;
    panelHtml = `
      <div class="vid-note-panel">
        <div class="inline-icon-row muted-text" style="font-size:12.5px;">
          ${lucide("sparkles", 13)} <span>generating ${escapeHtml(lbl)} from video transcript…</span>
        </div>
      </div>`;
  } else if (openMode && saved[openMode]) {
    const note = saved[openMode];
    panelHtml = `
      <div class="vid-note-panel">
        <div class="vid-note-head">
          <span class="weight-tag">${escapeHtml(STUDY_NOTE_MODES.find((m) => m[0] === openMode)?.[2] || openMode)} · ${escapeHtml(note.model || "gemini")}</span>
          <div class="inline-icon-row" style="gap:4px;">
            <button type="button" class="btn btn-sm btn-ghost" data-vid-regen="${escapeHtml(openMode)}" data-vid-key="${escapeHtml(videoKey)}"
              data-vid-el="${escapeHtml(vidId)}" data-vid-mod="${escapeHtml(modId)}" data-vid-unit="${escapeHtml(unitId)}" data-vid-title="${escapeHtml(videoTitle)}">
              ${lucide("rotate-ccw", 11)} regen
            </button>
            <button type="button" class="btn btn-sm btn-ghost" data-vid-close="${escapeHtml(videoKey)}">${lucide("x", 11)}</button>
          </div>
        </div>
        ${renderNoteBodyHtml(openMode, note, vidId)}
      </div>`;
  }

  return `
    <div class="vid-ai-wrap" data-vid-host="${escapeHtml(videoKey)}">
      <div class="vid-ai-bar">${btnsHtml}</div>
      ${panelHtml}
    </div>`;
}

export function wireVideoStudyInContainer(container, videoMetaLookup) {
  if (!state.videoNoteOpen) state.videoNoteOpen = {};
  if (!state.busyVideoNote) state.busyVideoNote = {};

  function rerender(videoKey, vidId, modId, unitId, videoTitle) {
    const host = container.querySelector(`[data-vid-host="${CSS.escape(videoKey)}"]`);
    if (!host) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = renderVideoStudyBarHtml(videoKey, vidId, modId, unitId, videoTitle);
    const next = tmp.firstElementChild;
    host.replaceWith(next);
    renderMath(next);
    bindInside(next);
  }

  async function runMode(videoKey, mode, vidId, modId, unitId, videoTitle) {
    if (state.busyVideoNote[videoKey]) return;
    state.busyVideoNote[videoKey] = mode;
    state.videoNoteOpen[videoKey] = mode;
    rerender(videoKey, vidId, modId, unitId, videoTitle);

    const meta = videoMetaLookup.get(videoKey) || {};
    try {
      const res = await api("/api/gemini/video-note", {
        method: "POST",
        body: JSON.stringify({
          video_key: videoKey,
          mode,
          module_id: modId,
          unit_id: unitId,
          video_title: videoTitle,
          unit_title: meta.unitTitle || "",
          transcript_text: meta.transcriptText || "",
          cues_snippet: meta.cuesSnippet || "",
        }),
      });
      state.progress = res.progress;
      refreshUsage(renderSidebar);
    } catch (err) {
      refreshUsage(renderSidebar);
      showToast(err.message);
      if (!state.progress?.video_notes?.[videoKey]?.[mode]) delete state.videoNoteOpen[videoKey];
    } finally {
      delete state.busyVideoNote[videoKey];
      rerender(videoKey, vidId, modId, unitId, videoTitle);
    }
  }

  function bindInside(scope) {
    scope.querySelectorAll("[data-vid-ai]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-vid-ai");
        const key = btn.getAttribute("data-vid-key");
        const vidId = btn.getAttribute("data-vid-el");
        const modId = btn.getAttribute("data-vid-mod");
        const unitId = btn.getAttribute("data-vid-unit");
        const title = btn.getAttribute("data-vid-title");
        if (state.progress?.video_notes?.[key]?.[mode]) {
          if (state.videoNoteOpen[key] === mode) delete state.videoNoteOpen[key];
          else state.videoNoteOpen[key] = mode;
          rerender(key, vidId, modId, unitId, title);
        } else {
          runMode(key, mode, vidId, modId, unitId, title);
        }
      });
    });

    scope.querySelectorAll("[data-vid-regen]").forEach((btn) => {
      btn.addEventListener("click", () => {
        runMode(
          btn.getAttribute("data-vid-key"),
          btn.getAttribute("data-vid-regen"),
          btn.getAttribute("data-vid-el"),
          btn.getAttribute("data-vid-mod"),
          btn.getAttribute("data-vid-unit"),
          btn.getAttribute("data-vid-title")
        );
      });
    });

    scope.querySelectorAll("[data-vid-close]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-vid-close");
        const host = container.querySelector(`[data-vid-host="${CSS.escape(key)}"]`);
        const refBtn = host?.querySelector("[data-vid-ai]");
        delete state.videoNoteOpen[key];
        if (refBtn) {
          rerender(key, refBtn.getAttribute("data-vid-el"), refBtn.getAttribute("data-vid-mod"), refBtn.getAttribute("data-vid-unit"), refBtn.getAttribute("data-vid-title"));
        }
      });
    });

    scope.querySelectorAll("[data-seek-vid]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const vid = document.getElementById(btn.getAttribute("data-seek-vid"));
        const sec = Number(btn.getAttribute("data-seek-sec") || 0);
        if (vid && typeof vid.play === "function") {
          vid.currentTime = sec;
          vid.play().catch(() => {});
          vid.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      });
    });
  }

  bindInside(container);
}

/* --- Reusable Study Tools Dropdown & Panel for Units & Whole Modules --- */

export function renderStudyNotePanelHtml({ scope = "unit", targetId, moduleId = "" }) {
  const noteKey = `${scope}:${targetId}`;
  const saved = state.progress?.study_notes?.[noteKey] || {};
  const openMode = state.studyNoteOpen?.[noteKey] || null;
  const busyMode = state.busyStudyNote?.[noteKey] || null;

  if (busyMode) {
    const lbl = STUDY_NOTE_MODES.find((m) => m[0] === busyMode)?.[2] || busyMode;
    const scopeTxt = scope === "module" ? "all units in this module" : "this unit";
    return `
      <div class="vid-note-panel" style="margin-bottom:12px;">
        <div class="inline-icon-row muted-text" style="font-size:12.5px;">
          ${lucide("sparkles", 13)} <span>generating ${escapeHtml(lbl)} for ${scopeTxt}…</span>
        </div>
      </div>`;
  }
  if (!openMode || !saved[openMode]) return "";
  const note = saved[openMode];
  return `
    <div class="vid-note-panel" style="margin-bottom:14px;">
      <div class="vid-note-head">
        <span class="weight-tag">${escapeHtml(scope === "module" ? "whole module" : "unit")} · ${escapeHtml(STUDY_NOTE_MODES.find((m) => m[0] === openMode)?.[2] || openMode)} · ${escapeHtml(note.model || "gemini")}</span>
        <div class="inline-icon-row" style="gap:4px;">
          <button type="button" class="btn btn-sm btn-ghost" data-sn-pdf="${escapeHtml(noteKey)}" title="save these notes as pdf">
            ${lucide("download", 11)} pdf
          </button>
          <button type="button" class="btn btn-sm btn-ghost" data-sn-regen="${escapeHtml(openMode)}"
            data-sn-scope="${escapeHtml(scope)}" data-sn-target="${escapeHtml(targetId)}"
            data-sn-mod="${escapeHtml(moduleId)}">
            ${lucide("rotate-ccw", 11)} regen
          </button>
          <button type="button" class="btn btn-sm btn-ghost" data-sn-close="${escapeHtml(noteKey)}">${lucide("x", 11)}</button>
        </div>
      </div>
      ${renderNoteBodyHtml(openMode, note)}
    </div>`;
}

export function renderStudyNotePanelHostHtml({ scope = "unit", targetId, moduleId = "" }) {
  const noteKey = `${scope}:${targetId}`;
  return `<div data-sn-host="${escapeHtml(noteKey)}" data-sn-scope="${escapeHtml(scope)}" data-sn-target="${escapeHtml(targetId)}" data-sn-mod="${escapeHtml(moduleId)}">${renderStudyNotePanelHtml({ scope, targetId, moduleId })}</div>`;
}

export function renderStudyToolsMenuHtml({ scope = "unit", targetId, moduleId = "", includeTextbook = false }) {
  const noteKey = `${scope}:${targetId}`;
  const saved = state.progress?.study_notes?.[noteKey] || {};
  const openMode = state.studyNoteOpen?.[noteKey] || null;
  const hasTb = Boolean(includeTextbook && state.progress?.textbooks?.[targetId]);
  const tbOpen = Boolean(includeTextbook && state.textbookOpen?.has(targetId));
  const anyOpen = Boolean(openMode || tbOpen);

  const tbItemHtml = includeTextbook
    ? `<button type="button" class="ai-menu-item ${tbOpen ? "is-active" : ""}" data-tb-trigger="${escapeHtml(targetId)}" data-tb-mod="${escapeHtml(moduleId)}" data-ai-menu-close>
         <span class="ai-menu-ico">${lucide("book-open", 13)}</span>
         <div class="ai-menu-copy">
           <span class="ai-menu-title">${hasTb && tbOpen ? "hide textbook" : "textbook notes"}</span>
           <div class="ai-menu-sub">full walkthrough &amp; worked examples</div>
         </div>
         ${hasTb ? '<span class="ai-menu-dot" title="saved"></span>' : ""}
       </button>
       <div class="ai-menu-sep"></div>`
    : "";

  const modeItemsHtml = STUDY_NOTE_MODES.map(([mode, icon, modeLabel, hint]) => {
    const isSaved = Boolean(saved[mode]);
    const isActive = openMode === mode;
    return `
      <button type="button" class="ai-menu-item ${isActive ? "is-active" : ""}"
        data-sn-mode="${escapeHtml(mode)}" data-sn-scope="${escapeHtml(scope)}"
        data-sn-target="${escapeHtml(targetId)}" data-sn-mod="${escapeHtml(moduleId)}" data-ai-menu-close>
        <span class="ai-menu-ico">${lucide(icon, 13)}</span>
        <div class="ai-menu-copy">
          <span class="ai-menu-title">${escapeHtml(modeLabel)}</span>
          <div class="ai-menu-sub">${escapeHtml(hint)}</div>
        </div>
        ${isSaved ? '<span class="ai-menu-dot" title="saved"></span>' : ""}
      </button>`;
  }).join("");

  const hasNlmLink = Boolean(state.progress?.notebooklm_links?.[`${scope}:${targetId}`]);
  const pdfItemHtml =
    scope === "unit"
      ? `<button type="button" class="ai-menu-item" data-unit-pdf="${escapeHtml(targetId)}" data-ai-menu-close>
           <span class="ai-menu-ico">${lucide("download", 13)}</span>
           <div class="ai-menu-copy">
             <span class="ai-menu-title">download pdf</span>
             <div class="ai-menu-sub">save this unit for offline reading</div>
           </div>
         </button>`
      : "";
  const nlmItemHtml = `
    <div class="ai-menu-sep"></div>
    ${pdfItemHtml}
    <button type="button" class="ai-menu-item" data-nlm-export="${escapeHtml(scope)}"
      data-nlm-target="${escapeHtml(targetId)}" data-nlm-mod="${escapeHtml(moduleId)}"
      data-nlm-title="${escapeHtml(scope === "module" ? "whole module" : "unit")}" data-ai-menu-close>
      <span class="ai-menu-ico">${lucide("book-marked", 13)}</span>
      <div class="ai-menu-copy">
        <span class="ai-menu-title">notebooklm pack</span>
        <div class="ai-menu-sub">export .md transcripts, slides &amp; notes</div>
      </div>
      ${hasNlmLink ? '<span class="ai-menu-dot" title="notebook linked"></span>' : ""}
    </button>`;

  return `
    <div class="ai-menu-wrap" data-ai-menu="${escapeHtml(noteKey)}">
      <button type="button" class="btn btn-sm ${scope === "unit" ? "btn-ghost" : ""} ai-menu-trigger ${anyOpen ? "btn-primary" : ""}"
        aria-haspopup="menu" aria-expanded="false" title="textbook notes, summarise, key points, bullet notes, formulas, pdf &amp; notebooklm">
        ${lucide("layers", 12)} <span>more</span> ${lucide("chevron-down", 11)}
      </button>
      <div class="ai-menu-popover hidden" role="menu">
        ${tbItemHtml}
        ${modeItemsHtml}
        ${nlmItemHtml}
      </div>
    </div>`;
}

export function renderStudyNoteBarHtml({ scope = "unit", targetId, moduleId = "" }) {
  return renderStudyNotePanelHostHtml({ scope, targetId, moduleId });
}

let aiMenuGlobalBound = false;

function closeAllAiMenus(exceptWrap = null) {
  document.querySelectorAll(".ai-menu-wrap").forEach((w) => {
    if (w === exceptWrap) return;
    w.querySelector(".ai-menu-popover")?.classList.add("hidden");
    w.querySelector(".ai-menu-trigger")?.setAttribute("aria-expanded", "false");
  });
}

export function wireStudyNotesInContainer(container) {
  if (!state.studyNoteOpen) state.studyNoteOpen = {};
  if (!state.busyStudyNote) state.busyStudyNote = {};

  if (!aiMenuGlobalBound) {
    aiMenuGlobalBound = true;
    document.addEventListener("click", (e) => {
      if (!e.target?.closest?.(".ai-menu-wrap")) closeAllAiMenus();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeAllAiMenus();
    });
  }

  function syncMenuState(scope, targetId) {
    const noteKey = `${scope}:${targetId}`;
    const wrap = container.querySelector(`.ai-menu-wrap[data-ai-menu="${CSS.escape(noteKey)}"]`);
    if (!wrap) return;
    const saved = state.progress?.study_notes?.[noteKey] || {};
    const openMode = state.studyNoteOpen?.[noteKey] || null;
    const tbOpen = Boolean(state.textbookOpen?.has(targetId));
    wrap.querySelector(".ai-menu-trigger")?.classList.toggle("btn-primary", Boolean(openMode || tbOpen));
    wrap.querySelectorAll("[data-sn-mode]").forEach((btn) => {
      const m = btn.getAttribute("data-sn-mode");
      btn.classList.toggle("is-active", openMode === m);
      if (saved[m] && !btn.querySelector(".ai-menu-dot")) {
        btn.insertAdjacentHTML("beforeend", '<span class="ai-menu-dot" title="saved"></span>');
      }
    });
  }

  function rerender(scope, targetId, moduleId) {
    const noteKey = `${scope}:${targetId}`;
    const host = container.querySelector(`[data-sn-host="${CSS.escape(noteKey)}"]`);
    if (!host) return;
    host.innerHTML = renderStudyNotePanelHtml({ scope, targetId, moduleId });
    renderMath(host);
    renderMermaidInContainer(host);
    renderMiniPlotsInContainer(host);
    bindPanelActions(host);
    syncMenuState(scope, targetId);
  }

  async function runMode(scope, targetId, moduleId, mode) {
    const noteKey = `${scope}:${targetId}`;
    if (state.busyStudyNote[noteKey]) return;
    state.busyStudyNote[noteKey] = mode;
    state.studyNoteOpen[noteKey] = mode;
    rerender(scope, targetId, moduleId);

    try {
      const res = await api("/api/gemini/study-note", {
        method: "POST",
        body: JSON.stringify({ scope, target_id: targetId, module_id: moduleId, mode }),
      });
      state.progress = res.progress;
      refreshUsage(renderSidebar);
    } catch (err) {
      refreshUsage(renderSidebar);
      showToast(err.message);
      if (!state.progress?.study_notes?.[noteKey]?.[mode]) delete state.studyNoteOpen[noteKey];
    } finally {
      delete state.busyStudyNote[noteKey];
      rerender(scope, targetId, moduleId);
    }
  }

  function bindPanelActions(scopeEl) {
    scopeEl.querySelectorAll("[data-sn-regen]").forEach((btn) => {
      btn.addEventListener("click", () => {
        runMode(
          btn.getAttribute("data-sn-scope"),
          btn.getAttribute("data-sn-target"),
          btn.getAttribute("data-sn-mod") || "",
          btn.getAttribute("data-sn-regen")
        );
      });
    });

    scopeEl.querySelectorAll("[data-sn-pdf]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const panel = btn.closest(".vid-note-panel");
        exportPrintablePdf({
          title: "study notes",
          htmlBody: panel ? panel.outerHTML : scopeEl.innerHTML,
          filename: "study-notes.pdf",
          onDesktopPrint: () => {
            if (!panel) return window.print();
            document.body.classList.add("print-only-panel");
            panel.classList.add("is-print-target");
            const cleanup = () => {
              document.body.classList.remove("print-only-panel");
              panel.classList.remove("is-print-target");
              window.removeEventListener("afterprint", cleanup);
            };
            window.addEventListener("afterprint", cleanup);
            window.print();
            setTimeout(cleanup, 1500);
          },
        });
      });
    });

    scopeEl.querySelectorAll("[data-sn-close]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const noteKey = btn.getAttribute("data-sn-close");
        const host = container.querySelector(`[data-sn-host="${CSS.escape(noteKey)}"]`);
        delete state.studyNoteOpen[noteKey];
        if (host) {
          rerender(
            host.getAttribute("data-sn-scope"),
            host.getAttribute("data-sn-target"),
            host.getAttribute("data-sn-mod") || ""
          );
        }
      });
    });
  }

  container.querySelectorAll(".ai-menu-wrap").forEach((wrap) => {
    const trigger = wrap.querySelector(".ai-menu-trigger");
    const pop = wrap.querySelector(".ai-menu-popover");
    if (!trigger || !pop) return;
    trigger.addEventListener("click", (e) => {
      e.stopPropagation();
      const willOpen = pop.classList.contains("hidden");
      closeAllAiMenus(wrap);
      pop.classList.toggle("hidden", !willOpen);
      trigger.setAttribute("aria-expanded", String(willOpen));
    });
    wrap.querySelectorAll("[data-ai-menu-close]").forEach((item) => {
      item.addEventListener("click", () => {
        pop.classList.add("hidden");
        trigger.setAttribute("aria-expanded", "false");
      });
    });
  });

  container.querySelectorAll("[data-sn-mode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-sn-mode");
      const sc = btn.getAttribute("data-sn-scope");
      const targetId = btn.getAttribute("data-sn-target");
      const modId = btn.getAttribute("data-sn-mod") || "";
      const noteKey = `${sc}:${targetId}`;
      if (state.progress?.study_notes?.[noteKey]?.[mode]) {
        if (state.studyNoteOpen[noteKey] === mode) delete state.studyNoteOpen[noteKey];
        else state.studyNoteOpen[noteKey] = mode;
        rerender(sc, targetId, modId);
      } else {
        runMode(sc, targetId, modId, mode);
      }
    });
  });

  renderMermaidInContainer(container);
  renderMiniPlotsInContainer(container);
  bindPanelActions(container);
}
