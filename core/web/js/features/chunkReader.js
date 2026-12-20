/* Full-Screen Chunked Reading Mode: 1 Gemini call splits a unit into balanced chunks + easy MCQs & fill-in-the-blanks */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, renderSimpleMarkdown, showToast } from "../components/ui.js";
import { renderMath } from "../math.js";
import { renderSidebar } from "./shell.js";

const STORAGE_KEY = "study_hub_unit_chunks_v3";

let overlayEl = null;
let keyHandler = null;
let prevOverflow = "";
let activeSession = null;

function loadStore() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function saveStore(store) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
  } catch {
    // ignore storage errors
  }
}

function getCachedUnit(uid) {
  const store = loadStore();
  return store[uid] || null;
}

function setCachedUnit(uid, data) {
  const store = loadStore();
  if (data) store[uid] = data;
  else delete store[uid];
  saveStore(store);
}

function normalizeAnswer(str) {
  return String(str || "")
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function closeChunkOverlay() {
  if (keyHandler) {
    document.removeEventListener("keydown", keyHandler);
    keyHandler = null;
  }
  if (overlayEl) {
    overlayEl.remove();
    overlayEl = null;
  }
  document.body.style.overflow = prevOverflow;
  activeSession = null;
}

function renderMcqsHtml(mcqs, ans) {
  if (!Array.isArray(mcqs) || !mcqs.length) return "";
  const picks = ans.mcqPicks || {};
  return mcqs
    .map((mcq, mi) => {
      const picked = typeof picks[mi] === "number" ? picks[mi] : null;
      const done = picked !== null;
      return `
        <div class="cfs-q-block">
          <div class="cfs-q-label">multiple choice ${mcqs.length > 1 ? mi + 1 : ""}</div>
          <div class="cfs-q-stem">${escapeHtml(mcq.question)}</div>
          <div class="cfs-mcq-choices">
            ${(mcq.choices || [])
              .map((ch, ci) => {
                let cls = "cfs-choice";
                if (done) {
                  if (ci === mcq.correct_index) cls += " is-correct";
                  else if (ci === picked) cls += " is-wrong";
                }
                return `<button type="button" class="${cls}" data-cfs-mcq="${mi}" data-cfs-choice="${ci}">${escapeHtml(ch)}</button>`;
              })
              .join("")}
          </div>
          ${
            done && mcq.explanation
              ? `<div class="cfs-q-expl ${picked === mcq.correct_index ? "is-correct" : "is-wrong"}">${picked === mcq.correct_index ? "correct — " : "not quite — "}${escapeHtml(mcq.explanation)}</div>`
              : ""
          }
        </div>`;
    })
    .join("");
}

function renderBlanksHtml(blanks, ans) {
  if (!Array.isArray(blanks) || !blanks.length) return "";
  const fbState = ans.blanks || {};
  return blanks
    .map((fb, fi) => {
      const st = fbState[fi] || {};
      const checked = Boolean(st.checked);
      const ok = Boolean(st.correct);
      const val = String(st.input || "");
      return `
        <div class="cfs-q-block">
          <div class="cfs-q-label">fill in the blank ${blanks.length > 1 ? fi + 1 : ""}</div>
          <div class="cfs-q-stem">${escapeHtml(fb.prompt)}</div>
          <div class="cfs-fb-row">
            <input
              type="text"
              class="text-input raw-case cfs-fb-input ${checked ? (ok ? "is-correct" : "is-wrong") : ""}"
              placeholder="${fb.hint ? `hint: ${escapeHtml(fb.hint)}` : "type the missing term…"}"
              value="${escapeHtml(val)}"
              data-cfs-fb-input="${fi}"
            />
            <button type="button" class="btn btn-sm" data-cfs-fb-check="${fi}">check</button>
            <button type="button" class="btn btn-sm btn-ghost" data-cfs-fb-reveal="${fi}">reveal</button>
          </div>
          ${
            checked
              ? `<div class="cfs-q-expl ${ok ? "is-correct" : "is-wrong"}">
                  ${ok ? `correct — "${escapeHtml(fb.answer)}"` : `answer: "${escapeHtml(fb.answer)}"`}
                  ${fb.explanation ? ` · ${escapeHtml(fb.explanation)}` : ""}
                </div>`
              : ""
          }
        </div>`;
    })
    .join("");
}

function saveSessionAnswers() {
  if (!activeSession) return;
  const cached = getCachedUnit(activeSession.uid);
  if (!cached) return;
  setCachedUnit(activeSession.uid, {
    ...cached,
    lastIndex: activeSession.index,
    answers: activeSession.answers,
  });
}

function renderOverlay() {
  if (!overlayEl || !activeSession) return;
  const { uid, title, chunks, index, loading, error, model, costTier, answers } = activeSession;
  const total = chunks.length;
  const pct = total ? Math.round(((index + 1) / total) * 100) : 0;

  let bodyHtml = "";
  let footerHtml = "";

  if (loading) {
    bodyHtml = `
      <div class="cfs-state-box">
        <div class="cfs-spinner"></div>
        <h3>splitting unit into digestible chunks…</h3>
        <p class="muted-text">one gemini pass builds balanced reading sections plus easy mcqs and fill-in-the-blanks for each chunk.</p>
      </div>`;
  } else if (error) {
    bodyHtml = `
      <div class="cfs-state-box">
        <h3>couldn't build chunks</h3>
        <p class="muted-text">${escapeHtml(error)}</p>
        <div style="display:flex;gap:8px;margin-top:8px;">
          <button type="button" class="btn btn-sm btn-primary" data-cfs-regen>${lucide("rotate-ccw", 12)} <span>try again</span></button>
          <button type="button" class="btn btn-sm btn-ghost" data-cfs-close>close</button>
        </div>
      </div>`;
  } else if (total > 0) {
    const ch = chunks[index];
    const chKey = String(index);
    const ans = answers[chKey] || { mcqPicks: {}, blanks: {} };
    const mcqCount = (ch.mcqs || []).length;
    const fbCount = (ch.fill_blanks || []).length;
    const isLast = index >= total - 1;

    bodyHtml = `
      <article class="cfs-article">
        <div class="cfs-chunk-kicker">chunk ${index + 1} of ${total}</div>
        <h1 class="cfs-chunk-title">${escapeHtml(ch.title || `part ${index + 1}`)}</h1>
        <div class="cfs-content md-body">${renderSimpleMarkdown(ch.content_md || "")}</div>

        ${
          mcqCount || fbCount
            ? `
              <section class="cfs-checks">
                <div class="cfs-checks-head">
                  <span class="cfs-checks-title">${lucide("sparkles", 13)} <span>quick check</span></span>
                  <span class="cfs-checks-meta">${mcqCount ? `${mcqCount} mcq` : ""}${mcqCount && fbCount ? " · " : ""}${fbCount ? `${fbCount} fill-in-the-blank` : ""}</span>
                </div>
                ${renderMcqsHtml(ch.mcqs, ans)}
                ${renderBlanksHtml(ch.fill_blanks, ans)}
              </section>`
            : ""
        }
      </article>
    `;

    footerHtml = `
      <footer class="cfs-footer">
        <button type="button" class="btn btn-sm btn-ghost" data-cfs-prev ${index === 0 ? "disabled" : ""}>prev</button>
        <div class="cfs-dots" role="tablist" aria-label="chunks">
          ${chunks
            .map(
              (_, i) =>
                `<button type="button" class="cfs-dot ${i === index ? "is-active" : i < index ? "is-done" : ""}" data-cfs-jump="${i}" title="chunk ${i + 1}"></button>`
            )
            .join("")}
        </div>
        ${
          isLast
            ? `<button type="button" class="btn btn-sm btn-primary" data-cfs-finish>
                ${lucide("check-circle-2", 13)} <span>finish &amp; go to unit questions</span>
              </button>`
            : `<button type="button" class="btn btn-sm btn-primary" data-cfs-next>
                <span>next chunk</span>
              </button>`
        }
      </footer>
    `;
  }

  overlayEl.innerHTML = `
    <div class="cfs-shell" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}">
      <header class="cfs-header">
        <div class="cfs-head-left">
          <span class="cfs-unit-badge">${lucide("layers", 12)} <span>chunk mode</span></span>
          <span class="cfs-unit-title">${escapeHtml(title)}</span>
          ${model ? `<span class="cfs-model-tag">${escapeHtml(model)}${costTier ? ` · ${escapeHtml(costTier)}` : ""}</span>` : ""}
        </div>
        <div class="cfs-head-right">
          ${total ? `<span class="cfs-progress-text">${index + 1}/${total}</span>` : ""}
          ${!loading && total ? `<button type="button" class="btn btn-sm btn-ghost" data-cfs-regen title="regenerate chunks with gemini">${lucide("rotate-ccw", 12)} <span>regenerate</span></button>` : ""}
          <button type="button" class="btn btn-sm btn-ghost" data-cfs-close title="close (esc)"><span>close</span></button>
        </div>
      </header>
      ${total ? `<div class="cfs-top-progress"><span style="width:${pct}%"></span></div>` : ""}
      <main class="cfs-main" id="cfsMainScroll">${bodyHtml}</main>
      ${footerHtml}
    </div>
  `;

  renderMath(overlayEl);
  wireOverlayEvents(uid);
}

function wireOverlayEvents(uid) {
  if (!overlayEl || !activeSession) return;
  overlayEl.querySelectorAll("[data-cfs-close]").forEach((el) => el.addEventListener("click", closeChunkOverlay));
  overlayEl.querySelector("[data-cfs-regen]")?.addEventListener("click", () => loadChunksForUnit(activeSession.modId, uid, activeSession.title, true));

  overlayEl.querySelector("[data-cfs-prev]")?.addEventListener("click", () => {
    if (activeSession.index > 0) {
      activeSession.index -= 1;
      saveSessionAnswers();
      renderOverlay();
      document.getElementById("cfsMainScroll")?.scrollTo({ top: 0, behavior: "smooth" });
    }
  });

  overlayEl.querySelector("[data-cfs-next]")?.addEventListener("click", () => {
    if (activeSession.index < activeSession.chunks.length - 1) {
      activeSession.index += 1;
      saveSessionAnswers();
      renderOverlay();
      document.getElementById("cfsMainScroll")?.scrollTo({ top: 0, behavior: "smooth" });
    }
  });

  overlayEl.querySelectorAll("[data-cfs-jump]").forEach((dot) => {
    dot.addEventListener("click", () => {
      const target = Number(dot.getAttribute("data-cfs-jump"));
      if (Number.isFinite(target) && target >= 0 && target < activeSession.chunks.length) {
        activeSession.index = target;
        saveSessionAnswers();
        renderOverlay();
        document.getElementById("cfsMainScroll")?.scrollTo({ top: 0, behavior: "smooth" });
      }
    });
  });

  overlayEl.querySelector("[data-cfs-finish]")?.addEventListener("click", () => {
    const unitId = activeSession.uid;
    closeChunkOverlay();
    const sec = document.getElementById(unitId);
    const quizEl = sec?.querySelector(".unit-quiz-wrap") || sec;
    quizEl?.scrollIntoView({ behavior: "smooth", block: "start" });
    showToast("all chunks done — try the unit questions");
  });

  const chKey = String(activeSession.index);
  const ensureAns = () => {
    if (!activeSession.answers[chKey]) activeSession.answers[chKey] = { mcqPicks: {}, blanks: {} };
    if (!activeSession.answers[chKey].mcqPicks) activeSession.answers[chKey].mcqPicks = {};
    if (!activeSession.answers[chKey].blanks) activeSession.answers[chKey].blanks = {};
    return activeSession.answers[chKey];
  };

  overlayEl.querySelectorAll("[data-cfs-mcq]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mi = Number(btn.getAttribute("data-cfs-mcq"));
      const ci = Number(btn.getAttribute("data-cfs-choice"));
      const ans = ensureAns();
      ans.mcqPicks[mi] = ci;
      saveSessionAnswers();
      const scrollTop = document.getElementById("cfsMainScroll")?.scrollTop || 0;
      renderOverlay();
      const main = document.getElementById("cfsMainScroll");
      if (main) main.scrollTop = scrollTop;
    });
  });

  overlayEl.querySelectorAll("[data-cfs-fb-input]").forEach((input) => {
    const fi = Number(input.getAttribute("data-cfs-fb-input"));
    input.addEventListener("input", () => {
      const ans = ensureAns();
      ans.blanks[fi] = { ...(ans.blanks[fi] || {}), input: input.value };
      saveSessionAnswers();
    });
    input.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        overlayEl?.querySelector(`[data-cfs-fb-check="${fi}"]`)?.click();
      }
    });
  });

  overlayEl.querySelectorAll("[data-cfs-fb-check]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const fi = Number(btn.getAttribute("data-cfs-fb-check"));
      const fb = activeSession.chunks[activeSession.index]?.fill_blanks?.[fi];
      if (!fb) return;
      const inputEl = overlayEl.querySelector(`[data-cfs-fb-input="${fi}"]`);
      const raw = inputEl?.value || "";
      const norm = normalizeAnswer(raw);
      const accepted = [fb.answer, ...(fb.acceptable || [])].map(normalizeAnswer).filter(Boolean);
      const ok = Boolean(norm) && accepted.some((a) => a === norm);
      const ans = ensureAns();
      ans.blanks[fi] = { input: raw, checked: true, correct: ok };
      saveSessionAnswers();
      const scrollTop = document.getElementById("cfsMainScroll")?.scrollTop || 0;
      renderOverlay();
      const main = document.getElementById("cfsMainScroll");
      if (main) main.scrollTop = scrollTop;
    });
  });

  overlayEl.querySelectorAll("[data-cfs-fb-reveal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const fi = Number(btn.getAttribute("data-cfs-fb-reveal"));
      const fb = activeSession.chunks[activeSession.index]?.fill_blanks?.[fi];
      if (!fb) return;
      const ans = ensureAns();
      ans.blanks[fi] = { input: fb.answer, checked: true, correct: false };
      saveSessionAnswers();
      const scrollTop = document.getElementById("cfsMainScroll")?.scrollTop || 0;
      renderOverlay();
      const main = document.getElementById("cfsMainScroll");
      if (main) main.scrollTop = scrollTop;
    });
  });
}

async function loadChunksForUnit(modId, uid, title, force = false) {
  if (!activeSession || activeSession.uid !== uid) return;
  if (!force) {
    const cached = getCachedUnit(uid);
    if (cached && Array.isArray(cached.chunks) && cached.chunks.length) {
      activeSession.chunks = cached.chunks;
      activeSession.index = Math.max(0, Math.min(cached.chunks.length - 1, Number(cached.lastIndex) || 0));
      activeSession.answers = cached.answers || {};
      activeSession.model = cached.model || "";
      activeSession.costTier = cached.costTier || "";
      activeSession.loading = false;
      activeSession.error = "";
      renderOverlay();
      return;
    }
  }

  activeSession.loading = true;
  activeSession.error = "";
  renderOverlay();

  try {
    const res = await api("/api/gemini/unit-chunks", {
      method: "POST",
      body: JSON.stringify({ module_id: modId, unit_id: uid }),
    });
    if (!activeSession || activeSession.uid !== uid) return;
    const chunks = Array.isArray(res.chunks) ? res.chunks : [];
    activeSession.chunks = chunks;
    activeSession.index = 0;
    activeSession.answers = {};
    activeSession.model = res.model || "";
    activeSession.costTier = res.cost_tier || "";
    activeSession.loading = false;
    activeSession.error = "";
    setCachedUnit(uid, {
      chunks,
      lastIndex: 0,
      answers: {},
      model: res.model || "",
      costTier: res.cost_tier || "",
    });
    refreshUsage(renderSidebar);
    renderOverlay();
  } catch (err) {
    if (!activeSession || activeSession.uid !== uid) return;
    activeSession.loading = false;
    activeSession.error = err.message || "failed to generate unit chunks";
    renderOverlay();
  }
}

export function openChunkFullscreen(modId, uid, title) {
  closeChunkOverlay();
  prevOverflow = document.body.style.overflow;
  document.body.style.overflow = "hidden";

  activeSession = {
    modId,
    uid,
    title: title || "unit",
    chunks: [],
    index: 0,
    answers: {},
    model: "",
    costTier: "",
    loading: true,
    error: "",
  };

  overlayEl = document.createElement("div");
  overlayEl.className = "cfs-overlay";
  document.body.appendChild(overlayEl);

  keyHandler = (ev) => {
    if (ev.key === "Escape") closeChunkOverlay();
  };
  document.addEventListener("keydown", keyHandler);

  loadChunksForUnit(modId, uid, title, false);
}

export function renderChunkToggleBtnHtml(uid) {
  const hasCache = Boolean(getCachedUnit(uid)?.chunks?.length);
  return `<button type="button" class="btn btn-sm btn-ghost ${hasCache ? "is-active" : ""}" data-cr-toggle="${escapeHtml(uid)}" title="open full-screen chunked reading with easy mcqs & fill-in-the-blanks (1 gemini call)">
    ${lucide("maximize-2", 12)} <span>${hasCache ? "chunk reader" : "chunk mode"}</span>
  </button>`;
}

export function wireChunkReaders(page) {
  const modId = state.route?.id || "";
  page.querySelectorAll('.unit-section[data-is-content="1"]').forEach((sec) => {
    const uid = sec.id;
    const title = sec.getAttribute("data-unit-title") || "unit";
    const btn = sec.querySelector(`[data-cr-toggle="${CSS.escape(uid)}"]`);
    if (!uid || !btn) return;
    btn.addEventListener("click", () => openChunkFullscreen(modId, uid, title));
  });
}
