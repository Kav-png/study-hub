/* Right-side spatial 3D outline rail: live ScrollSpy (unit + sub-section) + 3D dock lens hover */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { escapeHtml } from "../components/ui.js";

let activeCleanup = null;

export function cleanupTocDock() {
  if (activeCleanup) {
    activeCleanup();
    activeCleanup = null;
  }
}

function slugHeading(el, fallback) {
  if (!el.id) el.id = fallback;
  return el.id;
}

function wire3DFishEye(rail, onTargetSelect) {
  const stage = rail.querySelector(".toc-3d-stage");
  if (!stage) return { cleanup: () => {}, getTarget: () => null };
  const prefersReduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
  if (prefersReduced) return { cleanup: () => {}, getTarget: () => null };

  let rafId = 0;
  let lastY = null;
  let activeLensTarget = null;
  let cachedItems = [];
  let cacheDirty = true;
  const RADIUS = 68;

  const getVisibleItems = () => {
    if (cacheDirty) {
      cachedItems = Array.from(stage.querySelectorAll(".toc-item-3d")).filter(
        (el) => !el.classList.contains("toc-sub-link") || el.closest(".toc-unit-group.is-expanded")
      );
      cacheDirty = false;
    }
    return cachedItems;
  };

  const applyLens = () => {
    rafId = 0;
    if (lastY === null) return;
    const items = getVisibleItems();
    if (!items.length) return;

    // Pass 1: batch all DOM reads (zero layout thrashing)
    const measured = [];
    let bestEl = null;
    let bestDist = 46;
    for (let i = 0; i < items.length; i += 1) {
      const el = items[i];
      const rect = el.getBoundingClientRect();
      const centerY = rect.top + rect.height / 2;
      const dy = centerY - lastY;
      const absDy = Math.abs(dy);
      if (absDy < bestDist) {
        bestDist = absDy;
        bestEl = el;
      }
      measured.push({ el, dy, isCurrent: el.classList.contains("is-current") || el.classList.contains("is-current-unit") });
    }

    activeLensTarget = bestEl;

    // Pass 2: batch all DOM writes
    for (let i = 0; i < measured.length; i += 1) {
      const { el, dy, isCurrent } = measured[i];
      const influence = Math.exp(-(dy * dy) / (2 * RADIUS * RADIUS));
      const scale = 0.85 + influence * 0.37;
      const tz = -26 + influence * 82;
      const tx = 4 - influence * 15;
      const rx = Math.max(-10, Math.min(10, (dy / 140) * -9));
      const baseOpacity = isCurrent ? 0.78 : 0.44;
      const opacity = baseOpacity + influence * (1 - baseOpacity);

      el.style.transform = `translate3d(${tx.toFixed(1)}px, 0, ${tz.toFixed(1)}px) rotateX(${rx.toFixed(1)}deg) scale(${scale.toFixed(3)})`;
      el.style.opacity = opacity.toFixed(3);
      el.classList.toggle("is-lens-target", el === bestEl);
    }
  };

  const onMove = (e) => {
    lastY = e.clientY;
    stage.classList.add("is-hovering");
    if (!rafId) rafId = requestAnimationFrame(applyLens);
  };

  const onLeave = () => {
    lastY = null;
    activeLensTarget = null;
    cacheDirty = true;
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
    stage.classList.remove("is-hovering");
    stage.querySelectorAll(".toc-item-3d").forEach((el) => {
      el.style.transform = "";
      el.style.opacity = "";
      el.classList.remove("is-lens-target");
    });
  };

  const onPointerDown = (e) => {
    const link = e.target?.closest?.("a.toc-link") || activeLensTarget;
    if (link && e.button === 0 && onTargetSelect) {
      e.preventDefault();
      cacheDirty = true;
      onTargetSelect(link);
    }
  };

  stage.addEventListener("pointermove", onMove);
  stage.addEventListener("pointerleave", onLeave);
  stage.addEventListener("pointerdown", onPointerDown);
  return {
    getTarget: () => activeLensTarget,
    invalidate: () => { cacheDirty = true; },
    cleanup: () => {
      if (rafId) cancelAnimationFrame(rafId);
      stage.removeEventListener("pointermove", onMove);
      stage.removeEventListener("pointerleave", onLeave);
      stage.removeEventListener("pointerdown", onPointerDown);
    },
  };
}

function wireScrollSpy(rail, scroller, targets, onActiveChange) {
  if (!scroller || !targets.length) return () => {};
  let raf = 0;

  const update = () => {
    raf = 0;
    const scrollerRect = scroller.getBoundingClientRect();
    const anchorY = scrollerRect.top + 115;

    let active = targets[0];
    for (const t of targets) {
      if (!t.el || !t.el.isConnected) continue;
      const r = t.el.getBoundingClientRect();
      if (r.top <= anchorY) active = t;
      else break;
    }

    const maxScroll = Math.max(1, scroller.scrollHeight - scroller.clientHeight);
    const pct = Math.min(100, Math.max(0, Math.round((scroller.scrollTop / maxScroll) * 100)));
    onActiveChange(active, pct);
  };

  const onScroll = () => {
    if (!raf) raf = requestAnimationFrame(update);
  };

  scroller.addEventListener("scroll", onScroll, { passive: true });
  update();

  return () => {
    if (raf) cancelAnimationFrame(raf);
    scroller.removeEventListener("scroll", onScroll);
  };
}

export function mountModuleToc(page, mod) {
  cleanupTocDock();
  const toc = document.getElementById("tocRail");
  if (!toc) return;
  toc.classList.remove("hidden");

  const readUnits = state.progress.read_units || {};
  const unitData = mod.units.map((u) => {
    const sec = page.querySelector(`section.unit-section#${CSS.escape(u.id)}`);
    const subs = [];
    sec?.querySelectorAll(".md-body h3").forEach((h3, i) => {
      const id = slugHeading(h3, `${u.id}-part-${i + 1}`);
      const clone = h3.cloneNode(true);
      clone.querySelectorAll("button, .fc-add-inline-btn, svg").forEach((n) => n.remove());
      const title = (clone.textContent || "").replace(/\s+/g, " ").trim();
      if (title) subs.push({ id, title, el: h3 });
    });
    return { unit: u, el: sec, subs, isRead: Boolean(readUnits[u.id]) };
  });

  toc.innerHTML = `
    <div class="toc-status-card" id="tocStatusCard">
      <div class="toc-status-top">
        <span class="toc-status-unit" id="tocStatusUnit">unit 1 of ${mod.units.length}</span>
        <span class="toc-status-pct" id="tocStatusPct">0%</span>
      </div>
      <div class="toc-status-part" id="tocStatusPart">${escapeHtml(mod.units[0]?.title || mod.title)}</div>
      <div class="toc-progress-track"><div class="toc-progress-fill" id="tocProgressFill" style="width:0%"></div></div>
    </div>

    <div class="toc-3d-stage" id="tocStage">
      <div class="toc-title">units & parts</div>
      ${unitData
        .map(
          ({ unit, subs, isRead }) => `
            <div class="toc-unit-group" data-toc-unit-group="${unit.id}">
              <a href="#module/${mod.id}/${unit.id}" class="toc-link toc-item-3d toc-unit-link ${isRead ? "is-read" : ""}" data-toc-unit="${unit.id}">
                <span class="toc-unit-dot" aria-hidden="true"></span>
                <span class="toc-link-text">${unit.index}. ${escapeHtml(unit.title)}</span>
              </a>
              ${
                subs.length
                  ? `<div class="toc-sub-list" data-toc-subs="${unit.id}">
                      <div class="toc-sub-list-inner">
                        ${subs
                          .map(
                            (s) =>
                              `<a href="#module/${mod.id}/${s.id}" class="toc-link toc-sub-link toc-item-3d" data-toc-sub="${s.id}" data-parent-unit="${unit.id}">
                                <span class="toc-sub-dash" aria-hidden="true"></span>
                                <span class="toc-link-text">${escapeHtml(s.title)}</span>
                              </a>`
                          )
                          .join("")}
                      </div>
                    </div>`
                  : ""
              }
            </div>`
        )
        .join("")}
      <div class="toc-divider"></div>
      <a href="#module/${mod.id}/sec-notes" class="toc-link toc-item-3d" data-toc-section="sec-notes">
        ${lucide("pencil", 12)} <span class="toc-link-text">study notes</span>
      </a>
      <a href="#module/${mod.id}/assessment-studio" class="toc-link toc-cta toc-item-3d" data-toc-section="assessment-studio">
        ${lucide("sparkles", 12)} <span class="toc-link-text">mcqs & flashcards</span>
      </a>
    </div>
  `;

  let spyLocked = false;
  let spyLockTimer = 0;
  let lockedUnitId = null;
  let lensCtrl = null;

  function unlockSpy() {
    spyLocked = false;
    clearTimeout(spyLockTimer);
    spyLockTimer = 0;
  }

  function navigateToTocLink(a) {
    const href = a.getAttribute("href") || "";
    const parts = href.replace(/^#/, "").split("/");
    const anchor = parts[2];
    const targetEl = anchor ? document.getElementById(anchor) : null;
    if (!targetEl) return;
    const unitId = a.getAttribute("data-toc-unit") || a.getAttribute("data-parent-unit") || null;
    const secId = a.getAttribute("data-toc-section") || null;

    spyLocked = true;
    lockedUnitId = unitId;
    clearTimeout(spyLockTimer);
    spyLockTimer = setTimeout(unlockSpy, 2400);

    history.replaceState(null, "", href);
    if (unitId) lastKey = `unit:${unitId}:`;
    else if (secId) lastKey = `section:${secId}:`;
    toc.querySelectorAll(".toc-unit-group").forEach((g) => {
      const isMatch = unitId && g.getAttribute("data-toc-unit-group") === unitId;
      g.classList.toggle("is-expanded", Boolean(isMatch));
      g.querySelector(".toc-unit-link")?.classList.toggle("is-current-unit", Boolean(isMatch));
    });
    toc.querySelectorAll("[data-toc-section]").forEach((s) => {
      s.classList.toggle("is-current", Boolean(secId && s.getAttribute("data-toc-section") === secId));
    });
    lensCtrl?.invalidate?.();
    targetEl.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // Prevent default anchor jump so pointerdown/click navigation stays single-try & smooth
  toc.querySelectorAll("a.toc-link").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
    });
  });

  // Build flat ordered spy targets (each unit + its h3 parts + notes + studio)
  const targets = [];
  const mcEl = document.getElementById("sec-master-checklist");
  if (mcEl) targets.push({ kind: "section", sectionId: "sec-master-checklist", unitId: null, unitIndex: null, unitTitle: "master checklist", partTitle: "master checklist", subId: null, el: mcEl });
  unitData.forEach(({ unit, el, subs }) => {
    if (el) targets.push({ kind: "unit", unitId: unit.id, unitIndex: unit.index, unitTitle: unit.title, partTitle: unit.title, subId: null, el });
    subs.forEach((s) => {
      targets.push({ kind: "sub", unitId: unit.id, unitIndex: unit.index, unitTitle: unit.title, partTitle: s.title, subId: s.id, el: s.el });
    });
  });
  const notesEl = document.getElementById("sec-notes");
  if (notesEl) targets.push({ kind: "section", sectionId: "sec-notes", unitId: null, unitIndex: null, unitTitle: "study notes", partTitle: "study notes", subId: null, el: notesEl });
  const studioEl = document.getElementById("assessment-studio");
  if (studioEl) targets.push({ kind: "section", sectionId: "assessment-studio", unitId: null, unitIndex: null, unitTitle: "practice studio", partTitle: "mcqs & flashcards", subId: null, el: studioEl });

  const statusUnitEl = document.getElementById("tocStatusUnit");
  const statusPartEl = document.getElementById("tocStatusPart");
  const statusPctEl = document.getElementById("tocStatusPct");
  const fillEl = document.getElementById("tocProgressFill");

  let lastKey = "";
  const scroller = document.getElementById("contentLayout");
  const clearSpyLock = () => {
    lockedUnitId = null;
    unlockSpy();
  };
  scroller?.addEventListener("wheel", clearSpyLock, { passive: true });
  scroller?.addEventListener("touchstart", clearSpyLock, { passive: true });
  scroller?.addEventListener("scrollend", unlockSpy, { passive: true });
  const offSpy = wireScrollSpy(toc, scroller, targets, (active, pct) => {
    if (statusPctEl) statusPctEl.textContent = `${pct}%`;
    if (fillEl) fillEl.style.width = `${pct}%`;
    if (spyLocked) return;
    if (lockedUnitId && scroller && scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 4) {
      return;
    }
    const key = `${active.kind}:${active.unitId || active.sectionId}:${active.subId || ""}`;
    if (key === lastKey) return;
    lastKey = key;

    if (statusUnitEl) {
      statusUnitEl.textContent = active.unitIndex ? `unit ${active.unitIndex} of ${mod.units.length}` : active.unitTitle;
    }
    if (statusPartEl) {
      statusPartEl.textContent = active.partTitle || active.unitTitle;
    }

    let expandedChanged = false;
    toc.querySelectorAll(".toc-unit-group").forEach((g) => {
      const uid = g.getAttribute("data-toc-unit-group");
      const isActiveUnit = uid === active.unitId;
      if (g.classList.contains("is-expanded") !== isActiveUnit) expandedChanged = true;
      g.classList.toggle("is-expanded", isActiveUnit);
      g.querySelector(".toc-unit-link")?.classList.toggle("is-current-unit", isActiveUnit);
    });
    if (expandedChanged) lensCtrl?.invalidate?.();

    toc.querySelectorAll("[data-toc-section]").forEach((s) => {
      s.classList.toggle("is-current", s.getAttribute("data-toc-section") === active.sectionId);
    });
  });

  lensCtrl = wire3DFishEye(toc, navigateToTocLink);
  activeCleanup = () => {
    clearTimeout(spyLockTimer);
    scroller?.removeEventListener("wheel", clearSpyLock);
    scroller?.removeEventListener("touchstart", clearSpyLock);
    scroller?.removeEventListener("scrollend", unlockSpy);
    offSpy();
    lensCtrl?.cleanup();
  };
}

export function syncTocReadState(mod) {
  const toc = document.getElementById("tocRail");
  if (!toc || !mod) return;
  const readUnits = state.progress.read_units || {};
  mod.units.forEach((u) => {
    toc.querySelector(`[data-toc-unit="${u.id}"]`)?.classList.toggle("is-read", Boolean(readUnits[u.id]));
  });
}

export function mountObjectiveToc(page, obj) {
  cleanupTocDock();
  const toc = document.getElementById("tocRail");
  if (!toc) return;
  toc.classList.remove("hidden");

  const sections = [
    { id: "sec-checklist", label: `official skills (${obj.skills.length})`, icon: "list-checks" },
    { id: "sec-linked-study", label: "linked modules", icon: "book-open" },
    { id: "sec-notes", label: "study notes", icon: "pencil" },
    { id: "assessment-studio", label: "mcqs & flashcards", icon: "sparkles", cta: true },
  ];

  toc.innerHTML = `
    <div class="toc-status-card">
      <div class="toc-status-top">
        <span class="toc-status-unit">exam objective</span>
        <span class="toc-status-pct" id="tocStatusPct">0%</span>
      </div>
      <div class="toc-status-part" id="tocStatusPart">${escapeHtml(sections[0].label)}</div>
      <div class="toc-progress-track"><div class="toc-progress-fill" id="tocProgressFill" style="width:0%"></div></div>
    </div>
    <div class="toc-3d-stage" id="tocStage">
      <div class="toc-title">on this page</div>
      <a href="#module/${mod.id}/sec-master-checklist" class="toc-link toc-item-3d" data-toc-section="sec-master-checklist">
        ${lucide("list-checks", 12)} <span class="toc-link-text">master checklist</span>
      </a>
      ${sections
        .map(
          (s) =>
            `<a href="#objective/${obj.id}/${s.id}" class="toc-link toc-item-3d ${s.cta ? "toc-cta" : ""}" data-toc-section="${s.id}">
              ${lucide(s.icon, 12)} <span class="toc-link-text">${escapeHtml(s.label)}</span>
            </a>`
        )
        .join("")}
    </div>
  `;

  toc.querySelectorAll("a.toc-link").forEach((a) => {
    a.addEventListener("click", (e) => {
      const href = a.getAttribute("href") || "";
      const anchor = href.replace(/^#/, "").split("/")[2];
      const targetEl = anchor ? document.getElementById(anchor) : null;
      if (targetEl) {
        e.preventDefault();
        history.replaceState(null, "", href);
        targetEl.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
  });

  const targets = sections
    .map((s) => ({ sectionId: s.id, label: s.label, el: document.getElementById(s.id) }))
    .filter((t) => t.el);

  const scroller = document.getElementById("contentLayout");
  const statusPartEl = document.getElementById("tocStatusPart");
  const statusPctEl = document.getElementById("tocStatusPct");
  const fillEl = document.getElementById("tocProgressFill");

  const offSpy = wireScrollSpy(toc, scroller, targets, (active, pct) => {
    if (statusPctEl) statusPctEl.textContent = `${pct}%`;
    if (fillEl) fillEl.style.width = `${pct}%`;
    if (statusPartEl) statusPartEl.textContent = active.label;
    toc.querySelectorAll("[data-toc-section]").forEach((el) => {
      el.classList.toggle("is-current", el.getAttribute("data-toc-section") === active.sectionId);
    });
  });

  const lensCtrl = wire3DFishEye(toc, (a) => a.click());
  activeCleanup = () => {
    offSpy();
    lensCtrl?.cleanup();
  };
}

export function mountStudyNotesToc(page, activePath) {
  cleanupTocDock();
  const toc = document.getElementById("tocRail");
  if (!toc || !activePath) return;
  toc.classList.remove("hidden");

  const sections = [
    { id: "sec-sn-overview", label: `lp${activePath.index} overview`, icon: "compass" },
    ...(activePath.modules || []).map((m) => ({
      id: `sn-${m.module_id}`,
      label: `${String(m.index).padStart(2, "0")}. ${m.title}`,
      icon: "book-open",
    })),
    { id: "sec-sn-nice-to-know", label: "nice to know", icon: "info" },
  ];

  toc.innerHTML = `
    <div class="toc-status-card">
      <div class="toc-status-top">
        <span class="toc-status-unit">lp${escapeHtml(String(activePath.index))} notes</span>
        <span class="toc-status-pct" id="tocStatusPct">0%</span>
      </div>
      <div class="toc-status-part" id="tocStatusPart">${escapeHtml(sections[0].label)}</div>
      <div class="toc-progress-track"><div class="toc-progress-fill" id="tocProgressFill" style="width:0%"></div></div>
    </div>
    <div class="toc-3d-stage" id="tocStage">
      <div class="toc-title">on this page</div>
      <a href="#module/${mod.id}/sec-master-checklist" class="toc-link toc-item-3d" data-toc-section="sec-master-checklist">
        ${lucide("list-checks", 12)} <span class="toc-link-text">master checklist</span>
      </a>
      ${sections
        .map(
          (s) =>
            `<a href="#study-notes/${escapeHtml(activePath.id)}/${escapeHtml(s.id)}" class="toc-link toc-item-3d" data-toc-section="${escapeHtml(s.id)}">
              ${lucide(s.icon, 12)} <span class="toc-link-text">${escapeHtml(s.label)}</span>
            </a>`
        )
        .join("")}
    </div>
  `;

  toc.querySelectorAll("a.toc-link").forEach((a) => {
    a.addEventListener("click", (e) => {
      const href = a.getAttribute("href") || "";
      const anchor = href.replace(/^#/, "").split("/")[2];
      const targetEl = anchor ? document.getElementById(anchor) : null;
      if (targetEl) {
        e.preventDefault();
        history.replaceState(null, "", href);
        targetEl.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
  });

  const targets = sections
    .map((s) => ({ sectionId: s.id, label: s.label, el: document.getElementById(s.id) }))
    .filter((t) => t.el);

  const scroller = document.getElementById("contentLayout");
  const statusPartEl = document.getElementById("tocStatusPart");
  const statusPctEl = document.getElementById("tocStatusPct");
  const fillEl = document.getElementById("tocProgressFill");

  const offSpy = wireScrollSpy(toc, scroller, targets, (active, pct) => {
    if (statusPctEl) statusPctEl.textContent = `${pct}%`;
    if (fillEl) fillEl.style.width = `${pct}%`;
    if (statusPartEl) statusPartEl.textContent = active.label;
    toc.querySelectorAll("[data-toc-section]").forEach((el) => {
      el.classList.toggle("is-current", el.getAttribute("data-toc-section") === active.sectionId);
    });
  });

  const lensCtrl = wire3DFishEye(toc, (a) => a.click());
  activeCleanup = () => {
    offSpy();
    lensCtrl?.cleanup();
  };
}
