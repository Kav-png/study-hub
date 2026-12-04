/* API & Usage View: Live Gemini token accounting, monthly spend forecast & saved Ask conversations */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, downloadJson, formatUsd, formatNum } from "../api.js";
import {
  escapeHtml,
  renderSimpleMarkdown,
  showToast,
  renderPageHeader,
  renderPropsTable,
  renderStatsStrip,
  renderFilterTabs,
  renderDataTable,
  renderTrajectoryChart,
  DEFAULT_COST_TIERS,
  getModelCostInfo,
  costTierPillHtml,
} from "../components/ui.js";
import { openAskThreadModal } from "../components/askThread.js";
import { openCreateFlashcardModal } from "../features/highlights.js";
import { renderMath } from "../math.js";
import { appHooks } from "../features/shell.js";

const BUDGET_STORAGE_KEY = "studyhub_monthly_budget_usd";
let convLoadAttempted = false;
let convSubjectFilter = "all";

function readBudgetUsd() {
  try {
    const rawStr = localStorage.getItem(BUDGET_STORAGE_KEY);
    if (rawStr === null || rawStr === "") return 5;
    const raw = Number(rawStr);
    return Number.isFinite(raw) && raw >= 0 ? raw : 5;
  } catch (_) {
    return 5;
  }
}

function writeBudgetUsd(val) {
  try {
    localStorage.setItem(BUDGET_STORAGE_KEY, String(Math.max(0, Number(val) || 0)));
  } catch (_) {}
}

function buildConvFlashcardDraft(conv) {
  const turns = conv.turns || [];
  const firstQ = turns.find((t) => t.role === "user")?.text || `explain: ${(conv.selected_text || "").slice(0, 64)}`;
  const replies = turns.filter((t) => t.role === "model").map((t) => t.text).join("\n\n");
  return {
    itemId: conv.item_id || "general",
    subject: conv.subject || state.slug || "dp-750",
    unitIndex: conv.unit_index ?? null,
    tag: conv.unit_title || conv.module_title || "ask note",
    matchType: "snippet",
    matchKey: (conv.selected_text || "").slice(0, 60).toLowerCase(),
    front: firstQ.slice(0, 140),
    back: replies.slice(0, 900),
  };
}

function renderConversationsSectionHtml(conversations) {
  const list = Array.isArray(conversations) ? conversations : [];
  const subjects = [...new Set(list.map((c) => c.subject).filter(Boolean))];
  const filtered = convSubjectFilter === "all" ? list : list.filter((c) => c.subject === convSubjectFilter);

  const tabsHtml =
    subjects.length > 1
      ? renderFilterTabs(
          [{ id: "all", label: `all (${list.length})` }, ...subjects.map((s) => ({ id: s, label: s }))],
          convSubjectFilter,
          "data-conv-sub"
        )
      : "";

  const cardsHtml = filtered.length
    ? `<div class="conv-list">
        ${filtered
          .map((c) => {
            const turns = c.turns || [];
            const userCount = turns.filter((t) => t.role === "user").length;
            const firstQ = turns.find((t) => t.role === "user")?.text || "";
            const lastReply = [...turns].reverse().find((t) => t.role === "model")?.text || "";
            const ts = (c.updated_at || c.created_at || "").replace("T", " ").replace("Z", "");
            const metaParts = [c.module_title, c.unit_title].filter(Boolean).join(" · ");
            const quote = (c.selected_text || "").slice(0, 180);
            return `
              <div class="conv-card" data-conv-id="${escapeHtml(c.id)}">
                <div class="conv-card-head">
                  <div class="inline-icon-row" style="gap:6px;flex-wrap:wrap;">
                    <span class="tag-chip">${escapeHtml(c.subject || "workspace")}</span>
                    ${metaParts ? `<span class="weight-tag">${escapeHtml(metaParts)}</span>` : ""}
                    <span class="weight-tag">· ${userCount} ${userCount === 1 ? "question" : "questions"}</span>
                    ${c.model ? `<code style="font-size:11px;color:var(--text-muted);">${escapeHtml(c.model)}</code>` : ""}
                  </div>
                  <span class="conv-ts">${escapeHtml(ts)}</span>
                </div>
                ${quote ? `<div class="conv-quote">"${escapeHtml(quote)}${(c.selected_text || "").length > 180 ? "…" : ""}"</div>` : ""}
                ${firstQ ? `<div class="conv-q"><strong>q:</strong> ${escapeHtml(firstQ)}</div>` : ""}
                ${lastReply ? `<div class="conv-a chat-md">${renderSimpleMarkdown(lastReply.length > 360 ? lastReply.slice(0, 360) + "…" : lastReply)}</div>` : ""}
                <div class="conv-actions">
                  <button type="button" class="btn btn-sm btn-primary" data-conv-open="${escapeHtml(c.id)}">${lucide("bot", 12)} continue chat</button>
                  <button type="button" class="btn btn-sm" data-conv-fc="${escapeHtml(c.id)}">${lucide("plus", 12)} to flashcard</button>
                  <div class="spacer"></div>
                  <button type="button" class="btn btn-sm btn-ghost" style="color:var(--red);" data-conv-del="${escapeHtml(c.id)}">${lucide("trash-2", 12)} delete</button>
                </div>
              </div>`;
          })
          .join("")}
      </div>`
    : `<p class="muted-text">no saved ask conversations yet — highlight any passage while reading and click <strong>ask</strong> to start a thread.</p>`;

  return `
    <div class="section-header-row" style="margin-top:26px;">
      <h2>${lucide("bot", 15)} past ask conversations (${filtered.length})</h2>
      ${tabsHtml}
    </div>
    ${cardsHtml}`;
}

async function fetchConversationsAndPaint() {
  try {
    const res = await api("/api/conversations");
    state.conversations = Array.isArray(res.conversations) ? res.conversations : [];
  } catch (_) {
    state.conversations = state.conversations || [];
  }
  const host = document.getElementById("usageConversationsHost");
  if (host) {
    host.innerHTML = renderConversationsSectionHtml(state.conversations);
    renderMath(host);
    wireConversationsHost(host);
  }
}

function wireConversationsHost(host) {
  host.querySelectorAll("[data-conv-sub]").forEach((btn) => {
    btn.addEventListener("click", () => {
      convSubjectFilter = btn.getAttribute("data-conv-sub") || "all";
      host.innerHTML = renderConversationsSectionHtml(state.conversations);
      renderMath(host);
      wireConversationsHost(host);
    });
  });

  host.querySelectorAll("[data-conv-open]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-conv-open");
      const conv = (state.conversations || []).find((c) => c.id === id);
      if (!conv) return;
      openAskThreadModal({
        conversation: conv,
        onUpdated: () => {
          fetchConversationsAndPaint();
        },
        onConvertToFlashcard: (opts) => openCreateFlashcardModal(opts),
      });
    });
  });

  host.querySelectorAll("[data-conv-fc]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-conv-fc");
      const conv = (state.conversations || []).find((c) => c.id === id);
      if (!conv) return;
      openCreateFlashcardModal(buildConvFlashcardDraft(conv));
    });
  });

  host.querySelectorAll("[data-conv-del]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-conv-del");
      try {
        const res = await api("/api/conversations/delete", {
          method: "POST",
          body: JSON.stringify({ id }),
        });
        state.conversations = Array.isArray(res.conversations) ? res.conversations : [];
        host.innerHTML = renderConversationsSectionHtml(state.conversations);
        renderMath(host);
        wireConversationsHost(host);
        showToast("conversation deleted");
      } catch (err) {
        showToast(err.message);
      }
    });
  });
}

export function renderUsagePage() {
  const u = state.usage || {
    totals: { requests: 0, ok_requests: 0, error_requests: 0, input_tokens: 0, output_tokens: 0, thinking_tokens: 0, cached_tokens: 0, total_tokens: 0, cost_usd: 0, avg_latency_ms: 0 },
    forecast: { month_label: "", today_day: 1, days_in_month: 30, remaining_days: 29, mtd_cost_usd: 0, mtd_requests: 0, active_days_month: 0, daily_burn_usd: 0, projected_month_usd: 0, run_rate_30d_usd: 0, series: [] },
    by_model: [],
    by_action: [],
    pricing_rates: [],
    history: [],
  };
  const t = u.totals;
  const f = u.forecast || { month_label: "", today_day: 1, days_in_month: 30, remaining_days: 29, mtd_cost_usd: 0, mtd_requests: 0, active_days_month: 0, daily_burn_usd: 0, projected_month_usd: 0, run_rate_30d_usd: 0, series: [] };
  const budgetUsd = readBudgetUsd();
  const cfg = state.config || {};
  const filteredHistory = (u.history || []).filter((r) => {
    if (state.usageFilter === "ok") return r.status === "ok";
    if (state.usageFilter === "error") return r.status !== "ok";
    return true;
  });

  const linkForItem = (itemId) =>
    !itemId ? null : itemId.startsWith("obj-") ? `#objective/${itemId}` : itemId.startsWith("mod-") ? `#module/${itemId}` : null;
  const activeModel = cfg.model || "gemini-3.8-flash";
  const activeCost = getModelCostInfo(activeModel, cfg);
  const keyMask = cfg.masked_key || cfg.key_preview || "***";
  const overBudget = budgetUsd > 0 && f.projected_month_usd > budgetUsd;
  const budgetPct = budgetUsd > 0 ? Math.round((f.projected_month_usd / budgetUsd) * 100) : 0;

  const page = document.getElementById("pageContainer");
  page.innerHTML = `
    ${renderPageHeader({
      icon: "activity",
      title: "api & usage",
      subtitle: "live gemini api token accounting, monthly spend forecast, and saved ask conversations stored in <code>core/data/</code>.",
    })}

    ${renderPropsTable([
      {
        icon: "key-round",
        key: "api status",
        valueHtml: `<span class="status-dot ${cfg.has_api_key ? "dot-green" : "dot-amber"}"></span><span>${cfg.has_api_key ? `connected (${escapeHtml(keyMask)} via ${escapeHtml(cfg.key_source)})` : "not configured"}</span>`,
      },
      {
        icon: "cpu",
        key: "active model",
        valueHtml: `<code>${escapeHtml(activeModel)}</code> ${costTierPillHtml(activeCost.cost_tier, { prefix: "cost" })}<span class="weight-tag">· google ai studio free tier costs $0.00 within rate limits</span>`,
      },
      {
        icon: "settings",
        key: "actions",
        valueHtml: `
          <button type="button" id="usageOpenSettingsBtn" class="btn btn-sm btn-primary">${lucide("settings", 12)} api settings</button>
          <button type="button" id="usageRefreshBtn" class="btn btn-sm">${lucide("rotate-ccw", 12)} refresh</button>
          <button type="button" id="usageExportBtn" class="btn btn-sm">${lucide("download", 12)} export usage json</button>
          <button type="button" id="usageClearBtn" class="btn btn-sm btn-ghost" style="color:var(--red);">${lucide("trash-2", 12)} clear history</button>`,
      },
    ])}

    ${renderStatsStrip([
      { label: "estimated paid cost", valueHtml: escapeHtml(formatUsd(t.cost_usd)), color: "var(--green)", sub: "paid-tier estimate ($0 on free tier)" },
      { label: "api requests", valueHtml: formatNum(t.requests), sub: `${t.ok_requests} ok · ${t.error_requests} errors · avg ${t.avg_latency_ms}ms` },
      { label: "input tokens", valueHtml: formatNum(t.input_tokens), sub: `${formatNum(t.cached_tokens)} cached input tokens` },
      { label: "output + thinking", valueHtml: formatNum(t.output_tokens + t.thinking_tokens), sub: `${formatNum(t.output_tokens)} out · ${formatNum(t.thinking_tokens)} thinking` },
    ])}

    <div class="traj-panel">
      <div class="traj-header">
        <div>
          <h2 class="traj-title">${lucide("trending-up", 15)} monthly spend trajectory ${f.month_label ? `(${escapeHtml(f.month_label)})` : ""}</h2>
          <div class="traj-sub">
            solid blue = actual cumulative spend · dashed green = linear pace forecast (${f.remaining_days}d remaining)
          </div>
        </div>
        <div class="traj-budget-wrap">
          <label class="traj-budget-label" for="trajBudgetInput">monthly budget ($)</label>
          <input id="trajBudgetInput" class="text-input traj-budget-input" type="number" min="0" step="0.5" value="${budgetUsd}" />
          <span id="trajBudgetPill" class="score-pill ${overBudget ? "score-low" : "score-high"}">
            ${budgetUsd > 0 ? `${budgetPct}% of budget` : "no cap"}
          </span>
        </div>
      </div>

      ${renderStatsStrip([
        { label: "month-to-date", valueHtml: escapeHtml(formatUsd(f.mtd_cost_usd)), color: "var(--accent)", sub: `${f.mtd_requests} reqs across ${f.active_days_month} active ${f.active_days_month === 1 ? "day" : "days"}` },
        { label: "daily burn rate", valueHtml: escapeHtml(formatUsd(f.daily_burn_usd)), sub: "estimated usd / day at current pace" },
        { label: "projected month-end", valueHtml: escapeHtml(formatUsd(f.projected_month_usd)), color: overBudget ? "var(--red)" : "var(--green)", sub: `day ${f.today_day} of ${f.days_in_month}` },
        { label: "30-day run rate", valueHtml: escapeHtml(formatUsd(f.run_rate_30d_usd)), sub: "if today's pace holds for 30 days" },
      ])}

      <div id="trajChartHost">
        ${renderTrajectoryChart({
          series: f.series || [],
          todayDay: f.today_day || 1,
          daysInMonth: f.days_in_month || 30,
          budgetUsd,
          formatValue: formatUsd,
        })}
      </div>
    </div>

    <div id="usageConversationsHost">
      ${renderConversationsSectionHtml(state.conversations)}
    </div>

    <div class="domain-list" style="margin:26px 0 24px;">
      <div class="domain-block">
        <div class="section-header-row" style="margin-top:0;"><h2>${lucide("cpu", 15)} usage by model</h2></div>
        ${renderDataTable({
          headers: ["model", "cost tier", "reqs", "in", "out+think", "est. cost"],
          emptyText: "no api requests recorded yet.",
          rowsHtml: u.by_model.map((m) => {
            const tier = m.cost_tier || getModelCostInfo(m.model, cfg).cost_tier;
            return `
            <tr>
              <td><code>${escapeHtml(m.model)}</code></td>
              <td>${costTierPillHtml(tier)}</td>
              <td>${m.requests}</td>
              <td>${formatNum(m.input_tokens)}</td>
              <td>${formatNum(m.output_tokens + (m.thinking_tokens || 0))}</td>
              <td style="color:var(--green);font-weight:500;">${escapeHtml(formatUsd(m.cost_usd))}</td>
            </tr>`;
          }),
        })}
      </div>

      <div class="domain-block">
        <div class="section-header-row" style="margin-top:0;"><h2>${lucide("sparkles", 15)} usage by action</h2></div>
        ${renderDataTable({
          headers: ["action", "reqs", "total tokens", "est. cost"],
          emptyText: "run a test connection, mcq generator, or gemini coach to populate stats.",
          rowsHtml: u.by_action.map(
            (a) => `
            <tr>
              <td><span class="tag-chip">${escapeHtml(a.action)}</span></td>
              <td>${a.requests}</td>
              <td>${formatNum(a.total_tokens)}</td>
              <td style="color:var(--green);font-weight:500;">${escapeHtml(formatUsd(a.cost_usd))}</td>
            </tr>`
          ),
        })}
      </div>
    </div>

    <div class="section-header-row">
      <h2>${lucide("list-checks", 15)} request history (${filteredHistory.length})</h2>
      ${renderFilterTabs(
        [
          { id: "all", label: `all (${u.history.length})` },
          { id: "ok", label: `ok (${t.ok_requests})` },
          { id: "error", label: `errors (${t.error_requests})` },
        ],
        state.usageFilter,
        "data-uf"
      )}
    </div>

    ${renderDataTable({
      headers: ["time (utc)", "action", "topic", "model", "tokens (in / out / think)", "latency", "est. cost", "status"],
      emptyText: "no api requests in this view yet.",
      rowsHtml: filteredHistory.map((r) => {
        const href = linkForItem(r.item_id);
        const tsShort = (r.ts || "").replace("T", " ").replace("Z", "");
        return `
          <tr>
            <td style="font-size:11.5px;color:var(--text-muted);white-space:nowrap;">${escapeHtml(tsShort)}</td>
            <td><span class="tag-chip">${escapeHtml(r.action)}</span></td>
            <td style="max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml(r.item_title || "")}">
              ${href ? `<a href="${href}">${escapeHtml(r.item_title || r.item_id)}</a>` : escapeHtml(r.item_title || "—")}
            </td>
            <td><code style="font-size:11px;">${escapeHtml(r.model)}</code></td>
            <td style="font-size:12px;white-space:nowrap;font-variant-numeric:tabular-nums;">
              ${formatNum(r.input_tokens)} / ${formatNum(r.output_tokens)}${r.thinking_tokens ? ` / ${formatNum(r.thinking_tokens)}` : ""}
            </td>
            <td style="font-size:12px;color:var(--text-secondary);white-space:nowrap;">${r.latency_ms}ms</td>
            <td style="font-size:12px;color:var(--green);white-space:nowrap;">${escapeHtml(formatUsd(r.cost_usd))}</td>
            <td><span class="score-pill ${r.status === "ok" ? "score-high" : "score-low"}" title="${escapeHtml(r.error || "ok")}">${escapeHtml(r.status)}</span></td>
          </tr>
          ${r.error ? `<tr><td colspan="8" style="font-size:12px;color:var(--red);padding-top:2px;">error: ${escapeHtml(r.error)}</td></tr>` : ""}`;
      }),
    })}

    <div class="section-header-row" style="margin-top:34px;">
      <h2>${lucide("info", 15)} estimated pricing reference (per 1m tokens)</h2>
    </div>
    ${renderDataTable({
      headers: ["cost tier", "example models", "input / 1m", "output & thinking / 1m", "cached input / 1m"],
      rowsHtml: (
        Array.isArray(u.pricing_rates) && u.pricing_rates.some((r) => r.tier === "very low")
          ? u.pricing_rates
          : DEFAULT_COST_TIERS
      ).map(
        (pr) => `
        <tr>
          <td>${costTierPillHtml(pr.tier)}</td>
          <td><code>${escapeHtml(pr.examples || `*${pr.tier}*`)}</code></td>
          <td>$${pr.input.toFixed(2)}</td>
          <td>$${pr.output.toFixed(2)}</td>
          <td>$${pr.cached.toFixed(3)}</td>
        </tr>`
      ),
    })}
  `;

  document.getElementById("tocRail").classList.add("hidden");

  const convHost = document.getElementById("usageConversationsHost");
  if (convHost) {
    renderMath(convHost);
    wireConversationsHost(convHost);
  }
  if (!convLoadAttempted) {
    convLoadAttempted = true;
    fetchConversationsAndPaint();
  }

  const budgetInput = document.getElementById("trajBudgetInput");
  budgetInput?.addEventListener("input", () => {
    const nextBudget = Math.max(0, Number(budgetInput.value) || 0);
    writeBudgetUsd(nextBudget);
    const chartHost = document.getElementById("trajChartHost");
    if (chartHost) {
      chartHost.innerHTML = renderTrajectoryChart({
        series: f.series || [],
        todayDay: f.today_day || 1,
        daysInMonth: f.days_in_month || 30,
        budgetUsd: nextBudget,
        formatValue: formatUsd,
      });
    }
    const pill = document.getElementById("trajBudgetPill");
    if (pill) {
      const over = nextBudget > 0 && f.projected_month_usd > nextBudget;
      const pct = nextBudget > 0 ? Math.round((f.projected_month_usd / nextBudget) * 100) : 0;
      pill.className = `score-pill ${over ? "score-low" : "score-high"}`;
      pill.textContent = nextBudget > 0 ? `${pct}% of budget` : "no cap";
    }
  });

  document.getElementById("usageOpenSettingsBtn")?.addEventListener("click", () => appHooks.openSettings());
  document.getElementById("usageRefreshBtn")?.addEventListener("click", async () => {
    const [usageRes, convRes] = await Promise.all([api("/api/usage"), api("/api/conversations").catch(() => ({ conversations: [] }))]);
    state.usage = usageRes;
    state.conversations = Array.isArray(convRes.conversations) ? convRes.conversations : [];
    appHooks.renderAll();
    showToast("usage & conversations refreshed");
  });
  document.getElementById("usageExportBtn")?.addEventListener("click", () => {
    downloadJson("study_hub_api_usage.json", state.usage);
    showToast("exported study_hub_api_usage.json");
  });
  document.getElementById("usageClearBtn")?.addEventListener("click", async () => {
    state.usage = await api("/api/usage/clear", { method: "POST", body: JSON.stringify({}) });
    appHooks.renderAll();
    showToast("api usage history cleared");
  });
  page.querySelectorAll("[data-uf]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.usageFilter = btn.getAttribute("data-uf");
      renderUsagePage();
    });
  });
}
