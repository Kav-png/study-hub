/* Timed Unit Reading Challenge with 4-Star System & Viewport Auto-Pause/Resume */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, formatClock } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { celebrateCompletion } from "./celebration.js";

export const UNIT_CHALLENGE_TIERS = [
  { id: "challenging", label: "challenging", stars: 4, limitSec: 300, minScore: 80, desc: "under 5m · 80%+" },
  { id: "moderate", label: "moderate", stars: 3, limitSec: 600, minScore: 85, desc: "under 10m · 85%+" },
  { id: "timely", label: "timely", stars: 2, limitSec: 900, minScore: 90, desc: "under 15m · 90%+" },
  { id: "untimed", label: "untimed", stars: 1, limitSec: null, minScore: 75, desc: "no limit · 75%+" },
];

const TIER_BY_ID = Object.fromEntries(UNIT_CHALLENGE_TIERS.map((t) => [t.id, t]));
const STORAGE_KEY = "study_hub_unit_challenges_v1";

let activeTickId = null;
let viewportCleanup = null;
let currentPage = null;

function loadDrafts() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function saveDraft(uid, rec) {
  try {
    const all = loadDrafts();
    if (rec) {
      all[uid] = {
        tier: rec.tier,
        elapsedSec: rec.elapsedSec,
        warnedLow: rec.warnedLow,
        warnedUrgent: rec.warnedUrgent,
        warnedOver: rec.warnedOver,
        manualPaused: rec.manualPaused,
      };
    } else {
      delete all[uid];
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(all));
  } catch {
    // ignore storage errors
  }
}

export function getTierMeta(tierId) {
  return TIER_BY_ID[tierId] || TIER_BY_ID.untimed;
}

export function getUnitChallengeState(uid) {
  if (!state.unitChallenges[uid]) {
    const saved = loadDrafts()[uid];
    if (saved && TIER_BY_ID[saved.tier]) {
      state.unitChallenges[uid] = {
        unitId: uid,
        tier: saved.tier,
        elapsedSec: Math.max(0, Number(saved.elapsedSec) || 0),
        running: false,
        manualPaused: Boolean(saved.manualPaused),
        pauseReason: "paused",
        pickerOpen: false,
        warnedLow: Boolean(saved.warnedLow),
        warnedUrgent: Boolean(saved.warnedUrgent),
        warnedOver: Boolean(saved.warnedOver),
      };
    }
  }
  return state.unitChallenges[uid] || null;
}

export function renderStarsHtml(earned = 0, total = 4, size = 12) {
  const n = Math.max(0, Math.min(total, Number(earned) || 0));
  let html = "";
  for (let i = 1; i <= total; i += 1) {
    html += `<span class="uc-star ${i <= n ? "is-filled" : "is-empty"}">${lucide("star", size)}</span>`;
  }
  return `<span class="uc-stars" aria-label="${n} of ${total} stars" title="${n}/${total} stars">${html}</span>`;
}

function formatTimerReadout(rec) {
  const tier = getTierMeta(rec.tier);
  if (tier.limitSec == null) {
    return { text: `${formatClock(rec.elapsedSec)} elapsed`, cls: "" };
  }
  const rem = tier.limitSec - rec.elapsedSec;
  if (rem < 0) {
    return { text: `+${formatClock(Math.abs(rem))} over`, cls: "uc-over" };
  }
  const warnThreshold = Math.round(tier.limitSec * 0.2);
  const cls = rem <= 30 ? "uc-urgent" : rem <= warnThreshold ? "uc-warn" : "";
  return { text: `${formatClock(rem)} left`, cls };
}

function statusLabelFor(rec) {
  if (rec.running) return "reading";
  if (rec.manualPaused) return "paused";
  if (rec.pauseReason === "quiz") return "paused · on questions";
  if (rec.pauseReason === "away") return "paused · away";
  if (rec.pauseReason === "submitted") return "paused · review ready";
  return "paused";
}

function stopTick() {
  if (activeTickId) {
    clearInterval(activeTickId);
    activeTickId = null;
  }
}

function ensureTick() {
  if (activeTickId) return;
  activeTickId = setInterval(() => {
    let anyRunning = false;
    for (const [uid, rec] of Object.entries(state.unitChallenges)) {
      if (!rec || !rec.running) continue;
      anyRunning = true;
      rec.elapsedSec += 1;
      const tier = getTierMeta(rec.tier);
      if (tier.limitSec != null) {
        const rem = tier.limitSec - rec.elapsedSec;
        const warnAt = Math.round(tier.limitSec * 0.2);
        if (rem <= warnAt && rem > 30 && !rec.warnedLow) {
          rec.warnedLow = true;
          showToast(`${formatClock(rem)} left on ${tier.label} challenge — wrap up notes & try the questions`);
        } else if (rem <= 30 && rem > 0 && !rec.warnedUrgent) {
          rec.warnedUrgent = true;
          showToast(`30 seconds left on ${tier.label} challenge`);
        } else if (rem < 0 && !rec.warnedOver) {
          rec.warnedOver = true;
          showToast("time limit passed — finish for a lower star or reset to retry");
        }
      }
      if (rec.elapsedSec % 5 === 0) saveDraft(uid, rec);
      paintUnitChallengeUi(uid);
    }
    if (!anyRunning) stopTick();
  }, 1000);
}

function paintUnitChallengeUi(uid) {
  if (!currentPage) return;
  const host = currentPage.querySelector(`[data-uc-host="${CSS.escape(uid)}"]`);
  if (!host) return;
  const rec = getUnitChallengeState(uid);
  if (!rec) return;
  const readout = formatTimerReadout(rec);
  const timeEl = host.querySelector("[data-uc-time]");
  const statusEl = host.querySelector("[data-uc-status]");
  const pillEl = host.querySelector("[data-uc-pill]");
  if (timeEl) timeEl.textContent = readout.text;
  if (statusEl) statusEl.textContent = statusLabelFor(rec);
  if (pillEl) {
    pillEl.classList.remove("is-running", "is-paused", "uc-warn", "uc-urgent", "uc-over");
    pillEl.classList.add(rec.running ? "is-running" : "is-paused");
    if (readout.cls) pillEl.classList.add(readout.cls);
  }
  paintFloatingPill(uid);
}

function paintFloatingPill(preferredUid = null) {
  let pill = document.getElementById("ucFloatingPill");
  const activeEntry =
    (preferredUid && state.unitChallenges[preferredUid] && !state.unitChallenges[preferredUid].pickerOpen
      ? [preferredUid, state.unitChallenges[preferredUid]]
      : null) ||
    Object.entries(state.unitChallenges).find(([, r]) => r && r.running) ||
    Object.entries(state.unitChallenges).find(([, r]) => r && r.elapsedSec > 0 && !r.pickerOpen);

  if (!activeEntry || state.route?.view !== "module") {
    if (pill) pill.remove();
    return;
  }
  const [uid, rec] = activeEntry;
  if (!currentPage?.querySelector(`[data-uc-host="${CSS.escape(uid)}"]`)) {
    if (pill) pill.remove();
    return;
  }
  if (!pill) {
    pill = document.createElement("div");
    pill.id = "ucFloatingPill";
    pill.className = "uc-floating-pill";
    document.body.appendChild(pill);
  }
  const tier = getTierMeta(rec.tier);
  const readout = formatTimerReadout(rec);
  pill.className = `uc-floating-pill ${rec.running ? "is-running" : "is-paused"} ${readout.cls}`.trim();
  pill.innerHTML = `
    <span class="uc-dot"></span>
    <span class="uc-fp-tier">${escapeHtml(tier.label)}</span>
    <span class="uc-fp-time">${escapeHtml(readout.text)}</span>
    <span class="uc-fp-status">${escapeHtml(statusLabelFor(rec))}</span>
    <button type="button" class="uc-fp-btn" data-uc-fp-toggle="${escapeHtml(uid)}" title="${rec.running ? "pause timer" : "resume timer"}">${lucide(rec.running ? "pause" : "play", 11)}</button>
  `;
  pill.querySelector("[data-uc-fp-toggle]")?.addEventListener("click", () => {
    toggleManualPause(uid);
  });
}

function rerenderHost(uid) {
  if (!currentPage) return;
  const host = currentPage.querySelector(`[data-uc-host="${CSS.escape(uid)}"]`);
  if (!host) return;
  const title = host.getAttribute("data-uc-title") || "";
  host.innerHTML = renderUnitChallengeBarInnerHtml(uid, title);
  wireSingleHost(host, uid);
  paintFloatingPill(uid);
}

export function startUnitChallenge(uid, tierId) {
  const tier = getTierMeta(tierId);
  for (const [otherUid, other] of Object.entries(state.unitChallenges)) {
    if (otherUid !== uid && other?.running) {
      other.running = false;
      other.pauseReason = "away";
      saveDraft(otherUid, other);
      rerenderHost(otherUid);
    }
  }
  state.unitChallenges[uid] = {
    unitId: uid,
    tier: tier.id,
    elapsedSec: 0,
    running: true,
    manualPaused: false,
    pauseReason: "reading",
    pickerOpen: false,
    warnedLow: false,
    warnedUrgent: false,
    warnedOver: false,
  };
  saveDraft(uid, state.unitChallenges[uid]);
  ensureTick();
  rerenderHost(uid);
  showToast(
    tier.limitSec != null
      ? `started ${tier.label} (${formatClock(tier.limitSec)} · ${tier.minScore}%+) — timer pauses on questions`
      : `started untimed unit (${tier.minScore}%+ for 1 star)`
  );
}

export function toggleManualPause(uid) {
  const rec = getUnitChallengeState(uid);
  if (!rec) return;
  if (rec.running) {
    rec.running = false;
    rec.manualPaused = true;
    rec.pauseReason = "paused";
  } else {
    rec.manualPaused = false;
    rec.running = true;
    rec.pauseReason = "reading";
    ensureTick();
  }
  saveDraft(uid, rec);
  rerenderHost(uid);
}

export function resetUnitChallenge(uid) {
  delete state.unitChallenges[uid];
  saveDraft(uid, null);
  rerenderHost(uid);
  paintFloatingPill();
  showToast("unit timer reset");
}

export function resumeAndScrollToNotes(uid) {
  const rec = getUnitChallengeState(uid);
  if (rec) {
    rec.manualPaused = false;
    rec.running = true;
    rec.pauseReason = "reading";
    saveDraft(uid, rec);
    ensureTick();
    rerenderHost(uid);
  }
  const sec = document.getElementById(uid);
  sec?.scrollIntoView({ behavior: "smooth", block: "start" });
}

export function renderUnitChallengeBarInnerHtml(uid, title = "") {
  const saved = state.progress?.unit_challenges?.[uid] || null;
  const bestStars = Number(saved?.stars || 0);
  const rec = getUnitChallengeState(uid);
  const isPickerOpen = Boolean(rec?.pickerOpen);

  const metaHtml = saved
    ? `<span class="uc-best-meta">best ${saved.best_score}%${saved.best_elapsed_sec ? ` · ${formatClock(saved.best_elapsed_sec)}` : ""}</span>`
    : "";

  if (!rec || isPickerOpen) {
    return `
      <div class="uc-bar-row">
        <div class="uc-left">
          ${renderStarsHtml(bestStars, 4, 13)}
          <span class="uc-star-count">${bestStars}/4</span>
          ${metaHtml}
        </div>
        <div class="uc-right">
          <button type="button" class="btn btn-sm ${isPickerOpen ? "btn-ghost" : "btn-primary"}" data-uc-open-picker="${escapeHtml(uid)}" title="start a timed reading challenge for ${escapeHtml(title || "this unit")}">
            ${lucide("timer", 12)} <span>${isPickerOpen ? "close" : bestStars > 0 ? "retry challenge" : "start unit"}</span>
          </button>
        </div>
      </div>
      ${
        isPickerOpen
          ? `<div class="uc-picker">
              ${UNIT_CHALLENGE_TIERS.map(
                (t) => `
                <button type="button" class="uc-tier-opt" data-uc-start="${escapeHtml(uid)}" data-uc-tier="${escapeHtml(t.id)}">
                  <span class="uc-tier-top">${renderStarsHtml(t.stars, 4, 11)} <strong>${escapeHtml(t.label)}</strong></span>
                  <span class="uc-tier-desc">${escapeHtml(t.desc)}</span>
                </button>`
              ).join("")}
            </div>`
          : ""
      }
    `;
  }

  const tier = getTierMeta(rec.tier);
  const readout = formatTimerReadout(rec);
  return `
    <div class="uc-bar-row">
      <div class="uc-left">
        ${renderStarsHtml(bestStars, 4, 13)}
        <span class="uc-star-count">${bestStars}/4</span>
        ${metaHtml}
      </div>
      <div class="uc-right">
        <div class="uc-active-pill ${rec.running ? "is-running" : "is-paused"} ${readout.cls}" data-uc-pill>
          <span class="uc-dot"></span>
          <span class="uc-tier-badge">${escapeHtml(tier.label)} · ${tier.minScore}%+</span>
          <span class="uc-time" data-uc-time>${escapeHtml(readout.text)}</span>
          <span class="uc-status" data-uc-status>${escapeHtml(statusLabelFor(rec))}</span>
        </div>
        <button type="button" class="btn btn-sm btn-ghost" data-uc-toggle="${escapeHtml(uid)}" title="${rec.running ? "pause timer" : "resume timer"}">
          ${lucide(rec.running ? "pause" : "play", 12)} <span>${rec.running ? "pause" : "resume"}</span>
        </button>
        <button type="button" class="btn btn-sm btn-ghost" data-uc-reset="${escapeHtml(uid)}" title="stop and reset timer">
          ${lucide("rotate-ccw", 12)}
        </button>
      </div>
    </div>
  `;
}

export function renderUnitChallengeBarHtml(unit) {
  return `<div class="uc-bar" data-uc-host="${escapeHtml(unit.id)}" data-uc-title="${escapeHtml(unit.title || "")}">${renderUnitChallengeBarInnerHtml(unit.id, unit.title || "")}</div>`;
}

function wireSingleHost(host, uid) {
  host.querySelector(`[data-uc-open-picker="${CSS.escape(uid)}"]`)?.addEventListener("click", () => {
    const cur = getUnitChallengeState(uid);
    if (!cur) {
      state.unitChallenges[uid] = {
        unitId: uid,
        tier: "challenging",
        elapsedSec: 0,
        running: false,
        manualPaused: false,
        pauseReason: "paused",
        pickerOpen: true,
        warnedLow: false,
        warnedUrgent: false,
        warnedOver: false,
      };
    } else {
      cur.pickerOpen = !cur.pickerOpen;
    }
    rerenderHost(uid);
  });

  host.querySelectorAll(`[data-uc-start="${CSS.escape(uid)}"]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      const tierId = btn.getAttribute("data-uc-tier") || "challenging";
      startUnitChallenge(uid, tierId);
    });
  });

  host.querySelector(`[data-uc-toggle="${CSS.escape(uid)}"]`)?.addEventListener("click", () => {
    toggleManualPause(uid);
  });

  host.querySelector(`[data-uc-reset="${CSS.escape(uid)}"]`)?.addEventListener("click", () => {
    resetUnitChallenge(uid);
  });
}

export async function recordUnitChallengeAttempt(uid, score, { originEl = null } = {}) {
  const rec = getUnitChallengeState(uid);
  if (rec) {
    rec.running = false;
    rec.pauseReason = "submitted";
    saveDraft(uid, rec);
  }
  const timed = Boolean(rec && rec.tier !== "untimed");
  const tier = rec?.tier || "untimed";
  const elapsedSec = rec ? Math.max(0, Math.round(rec.elapsedSec)) : 0;

  try {
    const res = await api("/api/progress/unit-challenge/save", {
      method: "POST",
      body: JSON.stringify({ unit_id: uid, tier, elapsed_sec: elapsedSec, score, timed }),
    });
    state.progress = res.progress;
    const targetTier = getTierMeta(tier);
    const earned = Number(res.earned_stars || 0);
    const passedSelected = score >= targetTier.minScore && (targetTier.limitSec == null || elapsedSec <= targetTier.limitSec);
    if (passedSelected && rec) {
      delete state.unitChallenges[uid];
      saveDraft(uid, null);
    }
    rerenderHost(uid);
    if (res.is_new_best && earned > 0) {
      celebrateCompletion({
        level: "unit",
        originEl,
        message: `${earned}/4 stars earned (${res.earned_tier})`,
      });
    } else if (earned > 0) {
      showToast(`${earned}/4 stars (${res.earned_tier}) · ${score}%${timed ? ` in ${formatClock(elapsedSec)}` : ""}`);
    } else {
      showToast(`${score}% — below ${targetTier.minScore}% target. resume timer to review notes & retry.`);
    }
    return { ...res, passedSelected, targetTier, canResume: Boolean(rec && !passedSelected) };
  } catch {
    rerenderHost(uid);
    return null;
  }
}

export function cleanupUnitChallengeTracking() {
  if (viewportCleanup) {
    viewportCleanup();
    viewportCleanup = null;
  }
  const pill = document.getElementById("ucFloatingPill");
  if (pill) pill.remove();
}

export function wireUnitChallenges(page) {
  cleanupUnitChallengeTracking();
  currentPage = page;

  page.querySelectorAll("[data-uc-host]").forEach((host) => {
    const uid = host.getAttribute("data-uc-host");
    if (uid) wireSingleHost(host, uid);
  });

  let rafPending = false;
  const syncViewportPause = () => {
    rafPending = false;
    if (!currentPage || !document.body.contains(currentPage)) {
      cleanupUnitChallengeTracking();
      return;
    }
    const vh = window.innerHeight || 800;
    for (const [uid, rec] of Object.entries(state.unitChallenges)) {
      if (!rec || rec.pickerOpen || rec.manualPaused || rec.pauseReason === "submitted") continue;
      if (document.hidden) {
        if (rec.running) {
          rec.running = false;
          rec.pauseReason = "away";
          saveDraft(uid, rec);
          rerenderHost(uid);
        }
        continue;
      }
      const sec = document.getElementById(uid);
      if (!sec) continue;
      const quizEl = sec.querySelector(".unit-quiz-wrap");
      const quizRect = quizEl ? quizEl.getBoundingClientRect() : null;
      const secRect = sec.getBoundingClientRect();

      const onQuiz = Boolean(quizRect && quizRect.height > 40 && quizRect.top < vh * 0.68 && quizRect.bottom > vh * 0.22);
      const onNotes = !onQuiz && secRect.top < vh * 0.78 && secRect.bottom > vh * 0.16;

      let shouldRun = false;
      let nextReason = rec.pauseReason;
      if (onQuiz) {
        shouldRun = false;
        nextReason = "quiz";
      } else if (onNotes) {
        shouldRun = true;
        nextReason = "reading";
      } else {
        shouldRun = false;
        nextReason = "away";
      }

      if (rec.running !== shouldRun || rec.pauseReason !== nextReason) {
        rec.running = shouldRun;
        rec.pauseReason = nextReason;
        if (shouldRun) ensureTick();
        saveDraft(uid, rec);
        rerenderHost(uid);
      }
    }
  };

  const scheduleSync = () => {
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(syncViewportPause);
  };

  window.addEventListener("scroll", scheduleSync, { passive: true });
  window.addEventListener("resize", scheduleSync, { passive: true });
  document.addEventListener("visibilitychange", scheduleSync);

  viewportCleanup = () => {
    window.removeEventListener("scroll", scheduleSync);
    window.removeEventListener("resize", scheduleSync);
    document.removeEventListener("visibilitychange", scheduleSync);
  };

  // Start tick if anything is already running
  if (Object.values(state.unitChallenges).some((r) => r?.running)) {
    ensureTick();
  }
  paintFloatingPill();
}
