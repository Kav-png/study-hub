/* Skills Measured Overview View */

import { lucide, hydrateIcons } from "../icons.js";
import { state } from "../state.js";
import { escapeHtml, scorePillHtml, renderPageHeader, renderPropsTable } from "../components/ui.js";
import { renderMath } from "../math.js";

export function renderSkillsOverview() {
  const { domains = [], objectives = [], skills_measured = {}, meta = {} } = state.curriculum;
  const assessments = state.progress.assessments || {};
  const sub = state.subject || {};
  const shortName = sub.short_name || state.slug || "workspace";
  const totalSkills = meta.total_skills ?? objectives.reduce((s, o) => s + (o.skills?.length || 0), 0);
  const extLinks = (sub.links || [])
    .map((l) => `<a href="${escapeHtml(l.url)}" target="_blank" rel="noopener" class="tag-chip">${escapeHtml(l.label)} ${lucide("external-link", 11)}</a>`)
    .join("");

  const page = document.getElementById("pageContainer");
  page.innerHTML = `
    ${renderPageHeader({ icon: "clipboard-list", title: `${shortName} skills measured` })}

    ${renderPropsTable([
      { icon: "tag", key: "track", valueHtml: `<span>${escapeHtml(shortName)} · ${escapeHtml(sub.subtitle || "study track")}</span>` },
      { icon: "target", key: "scope", valueHtml: `<span>${domains.length} domains · ${objectives.length} objectives · ${totalSkills} skills</span>` },
      {
        icon: "link",
        key: "links",
        valueHtml: `<a href="#graph" class="tag-chip">${lucide("share-2", 12)} view in knowledge graph</a>${extLinks}`,
      },
    ])}

    ${
      skills_measured?.audience_html
        ? `<div class="notion-callout callout-note">
            <div class="callout-icon">${lucide("info", 15)}</div>
            <div class="callout-body">
              <div class="callout-title">overview</div>
              <div class="md-body">${skills_measured.audience_html}</div>
            </div>
          </div>`
        : ""
    }

    ${domains
      .map((d) => {
        const dObjs = objectives.filter((o) => o.domain_id === d.id);
        return `
          <div class="unit-section">
            <div class="unit-header">
              <h2 class="unit-header-title">${lucide(d.icon, 18)} ${escapeHtml(d.title)}</h2>
              <span class="domain-weight-badge">${escapeHtml(d.weight_label)}</span>
            </div>
            ${dObjs
              .map(
                (o) => `
                <div style="padding:14px 0;border-bottom:1px solid var(--border);">
                  <div class="domain-card-top">
                    <a href="#objective/${o.id}" class="domain-card-title">${lucide("target", 14)} ${escapeHtml(o.title)}</a>
                    ${scorePillHtml(assessments[o.id]?.score)}
                  </div>
                  <ul style="margin:6px 0 12px;padding-left:20px;font-size:13.5px;color:#d8d8de;">
                    ${o.skills.map((sk) => `<li>${escapeHtml(sk)}</li>`).join("")}
                  </ul>
                  <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
                    ${o.linked_modules
                      .map((lm) => `<a href="#module/${lm.id}" class="tag-chip">${lucide(lm.icon, 12)} ${String(lm.index).padStart(2, "0")}. ${escapeHtml(lm.title)}</a>`)
                      .join("")}
                    <a href="#objective/${o.id}/assessment-studio" class="btn btn-sm btn-ghost" style="margin-left:auto;color:var(--accent);">mcqs & flashcards ${lucide("arrow-right", 12)}</a>
                  </div>
                </div>`
              )
              .join("")}
          </div>`;
      })
      .join("")}
  `;

  hydrateIcons(page);
  renderMath(page);
  document.getElementById("tocRail").classList.add("hidden");
}
