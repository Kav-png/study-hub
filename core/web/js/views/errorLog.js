/* Running Error Log View: 1-line trap/fix table across all modules & domains */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api } from "../api.js";
import { escapeHtml, showToast, renderPageHeader, renderFilterTabs } from "../components/ui.js";
import { renderSidebar } from "../features/shell.js";
import { cleanupTocDock } from "../features/tocDock.js";

const viewState = {
  filter: "open",
  domainFilter: "all",
};

export function renderErrorLogPage() {
  cleanupTocDock();
  document.getElementById("tocRail")?.classList.add("hidden");
  const page = document.getElementById("pageContainer");
  page.className = "page-container";

  const modules = state.curriculum?.modules || [];
  const domains = state.curriculum?.domains || [];
  const modById = Object.fromEntries(modules.map((m) => [m.id, m]));
  const domById = Object.fromEntries(domains.map((d) => [d.id, d]));

  const entries = Array.isArray(state.progress?.error_log) ? state.progress.error_log : [];
  const openCount = entries.filter((e) => !e.resolved).length;
  const resolvedCount = entries.filter((e) => e.resolved).length;

  const filtered = entries.filter((e) => {
    if (viewState.filter === "open" && e.resolved) return false;
    if (viewState.filter === "resolved" && !e.resolved) return false;
    if (viewState.domainFilter !== "all") {
      const mDom = e.domain_id || modById[e.module_id]?.domain_id || "";
      if (mDom !== viewState.domainFilter) return false;
    }
    return true;
  });

  page.innerHTML = `
    ${renderPageHeader({
      icon: "alert-triangle",
      title: "error log",
      subtitle: `${openCount} open rule${openCount === 1 ? "" : "s"} to drill · ${resolvedCount} resolved — review every miss and guessed question before mocks.`,
    })}

    <form id="errLogAddForm" class="errlog-form">
      <div class="errlog-form-row">
        <select id="errLogModSelect" class="text-input">
          <option value="">general / mixed mock</option>
          ${modules
            .map((m) => `<option value="${escapeHtml(m.id)}">${String(m.index).padStart(2, "0")}. ${escapeHtml(m.title)}</option>`)
            .join("")}
        </select>
        <input id="errLogTopicInput" class="text-input raw-case" type="text" placeholder="topic / formula (e.g., 1-tail 95% VaR)" maxlength="140" />
      </div>
      <div class="errlog-form-row">
        <input id="errLogTrapInput" class="text-input raw-case" type="text" placeholder="what went wrong / trap (e.g., used z=1.96 instead of 1.645)" maxlength="400" required />
        <input id="errLogFixInput" class="text-input raw-case" type="text" placeholder="1-line fix rule (e.g., VaR is 1-tailed: 95% -> 1.645, 99% -> 2.326)" maxlength="400" required />
        <button type="submit" class="btn btn-sm btn-primary">${lucide("plus", 12)} add rule</button>
      </div>
    </form>

    <div class="section-header-row" style="margin-top:16px;">
      ${renderFilterTabs(
        [
          { id: "open", label: `open (${openCount})` },
          { id: "all", label: `all (${entries.length})` },
          { id: "resolved", label: `resolved (${resolvedCount})` },
        ],
        viewState.filter,
        "data-errlog-filter"
      )}
      <select id="errLogDomainSelect" class="text-input" style="max-width:260px;">
        <option value="all">all domains</option>
        ${domains
          .map((d) => `<option value="${escapeHtml(d.id)}" ${viewState.domainFilter === d.id ? "selected" : ""}>${escapeHtml(d.code)}: ${escapeHtml(d.title)}</option>`)
          .join("")}
      </select>
    </div>

    <div class="errlog-list">
      ${
        filtered.length
          ? filtered
              .map((e) => {
                const mod = modById[e.module_id];
                const dom = domById[e.domain_id || mod?.domain_id];
                const modLabel = mod ? `${String(mod.index).padStart(2, "0")}. ${mod.title}` : e.module_title || "general";
                return `
                  <div class="errlog-row ${e.resolved ? "is-resolved" : ""}" data-err-id="${escapeHtml(e.id)}">
                    <button type="button" class="dl-check" data-err-toggle="${escapeHtml(e.id)}" title="mark ${e.resolved ? "open" : "resolved"}">
                      ${lucide(e.resolved ? "check-circle-2" : "square", 17)}
                    </button>
                    <div class="errlog-copy">
                      <div class="errlog-meta">
                        ${mod ? `<a href="#module/${escapeHtml(mod.id)}" class="tag-chip">${escapeHtml(modLabel)}</a>` : `<span class="weight-tag">${escapeHtml(modLabel)}</span>`}
                        ${dom ? `<span class="domain-weight-badge">${escapeHtml(dom.code)}</span>` : ""}
                        ${e.topic ? `<span class="weight-tag raw-case">${escapeHtml(e.topic)}</span>` : ""}
                        <span class="muted-text" style="font-size:11px;">${escapeHtml(String(e.ts || "").slice(0, 10))}</span>
                      </div>
                      <div class="errlog-trap raw-case"><strong>trap:</strong> ${escapeHtml(e.trap)}</div>
                      <div class="errlog-fix raw-case"><strong>fix:</strong> ${escapeHtml(e.fix)}</div>
                    </div>
                    <button type="button" class="icon-btn" data-err-del="${escapeHtml(e.id)}" title="delete rule">${lucide("trash-2", 14)}</button>
                  </div>`;
              })
              .join("")
          : `<div class="chat-empty" style="padding:18px;">no error-log entries match this filter. log every missed or guessed question during your 15-minute debrief.</div>`
      }
    </div>
  `;

  page.querySelectorAll("[data-errlog-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      viewState.filter = btn.getAttribute("data-errlog-filter") || "open";
      renderErrorLogPage();
    });
  });

  document.getElementById("errLogDomainSelect")?.addEventListener("change", (ev) => {
    viewState.domainFilter = ev.target.value || "all";
    renderErrorLogPage();
  });

  document.getElementById("errLogAddForm")?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const modId = document.getElementById("errLogModSelect")?.value || "";
    const mod = modById[modId];
    const topic = document.getElementById("errLogTopicInput")?.value.trim() || "";
    const trap = document.getElementById("errLogTrapInput")?.value.trim() || "";
    const fix = document.getElementById("errLogFixInput")?.value.trim() || "";
    if (!trap || !fix) return;
    try {
      const res = await api("/api/progress/error-log-add", {
        method: "POST",
        body: JSON.stringify({
          module_id: modId,
          module_title: mod ? `${String(mod.index).padStart(2, "0")}. ${mod.title}` : "",
          domain_id: mod?.domain_id || "",
          topic,
          trap,
          fix,
        }),
      });
      state.progress = res.progress;
      renderSidebar();
      renderErrorLogPage();
      showToast("added rule to error log");
    } catch (err) {
      showToast(err.message || "failed to save rule");
    }
  });

  page.querySelectorAll("[data-err-toggle]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-err-toggle");
      try {
        const res = await api("/api/progress/error-log-toggle", {
          method: "POST",
          body: JSON.stringify({ id }),
        });
        state.progress = res.progress;
        renderSidebar();
        renderErrorLogPage();
      } catch (err) {
        showToast(err.message);
      }
    });
  });

  page.querySelectorAll("[data-err-del]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-err-del");
      try {
        const res = await api("/api/progress/error-log-delete", {
          method: "POST",
          body: JSON.stringify({ id }),
        });
        state.progress = res.progress;
        renderSidebar();
        renderErrorLogPage();
        showToast("removed error-log entry");
      } catch (err) {
        showToast(err.message);
      }
    });
  });
}
