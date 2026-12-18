/* Pre-Computed Study Notes, Layman Mermaid Diagrams, Essential Flashcards & Nice-to-Know View */

import { lucide, hydrateIcons } from "../icons.js";
import { state } from "../state.js";
import { api, exportPrintablePdf } from "../api.js";
import {
  escapeHtml,
  showToast,
  fillClass,
  renderPageHeader,
  renderStatsStrip,
  renderFilterTabs,
} from "../components/ui.js";
import {
  formatInlineCode,
  getAllFlashcardsForPath,
  renderFlipCard,
  renderRatingButtons,
} from "../components/flashcard.js";
import { renderMermaidCardHtml, renderMermaidInContainer } from "../mermaid.js";
import { renderMath } from "../math.js";
import { navigate, renderSidebar } from "../features/shell.js";
import { cleanupTocDock, mountStudyNotesToc } from "../features/tocDock.js";

function formatExampleBlock(raw) {
  const txt = String(raw || "").trim();
  if (!txt) return "";
  if (txt.includes("\n")) {
    return `<pre class="sn-example-pre"><code>${escapeHtml(txt)}</code></pre>`;
  }
  return `<ul class="sn-sub-list"><li>${formatInlineCode(txt)}</li></ul>`;
}

function renderBulletText(raw, cls = "sn-sub-list", { splitSemicolon = false } = {}) {
  const txt = String(raw || "").trim();
  if (!txt) return "";
  const items = splitSemicolon
    ? txt.split(/;\s+(?=[a-zA-Z`])/).map((s) => s.trim()).filter(Boolean)
    : [txt];
  return `<ul class="${cls}">${items.map((it) => `<li>${formatInlineCode(it)}</li>`).join("")}</ul>`;
}

function renderConceptCardHtml(c) {
  const bullets = Array.isArray(c.must_know) ? c.must_know : [];
  return `
    <article class="sn-concept-card">
      <div class="sn-concept-head">
        <h4>${escapeHtml(c.topic || "")}</h4>
      </div>
      ${
        c.layman
          ? `<div class="sn-layman-box">
              <span class="sn-kicker">in plain english</span>
              ${renderBulletText(c.layman, "sn-sub-list")}
            </div>`
          : ""
      }
      ${
        bullets.length
          ? `<div class="sn-must-wrap">
              <div class="sn-kicker">must know</div>
              <ul class="sn-must-list">
                ${bullets.map((b) => `<li>${formatInlineCode(b)}</li>`).join("")}
              </ul>
            </div>`
          : ""
      }
      ${
        c.example
          ? `<div class="sn-example-box">
              <div class="sn-kicker">example</div>
              ${formatExampleBlock(c.example)}
            </div>`
          : ""
      }
      ${
        c.exam_trap
          ? `<div class="exam-note-trap">
              <ul class="sn-trap-list">
                <li><span class="exam-note-kicker">watch out:</span> ${formatInlineCode(c.exam_trap)}</li>
              </ul>
            </div>`
          : ""
      }
    </article>`;
}

function renderNotesBodyHtml(activePath) {
  const objById = Object.fromEntries((state.curriculum?.objectives || []).map((o) => [o.id, o]));
  const pathObjectives = (activePath.objective_ids || []).map((oid) => objById[oid]).filter(Boolean);
  const pathDiagrams = activePath.path_diagrams || [];
  const modules = activePath.modules || [];

  const pathNice = activePath.path_nice_to_know || [];
  const moduleNiceGroups = modules
    .filter((m) => Array.isArray(m.nice_to_know) && m.nice_to_know.length > 0)
    .map((m) => ({
      title: `${String(m.index).padStart(2, "0")}. ${m.title}`,
      items: m.nice_to_know,
    }));

  return `
    <section id="sec-sn-overview" class="sn-overview">
      <div class="sn-overview-top">
        <div>
          <div class="inline-icon-row" style="gap:8px;flex-wrap:wrap;margin-bottom:6px;">
            <span class="domain-weight-badge">lp${escapeHtml(String(activePath.index))}</span>
            ${activePath.domain_code ? `<span class="domain-weight-badge">${escapeHtml(activePath.domain_code)} · ${escapeHtml(activePath.weight_label || "")}</span>` : ""}
          </div>
          <h2 class="sn-path-title">${escapeHtml(activePath.title || "")}</h2>
        </div>
      </div>
      ${activePath.summary ? renderBulletText(activePath.summary, "sn-summary-list", { splitSemicolon: true }) : ""}
      ${
        pathObjectives.length
          ? `<div class="sn-obj-chips">
              ${pathObjectives
                .map((o) => `<a href="#objective/${escapeHtml(o.id)}" class="tag-chip">${lucide("target", 12)} ${escapeHtml(o.title)}</a>`)
                .join("")}
            </div>`
          : ""
      }
      ${
        pathDiagrams.length
          ? `<div class="sn-diagrams-grid">${pathDiagrams.map((d) => renderMermaidCardHtml(d)).join("")}</div>`
          : ""
      }
    </section>

    ${modules
      .map((m) => {
        const cardCount = (m.flashcards || []).length;
        const concepts = m.essential_concepts || [];
        const diagrams = m.diagrams || [];
        return `
          <section id="sn-${escapeHtml(m.module_id)}" class="sn-mod-block">
            <div class="sn-mod-head">
              <div>
                <span class="unit-badge">module ${String(m.index).padStart(2, "0")}</span>
                <h2 class="sn-mod-title">${escapeHtml(m.title || "")}</h2>
              </div>
              <div class="sn-mod-actions">
                ${
                  cardCount
                    ? `<button type="button" class="btn btn-sm btn-primary" data-sn-mod-fc="${escapeHtml(m.module_id)}">
                        ${lucide("rectangle-horizontal", 12)} <span>practice ${cardCount} flashcards</span>
                      </button>`
                    : ""
                }
                <a href="#module/${escapeHtml(m.module_id)}" class="btn btn-sm btn-ghost">
                  ${lucide("book-open", 12)} <span>full module</span>
                </a>
              </div>
            </div>

            ${m.tldr ? renderBulletText(m.tldr, "sn-tldr-list") : ""}

            ${
              concepts.length
                ? `<div class="sn-concepts-grid">${concepts.map(renderConceptCardHtml).join("")}</div>`
                : ""
            }

            ${
              diagrams.length
                ? `<div class="sn-diagrams-grid">${diagrams.map((d) => renderMermaidCardHtml(d)).join("")}</div>`
                : ""
            }
          </section>`;
      })
      .join("")}

    ${
      pathNice.length || moduleNiceGroups.length
        ? `<section id="sec-sn-nice-to-know" class="sn-nice-section">
            <div class="sn-nice-head">
              <div class="inline-icon-row" style="gap:8px;">
                ${lucide("info", 15)}
                <h3>nice to know — optional depth &amp; edge cases</h3>
              </div>
              <p class="muted-text" style="margin:4px 0 0;">secondary details separated from the essential must-know exam bullets above.</p>
            </div>
            ${
              pathNice.length
                ? `<div class="sn-nice-group">
                    <div class="sn-nice-group-title">path-wide context</div>
                    <ul class="sn-nice-list">
                      ${pathNice.map((it) => `<li><strong>${escapeHtml(it.point || "")}:</strong> ${formatInlineCode(it.detail || "")}</li>`).join("")}
                    </ul>
                  </div>`
                : ""
            }
            <div class="sn-nice-groups">
              ${moduleNiceGroups
                .map(
                  (grp) => `
                  <div class="sn-nice-group">
                    <div class="sn-nice-group-title">${escapeHtml(grp.title)}</div>
                    <ul class="sn-nice-list">
                      ${grp.items.map((it) => `<li><strong>${escapeHtml(it.point || "")}:</strong> ${formatInlineCode(it.detail || "")}</li>`).join("")}
                    </ul>
                  </div>`
                )
                .join("")}
            </div>
          </section>`
        : ""
    }`;
}

function getScopedFlashcards(scopeId, paths) {
  const raw = scopeId === "all-flashcards" ? getAllFlashcardsForPath(null) : getAllFlashcardsForPath(scopeId);
  const orderKey = scopeId;
  const order = state.snFcShuffleOrder[orderKey];
  if (!order || !order.length) return raw;
  const byId = Object.fromEntries(raw.map((c) => [c.id, c]));
  const ordered = order.map((id) => byId[id]).filter(Boolean);
  const extras = raw.filter((c) => !order.includes(c.id));
  return [...ordered, ...extras];
}

function renderFlashcardsModeHtml(scopeId, activePath, paths) {
  const allScoped = getScopedFlashcards(scopeId, paths);
  const statuses = state.progress?.flashcard_status || {};

  // Build filter options (by module when viewing a single path, or by path when viewing all-flashcards)
  const filterItems =
    scopeId === "all-flashcards"
      ? paths.map((p) => ({
          id: p.id,
          label: `lp${p.index}: ${p.title}`,
          count: allScoped.filter((c) => c.path_id === p.id).length,
        }))
      : (activePath?.modules || []).map((m) => ({
          id: m.module_id,
          label: `${String(m.index).padStart(2, "0")}. ${m.title}`,
          count: allScoped.filter((c) => c.module_id === m.module_id).length,
        }));

  const validFilter = state.snFcModule === "all" || filterItems.some((f) => f.id === state.snFcModule);
  if (!validFilter) state.snFcModule = "all";

  const moduleFiltered =
    state.snFcModule === "all"
      ? allScoped
      : scopeId === "all-flashcards"
      ? allScoped.filter((c) => c.path_id === state.snFcModule)
      : allScoped.filter((c) => c.module_id === state.snFcModule);

  const masteredCount = moduleFiltered.filter((c) => statuses[c.id] === "mastered").length;
  const reviewCount = moduleFiltered.filter((c) => statuses[c.id] === "review").length;

  const filtered = moduleFiltered.filter((c) => {
    if (state.snFcFilter === "mastered") return statuses[c.id] === "mastered";
    if (state.snFcFilter === "review") return statuses[c.id] === "review";
    return true;
  });

  if (state.snFcIndex >= filtered.length) state.snFcIndex = 0;
  const card = filtered[state.snFcIndex] || null;
  const cardStatus = card ? statuses[card.id] || "unseen" : "unseen";
  const pct = moduleFiltered.length ? Math.round((masteredCount / moduleFiltered.length) * 100) : 0;

  return `
    <div class="sn-fc-shell">
      <div class="sn-fc-scope-row">
        <label class="sn-fc-select-wrap">
          <span>${scopeId === "all-flashcards" ? "learning path" : "module"}</span>
          <select id="snFcModuleSelect" class="text-input">
            <option value="all" ${state.snFcModule === "all" ? "selected" : ""}>all (${allScoped.length})</option>
            ${filterItems
              .map(
                (f) =>
                  `<option value="${escapeHtml(f.id)}" ${state.snFcModule === f.id ? "selected" : ""}>${escapeHtml(f.label)} (${f.count})</option>`
              )
              .join("")}
          </select>
        </label>

        <div class="inline-icon-row" style="gap:6px;flex-wrap:wrap;">
          <button type="button" class="btn btn-sm ${state.snFcView === "deck" ? "btn-primary" : ""}" data-sn-fc-view="deck">
            ${lucide("rectangle-horizontal", 12)} <span>flip deck</span>
          </button>
          <button type="button" class="btn btn-sm ${state.snFcView === "list" ? "btn-primary" : ""}" data-sn-fc-view="list">
            ${lucide("list-checks", 12)} <span>list view</span>
          </button>
          <button type="button" id="snFcShuffleBtn" class="btn btn-sm">
            ${lucide("shuffle", 12)} <span>shuffle</span>
          </button>
        </div>
      </div>

      <div class="fc-toolbar">
        ${renderFilterTabs(
          [
            { id: "all", label: `all (${moduleFiltered.length})` },
            { id: "review", label: `review (${reviewCount})` },
            { id: "mastered", label: `mastered (${masteredCount})` },
          ],
          state.snFcFilter,
          "data-sn-fc-filter"
        )}
        <span style="font-size:12px;color:var(--text-muted);">mastered: ${masteredCount}/${moduleFiltered.length} (${pct}%)</span>
      </div>

      <div class="progress-bar" style="margin:6px 0 14px;">
        <div class="progress-fill ${fillClass(pct)}" style="width:${pct}%"></div>
      </div>

      ${
        !filtered.length
          ? `<div class="chat-empty">no cards in this filter.</div>`
          : state.snFcView === "list"
          ? `<div class="sn-fc-list">
              ${filtered
                .map((c, idx) => {
                  const st = statuses[c.id] || "unseen";
                  return `
                    <div class="sn-fc-list-item ${st === "mastered" ? "is-mastered" : ""}">
                      <div class="sn-fc-list-meta">
                        <span class="tag-chip">${escapeHtml(c.tag || "concept")}</span>
                        <span class="weight-tag">${escapeHtml(c.module_title || "")} · #${idx + 1}</span>
                      </div>
                      <div class="sn-fc-list-q">${formatInlineCode(c.front)}</div>
                      <div class="sn-fc-list-a">${formatInlineCode(c.back)}</div>
                      <div class="sn-fc-list-actions">
                        <button type="button" class="btn btn-sm ${st === "review" ? "btn-primary" : "btn-ghost"}" data-sn-rate-card="${escapeHtml(c.id)}" data-sn-rate-mod="${escapeHtml(c.module_id || "")}" data-sn-rate-val="review">
                          ${lucide("rotate-ccw", 11)} needs review
                        </button>
                        <button type="button" class="btn btn-sm ${st === "mastered" ? "btn-success" : "btn-ghost"}" data-sn-rate-card="${escapeHtml(c.id)}" data-sn-rate-mod="${escapeHtml(c.module_id || "")}" data-sn-rate-val="mastered">
                          ${lucide("check-circle-2", 11)} got it
                        </button>
                      </div>
                    </div>`;
                })
                .join("")}
            </div>`
          : `
            ${renderFlipCard({
              card,
              flipped: state.snFcFlipped,
              status: cardStatus,
              counterLabel: `${state.snFcIndex + 1} / ${filtered.length}`,
              elId: "snFlashcardEl",
            })}
            <div class="sn-fc-source-line">
              <span>from: <a href="#study-notes/${escapeHtml(card.path_id)}/sn-${escapeHtml(card.module_id)}">${escapeHtml(card.module_title || "")}</a></span>
              <span>click or space to flip · arrows to navigate</span>
            </div>
            <div class="fc-controls">
              <div style="display:flex;gap:8px;align-items:center;">
                <button type="button" id="snFcPrevBtn" class="btn btn-sm">${lucide("arrow-left", 12)} prev</button>
                <span style="font-size:12px;color:var(--text-muted);min-width:56px;text-align:center;">${state.snFcIndex + 1} / ${filtered.length}</span>
                <button type="button" id="snFcNextBtn" class="btn btn-sm">next ${lucide("arrow-right", 12)}</button>
              </div>
              ${renderRatingButtons({ reviewId: "snFcReviewBtn", gotItId: "snFcMasteredBtn" })}
            </div>`
      }
    </div>`;
}

export function renderStudyNotesPage(pathId = null, anchor = null) {
  const page = document.getElementById("pageContainer");
  const paths = state.studyNotes?.paths || [];

  if (!paths.length) {
    cleanupTocDock();
    page.innerHTML = `
      ${renderPageHeader({
        icon: "book-marked",
        title: "study notes & essential flashcards",
        subtitle: "concise must-know points, layman visual diagrams, and active-recall decks.",
      })}
      <div class="notion-callout">
        <div class="callout-icon">${lucide("info", 15)}</div>
        <div class="callout-body">
          <div class="callout-title">no pre-computed study notes yet for this subject</div>
          <p>add <code>study_notes.json</code> under this subject's <code>data/</code> folder or use ai quick learn inside any module.</p>
          <a href="#dashboard" class="btn btn-sm btn-primary">${lucide("arrow-left", 12)} back to dashboard</a>
        </div>
      </div>`;
    hydrateIcons(page);
    return;
  }

  const isAllFlashcards = pathId === "all-flashcards";
  const activePath = isAllFlashcards ? null : paths.find((p) => p.id === pathId) || paths[0];
  const scopeId = isAllFlashcards ? "all-flashcards" : activePath.id;

  if (isAllFlashcards || anchor === "flashcards") {
    state.snMode = "flashcards";
  } else if (anchor && anchor.startsWith("sn-")) {
    state.snMode = "notes";
  }

  const allCards = getAllFlashcardsForPath(null);
  const statuses = state.progress?.flashcard_status || {};
  const masteredTotal = allCards.filter((c) => statuses[c.id] === "mastered").length;
  const totalConcepts = paths.reduce(
    (sum, p) => sum + (p.modules || []).reduce((ms, m) => ms + (m.essential_concepts?.length || 0), 0),
    0
  );
  const totalDiagrams = paths.reduce(
    (sum, p) =>
      sum +
      (p.path_diagrams?.length || 0) +
      (p.modules || []).reduce((ms, m) => ms + (m.diagrams?.length || 0), 0),
    0
  );

  const pathCardsCount = isAllFlashcards ? allCards.length : getAllFlashcardsForPath(activePath.id).length;

  page.innerHTML = `
    ${renderPageHeader({
      icon: "book-marked",
      title: "study notes & essential flashcards",
      subtitle: "distilled must-know concepts to meet exam objectives, layman visual diagrams, and rapid-recall flashcards.",
    })}

    ${renderStatsStrip([
      { label: "learning paths", valueHtml: `${paths.length}`, sub: `${paths.reduce((s, p) => s + (p.modules?.length || 0), 0)} modules covered` },
      { label: "must-know blocks", valueHtml: `${totalConcepts}`, sub: "core exam concepts" },
      { label: "visual diagrams", valueHtml: `${totalDiagrams}`, sub: "layman mermaid examples" },
      { label: "essential flashcards", valueHtml: `${masteredTotal}<span style="font-size:14px;color:var(--text-muted);font-weight:500;">/${allCards.length}</span>`, sub: "mastered across paths" },
    ])}

    <div class="sn-path-tabs" role="tablist" aria-label="learning paths">
      ${paths
        .map((p) => {
          const active = !isAllFlashcards && p.id === activePath.id;
          return `
            <a href="#study-notes/${escapeHtml(p.id)}" class="sn-path-tab ${active ? "active" : ""}" title="${escapeHtml(p.title)}">
              <span class="sn-path-code">lp${escapeHtml(String(p.index))}</span>
              <span class="sn-path-tab-label">${escapeHtml(p.title)}</span>
              ${p.weight_label ? `<span class="weight-tag">${escapeHtml(p.weight_label)}</span>` : ""}
            </a>`;
        })
        .join("")}
      <a href="#study-notes/all-flashcards" class="sn-path-tab ${isAllFlashcards ? "active" : ""}">
        ${lucide("rectangle-horizontal", 13)}
        <span>all flashcards (${allCards.length})</span>
      </a>
    </div>

    ${
      !isAllFlashcards
        ? `<div class="sn-mode-bar">
            <div class="sn-mode-switch">
              <button type="button" class="btn btn-sm ${state.snMode === "notes" ? "btn-primary" : ""}" data-sn-mode-btn="notes">
                ${lucide("book-open", 12)} <span>essential notes</span>
              </button>
              <button type="button" class="btn btn-sm ${state.snMode === "flashcards" ? "btn-primary" : ""}" data-sn-mode-btn="flashcards">
                ${lucide("rectangle-horizontal", 12)} <span>essential flashcards (${pathCardsCount})</span>
              </button>
            </div>
            <div class="inline-icon-row" style="gap:6px;">
              ${
                state.snMode === "notes"
                  ? `<button type="button" id="snExportPdfBtn" class="btn btn-sm" title="print or save this path's notes as pdf">
                      ${lucide("download", 12)} <span>export pdf</span>
                    </button>`
                  : ""
              }
            </div>
          </div>`
        : ""
    }

    <div id="snContentBody">
      ${
        isAllFlashcards || state.snMode === "flashcards"
          ? renderFlashcardsModeHtml(scopeId, activePath, paths)
          : renderNotesBodyHtml(activePath)
      }
    </div>
  `;

  hydrateIcons(page);
  renderMath(page);

  if (!isAllFlashcards && state.snMode === "notes") {
    renderMermaidInContainer(page);
    mountStudyNotesToc(page, activePath);
  } else {
    cleanupTocDock();
  }

  // Mode toggle buttons
  page.querySelectorAll("[data-sn-mode-btn]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.snMode = btn.getAttribute("data-sn-mode-btn");
      state.snFcModule = "all";
      state.snFcIndex = 0;
      state.snFcFlipped = false;
      const nextHash = state.snMode === "flashcards" ? `#study-notes/${activePath.id}/flashcards` : `#study-notes/${activePath.id}`;
      history.replaceState(null, "", nextHash);
      renderStudyNotesPage(activePath.id, state.snMode === "flashcards" ? "flashcards" : null);
    });
  });

  // Jump from a module card straight into its flashcards
  page.querySelectorAll("[data-sn-mod-fc]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.snMode = "flashcards";
      state.snFcModule = btn.getAttribute("data-sn-mod-fc") || "all";
      state.snFcIndex = 0;
      state.snFcFlipped = false;
      history.replaceState(null, "", `#study-notes/${activePath.id}/flashcards`);
      renderStudyNotesPage(activePath.id, "flashcards");
      document.getElementById("contentLayout")?.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  document.getElementById("snExportPdfBtn")?.addEventListener("click", () => {
    exportPrintablePdf({
      title: activePath?.title || "study notes",
      htmlBody: page.innerHTML,
      filename: `${activePath?.id || "study-notes"}.pdf`,
      onDesktopPrint: () => window.print(),
    });
  });

  // Flashcard controls
  document.getElementById("snFcModuleSelect")?.addEventListener("change", (e) => {
    state.snFcModule = e.target.value;
    state.snFcIndex = 0;
    state.snFcFlipped = false;
    renderStudyNotesPage(scopeId, isAllFlashcards ? null : "flashcards");
  });

  page.querySelectorAll("[data-sn-fc-view]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.snFcView = btn.getAttribute("data-sn-fc-view");
      renderStudyNotesPage(scopeId, isAllFlashcards ? null : "flashcards");
    });
  });

  page.querySelectorAll("[data-sn-fc-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.snFcFilter = btn.getAttribute("data-sn-fc-filter");
      state.snFcIndex = 0;
      state.snFcFlipped = false;
      renderStudyNotesPage(scopeId, isAllFlashcards ? null : "flashcards");
    });
  });

  document.getElementById("snFcShuffleBtn")?.addEventListener("click", () => {
    const cards = getScopedFlashcards(scopeId, paths);
    const ids = cards.map((c) => c.id);
    for (let i = ids.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [ids[i], ids[j]] = [ids[j], ids[i]];
    }
    state.snFcShuffleOrder[scopeId] = ids;
    state.snFcIndex = 0;
    state.snFcFlipped = false;
    showToast("deck shuffled");
    renderStudyNotesPage(scopeId, isAllFlashcards ? null : "flashcards");
  });

  document.getElementById("snFlashcardEl")?.addEventListener("click", () => {
    state.snFcFlipped = !state.snFcFlipped;
    document.getElementById("snFlashcardEl")?.classList.toggle("flipped", state.snFcFlipped);
  });

  const getActiveFiltered = () => {
    const allScoped = getScopedFlashcards(scopeId, paths);
    const stMap = state.progress?.flashcard_status || {};
    const modFiltered =
      state.snFcModule === "all"
        ? allScoped
        : scopeId === "all-flashcards"
        ? allScoped.filter((c) => c.path_id === state.snFcModule)
        : allScoped.filter((c) => c.module_id === state.snFcModule);
    return modFiltered.filter((c) => {
      if (state.snFcFilter === "mastered") return stMap[c.id] === "mastered";
      if (state.snFcFilter === "review") return stMap[c.id] === "review";
      return true;
    });
  };

  const stepDeck = (delta) => {
    const list = getActiveFiltered();
    if (!list.length) return;
    state.snFcIndex = (state.snFcIndex + delta + list.length) % list.length;
    state.snFcFlipped = false;
    renderStudyNotesPage(scopeId, isAllFlashcards ? null : "flashcards");
  };

  document.getElementById("snFcPrevBtn")?.addEventListener("click", () => stepDeck(-1));
  document.getElementById("snFcNextBtn")?.addEventListener("click", () => stepDeck(1));

  async function rateCard(cardId, itemId, status, advance = false) {
    state.progress = await api("/api/progress/flashcard-status", {
      method: "POST",
      body: JSON.stringify({ card_id: cardId, item_id: itemId, status }),
    });
    renderSidebar();
    if (advance) {
      const nextList = getActiveFiltered();
      state.snFcFlipped = false;
      state.snFcIndex = nextList.length ? (state.snFcIndex + 1) % nextList.length : 0;
    }
    renderStudyNotesPage(scopeId, isAllFlashcards ? null : "flashcards");
  }

  document.getElementById("snFcMasteredBtn")?.addEventListener("click", () => {
    const card = getActiveFiltered()[state.snFcIndex];
    if (card) rateCard(card.id, card.module_id || "", "mastered", true);
  });
  document.getElementById("snFcReviewBtn")?.addEventListener("click", () => {
    const card = getActiveFiltered()[state.snFcIndex];
    if (card) rateCard(card.id, card.module_id || "", "review", true);
  });

  page.querySelectorAll("[data-sn-rate-card]").forEach((btn) => {
    btn.addEventListener("click", () => {
      rateCard(
        btn.getAttribute("data-sn-rate-card"),
        btn.getAttribute("data-sn-rate-mod") || "",
        btn.getAttribute("data-sn-rate-val"),
        false
      );
    });
  });
}
