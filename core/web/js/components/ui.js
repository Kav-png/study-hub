/* Core UI primitives, escaping, toast, score badges, and reusable layout builders */

import { lucide } from "../icons.js";

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function renderSimpleMarkdown(raw) {
  const src = String(raw ?? "").replace(/\r\n/g, "\n").trim();
  if (!src) return "";

  const codeBlocks = [];
  const withCodeTokens = src.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, _lang, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push(`<pre class="chat-md-pre"><code>${escapeHtml(code.replace(/\n$/, ""))}</code></pre>`);
    return `\n@@CODEBLOCK_${idx}@@\n`;
  });

  const formatInline = (line) => {
    const spans = [];
    let s = line;
    // Protect inline code spans first
    s = s.replace(/`([^`\n]+)`/g, (_, code) => {
      const idx = spans.length;
      spans.push(`<code>${escapeHtml(code)}</code>`);
      return `@@SPAN_${idx}@@`;
    });
    // Protect LaTeX math spans so underscores/asterisks inside formulas stay intact
    s = s.replace(/(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|(?<!\\)\$(?!\$)[^$\n]+?(?<!\\)\$(?!\$))/g, (m) => {
      const idx = spans.length;
      spans.push(escapeHtml(m));
      return `@@SPAN_${idx}@@`;
    });
    s = escapeHtml(s);
    s = s.replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/(^|[\s(])\*([^*\s][^*\n]*?[^*\s]|[^*\s])\*(?=[\s.,;:!?)]|$)/g, "$1<em>$2</em>");
    return s.replace(/@@SPAN_(\d+)@@/g, (_, i) => spans[Number(i)] ?? "");
  };

  const lines = withCodeTokens.split("\n");
  const out = [];
  let listType = null;
  let para = [];

  const flushPara = () => {
    if (!para.length) return;
    out.push(`<p>${para.map(formatInline).join("<br/>")}</p>`);
    para = [];
  };
  const closeList = () => {
    if (!listType) return;
    out.push(listType === "ul" ? "</ul>" : "</ol>");
    listType = null;
  };

  const isPipeRow = (s) => s.includes("|") && (s.startsWith("|") || s.split("|").length >= 3);
  const isTableSep = (s) => /^\|?(?:\s*:?-{2,}:?\s*\|)+\s*(?::?-{2,}:?\s*\|?)?$/.test(s);
  const splitTableRow = (s) => {
    const inner = s.replace(/^\|/, "").replace(/\|$/, "");
    return inner.split(/(?<!\\)\|/).map((c) => c.replace(/\\\|/g, "|").trim());
  };
  const parseAlign = (sepCell) => {
    const t = sepCell.trim();
    if (t.startsWith(":") && t.endsWith(":")) return "center";
    if (t.endsWith(":")) return "right";
    return "left";
  };

  for (let i = 0; i < lines.length; i += 1) {
    const trimmed = lines[i].trim();
    if (!trimmed) {
      flushPara();
      closeList();
      continue;
    }
    const cbMatch = trimmed.match(/^@@CODEBLOCK_(\d+)@@$/);
    if (cbMatch) {
      flushPara();
      closeList();
      out.push(codeBlocks[Number(cbMatch[1])] ?? "");
      continue;
    }
    if (/^(?:---+|\*\*\*+)$/.test(trimmed)) {
      flushPara();
      closeList();
      out.push('<hr class="chat-md-hr" />');
      continue;
    }
    if (isPipeRow(trimmed) && i + 1 < lines.length && isTableSep(lines[i + 1].trim())) {
      flushPara();
      closeList();
      const headers = splitTableRow(trimmed);
      const aligns = splitTableRow(lines[i + 1].trim()).map(parseAlign);
      i += 2;
      const bodyRows = [];
      while (i < lines.length && isPipeRow(lines[i].trim()) && !isTableSep(lines[i].trim())) {
        bodyRows.push(splitTableRow(lines[i].trim()));
        i += 1;
      }
      i -= 1;
      const ths = headers
        .map((h, idx) => `<th style="text-align:${aligns[idx] || "left"}">${formatInline(h)}</th>`)
        .join("");
      const trs = bodyRows
        .map(
          (row) =>
            `<tr>${headers
              .map((_, idx) => `<td style="text-align:${aligns[idx] || "left"}">${formatInline(row[idx] ?? "")}</td>`)
              .join("")}</tr>`
        )
        .join("");
      out.push(`<div class="chat-md-table-wrap"><table class="chat-md-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table></div>`);
      continue;
    }
    const hMatch = trimmed.match(/^#{1,4}\s+(.+)$/);
    if (hMatch) {
      flushPara();
      closeList();
      out.push(`<div class="chat-md-h">${formatInline(hMatch[1])}</div>`);
      continue;
    }
    const ulMatch = trimmed.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      flushPara();
      if (listType !== "ul") {
        closeList();
        listType = "ul";
        out.push('<ul class="chat-md-list">');
      }
      out.push(`<li>${formatInline(ulMatch[1])}</li>`);
      continue;
    }
    const olMatch = trimmed.match(/^\d+[.)]\s+(.+)$/);
    if (olMatch) {
      flushPara();
      if (listType !== "ol") {
        closeList();
        listType = "ol";
        out.push('<ol class="chat-md-list">');
      }
      out.push(`<li>${formatInline(olMatch[1])}</li>`);
      continue;
    }
    closeList();
    para.push(trimmed);
  }
  flushPara();
  closeList();

  return out.join("");
}

export function showToast(msg) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 2600);
}

export function scoreClass(score) {
  if (score === null || score === undefined) return "score-none";
  if (score >= 80) return "score-high";
  if (score >= 60) return "score-mid";
  return "score-low";
}

export function fillClass(score) {
  if (score === null || score === undefined) return "fill-accent";
  if (score >= 80) return "fill-high";
  if (score >= 60) return "fill-mid";
  return "fill-low";
}

export function scorePillHtml(score) {
  if (score === null || score === undefined) {
    return `<span class="score-pill score-none">—</span>`;
  }
  return `<span class="score-pill ${scoreClass(score)}">${score}</span>`;
}

export const FALLBACK_GEMINI_MODELS = [
  "gemini-3.8-flash",
  "gemini-3.8-flash-lite",
  "gemini-3.8-pro",
  "gemini-3.5-flash-lite",
  "gemini-3.5-flash",
  "gemini-3.5-pro",
  "gemini-3.0-flash",
  "gemini-3.0-pro",
  "gemini-2.5-flash-lite",
  "gemini-2.5-flash",
  "gemini-2.5-pro",
  "gemini-2.0-flash-lite",
  "gemini-2.0-flash",
];

export const DEFAULT_COST_TIERS = [
  { tier: "very low", examples: "*-flash-lite, *-8b", input: 0.2, output: 1.0, cached: 0.02 },
  { tier: "low", examples: "gemini-2.5-flash, gemini-4-hydrogen", input: 0.3, output: 2.5, cached: 0.03 },
  { tier: "medium", examples: "gemini-3.x-flash, gemini-4-neon", input: 0.75, output: 3.75, cached: 0.075 },
  { tier: "high", examples: "gemini-2.5/3.1-pro, gemini-4-argon", input: 1.25, output: 10.0, cached: 0.125 },
  { tier: "very high", examples: "gemini-3.8-pro, gemini-4-carbon", input: 2.0, output: 15.0, cached: 0.2 },
];

const COST_TIER_META = {
  "very low": { cls: "cost-very-low", rank: 1, input: 0.2, output: 1.0, cached: 0.02 },
  low: { cls: "cost-low", rank: 2, input: 0.3, output: 2.5, cached: 0.03 },
  medium: { cls: "cost-medium", rank: 3, input: 0.75, output: 3.75, cached: 0.075 },
  high: { cls: "cost-high", rank: 4, input: 1.25, output: 10.0, cached: 0.125 },
  "very high": { cls: "cost-very-high", rank: 5, input: 2.0, output: 15.0, cached: 0.2 },
};

const EXCLUDED_MODEL_RE = /(?:embedding|imagen|veo|tts|audio|image|banana|transcribe|robotics|computer-use|aqa|bisheng)/i;
export const PINNED_MODEL_RE = /(?:-\d{3}|-\d{2}-\d{2,4}|-\d{4,}|preview|exp|experimental|latest|customtools)/i;

export function isSupportedTextModel(model) {
  const s = String(model || "").trim();
  return Boolean(s && /^gemini-/i.test(s) && !EXCLUDED_MODEL_RE.test(s));
}

export function extractModelVersion(model) {
  const m = String(model || "").match(/gemini-(?:omni-)?(\d+(?:\.\d+)?)/i);
  return m ? parseFloat(m[1]) : 0;
}

export function sortGeminiModels(models, activeModel = "") {
  const uniq = [...new Set((models || []).filter(Boolean))];
  return uniq.sort((a, b) => {
    const aPri = a === "gemini-3.8-flash" ? 0 : a === activeModel ? 1 : 2;
    const bPri = b === "gemini-3.8-flash" ? 0 : b === activeModel ? 1 : 2;
    if (aPri !== bPri) return aPri - bPri;
    const aPin = PINNED_MODEL_RE.test(a) ? 1 : 0;
    const bPin = PINNED_MODEL_RE.test(b) ? 1 : 0;
    if (aPin !== bPin) return aPin - bPin;
    const aVer = extractModelVersion(a);
    const bVer = extractModelVersion(b);
    if (aVer !== bVer) return bVer - aVer;
    const aRank = getModelCostInfo(a).rank || 3;
    const bRank = getModelCostInfo(b).rank || 3;
    if (aRank !== bRank) return aRank - bRank;
    return a.localeCompare(b);
  });
}

export function getModelCostInfo(model, configObj = null) {
  const fromBackend = (configObj?.model_details || []).find((d) => d.model === model);
  if (fromBackend && COST_TIER_META[fromBackend.cost_tier]) {
    return { ...COST_TIER_META[fromBackend.cost_tier], ...fromBackend };
  }
  const low = String(model || "").trim().toLowerCase();
  const ver = extractModelVersion(low);
  let tier = "medium";
  if (low.includes("flash-lite") || low.includes("-lite") || low.includes("8b") || low.includes("nano")) {
    tier = "very low";
  } else if (low.includes("ultra") || low.includes("deep-think") || low.includes("4-carbon")) {
    tier = "very high";
  } else if (low.includes("4-argon")) {
    tier = "high";
  } else if (low.includes("4-neon")) {
    tier = "medium";
  } else if (low.includes("4-hydrogen") || low.includes("4-helium")) {
    tier = "low";
  } else if (low.includes("pro")) {
    tier = ver >= 3.5 || low.includes("pro-latest") ? "very high" : "high";
  } else if (low.includes("flash")) {
    tier = ver > 0 && ver < 3.0 && !low.includes("omni") && !low.includes("thinking") ? "low" : "medium";
  } else if (ver >= 4.0) {
    tier = "high";
  }
  return { model, cost_tier: tier, ...COST_TIER_META[tier], recommended: model === "gemini-3.8-flash" };
}

export function costTierPillHtml(tier, { prefix = "" } = {}) {
  const clean = COST_TIER_META[tier] ? tier : "medium";
  const cls = COST_TIER_META[clean].cls;
  const label = prefix ? `${prefix}: ${clean}` : clean;
  return `<span class="cost-tier-pill ${cls}">${escapeHtml(label)}</span>`;
}

export function renderPageHeader({ icon, title, subtitle = "" }) {
  return `
    <div class="page-header-row">
      <span class="notion-page-icon">${lucide(icon, 24)}</span>
      <h1 class="notion-page-title">${escapeHtml(title)}</h1>
    </div>
    ${subtitle ? `<p class="notion-subtitle">${subtitle}</p>` : ""}
  `;
}

export function renderPropsTable(rows) {
  const valid = (rows || []).filter(Boolean);
  if (!valid.length) return "";
  return `
    <div class="notion-props">
      ${valid
        .map(
          (r) => `
          <div class="prop-key">${r.icon ? lucide(r.icon, 13) : ""} ${escapeHtml(r.key)}</div>
          <div class="prop-val">${r.valueHtml ?? ""}</div>
        `
        )
        .join("")}
    </div>
  `;
}

export function renderStatsStrip(items) {
  const valid = (items || []).filter(Boolean);
  return `
    <div class="stats-strip">
      ${valid
        .map(
          (it) => `
          <div class="stat-item">
            <div class="stat-label">${escapeHtml(it.label)}</div>
            <div class="stat-value"${it.color ? ` style="color:${it.color};"` : ""}>${it.valueHtml ?? ""}</div>
            ${it.sub ? `<div class="stat-sub">${it.sub}</div>` : ""}
          </div>
        `
        )
        .join("")}
    </div>
  `;
}

export function renderFilterTabs(tabs, activeId, attrName, extraAttrs = "") {
  const extra = extraAttrs ? ` ${extraAttrs}` : "";
  return `
    <div class="filter-tabs">
      ${(tabs || [])
        .map(
          (t) =>
            `<button type="button" class="filter-tab ${t.id === activeId ? "active" : ""}" ${attrName}="${escapeHtml(t.id)}"${extra}>${escapeHtml(t.label)}</button>`
        )
        .join("")}
    </div>
  `;
}

export function renderPageFooterNav({ prev, next } = {}) {
  return `
    <div class="page-footer-nav">
      ${prev ? `<a href="${escapeHtml(prev.href)}" class="btn btn-ghost">${lucide("arrow-left", 13)} ${escapeHtml(prev.label)}</a>` : "<span></span>"}
      ${next ? `<a href="${escapeHtml(next.href)}" class="btn btn-ghost">${escapeHtml(next.label)} ${lucide("arrow-right", 13)}</a>` : "<span></span>"}
    </div>
  `;
}

export function renderDataTable({ headers, rowsHtml, emptyText = "no data yet." }) {
  const body = Array.isArray(rowsHtml) ? rowsHtml.join("") : String(rowsHtml ?? "");
  if (!body.trim()) return `<p class="muted-text">${escapeHtml(emptyText)}</p>`;
  return `
    <div class="table-wrap">
      <table class="notion-db-table">
        <thead>
          <tr>${(headers || []).map((h) => `<th>${escapeHtml(h)}</th>`).join("")}</tr>
        </thead>
        <tbody>${body}</tbody>
      </table>
    </div>
  `;
}

function niceCeiling(rawMax, steps = 3) {
  const safe = Math.max(0.01, Number(rawMax) || 0.01);
  const rawStep = safe / steps;
  const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const norm = rawStep / mag;
  const niceNorm = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
  return niceNorm * mag * steps;
}

function formatAxisUsd(val, yMax) {
  const n = Number(val || 0);
  if (n === 0) return "$0";
  if (yMax < 0.05) return `$${n.toFixed(3)}`;
  if (yMax < 10) return `$${n.toFixed(2)}`;
  if (yMax < 100) return `$${n.toFixed(1)}`;
  return `$${Math.round(n)}`;
}

export function renderTrajectoryChart({
  series = [],
  todayDay = 1,
  daysInMonth = 30,
  budgetUsd = 5,
  formatValue = (v) => `$${Number(v || 0).toFixed(2)}`,
} = {}) {
  const W = 760;
  const H = 228;
  const padL = 56;
  const padR = 24;
  const padT = 34;
  const padB = 30;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const steps = 3;

  const vals = series.flatMap((d) => [d.actual_usd, d.forecast_usd]).filter((v) => typeof v === "number");
  const maxSeries = Math.max(0.01, ...vals);
  const showBudgetLine = budgetUsd > 0 && budgetUsd <= maxSeries * 3.5;
  const targetMax = Math.max(maxSeries * 1.18, showBudgetLine ? budgetUsd * 1.12 : maxSeries * 1.18);
  const yMax = niceCeiling(targetMax, steps);

  const xOf = (day) => padL + ((Math.max(1, day) - 1) / Math.max(1, daysInMonth - 1)) * plotW;
  const yOf = (val) => padT + plotH - (Math.max(0, val) / Math.max(1e-6, yMax)) * plotH;

  const actualPts = series.filter((d) => typeof d.actual_usd === "number");
  const forecastPts = series.filter((d) => typeof d.forecast_usd === "number");

  const actualPath = actualPts.map((d, i) => `${i === 0 ? "M" : "L"}${xOf(d.day).toFixed(1)},${yOf(d.actual_usd).toFixed(1)}`).join(" ");
  const actualArea = actualPts.length
    ? `${actualPath} L${xOf(actualPts[actualPts.length - 1].day).toFixed(1)},${(padT + plotH).toFixed(1)} L${xOf(actualPts[0].day).toFixed(1)},${(padT + plotH).toFixed(1)} Z`
    : "";
  const forecastPath = forecastPts.map((d, i) => `${i === 0 ? "M" : "L"}${xOf(d.day).toFixed(1)},${yOf(d.forecast_usd).toFixed(1)}`).join(" ");
  const forecastArea = forecastPts.length > 1
    ? `${forecastPath} L${xOf(forecastPts[forecastPts.length - 1].day).toFixed(1)},${(padT + plotH).toFixed(1)} L${xOf(forecastPts[0].day).toFixed(1)},${(padT + plotH).toFixed(1)} Z`
    : "";

  const todayPt = actualPts[actualPts.length - 1];
  const endPt = forecastPts[forecastPts.length - 1];
  const todayX = xOf(todayDay);
  const todayPillW = 68;
  const todayPillX = Math.min(W - padR - todayPillW, Math.max(padL, todayX - todayPillW / 2));

  // Evenly spaced, collision-free X-axis ticks
  const xTicks = [1, Math.round(daysInMonth * 0.25), Math.round(daysInMonth * 0.5), Math.round(daysInMonth * 0.75), daysInMonth]
    .filter((d, idx, arr) => idx === 0 || d - arr[idx - 1] >= 4);

  const endVal = endPt ? endPt.forecast_usd : todayPt ? todayPt.actual_usd : 0;
  const endY = endPt ? yOf(endPt.forecast_usd) : padT + plotH;
  const endLabelY = Math.max(padT + 14, endY - 11);

  return `
    <div class="traj-chart-wrap">
      <div class="traj-legend">
        <span class="traj-legend-item"><span class="traj-swatch swatch-actual"></span> actual spend</span>
        <span class="traj-legend-item"><span class="traj-swatch swatch-forecast"></span> projected pace</span>
        ${showBudgetLine ? `<span class="traj-legend-item"><span class="traj-swatch swatch-budget"></span> budget (${escapeHtml(formatAxisUsd(budgetUsd, yMax))})</span>` : ""}
      </div>
      <svg class="traj-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="monthly api spend trajectory">
        <defs>
          <linearGradient id="trajActualGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#0a84ff" stop-opacity="0.28" />
            <stop offset="100%" stop-color="#0a84ff" stop-opacity="0.01" />
          </linearGradient>
          <linearGradient id="trajForecastGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#30d158" stop-opacity="0.14" />
            <stop offset="100%" stop-color="#30d158" stop-opacity="0.005" />
          </linearGradient>
        </defs>

        ${Array.from({ length: steps + 1 }, (_, i) => {
          const v = (yMax / steps) * i;
          const y = yOf(v);
          return `
            <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}"
              stroke="${i === 0 ? "rgba(255,255,255,0.12)" : "rgba(255,255,255,0.06)"}" stroke-width="1" />
            <text x="${padL - 10}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="#8e8e93" font-size="11" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${escapeHtml(formatAxisUsd(v, yMax))}</text>`;
        }).join("")}

        ${
          showBudgetLine
            ? `<line x1="${padL}" y1="${yOf(budgetUsd).toFixed(1)}" x2="${W - padR}" y2="${yOf(budgetUsd).toFixed(1)}"
                 stroke="#ff9f0a" stroke-opacity="0.7" stroke-dasharray="5 4" stroke-width="1.4" />
               <text x="${W - padR}" y="${(yOf(budgetUsd) - 6).toFixed(1)}" text-anchor="end" fill="#ff9f0a" font-size="10.5" font-weight="500">budget ${escapeHtml(formatAxisUsd(budgetUsd, yMax))}</text>`
            : ""
        }

        <line x1="${todayX.toFixed(1)}" y1="${padT}" x2="${todayX.toFixed(1)}" y2="${(padT + plotH).toFixed(1)}"
          stroke="rgba(10,132,255,0.42)" stroke-dasharray="3 3" stroke-width="1.2" />
        <rect x="${todayPillX.toFixed(1)}" y="7" width="${todayPillW}" height="19" rx="9.5"
          fill="rgba(10,132,255,0.18)" stroke="rgba(10,132,255,0.42)" stroke-width="1" />
        <text x="${(todayPillX + todayPillW / 2).toFixed(1)}" y="20" text-anchor="middle" fill="#64b5ff" font-size="10.5" font-weight="600">today · d${todayDay}</text>

        ${forecastArea ? `<path d="${forecastArea}" fill="url(#trajForecastGrad)" />` : ""}
        ${actualArea ? `<path d="${actualArea}" fill="url(#trajActualGrad)" />` : ""}
        ${forecastPath ? `<path d="${forecastPath}" fill="none" stroke="#30d158" stroke-width="2.2" stroke-dasharray="6 4" stroke-linecap="round" />` : ""}
        ${actualPath ? `<path d="${actualPath}" fill="none" stroke="#0a84ff" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" />` : ""}

        ${
          todayPt
            ? `<circle cx="${xOf(todayPt.day).toFixed(1)}" cy="${yOf(todayPt.actual_usd).toFixed(1)}" r="4.5" fill="#0a84ff" stroke="#1c1c1e" stroke-width="2"><title>day ${todayPt.day}: ${escapeHtml(formatValue(todayPt.actual_usd))}</title></circle>`
            : ""
        }
        ${
          endPt
            ? `<circle cx="${xOf(endPt.day).toFixed(1)}" cy="${yOf(endPt.forecast_usd).toFixed(1)}" r="4.2" fill="#30d158" stroke="#1c1c1e" stroke-width="2"><title>day ${endPt.day} forecast: ${escapeHtml(formatValue(endPt.forecast_usd))}</title></circle>
               <text x="${(xOf(endPt.day) - 2).toFixed(1)}" y="${endLabelY.toFixed(1)}" text-anchor="end" fill="#30d158" font-size="11" font-weight="600" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">est. ${escapeHtml(formatValue(endVal))}</text>`
            : ""
        }

        ${xTicks
          .map((d, idx) => {
            const anchor = idx === 0 ? "start" : idx === xTicks.length - 1 ? "end" : "middle";
            return `<text x="${xOf(d).toFixed(1)}" y="${H - 8}" text-anchor="${anchor}" fill="#8e8e93" font-size="11">day ${d}</text>`;
          })
          .join("")}
      </svg>
    </div>
  `;
}
