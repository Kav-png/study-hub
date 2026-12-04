/* Assessment evaluation summary card renderer */

import { lucide } from "../icons.js";
import { escapeHtml } from "./ui.js";

export function renderEvalCardHtml(assessment) {
  if (!assessment) return "";
  const color =
    assessment.score >= 80 ? "var(--green)" : assessment.score >= 60 ? "var(--amber)" : "var(--red)";
  return `
    <div class="eval-card">
      <div class="eval-top">
        <div>
          <div style="font-size:11px;color:var(--text-muted);">latest evaluation · ${escapeHtml(assessment.source || "saved")}</div>
          <div class="eval-big-score" style="color:${color};">${assessment.score}<span style="font-size:14px;color:var(--text-muted);font-weight:500;"> / 100</span></div>
        </div>
        <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(assessment.updated_at || "")}</div>
      </div>
      ${assessment.summary ? `<p style="margin:0 0 8px;font-size:13px;">${escapeHtml(assessment.summary)}</p>` : ""}

      ${
        assessment.strengths?.length || assessment.gaps?.length
          ? `
          <div class="eval-columns">
            <div class="eval-list-box">
              <h4 style="color:var(--green);">${lucide("check-circle-2", 13)} strengths</h4>
              ${assessment.strengths?.length ? `<ul>${assessment.strengths.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul>` : `<span class="muted-text">none listed</span>`}
            </div>
            <div class="eval-list-box">
              <h4 style="color:var(--red);">${lucide("target", 13)} gaps</h4>
              ${assessment.gaps?.length ? `<ul>${assessment.gaps.map((g) => `<li>${escapeHtml(g)}</li>`).join("")}</ul>` : `<span class="muted-text">no gaps flagged</span>`}
            </div>
          </div>
        `
          : ""
      }

      ${
        assessment.history?.length > 1
          ? `<div style="margin-top:10px;font-size:11.5px;color:var(--text-muted);">history: ${assessment.history.map((h) => `${h.score}/100`).join(" <- ")}</div>`
          : ""
      }
    </div>
  `;
}
