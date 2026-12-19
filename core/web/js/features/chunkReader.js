/* Chunked Reading Recall: splits long units into bite-sized chunks with Gemini MCQ + fill-in-the-blank checks */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { renderSidebar } from "./shell.js";

const STORAGE_KEY = "study_hub_chunk_reader_v2";
const MAX_BLOCKS_PER_CHUNK = 4;
const busyChunks = new Set();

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

function getUnitChunkState(uid) {
  const store = loadStore();
  const s = store[uid];
  return {
    active: Boolean(s?.active),
    index: Math.max(0, Number(s?.index) || 0),
    checks: s?.checks && typeof s.checks === "object" ? s.checks : {},
    answers: s?.answers && typeof s.answers === "object" ? s.answers : {},
  };
}

function setUnitChunkState(uid, patch) {
  const store = loadStore();
  const cur = getUnitChunkState(uid);
  store[uid] = { ...cur, ...patch };
  saveStore(store);
  return store[uid];
}

function normalizeAnswer(str) {
  return String(str || "")
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function groupElementsIntoChunks(container) {
  if (container.classList.contains("lesson-steps")) {
    const steps = [...container.querySelectorAll(":scope > .lesson-step")];
    return steps.map((el) => [el]);
  }
  const kids = [...container.children].filter((el) => {
    const tag = el.tagName?.toLowerCase();
    return tag !== "script" && tag !== "style";
  });
  if (kids.length <= 2) return kids.length ? [kids] : [];

  const chunks = [];
  let current = [];
  for (const el of kids) {
    const tag = el.tagName?.toLowerCase() || "";
    const isHeading = tag === "h2" || tag === "h3" || tag === "h4";
    if (isHeading && current.length > 0) {
      chunks.push(current);
      current = [el];
      continue;
    }
    current.push(el);
    if (current.length >= MAX_BLOCKS_PER_CHUNK && !isHeading) {
      chunks.push(current);
      current = [];
    }
  }
  if (current.length) chunks.push(current);
  if (chunks.length > 1 && chunks[chunks.length - 1].length === 1) {
    const tag = chunks[chunks.length - 1][0].tagName?.toLowerCase();
    if (tag === "h2" || tag === "h3" || tag === "h4") {
      chunks[chunks.length - 2].push(...chunks.pop());
    }
  }
  return chunks;
}

function getChunkContainer(sec) {
  return sec.querySelector(":scope > .lesson-steps") || sec.querySelector(":scope > .md-body");
}

function extractChunkText(group) {
  return group
    .map((el) => (el.innerText || el.textContent || "").trim())
    .filter(Boolean)
    .join("\n\n")
    .slice(0, 3500);
}

function clearChunking(sec) {
  sec.classList.remove("is-chunked");
  sec.querySelectorAll(".cr-chunk-hidden").forEach((el) => el.classList.remove("cr-chunk-hidden"));
  sec.querySelectorAll(".cr-chunk-active").forEach((el) => el.classList.remove("cr-chunk-active"));
  sec.querySelector(":scope > .cr-controls")?.remove();
}

function renderCheckBodyHtml(uid, idx, check, ans, isBusy) {
  if (isBusy) {
    return `<div class="cr-check-empty">generating quick mcq &amp; fill-in-the-blank with gemini…</div>`;
  }
  if (!check) {
    return `<div class="cr-check-empty">generate a quick 2-question concept check (1 mcq + 1 fill-in-the-blank) grounded in this chunk only.</div>`;
  }

  const mcq = check.mcq;
  const fb = check.fill_blank;
  const picked = typeof ans?.mcqPick === "number" ? ans.mcqPick : null;
  const mcqDone = picked !== null && mcq;

  const mcqHtml = mcq
    ? `
      <div class="cr-q-block">
        <div class="cr-q-label">multiple choice</div>
        <div class="cr-q-stem">${escapeHtml(mcq.question)}</div>
        <div class="cr-mcq-choices">
          ${mcq.choices
            .map((ch, ci) => {
              let cls = "cr-choice";
              if (mcqDone) {
                if (ci === mcq.correct_index) cls += " is-correct";
                else if (ci === picked) cls += " is-wrong";
              }
              return `<button type="button" class="${cls}" data-cr-mcq-pick="${ci}">${escapeHtml(ch)}</button>`;
            })
            .join("")}
        </div>
        ${
          mcqDone && mcq.explanation
            ? `<div class="cr-q-expl ${picked === mcq.correct_index ? "is-correct" : "is-wrong"}">${picked === mcq.correct_index ? "correct — " : "not quite — "}${escapeHtml(mcq.explanation)}</div>`
            : ""
        }
      </div>`
    : "";

  const fbChecked = Boolean(ans?.fbChecked);
  const fbCorrect = Boolean(ans?.fbCorrect);
  const fbVal = String(ans?.fbInput || "");
  const fbHtml = fb
    ? `
      <div class="cr-q-block">
        <div class="cr-q-label">fill in the blank</div>
        <div class="cr-q-stem">${escapeHtml(fb.prompt)}</div>
        <div class="cr-fb-row">
          <input
            type="text"
            class="text-input raw-case cr-fb-input ${fbChecked ? (fbCorrect ? "is-correct" : "is-wrong") : ""}"
            placeholder="${fb.hint ? `hint: ${escapeHtml(fb.hint)}` : "type the missing term…"}"
            value="${escapeHtml(fbVal)}"
            data-cr-fb-input
          />
          <button type="button" class="btn btn-sm" data-cr-fb-check>check</button>
          <button type="button" class="btn btn-sm btn-ghost" data-cr-fb-reveal>reveal</button>
        </div>
        ${
          fbChecked
            ? `<div class="cr-q-expl ${fbCorrect ? "is-correct" : "is-wrong"}">
                ${fbCorrect ? `correct — "${escapeHtml(fb.answer)}"` : `answer: "${escapeHtml(fb.answer)}"`}
                ${fb.explanation ? ` · ${escapeHtml(fb.explanation)}` : ""}
              </div>`
            : ""
        }
      </div>`
    : "";

  const modelNote = check.model
    ? `<span class="cr-model-tag">${escapeHtml(check.model)}${check.cost_tier ? ` · ${escapeHtml(check.cost_tier)}` : ""}</span>`
    : "";

  return `${mcqHtml}${fbHtml}${modelNote ? `<div class="cr-meta-row">${modelNote}</div>` : ""}`;
}

function applyChunking(sec, uid) {
  const container = getChunkContainer(sec);
  if (!container) return false;
  const chunks = groupElementsIntoChunks(container);
  if (chunks.length <= 1) {
    clearChunking(sec);
    return false;
  }

  const st = getUnitChunkState(uid);
  const idx = Math.max(0, Math.min(chunks.length - 1, st.index));
  if (idx !== st.index) setUnitChunkState(uid, { index: idx });

  sec.classList.add("is-chunked");
  chunks.forEach((group, gi) => {
    const visible = gi === idx;
    group.forEach((el) => {
      el.classList.toggle("cr-chunk-hidden", !visible);
      el.classList.toggle("cr-chunk-active", visible);
    });
  });

  const existingControls = sec.querySelector(":scope > .cr-controls");
  if (existingControls) existingControls.remove();

  const key = String(idx);
  const busyKey = `${uid}:${key}`;
  const isBusy = busyChunks.has(busyKey);
  const check = st.checks[key] || null;
  const ans = st.answers[key] || {};
  const isLast = idx >= chunks.length - 1;
  const pct = Math.round(((idx + 1) / chunks.length) * 100);
  const unitTitle = sec.getAttribute("data-unit-title") || "unit";
  const modId = state.route?.id || "";

  const controls = document.createElement("div");
  controls.className = "cr-controls";
  controls.innerHTML = `
    <div class="cr-progress-row">
      <div class="cr-progress-track" aria-hidden="true">
        <span class="cr-progress-fill" style="width:${pct}%"></span>
      </div>
      <span class="cr-progress-label">chunk ${idx + 1} of ${chunks.length}</span>
    </div>
    <div class="cr-check-card">
      <div class="cr-check-head">
        <span class="cr-check-title">${lucide("sparkles", 12)} <span>concept check (mcq + blank)</span></span>
        <button type="button" class="btn btn-sm ${check ? "btn-ghost" : ""}" data-cr-gen ${isBusy ? "disabled" : ""}>
          ${lucide(check ? "rotate-ccw" : "sparkles", 12)} <span>${isBusy ? "generating…" : check ? "new check" : "generate check"}</span>
        </button>
      </div>
      ${renderCheckBodyHtml(uid, idx, check, ans, isBusy)}
    </div>
    <div class="cr-btn-row">
      <div class="cr-btn-group">
        <button type="button" class="btn btn-sm btn-ghost" data-cr-prev ${idx === 0 ? "disabled" : ""}>prev</button>
        <button type="button" class="btn btn-sm btn-ghost" data-cr-exit>show all</button>
      </div>
      <div class="cr-btn-group">
        ${
          isLast
            ? `<button type="button" class="btn btn-sm btn-primary" data-cr-finish>
                ${lucide("check-circle-2", 12)} <span>all chunks done · go to questions</span>
              </button>`
            : `<button type="button" class="btn btn-sm btn-primary" data-cr-next>
                <span>got it · next chunk</span>
              </button>`
        }
      </div>
    </div>
  `;

  container.insertAdjacentElement("afterend", controls);

  controls.querySelector("[data-cr-gen]")?.addEventListener("click", async () => {
    const chunkText = extractChunkText(chunks[idx]);
    if (chunkText.length < 20) {
      return showToast("this chunk is too short to generate questions");
    }
    busyChunks.add(busyKey);
    applyChunking(sec, uid);
    try {
      const res = await api("/api/gemini/chunk-check", {
        method: "POST",
        body: JSON.stringify({
          module_id: modId,
          unit_title: unitTitle,
          chunk_index: idx,
          chunk_text: chunkText,
        }),
      });
      const cur = getUnitChunkState(uid);
      setUnitChunkState(uid, {
        checks: { ...cur.checks, [key]: { mcq: res.mcq, fill_blank: res.fill_blank, model: res.model, cost_tier: res.cost_tier } },
        answers: { ...cur.answers, [key]: {} },
      });
      refreshUsage(renderSidebar);
    } catch (err) {
      showToast(err.message || "failed to generate chunk check");
    } finally {
      busyChunks.delete(busyKey);
      applyChunking(sec, uid);
    }
  });

  controls.querySelectorAll("[data-cr-mcq-pick]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pick = Number(btn.getAttribute("data-cr-mcq-pick"));
      const cur = getUnitChunkState(uid);
      setUnitChunkState(uid, {
        answers: { ...cur.answers, [key]: { ...(cur.answers[key] || {}), mcqPick: pick } },
      });
      applyChunking(sec, uid);
    });
  });

  const fbInput = controls.querySelector("[data-cr-fb-input]");
  const saveFbInput = () => {
    const cur = getUnitChunkState(uid);
    setUnitChunkState(uid, {
      answers: { ...cur.answers, [key]: { ...(cur.answers[key] || {}), fbInput: fbInput?.value || "" } },
    });
  };
  fbInput?.addEventListener("input", saveFbInput);
  fbInput?.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      controls.querySelector("[data-cr-fb-check]")?.click();
    }
  });

  controls.querySelector("[data-cr-fb-check]")?.addEventListener("click", () => {
    if (!check?.fill_blank) return;
    const raw = fbInput?.value || "";
    const norm = normalizeAnswer(raw);
    const accepted = [check.fill_blank.answer, ...(check.fill_blank.acceptable || [])].map(normalizeAnswer).filter(Boolean);
    const ok = Boolean(norm) && accepted.some((a) => a === norm);
    const cur = getUnitChunkState(uid);
    setUnitChunkState(uid, {
      answers: { ...cur.answers, [key]: { ...(cur.answers[key] || {}), fbInput: raw, fbChecked: true, fbCorrect: ok } },
    });
    applyChunking(sec, uid);
  });

  controls.querySelector("[data-cr-fb-reveal]")?.addEventListener("click", () => {
    if (!check?.fill_blank) return;
    const cur = getUnitChunkState(uid);
    setUnitChunkState(uid, {
      answers: { ...cur.answers, [key]: { ...(cur.answers[key] || {}), fbInput: check.fill_blank.answer, fbChecked: true, fbCorrect: false } },
    });
    applyChunking(sec, uid);
  });

  controls.querySelector("[data-cr-prev]")?.addEventListener("click", () => {
    setUnitChunkState(uid, { active: true, index: Math.max(0, idx - 1) });
    applyChunking(sec, uid);
    sec.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  controls.querySelector("[data-cr-next]")?.addEventListener("click", () => {
    setUnitChunkState(uid, { active: true, index: Math.min(chunks.length - 1, idx + 1) });
    applyChunking(sec, uid);
    sec.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  controls.querySelector("[data-cr-exit]")?.addEventListener("click", () => {
    setUnitChunkState(uid, { active: false });
    clearChunking(sec);
    syncToggleButton(sec, false);
  });

  controls.querySelector("[data-cr-finish]")?.addEventListener("click", () => {
    setUnitChunkState(uid, { active: false, index: 0 });
    clearChunking(sec);
    syncToggleButton(sec, false);
    const quizEl = sec.querySelector(".unit-quiz-wrap");
    if (quizEl) {
      quizEl.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    showToast("all chunks reviewed — try the unit questions");
  });

  return true;
}

function syncToggleButton(sec, active) {
  const btn = sec.querySelector("[data-cr-toggle]");
  if (!btn) return;
  btn.classList.toggle("is-active", active);
  const lbl = btn.querySelector("span");
  if (lbl) lbl.textContent = active ? "full view" : "chunk mode";
}

export function renderChunkToggleBtnHtml(uid) {
  const active = getUnitChunkState(uid).active;
  return `<button type="button" class="btn btn-sm btn-ghost ${active ? "is-active" : ""}" data-cr-toggle="${escapeHtml(uid)}" title="break this unit into bite-sized chunks with gemini mcq + fill-in-the-blank checks">
    ${lucide("layers", 12)} <span>${active ? "full view" : "chunk mode"}</span>
  </button>`;
}

export function wireChunkReaders(page) {
  page.querySelectorAll('.unit-section[data-is-content="1"]').forEach((sec) => {
    const uid = sec.id;
    if (!uid) return;
    const container = getChunkContainer(sec);
    const toggleBtn = sec.querySelector(`[data-cr-toggle="${CSS.escape(uid)}"]`);
    if (!container || !toggleBtn) return;

    const chunks = groupElementsIntoChunks(container);
    if (chunks.length <= 1) {
      toggleBtn.style.display = "none";
      return;
    }

    if (getUnitChunkState(uid).active) {
      applyChunking(sec, uid);
      syncToggleButton(sec, true);
    }

    toggleBtn.addEventListener("click", () => {
      const nextActive = !sec.classList.contains("is-chunked");
      setUnitChunkState(uid, { active: nextActive });
      if (nextActive) {
        const applied = applyChunking(sec, uid);
        syncToggleButton(sec, applied);
        if (applied) showToast("chunk mode on — read one section at a time");
      } else {
        clearChunking(sec);
        syncToggleButton(sec, false);
      }
    });
  });
}
