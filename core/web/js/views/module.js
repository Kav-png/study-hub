/* Learning Module Page View */

import { lucide, hydrateIcons } from "../icons.js";
import { state } from "../state.js";
import { api, recordReread, exportPrintablePdf } from "../api.js";
import { getConceptsForItem, getItemDecay, isEligibleContentUnit, decayPillHtml, decayStatusBadgeHtml, scoreBreakdownBadgeHtml } from "../domain.js";
import { escapeHtml, showToast, renderPageHeader, renderPropsTable, renderPageFooterNav } from "../components/ui.js";
import { openLightbox } from "../components/modal.js";
import { appHooks, navigate, renderSidebar } from "../features/shell.js";
import { renderQuickLearnSheetHtml, wireQuickLearnInContainer } from "../features/quickLearn.js";
import { renderUnitQuizHtml, wireAllUnitQuizzes } from "../features/unitQuiz.js";
import { renderUnitChallengeBarHtml, wireUnitChallenges } from "../features/unitChallenge.js";
import { renderModuleChecklistHtml, wireModuleChecklist } from "../features/moduleChecklist.js";
import { applyModuleTextHighlights, openHighlightsModal } from "../features/highlights.js";
import { renderAssessmentStudioHtml, wireAssessmentStudio, wireNotesAutosave } from "../features/studio.js";
import { renderSourceMaterialsHtml, wireSourceMaterials } from "../features/sourceMaterials.js";
import { celebrateCompletion } from "../features/celebration.js";
import { readUnit, readTopic, syncReadButtons } from "../features/readAloud.js";
import { mountModuleToc, syncTocReadState } from "../features/tocDock.js";
import { renderTextbookSheetHtml, wireTextbookInContainer } from "../features/textbook.js";
import { renderMindmapPanelHtml, wireMindmapInContainer } from "../features/mindmap.js";
import { renderVideoStudyBarHtml, wireVideoStudyInContainer, renderStudyToolsMenuHtml, renderStudyNotePanelHostHtml, wireStudyNotesInContainer } from "../features/videoStudy.js";
import { renderVoiceReflectDockHtml, wireVoiceReflectDock } from "../features/voiceReflect.js";
import { wireNotebookLmTriggers } from "../features/notebooklm.js";
import { renderProblemList } from "../components/problem.js";
import { renderMath } from "../math.js";
import { refreshUsage } from "../api.js";

function renderUnitMediaHtml(item, keyPrefix = "", { modId = "", unitId = "", unitTitle = "", videoMetaLookup = null } = {}) {
  const videos = item.videos || [];
  const slides = item.slides || [];
  if (!videos.length && !slides.length) return "";
  const idBase = keyPrefix || item.id || "sec";

  const videosHtml = videos
    .map((v, vi) => {
      const vidId = `vid-${idBase}-${vi}`;
      const videoKey = `${idBase}-v${vi}`;
      const videoSrc = v.local_video || v.mp4_url || "";
      const playerHtml = videoSrc
        ? `<video id="${escapeHtml(vidId)}" class="unit-video-el" controls preload="metadata" src="${escapeHtml(videoSrc)}"></video>`
        : v.youtube_id
        ? `<div class="unit-video-embed"><iframe src="https://www.youtube.com/embed/${escapeHtml(v.youtube_id)}" title="${escapeHtml(v.title || "lecture video")}" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen loading="lazy"></iframe></div>`
        : "";
      const linkBtn = v.youtube_url
        ? `<a href="${escapeHtml(v.youtube_url)}" target="_blank" rel="noopener" class="btn btn-sm btn-ghost">youtube ${lucide("external-link", 11)}</a>`
        : v.mp4_url
        ? `<a href="${escapeHtml(v.mp4_url)}" target="_blank" rel="noopener" class="btn btn-sm btn-ghost">mp4 ${lucide("external-link", 11)}</a>`
        : "";
      const cues = v.transcript_cues || [];
      const hasTranscript = cues.length > 0 || Boolean(v.transcript_text);
      if (hasTranscript && videoMetaLookup) {
        videoMetaLookup.set(videoKey, {
          unitTitle,
          transcriptText: (v.transcript_text || "").slice(0, 11000),
          cuesSnippet: cues.slice(0, 220).map((c) => `[${c.ts_label || ""}] ${c.text || ""}`).join("\n").slice(0, 11000),
        });
      }
      const aiBarHtml = hasTranscript
        ? renderVideoStudyBarHtml(videoKey, vidId, modId, unitId, v.title || item.title || `lecture video ${vi + 1}`)
        : "";
      const transcriptHtml = cues.length
        ? `<details class="unit-transcript-details">
            <summary>${lucide("scroll-text", 12)} transcript (${cues.length} cues — click timestamp to seek)</summary>
            <div class="unit-transcript-list">
              ${cues
                .map((c) => {
                  const sec = Math.floor(c.start || 0);
                  const tsTag = videoSrc
                    ? `<button type="button" class="transcript-ts transcript-seek-btn" data-seek-vid="${escapeHtml(vidId)}" data-seek-sec="${sec}">${escapeHtml(c.ts_label || "")}</button>`
                    : v.youtube_id
                    ? `<a href="https://www.youtube.com/watch?v=${escapeHtml(v.youtube_id)}&t=${sec}s" target="_blank" rel="noopener" class="transcript-ts">${escapeHtml(c.ts_label || "")}</a>`
                    : `<span class="transcript-ts">${escapeHtml(c.ts_label || "")}</span>`;
                  return `<div class="transcript-cue">${tsTag}<span>${escapeHtml(c.text || "")}</span></div>`;
                })
                .join("")}
            </div>
          </details>`
        : "";

      const nlmVidBtn = hasTranscript
        ? `<button type="button" class="btn btn-sm btn-ghost" data-nlm-export="video" data-nlm-mod="${escapeHtml(modId)}" data-nlm-unit="${escapeHtml(unitId)}" data-nlm-vtitle="${escapeHtml(v.title || "")}" data-nlm-vidx="${vi}" data-nlm-title="${escapeHtml(v.title || `lecture video ${vi + 1}`)}" title="export this video's transcript as a notebooklm source">${lucide("book-marked", 11)} notebooklm</button>`
        : "";
      return `
        <div class="unit-media-card">
          <div class="unit-media-head">
            <span class="inline-icon-row">${lucide("play", 13)} <strong>${escapeHtml(v.title || `lecture video ${vi + 1}`)}</strong></span>
            <span class="inline-icon-row" style="gap:4px;">${nlmVidBtn}${linkBtn}</span>
          </div>
          ${playerHtml}
          ${aiBarHtml}
          ${transcriptHtml}
        </div>`;
    })
    .join("");

  const slidesHtml = slides
    .map((s) => {
      const pages = s.pages || [];
      return `
        <div class="unit-media-card">
          <div class="unit-media-head">
            <span class="inline-icon-row">${lucide("layers", 13)} <strong>${escapeHtml(s.label || s.filename || "lecture slides")}</strong> <span class="weight-tag">${pages.length} slides</span></span>
            ${s.source_url ? `<a href="${escapeHtml(s.source_url)}" target="_blank" rel="noopener" class="btn btn-sm btn-ghost">pdf ${lucide("external-link", 11)}</a>` : ""}
          </div>
          ${
            pages.length
              ? `<div class="slide-thumb-strip">
                  ${pages
                    .map(
                      (pg) => `
                      <figure class="slide-thumb-item">
                        <img src="${escapeHtml(pg.image)}" alt="slide ${pg.page}: ${escapeHtml(pg.title || "")}" class="zoomable-img slide-thumb-img" loading="lazy" />
                        <figcaption>p.${pg.page}</figcaption>
                      </figure>`
                    )
                    .join("")}
                </div>`
              : ""
          }
        </div>`;
    })
    .join("");

  return `<div class="unit-media-wrap">${videosHtml}${slidesHtml}</div>`;
}

function wireMarkdownInteractions(container) {
  container.querySelectorAll("[data-copy-code]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const code = btn.closest(".code-block")?.querySelector("code")?.textContent || "";
      await navigator.clipboard.writeText(code);
      btn.textContent = "copied";
      setTimeout(() => (btn.textContent = "copy"), 1500);
    });
  });

  container.querySelectorAll(".zoomable-img").forEach((img) => {
    img.addEventListener("click", () => openLightbox(img.src, img.alt || ""));
  });

  container.querySelectorAll("[data-seek-vid]").forEach((btn) => {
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

export function renderModulePage(modId) {
  const mod = state.curriculum.modules.find((m) => m.id === modId);
  if (!mod) return navigate("#dashboard");

  const domain = state.curriculum.domains.find((d) => d.id === mod.domain_id);
  const linkedObjs = mod.linked_objective_ids
    .map((oid) => state.curriculum.objectives.find((o) => o.id === oid))
    .filter(Boolean);
  const readUnits = state.progress.read_units || {};
  const readCount = mod.units.filter((u) => readUnits[u.id]).length;
  const noteVal = state.progress.notes?.[mod.id] || "";
  const concepts = getConceptsForItem(mod.title, mod.units.map((u) => u.title).join(" "));
  const dec = getItemDecay(mod.id);
  const modHighlights = state.progress.text_highlights?.[mod.id] || [];

  const idx = state.curriculum.modules.findIndex((m) => m.id === mod.id);
  const prevMod = idx > 0 ? state.curriculum.modules[idx - 1] : null;
  const nextMod = idx < state.curriculum.modules.length - 1 ? state.curriculum.modules[idx + 1] : null;

  const videoMetaLookup = new Map();
  const checkedSkills = state.progress.checked_skills || {};
  const modErrors = (state.progress.error_log || []).filter((e) => e.module_id === mod.id && !e.resolved);
  const snPath = (state.studyNotes?.paths || []).find((p) => (p.modules || []).some((m) => m.module_id === mod.id));
  const page = document.getElementById("pageContainer");
  page.innerHTML = `
    ${renderPageHeader({ icon: mod.icon, title: `${String(mod.index).padStart(2, "0")}. ${mod.title}` })}

    ${renderPropsTable([
      {
        icon: "book-open",
        key: "path",
        valueHtml: `<span>${escapeHtml(mod.learning_path_title)}</span>${domain ? `<span class="domain-weight-badge">${escapeHtml(domain.code)} · ${escapeHtml(domain.weight_label)}</span>` : ""}`,
      },
      mod.estimated_time
        ? {
            icon: "clock",
            key: "est. time",
            valueHtml: `<span class="weight-tag">${escapeHtml(mod.estimated_time)}</span>`,
          }
        : null,
      {
        icon: "target",
        key: "objectives",
        valueHtml: linkedObjs.length
          ? linkedObjs.map((o) => `<a href="#objective/${o.id}" class="tag-chip">${lucide("target", 12)} ${escapeHtml(o.title)}</a>`).join("")
          : `<span style="color:var(--text-muted)">foundational for ${escapeHtml(domain?.title || state.subject?.short_name || "this track")}</span>`,
      },
      concepts.length
        ? {
            icon: "tag",
            key: "concepts",
            valueHtml: concepts.map((c) => `<a href="#graph/${c.id}" class="tag-chip">#${escapeHtml(c.label)}</a>`).join(""),
          }
        : null,
      {
        icon: "trophy",
        key: "progress",
        valueHtml: `
          <span id="moduleReadCount">${readCount}/${mod.units.length} units</span>
          <span id="moduleScoreSlot" class="inline-icon-row" style="gap:6px;flex-wrap:wrap;">
            ${decayPillHtml(dec)}
            ${scoreBreakdownBadgeHtml(dec)}
            ${decayStatusBadgeHtml(dec)}
          </span>
          ${dec.effective !== null ? `<button type="button" class="btn btn-sm" id="markRereadBtn" title="log that you re-read this module to recover decayed retention">${lucide("rotate-ccw", 12)} i re-read this</button>` : ""}
          ${mod.url ? `<a href="${mod.url}" target="_blank" rel="noopener" class="btn btn-sm btn-ghost">source ${lucide("external-link", 11)}</a>` : ""}`,
      },
    ])}

    <div class="module-tools-bar" role="toolbar" aria-label="module study tools">
      ${
        snPath
          ? `<a href="#study-notes/${escapeHtml(snPath.id)}/sn-${escapeHtml(mod.id)}" class="btn btn-sm btn-primary" title="open distilled must-know study notes, layman diagrams &amp; flashcards">
              ${lucide("book-marked", 12)} <span>essential notes</span>
            </a>`
          : ""
      }
      <button type="button" id="readTopicBtn" class="btn btn-sm" title="read this topic aloud with live boxed focus (free browser speech, no ai credits)">
        ${lucide("audio-lines", 12)} <span>read topic</span>
      </button>
      <button type="button" class="btn btn-sm" data-ql-trigger="module" data-ql-id="${mod.id}">
        ${lucide("sparkles", 12)} <span>${state.progress.quick_learns?.[mod.id] ? (state.quickLearnOpen.has(mod.id) ? "hide quick learn" : "quick learn") : "quick learn topic"}</span>
      </button>
      <button type="button" class="btn btn-sm ${state.mindmapOpen?.has(mod.id) ? "btn-primary" : ""}" data-mm-trigger="${mod.id}" title="interactive notebooklm-style mindmap across all units">
        ${lucide("git-branch", 12)} <span>${state.progress.mindmaps?.[mod.id] ? (state.mindmapOpen?.has(mod.id) ? "hide mindmap" : "mindmap") : "mindmap"}</span>
      </button>
      ${renderStudyToolsMenuHtml({ scope: "module", targetId: mod.id, moduleId: mod.id })}
      <button type="button" id="openHighlightsBtn" class="btn btn-sm ${modHighlights.length ? "btn-primary" : ""}" title="view all highlighted text &amp; context blocks">
        ${lucide("bookmark", 12)} <span>highlights (${modHighlights.length})</span>
      </button>
      <button type="button" id="exportPdfBtn" class="btn btn-sm" title="save module as pdf for offline reading">
        ${lucide("download", 12)} <span>export pdf</span>
      </button>
      <a href="#module/${mod.id}/sec-sources" class="btn btn-sm" title="upload notes or paste excerpts and generate custom mcqs">${lucide("file-text", 12)} <span>upload notes &amp; gen qs</span></a>
      <a href="#module/${mod.id}/sec-master-checklist" class="btn btn-sm" title="combined learning-objective checklist across all units">${lucide("list-checks", 12)} <span>master checklist</span></a>
      <a href="#module/${mod.id}/assessment-studio" class="btn btn-sm">${lucide("list-checks", 12)} mcqs & flashcards</a>
      <a href="#graph/${mod.id}" class="btn btn-sm">${lucide("share-2", 12)} open in graph</a>
    </div>

    ${renderStudyNotePanelHostHtml({ scope: "module", targetId: mod.id, moduleId: mod.id })}

    <div data-ql-host="${mod.id}" data-ql-scope="module">${renderQuickLearnSheetHtml("module", mod.id, "")}</div>
    <div data-mm-host="${mod.id}">${renderMindmapPanelHtml(mod.id)}</div>
    <div id="sec-master-checklist" data-mod-checklist-host="${mod.id}">${renderModuleChecklistHtml(mod)}</div>

    ${mod.units
      .map((u) => {
        const isRead = Boolean(readUnits[u.id]);
        const isContent = isEligibleContentUnit(u);
        const bodyHtml =
          u.is_quiz && mod.quiz_questions?.length
            ? `<p class="muted-text">all ${mod.quiz_questions.length} knowledge check questions are loaded as an interactive quiz in the <a href="#module/${mod.id}/assessment-studio">practice & mastery studio</a> below.</p>`
            : u.html;

        return `
          <section id="${u.id}" class="unit-section" data-unit-index="${u.index}" data-unit-title="${escapeHtml(u.title)}" data-is-content="${isContent ? "1" : "0"}">
            <div class="unit-header">
              <div>
                <span class="unit-badge">unit ${u.index} of ${mod.units.length}</span>
                <h2 class="unit-header-title">${escapeHtml(u.title)}</h2>
              </div>
              <div class="unit-controls">
                ${(() => {
                  const uHlCount = modHighlights.filter((h) => h.unit_id === u.id).length;
                  return `<button type="button" class="btn btn-sm btn-ghost ${uHlCount ? "" : "hidden"}" data-unit-hl-btn="${u.id}" title="view highlighted text &amp; context blocks in this unit">${lucide("bookmark", 11)} <span>${uHlCount} ${uHlCount === 1 ? "highlight" : "highlights"}</span></button>`;
                })()}
                <button type="button" class="btn btn-sm btn-ghost icon-btn-sm" data-tts-unit="${u.id}" title="read this unit aloud with boxed progression (free browser speech)" aria-label="read aloud">
                  ${lucide("volume-2", 13)}
                </button>
                ${
                  isContent
                    ? `<button type="button" class="btn btn-sm btn-ghost ${state.studyNoteOpen?.[`unit:${u.id}`] === "learn_mode" ? "btn-primary" : ""}" data-sn-mode="learn_mode" data-sn-scope="unit" data-sn-target="${u.id}" data-sn-mod="${mod.id}" title="tutor walkthrough: explains every bullet in plain english with math derivations, examples & memory hooks">
                        ${lucide("lightbulb", 12)} <span>learn</span>
                      </button>`
                    : ""
                }
                ${
                  isContent
                    ? `<button type="button" class="btn btn-sm btn-ghost" data-unit-easy-qs="${u.id}" title="convert this entire unit into easy recall questions (up to 20) so you can learn by answering">
                        ${lucide("list-checks", 12)} <span>easy qs</span>
                      </button>`
                    : ""
                }
                ${
                  isContent
                    ? `<button type="button" class="btn btn-sm btn-ghost" data-ql-trigger="unit" data-ql-id="${u.id}" data-ql-mod="${mod.id}" title="generate or view quick learn summary for this unit">
                        ${lucide("sparkles", 12)} <span>${state.progress.quick_learns?.[u.id] ? (state.quickLearnOpen.has(u.id) ? "hide summary" : "quick learn") : "quick learn"}</span>
                      </button>`
                    : ""
                }
                ${!u.is_quiz ? renderStudyToolsMenuHtml({ scope: "unit", targetId: u.id, moduleId: mod.id, includeTextbook: isContent }) : ""}
                ${
                  u.kaplan_url || u.garp_url
                    ? `${u.kaplan_url ? `<a href="${escapeHtml(u.kaplan_url)}" target="_blank" rel="noopener" class="btn btn-sm btn-ghost" title="open on kaplanlearn">kaplan ${lucide("external-link", 11)}</a>` : ""}${u.garp_url ? `<a href="${escapeHtml(u.garp_url)}" target="_blank" rel="noopener" class="btn btn-sm btn-ghost" title="open on garp learning">garp ${lucide("external-link", 11)}</a>` : ""}`
                    : u.url
                    ? `<a href="${u.url}" target="_blank" rel="noopener" class="btn btn-sm btn-ghost">source ${lucide("external-link", 11)}</a>`
                    : ""
                }
              </div>
            </div>
            ${isContent ? renderUnitChallengeBarHtml(u) : ""}
            ${!u.is_quiz ? renderStudyNotePanelHostHtml({ scope: "unit", targetId: u.id, moduleId: mod.id }) : ""}
            ${isContent ? `<div data-ql-host="${u.id}" data-ql-scope="unit" data-ql-mod="${mod.id}">${renderQuickLearnSheetHtml("unit", u.id, mod.id)}</div>` : ""}
            ${isContent ? `<div data-tb-host="${u.id}">${renderTextbookSheetHtml(u.id, mod.id)}</div>` : ""}
            ${
              Array.isArray(u.lo_items) && u.lo_items.length
                ? (() => {
                    const doneLo = u.lo_items.filter((lo) => checkedSkills[lo.skill_key]).length;
                    return `
                      <div class="lo-checklist-wrap" data-lo-wrap="${escapeHtml(u.id)}">
                        <div class="lo-checklist-head">
                          <span class="inline-icon-row">${lucide("target", 13)} <strong>official learning objectives</strong></span>
                          <span class="weight-tag lo-checklist-count" data-lo-count="${escapeHtml(u.id)}">${doneLo}/${u.lo_items.length}</span>
                        </div>
                        <div class="lo-checklist-items">
                          ${u.lo_items
                            .map((lo) => {
                              const isChecked = Boolean(checkedSkills[lo.skill_key]);
                              const verb = String(lo.verb || "explain").toLowerCase();
                              return `
                                <label class="skill-todo lo-todo ${isChecked ? "done" : ""}">
                                  <input type="checkbox" data-lo-skill-key="${escapeHtml(lo.skill_key)}" data-lo-unit="${escapeHtml(u.id)}" ${isChecked ? "checked" : ""} />
                                  <span class="lo-verb-tag lo-verb-${escapeHtml(verb)}">${escapeHtml(verb)}</span>
                                  <span class="lo-item-text">${escapeHtml(lo.text)}</span>
                                </label>`;
                            })
                            .join("")}
                        </div>
                      </div>`;
                  })()
                : ""
            }
            ${
              u.sections?.length
                ? `<div class="lesson-steps">
                    ${u.sections
                      .map(
                        (sec, si) => `
                        <div class="lesson-step" id="${escapeHtml(sec.id || `${u.id}-step-${si + 1}`)}">
                          ${sec.title ? `<div class="md-body"><h3 id="${escapeHtml(sec.id || `${u.id}-step-${si + 1}`)}-h">${escapeHtml(sec.title)}</h3></div>` : ""}
                          ${renderUnitMediaHtml(sec, sec.id || `${u.id}-s${si}`, { modId: mod.id, unitId: u.id, unitTitle: u.title, videoMetaLookup })}
                          ${sec.html ? `<div class="md-body">${sec.html}</div>` : ""}
                          ${sec.problems?.length ? `<div class="unit-problems-wrap"><div class="unit-problems-subhead">${lucide("list-checks", 13)} check your understanding (${sec.problems.length})</div><div data-sec-problems-host="${escapeHtml(sec.id || `${u.id}-s${si}`)}"></div></div>` : ""}
                        </div>`
                      )
                      .join("")}
                  </div>`
                : `${renderUnitMediaHtml(u, u.id, { modId: mod.id, unitId: u.id, unitTitle: u.title, videoMetaLookup })}
                   <div class="md-body">${bodyHtml}</div>
                   ${u.problems?.length ? `<div class="unit-problems-wrap"><h3 class="unit-problems-title">${lucide("list-checks", 14)} course problems (${u.problems.length})</h3><div data-unit-problems-host="${u.id}"></div></div>` : ""}`
            }
            ${isContent ? `<div class="unit-quiz-wrap" data-unit-quiz-host="${u.id}">${renderUnitQuizHtml(mod, u)}</div>` : ""}
            <div class="unit-footer">
              <span class="unit-footer-meta">unit ${u.index} of ${mod.units.length}</span>
              <label class="read-checkbox-label ${isRead ? "checked" : ""}">
                <input type="checkbox" data-unit-read="${u.id}" ${isRead ? "checked" : ""} />
                <span>${isRead ? "read" : "mark read"}</span>
              </label>
            </div>
          </section>`;
      })
      .join("")}

    <div id="sec-sources" data-sources-host="${mod.id}">${renderSourceMaterialsHtml(mod.id, mod)}</div>

    <div class="notes-section" id="sec-notes">
      <h3>${lucide("pencil", 14)} study notes</h3>
      <textarea id="personalNotesInput" class="notes-textarea" placeholder="jot down commands, gotchas, or key concepts…">${escapeHtml(noteVal)}</textarea>
    </div>

    <details class="mod-errlog-box" ${modErrors.length ? "open" : ""}>
      <summary>
        <span class="inline-icon-row">${lucide("alert-triangle", 13)} <span>log a mistake (error log)</span> <span class="weight-tag">${modErrors.length} open</span></span>
        <a href="#error-log" class="btn btn-sm btn-ghost">full error log ${lucide("arrow-right", 11)}</a>
      </summary>
      <form id="modErrLogForm" class="errlog-form" style="margin-top:10px;">
        <div class="errlog-form-row">
          <input id="modErrTopic" class="text-input raw-case" type="text" placeholder="topic / formula (optional)" maxlength="140" />
          <input id="modErrTrap" class="text-input raw-case" type="text" placeholder="what went wrong / trap" maxlength="400" required />
          <input id="modErrFix" class="text-input raw-case" type="text" placeholder="1-line fix rule" maxlength="400" required />
          <button type="submit" class="btn btn-sm btn-primary">${lucide("plus", 12)} save</button>
        </div>
      </form>
      ${
        modErrors.length
          ? `<div class="mod-errlog-mini">
              ${modErrors
                .slice(0, 5)
                .map(
                  (e) => `<div class="mod-errlog-mini-row raw-case"><strong>${escapeHtml(e.topic || "trap")}:</strong> ${escapeHtml(e.trap)} &rarr; <span>${escapeHtml(e.fix)}</span></div>`
                )
                .join("")}
            </div>`
          : ""
      }
    </details>

    ${renderAssessmentStudioHtml(mod.id, mod, "module")}

    ${renderPageFooterNav({
      prev: prevMod ? { href: `#module/${prevMod.id}`, label: `${String(prevMod.index).padStart(2, "0")}. ${prevMod.title}` } : null,
      next: nextMod
        ? { href: `#module/${nextMod.id}`, label: `${String(nextMod.index).padStart(2, "0")}. ${nextMod.title}` }
        : { href: "#dashboard", label: "dashboard" },
    })}
    ${renderVoiceReflectDockHtml(mod)}
  `;

  hydrateIcons(page);
  wireVoiceReflectDock(page, mod);
  if (state.slug) {
    page.querySelectorAll('img[src^="/images/"]').forEach((img) => {
      img.setAttribute("src", `/${encodeURIComponent(state.slug)}${img.getAttribute("src")}`);
    });
  }

  page.querySelectorAll("[data-unit-read]").forEach((cb) => {
    cb.addEventListener("change", async () => {
      const unitId = cb.getAttribute("data-unit-read");
      const read = cb.checked;
      const prevCount = mod.units.filter((u) => state.progress.read_units?.[u.id]).length;
      const lbl = cb.closest(".read-checkbox-label");
      lbl.classList.toggle("checked", read);
      lbl.querySelector("span").textContent = read ? "read" : "mark read";
      state.progress = await api("/api/progress/unit-read", {
        method: "POST",
        body: JSON.stringify({ unit_id: unitId, module_id: mod.id, read }),
      });
      const newCount = mod.units.filter((u) => state.progress.read_units?.[u.id]).length;
      const countEl = document.getElementById("moduleReadCount");
      if (countEl) countEl.textContent = `${newCount}/${mod.units.length} units`;
      renderSidebar();
      syncTocReadState(mod);
      if (read) {
        if (prevCount < mod.units.length && newCount === mod.units.length) {
          celebrateCompletion({ level: "topic", originEl: lbl, message: `topic complete — all ${mod.units.length} units read` });
        } else {
          celebrateCompletion({ level: "unit", originEl: lbl });
        }
      }
    });
  });

  document.getElementById("readTopicBtn")?.addEventListener("click", () => {
    readTopic(page, {
      readUnits: state.progress.read_units || {},
      onTopicFinish: () => celebrateCompletion({ level: "topic", message: "finished reading topic" }),
    });
  });

  page.querySelectorAll("[data-tts-unit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const unitSec = btn.closest("section.unit-section");
      if (unitSec) readUnit(unitSec);
    });
  });

  page.querySelectorAll("[data-unit-pdf]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const unitSec = btn.closest("section.unit-section");
      const unitTitle = unitSec?.getAttribute("data-unit-title") || mod.title;
      exportPrintablePdf({
        title: `${mod.title} — ${unitTitle}`,
        htmlBody: unitSec ? unitSec.outerHTML : page.innerHTML,
        filename: `${mod.id}-${unitSec?.id || "unit"}.pdf`,
        onDesktopPrint: () => {
          if (!unitSec) return window.print();
          document.body.classList.add("print-only-unit");
          unitSec.classList.add("is-print-unit");
          const cleanup = () => {
            document.body.classList.remove("print-only-unit");
            unitSec.classList.remove("is-print-unit");
            window.removeEventListener("afterprint", cleanup);
          };
          window.addEventListener("afterprint", cleanup);
          window.print();
          setTimeout(cleanup, 1500);
        },
      });
    });
  });

  document.getElementById("markRereadBtn")?.addEventListener("click", async () => {
    await recordReread(mod.id);
    appHooks.renderAll();
    showToast("re-read logged — retention refreshed");
  });

  document.getElementById("openHighlightsBtn")?.addEventListener("click", () => {
    openHighlightsModal(mod);
  });
  document.getElementById("exportPdfBtn")?.addEventListener("click", () => {
    exportPrintablePdf({
      title: mod.title,
      htmlBody: page.innerHTML,
      filename: `${mod.id}.pdf`,
      onDesktopPrint: () => window.print(),
    });
  });
  page.querySelectorAll("[data-unit-hl-btn]").forEach((btn) => {
    btn.addEventListener("click", () => {
      openHighlightsModal(mod, { filterUnitId: btn.getAttribute("data-unit-hl-btn") || "" });
    });
  });

  wireQuickLearnInContainer(page);
  wireMindmapInContainer(page);
  wireTextbookInContainer(page);
  wireVideoStudyInContainer(page, videoMetaLookup);
  wireStudyNotesInContainer(page);
  wireNotebookLmTriggers(page);
  const refreshStudioHost = () => {
    const studioEl = document.getElementById("assessment-studio");
    if (!studioEl) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = renderAssessmentStudioHtml(mod.id, mod, "module");
    const nextEl = tmp.firstElementChild;
    studioEl.replaceWith(nextEl);
    wireAssessmentStudio(mod.id, mod);
    renderMath(nextEl);
  };
  const openFlashcardDraftDrawer = ({ source_scope, style, checklist_focus } = {}) => {
    if (source_scope) state.fcDraftPrefs.source_scope = source_scope;
    if (style) state.fcDraftPrefs.style = style;
    if (checklist_focus) state.fcDraftPrefs.checklist_focus = checklist_focus;
    state.fcDraftPanelOpen[mod.id] = true;
    state.studioTab = "flashcards";
    refreshStudioHost();
    document.getElementById("assessment-studio")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const refreshChecklistHost = () => {
    const host = page.querySelector(`[data-mod-checklist-host="${CSS.escape(mod.id)}"]`);
    if (!host) return;
    host.innerHTML = renderModuleChecklistHtml(mod);
    renderMath(host);
    wireModuleChecklist(page, mod, {
      onUpdated: refreshUnitHosts,
      onDraftFlashcards: () => openFlashcardDraftDrawer({ style: "checklist_coverage" }),
    });
  };
  const refreshUnitHosts = () => {
    for (const u of mod.units) {
      const h = page.querySelector(`[data-unit-quiz-host="${u.id}"]`);
      if (h) {
        h.innerHTML = renderUnitQuizHtml(mod, u);
        renderMath(h);
      }
    }
    wireAllUnitQuizzes(page, mod, { onChecklistUpdated: refreshChecklistHost });
  };
  wireModuleChecklist(page, mod, {
    onUpdated: refreshUnitHosts,
    onDraftFlashcards: () => openFlashcardDraftDrawer({ style: "checklist_coverage" }),
  });
  wireAllUnitQuizzes(page, mod, { onChecklistUpdated: refreshChecklistHost });
  wireUnitChallenges(page);
  wireMarkdownInteractions(page);
  wireNotesAutosave(mod.id);
  wireAssessmentStudio(mod.id, mod);
  wireSourceMaterials(page, mod.id, mod, {
    onQuestionsGenerated: refreshStudioHost,
    onOpenFlashcardDraft: () => openFlashcardDraftDrawer(),
  });

  page.querySelectorAll("[data-lo-skill-key]").forEach((cb) => {
    cb.addEventListener("change", async () => {
      const key = cb.getAttribute("data-lo-skill-key");
      const unitId = cb.getAttribute("data-lo-unit");
      const checked = cb.checked;
      cb.closest(".skill-todo")?.classList.toggle("done", checked);
      state.progress = await api("/api/progress/skill-check", {
        method: "POST",
        body: JSON.stringify({ key, checked }),
      });
      const wrap = page.querySelector(`[data-lo-wrap="${CSS.escape(unitId)}"]`);
      const allCbs = wrap ? [...wrap.querySelectorAll("[data-lo-skill-key]")] : [];
      const doneCnt = allCbs.filter((el) => el.checked).length;
      const badge = page.querySelector(`[data-lo-count="${CSS.escape(unitId)}"]`);
      if (badge) badge.textContent = `${doneCnt}/${allCbs.length}`;
      renderSidebar();
      if (checked && allCbs.length > 0 && doneCnt === allCbs.length) {
        celebrateCompletion({ level: "unit", originEl: cb, message: "all unit learning objectives checked" });
      }
    });
  });

  document.getElementById("modErrLogForm")?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const topic = document.getElementById("modErrTopic")?.value.trim() || "";
    const trap = document.getElementById("modErrTrap")?.value.trim() || "";
    const fix = document.getElementById("modErrFix")?.value.trim() || "";
    if (!trap || !fix) return;
    try {
      const res = await api("/api/progress/error-log-add", {
        method: "POST",
        body: JSON.stringify({
          module_id: mod.id,
          module_title: `${String(mod.index).padStart(2, "0")}. ${mod.title}`,
          domain_id: mod.domain_id || "",
          topic,
          trap,
          fix,
        }),
      });
      state.progress = res.progress;
      showToast("saved to error log");
      renderModulePage(mod.id);
    } catch (err) {
      showToast(err.message || "failed to save rule");
    }
  });

  const gradeProofCb = async (prob, answerText) => {
    const res = await api("/api/gemini/grade-proof", {
      method: "POST",
      body: JSON.stringify({ problem: prob, answer: answerText }),
    });
    refreshUsage(renderSidebar);
    return res.evaluation;
  };

  mod.units.forEach((u) => {
    if (u.sections?.length) {
      u.sections.forEach((sec, si) => {
        if (!sec.problems?.length) return;
        const secKey = sec.id || `${u.id}-s${si}`;
        const host = page.querySelector(`[data-sec-problems-host="${CSS.escape(secKey)}"]`);
        if (host) {
          renderProblemList(host, { problems: sec.problems, stateMap: state.problemStates, onGradeProof: gradeProofCb });
        }
      });
    } else if (u.problems?.length) {
      const host = page.querySelector(`[data-unit-problems-host="${CSS.escape(u.id)}"]`);
      if (host) {
        renderProblemList(host, { problems: u.problems, stateMap: state.problemStates, onGradeProof: gradeProofCb });
      }
    }
  });

  renderMath(page);
  applyModuleTextHighlights(page, mod);
  mountModuleToc(page, mod);
  syncReadButtons();
}
