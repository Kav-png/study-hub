/* Exam Objective Page View */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, recordReread } from "../api.js";
import { getConceptsForItem, getItemDecay, decayPillHtml, decayStatusBadgeHtml } from "../domain.js";
import { escapeHtml, showToast, scorePillHtml, renderPageHeader, renderPropsTable, renderPageFooterNav } from "../components/ui.js";
import { appHooks, navigate, renderSidebar } from "../features/shell.js";
import { renderQuickLearnSheetHtml, wireQuickLearnInContainer } from "../features/quickLearn.js";
import { renderAssessmentStudioHtml, wireAssessmentStudio, wireNotesAutosave } from "../features/studio.js";
import { celebrateCompletion } from "../features/celebration.js";
import { readTopic, syncReadButtons } from "../features/readAloud.js";
import { mountObjectiveToc } from "../features/tocDock.js";
import { renderMath } from "../math.js";

export function renderObjectivePage(objId) {
  const obj = state.curriculum.objectives.find((o) => o.id === objId);
  if (!obj) return navigate("#skills");

  const checkedSkills = state.progress.checked_skills || {};
  const doneCount = obj.skills.filter((_, i) => checkedSkills[`${obj.id}::${i}`]).length;
  const noteVal = state.progress.notes?.[obj.id] || "";
  const concepts = getConceptsForItem(obj.title, obj.skills.join(" "));
  const dec = getItemDecay(obj.id);

  const idx = state.curriculum.objectives.findIndex((o) => o.id === obj.id);
  const prevObj = idx > 0 ? state.curriculum.objectives[idx - 1] : null;
  const nextObj = idx < state.curriculum.objectives.length - 1 ? state.curriculum.objectives[idx + 1] : null;

  const page = document.getElementById("pageContainer");
  page.innerHTML = `
    ${renderPageHeader({ icon: "target", title: obj.title })}

    ${renderPropsTable([
      {
        icon: "folder",
        key: "domain",
        valueHtml: `<span>${escapeHtml(obj.domain_title)}</span><span class="domain-weight-badge">${escapeHtml(obj.domain_weight_label)}</span>`,
      },
      {
        icon: "trophy",
        key: "mastery",
        valueHtml: `
          ${decayPillHtml(dec)}
          ${decayStatusBadgeHtml(dec)}
          ${dec.effective !== null ? `<button type="button" class="btn btn-sm" id="markRereadBtn" title="log that you re-read this objective to refresh memory retention">${lucide("rotate-ccw", 12)} i re-read this</button>` : ""}
          <button type="button" id="readTopicBtn" class="btn btn-sm" title="read objective skills aloud (free browser speech, no ai credits)">
            ${lucide("audio-lines", 12)} <span>read topic</span>
          </button>
          <button type="button" class="btn btn-sm" data-ql-trigger="objective" data-ql-id="${obj.id}">
            ${lucide("sparkles", 12)} <span>${state.progress.quick_learns?.[obj.id] ? (state.quickLearnOpen.has(obj.id) ? "hide quick learn" : "quick learn") : "quick learn summary"}</span>
          </button>
          <a href="#objective/${obj.id}/assessment-studio" class="btn btn-sm btn-primary">${lucide("list-checks", 12)} practice mcqs & flashcards</a>
          <a href="#graph/${obj.id}" class="btn btn-sm">${lucide("share-2", 12)} open in graph</a>`,
      },
      {
        icon: "book-open",
        key: "modules",
        valueHtml: obj.linked_modules
          .map((lm) => `<a href="#module/${lm.id}" class="tag-chip">${lucide(lm.icon, 12)} ${String(lm.index).padStart(2, "0")}. ${escapeHtml(lm.title)}</a>`)
          .join(""),
      },
      concepts.length
        ? {
            icon: "tag",
            key: "concepts",
            valueHtml: concepts.map((c) => `<a href="#graph/${c.id}" class="tag-chip">#${escapeHtml(c.label)}</a>`).join(""),
          }
        : null,
    ])}

    <div data-ql-host="${obj.id}" data-ql-scope="objective">${renderQuickLearnSheetHtml("objective", obj.id, "")}</div>

    <h2 id="sec-checklist" style="font-size:17px;margin-bottom:4px;">official exam skills (${doneCount}/${obj.skills.length})</h2>
    <p class="muted-text">check off each requirement as you study, then test yourself with mcqs and flashcards below.</p>
    <div class="skills-checklist">
      ${obj.skills
        .map((skill, i) => {
          const key = `${obj.id}::${i}`;
          const checked = Boolean(checkedSkills[key]);
          return `
            <label class="skill-todo ${checked ? "done" : ""}">
              <input type="checkbox" data-skill-key="${escapeHtml(key)}" ${checked ? "checked" : ""} />
              <span>${escapeHtml(skill)}</span>
            </label>`;
        })
        .join("")}
    </div>

    <h2 id="sec-linked-study" style="font-size:17px;margin:28px 0 10px;">linked study material</h2>
    ${obj.linked_modules
      .map((lm) => {
        const fullMod = state.curriculum.modules.find((m) => m.id === lm.id);
        if (!fullMod) return "";
        const modScore = state.progress.assessments?.[fullMod.id]?.score;
        const readCount = fullMod.units.filter((u) => state.progress.read_units?.[u.id]).length;
        return `
          <div style="padding:12px 0;border-bottom:1px solid var(--border);">
            <div class="domain-card-top">
              <a href="#module/${fullMod.id}" class="domain-card-title">${lucide(fullMod.icon, 15)} ${String(fullMod.index).padStart(2, "0")}. ${escapeHtml(fullMod.title)}</a>
              <div style="display:flex;gap:8px;align-items:center;">
                ${fullMod.estimated_time ? `<span class="weight-tag">${lucide("clock", 11)} ${escapeHtml(fullMod.estimated_time)}</span>` : ""}
                <span class="weight-tag">${readCount}/${fullMod.units.length} units</span>
                ${scorePillHtml(modScore)}
              </div>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:8px;">
              ${fullMod.units.map((u) => `<a href="#module/${fullMod.id}/${u.id}" class="tag-chip">${u.index}. ${escapeHtml(u.title)}</a>`).join("")}
            </div>
          </div>`;
      })
      .join("")}

    <div class="notes-section" id="sec-notes">
      <h3>${lucide("pencil", 14)} study notes</h3>
      <textarea id="personalNotesInput" class="notes-textarea" placeholder="key takeaways, sql snippets, or exam gotchas…">${escapeHtml(noteVal)}</textarea>
    </div>

    ${renderAssessmentStudioHtml(obj.id, obj, "objective")}

    ${renderPageFooterNav({
      prev: prevObj ? { href: `#objective/${prevObj.id}`, label: prevObj.title } : null,
      next: nextObj ? { href: `#objective/${nextObj.id}`, label: nextObj.title } : { href: "#dashboard", label: "dashboard" },
    })}
  `;

  page.querySelectorAll("[data-skill-key]").forEach((cb) => {
    cb.addEventListener("change", async () => {
      const key = cb.getAttribute("data-skill-key");
      const checked = cb.checked;
      const prevDone = obj.skills.filter((_, i) => state.progress.checked_skills?.[`${obj.id}::${i}`]).length;
      cb.closest(".skill-todo").classList.toggle("done", checked);
      state.progress = await api("/api/progress/skill-check", {
        method: "POST",
        body: JSON.stringify({ key, checked }),
      });
      const nextDone = obj.skills.filter((_, i) => state.progress.checked_skills?.[`${obj.id}::${i}`]).length;
      const heading = document.getElementById("sec-checklist");
      if (heading) heading.textContent = `official exam skills (${nextDone}/${obj.skills.length})`;
      renderSidebar();
      if (checked && prevDone < obj.skills.length && nextDone === obj.skills.length) {
        celebrateCompletion({ level: "topic", originEl: cb, message: "objective checklist complete!" });
      }
    });
  });

  document.getElementById("readTopicBtn")?.addEventListener("click", () => {
    readTopic(page, {
      onTopicFinish: () => celebrateCompletion({ level: "unit", message: "finished reading objective" }),
    });
  });

  document.getElementById("markRereadBtn")?.addEventListener("click", async () => {
    await recordReread(obj.id);
    appHooks.renderAll();
    showToast("re-read logged — memory refreshed");
  });

  wireQuickLearnInContainer(page);
  wireNotesAutosave(obj.id);
  wireAssessmentStudio(obj.id, obj);

  renderMath(page);
  mountObjectiveToc(page, obj);
  syncReadButtons();
}
