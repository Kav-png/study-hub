/* PS5-Style Spatial Workspace Launcher (reuses core icons, modal, and celebration SFX preferences) */

import { lucide, hydrateIcons } from "/core/js/icons.js";
import { escapeHtml, showToast } from "/core/js/components/ui.js";
import { openSheetModal, closeSheetModal, wireModalGlobals } from "/core/js/components/modal.js";
import { isSfxMuted, setSfxMuted } from "/core/js/features/celebration.js";

const ACCENT_SWATCHES = ["#0a84ff", "#30d158", "#bf5af2", "#ff9f0a", "#64d2ff", "#ff375f"];
const ICON_CHOICES = ["database", "cpu", "shield", "rocket", "layers", "book-marked", "compass", "workflow", "git-branch", "sparkles"];

let subjects = [];
let selectedIdx = 0;
let audioCtx = null;
let activeBackdropLayer = "A";

function setSmoothBackdrop(accentHex) {
  const a = document.getElementById("ps5BackdropA");
  const b = document.getElementById("ps5BackdropB");
  if (!a || !b) return;
  const nextLayer = activeBackdropLayer === "A" ? b : a;
  const prevLayer = activeBackdropLayer === "A" ? a : b;
  // Ultra-subtle, wide, matte atmospheric tint — zero harsh spotlight rings
  nextLayer.style.background = `linear-gradient(155deg, ${hexToRgba(accentHex, 0.085)} 0%, ${hexToRgba(accentHex, 0.025)} 38%, #0d0e11 78%, #0a0b0e 100%)`;
  nextLayer.classList.add("is-visible");
  prevLayer.classList.remove("is-visible");
  activeBackdropLayer = activeBackdropLayer === "A" ? "B" : "A";
}

function playNavTick(kind = "move") {
  if (isSfxMuted()) return;
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return;
  if (!audioCtx) audioCtx = new Ctx();
  if (audioCtx.state === "suspended") audioCtx.resume().catch(() => {});

  const now = audioCtx.currentTime + 0.005;
  const osc = audioCtx.createOscillator();
  const env = audioCtx.createGain();
  if (kind === "launch") {
    osc.type = "triangle";
    osc.frequency.setValueAtTime(440, now);
    osc.frequency.exponentialRampToValueAtTime(660, now + 0.14);
    env.gain.setValueAtTime(0.0001, now);
    env.gain.exponentialRampToValueAtTime(0.11, now + 0.015);
    env.gain.exponentialRampToValueAtTime(0.0001, now + 0.22);
  } else {
    // Crisp, subtle PS5-like focus tick
    osc.type = "sine";
    osc.frequency.setValueAtTime(520, now);
    osc.frequency.exponentialRampToValueAtTime(340, now + 0.045);
    env.gain.setValueAtTime(0.0001, now);
    env.gain.exponentialRampToValueAtTime(0.055, now + 0.006);
    env.gain.exponentialRampToValueAtTime(0.0001, now + 0.055);
  }
  osc.connect(env);
  env.connect(audioCtx.destination);
  osc.start(now);
  osc.stop(now + 0.25);
}

function hexToRgba(hex, alpha) {
  const clean = (hex || "#0a84ff").replace("#", "");
  if (clean.length !== 6) return `rgba(10, 132, 255, ${alpha})`;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function updateClock() {
  const el = document.getElementById("ps5Clock");
  if (!el) return;
  const d = new Date();
  el.textContent = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function syncSfxBtn() {
  const btn = document.getElementById("ps5SfxBtn");
  const iconEl = document.getElementById("ps5SfxIcon");
  const txtEl = document.getElementById("ps5SfxText");
  if (!btn || !iconEl) return;
  const muted = isSfxMuted();
  iconEl.innerHTML = lucide(muted ? "volume-x" : "volume-2", 13);
  if (txtEl) txtEl.textContent = muted ? "sfx off" : "sfx";
  btn.classList.toggle("muted", muted);
}

function totalTiles() {
  return subjects.length + 1; // subjects + "new workspace" tile
}

function selectIndex(idx, { sound = true, direction = null } = {}) {
  const count = totalTiles();
  if (!count) return;
  const prev = selectedIdx;
  const next = ((idx % count) + count) % count;
  if (next === prev && document.querySelector(".ps5-hero-slide.is-active")) return;

  // Determine travel direction (+1 moving right along track, -1 moving left)
  let dir = direction;
  if (!dir) {
    if (next === prev) dir = 0;
    else if (prev === count - 1 && next === 0) dir = 1;
    else if (prev === 0 && next === count - 1) dir = -1;
    else dir = next > prev ? 1 : -1;
  }

  if (next !== prev && sound) playNavTick("move");
  selectedIdx = next;

  // Toggle selection classes in-place so CSS transform/margin transitions animate smoothly instead of re-mounting DOM
  const tiles = document.querySelectorAll(".ps5-tile");
  if (tiles.length === count) {
    tiles.forEach((tile) => {
      const isSel = Number(tile.getAttribute("data-tile-idx")) === selectedIdx;
      tile.classList.toggle("is-selected", isSel);
      tile.setAttribute("aria-selected", String(isSel));
    });
  } else {
    renderCarousel();
  }

  renderHero(dir);
  const activeTile = document.querySelector(`.ps5-tile[data-tile-idx="${selectedIdx}"]`);
  activeTile?.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
}

function launchSelected() {
  if (selectedIdx === subjects.length) {
    playNavTick("move");
    return openCreateWorkspaceModal();
  }
  const sub = subjects[selectedIdx];
  if (!sub) return;
  playNavTick("launch");
  setTimeout(() => {
    window.location.href = sub.url;
  }, 95);
}

function renderCarousel() {
  const el = document.getElementById("ps5Carousel");
  if (!el) return;

  const tilesHtml = subjects
    .map((s, i) => {
      const sel = i === selectedIdx;
      const pct = s.stats?.units_total ? Math.round((s.stats.units_read / s.stats.units_total) * 100) : 0;
      const badge = s.stats?.scored_items > 0 ? `${s.stats.readiness}/100` : `${pct}%`;
      const dueDot = s.stats?.due_recall > 0 ? `<span class="ps5-tile-recall-dot" title="${s.stats.due_recall} due for recall"></span>` : "";
      return `
        <button type="button" class="ps5-tile ${sel ? "is-selected" : ""}" role="option" aria-selected="${sel}"
          data-tile-idx="${i}" style="--tile-accent:${escapeHtml(s.accent || "#0a84ff")};">
          <div class="ps5-tile-top">
            <span class="ps5-tile-icon">${lucide(s.icon || "book-marked", 22)}</span>
            <span class="ps5-tile-badge">${dueDot}${escapeHtml(badge)}</span>
          </div>
          <div class="ps5-tile-bottom">
            <div class="ps5-tile-name">${escapeHtml(s.short_name || s.slug)}</div>
            <div class="ps5-tile-slug">/${escapeHtml(s.slug)}</div>
            <div class="ps5-tile-bar"><div class="ps5-tile-bar-fill" style="width:${Math.max(4, pct)}%"></div></div>
          </div>
        </button>`;
    })
    .join("");

  const createIdx = subjects.length;
  const createSel = selectedIdx === createIdx;
  const createHtml = `
    <button type="button" class="ps5-tile is-create ${createSel ? "is-selected" : ""}" role="option" aria-selected="${createSel}"
      data-tile-idx="${createIdx}" style="--tile-accent:#64d2ff;">
      <div class="ps5-tile-top">
        <span class="ps5-tile-icon">${lucide("plus", 22)}</span>
        <span class="ps5-tile-badge">new</span>
      </div>
      <div class="ps5-tile-bottom">
        <div class="ps5-tile-name">new workspace</div>
        <div class="ps5-tile-slug">/create</div>
      </div>
    </button>`;

  el.innerHTML = tilesHtml + createHtml;

  el.querySelectorAll(".ps5-tile").forEach((btn) => {
    const idx = Number(btn.getAttribute("data-tile-idx"));
    btn.addEventListener("click", () => {
      if (idx === selectedIdx) launchSelected();
      else selectIndex(idx);
    });
    btn.addEventListener("dblclick", () => {
      selectIndex(idx, { sound: false });
      launchSelected();
    });
  });
}

function buildHeroInnerHtml() {
  if (selectedIdx === subjects.length) {
    return {
      accent: "#a1a1aa",
      isCreate: true,
      html: `
        <div class="ps5-hero-tags">
          <span class="ps5-hero-cat">workspace generator</span>
          <span class="ps5-hero-url">subjects/&lt;slug&gt;/</span>
        </div>
        <h1 class="ps5-hero-title">create a new study workspace</h1>
        <p class="ps5-hero-sub">
          scaffold a new subject folder under <code>subjects/&lt;slug&gt;/</code> with its own progress file, manifest, and starter curriculum —
          automatically inheriting the shared knowledge graph, read-aloud reader, flashcards, spaced repetition, and gemini coach from <code>core/</code>.
        </p>
        <div class="ps5-hero-actions">
          <button type="button" class="ps5-launch-btn" data-hero-create>
            ${lucide("plus", 16)} <span>create workspace</span> <kbd>enter</kbd>
          </button>
        </div>`,
    };
  }

  const s = subjects[selectedIdx];
  if (!s) return null;
  const accent = s.accent || "#0a84ff";
  const st = s.stats || {};
  const pct = st.units_total ? Math.round((st.units_read / st.units_total) * 100) : 0;

  return {
    accent,
    isCreate: false,
    html: `
      <div class="ps5-hero-tags">
        <span class="ps5-hero-cat">${escapeHtml(s.category || "workspace")}</span>
        <span class="ps5-hero-url">/${escapeHtml(s.slug)}</span>
        ${s.badge ? `<span class="ps5-hero-url">${escapeHtml(s.badge)}</span>` : ""}
      </div>
      <h1 class="ps5-hero-title">${escapeHtml(s.title)}</h1>
      <p class="ps5-hero-sub">${escapeHtml(s.subtitle)}</p>

      <div class="ps5-hero-stats">
        <div>
          <div class="ps5-stat-val" style="color:${st.readiness >= 70 ? "var(--green)" : "var(--text-primary)"};">${st.scored_items > 0 ? `${st.readiness}/100` : "—"}</div>
          <div class="ps5-stat-lbl">readiness</div>
        </div>
        <div>
          <div class="ps5-stat-val">${st.units_read || 0}/${st.units_total || 0}</div>
          <div class="ps5-stat-lbl">units read (${pct}%)</div>
        </div>
        <div>
          <div class="ps5-stat-val" style="color:${st.due_recall > 0 ? "var(--amber)" : "var(--green)"};">${st.due_recall || 0}</div>
          <div class="ps5-stat-lbl">due for recall</div>
        </div>
        <div>
          <div class="ps5-stat-val">${st.modules || 0}</div>
          <div class="ps5-stat-lbl">modules · ${st.objectives || 0} objectives</div>
        </div>
      </div>

      <div class="ps5-hero-actions">
        <a href="${escapeHtml(s.url)}" class="ps5-launch-btn" data-hero-open>
          ${lucide("play", 15)} <span>open workspace</span> <kbd>enter</kbd>
        </a>
        <a href="${escapeHtml(s.url)}#graph" class="ps5-secondary-btn">
          ${lucide("share-2", 14)} <span>knowledge graph</span>
        </a>
        <a href="${escapeHtml(s.url)}#usage" class="ps5-secondary-btn">
          ${lucide("activity", 14)} <span>api usage</span>
        </a>
      </div>`,
  };
}

function renderHero(direction = 0) {
  const stage = document.getElementById("ps5Hero");
  if (!stage) return;
  const data = buildHeroInnerHtml();
  if (!data) return;

  setSmoothBackdrop(data.accent);
  stage.style.setProperty("--hero-accent", data.accent);

  const wireSlide = (slideEl) => {
    slideEl.querySelector("[data-hero-create]")?.addEventListener("click", openCreateWorkspaceModal);
    slideEl.querySelector("[data-hero-open]")?.addEventListener("click", (e) => {
      e.preventDefault();
      launchSelected();
    });
  };

  const prevSlides = [...stage.querySelectorAll(".ps5-hero-slide")];
  const prefersReduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;

  // Initial load or reduced motion: mount directly without sliding
  if (!direction || !prevSlides.length || prefersReduced) {
    stage.innerHTML = "";
    const slide = document.createElement("div");
    slide.className = "ps5-hero-slide is-active";
    slide.innerHTML = data.html;
    stage.appendChild(slide);
    wireSlide(slide);
    return;
  }

  // Sweep any already-leaving slides immediately on rapid keypresses
  prevSlides.forEach((el) => {
    if (el.classList.contains("is-leaving")) el.remove();
  });

  const outgoing = stage.querySelector(".ps5-hero-slide.is-active");
  const incoming = document.createElement("div");
  incoming.className = `ps5-hero-slide ${direction > 0 ? "is-entering-right" : "is-entering-left"}`;
  incoming.innerHTML = data.html;
  wireSlide(incoming);

  if (outgoing) {
    outgoing.classList.remove("is-active");
    outgoing.classList.add("is-leaving");
    // Pin height during transition so layout stays rock steady
    stage.style.minHeight = `${Math.max(278, outgoing.offsetHeight)}px`;
  }
  stage.appendChild(incoming);

  // Force reflow so browser registers start transform before gliding along the track
  void incoming.offsetWidth;

  requestAnimationFrame(() => {
    if (outgoing) {
      outgoing.classList.add(direction > 0 ? "is-leaving-left" : "is-leaving-right");
      setTimeout(() => outgoing.remove(), 440);
    }
    incoming.classList.remove("is-entering-right", "is-entering-left");
    incoming.classList.add("is-active");
  });
}

function openCreateWorkspaceModal() {
  let chosenAccent = ACCENT_SWATCHES[0];
  let chosenIcon = ICON_CHOICES[0];

  openSheetModal({
    icon: "plus",
    title: "create new workspace",
    bodyHtml: `
      <p class="muted-text" style="margin-bottom:10px;">
        creates <code>subjects/&lt;slug&gt;/</code> with its own manifest, starter curriculum, and isolated progress file — reusing 100% of <code>core/</code>.
      </p>
      <label class="form-label" for="newSubTitle">workspace title</label>
      <input id="newSubTitle" class="text-input" type="text" placeholder="e.g. system design study hub" autocomplete="off" />

      <label class="form-label" for="newSubSlug">url slug (mounted at /&lt;slug&gt;)</label>
      <input id="newSubSlug" class="text-input" type="text" placeholder="e.g. system-design" autocomplete="off" />

      <label class="form-label" for="newSubSub">subtitle / focus</label>
      <input id="newSubSub" class="text-input" type="text" placeholder="e.g. distributed systems, caching, queues, and architecture trade-offs" />

      <label class="form-label" for="newSubCat">category</label>
      <input id="newSubCat" class="text-input" type="text" value="study track" />

      <label class="form-label">accent color</label>
      <div id="accentSwatches" class="swatch-row">
        ${ACCENT_SWATCHES.map((c, i) => `<button type="button" class="swatch-btn ${i === 0 ? "active" : ""}" data-accent="${c}" style="background:${c};" aria-label="${c}"></button>`).join("")}
      </div>

      <label class="form-label">icon</label>
      <div id="iconChoices" class="swatch-row">
        ${ICON_CHOICES.map((ic, i) => `<button type="button" class="icon-pick-btn ${i === 0 ? "active" : ""}" data-icon-pick="${ic}" title="${ic}">${lucide(ic, 16)}</button>`).join("")}
      </div>

      <div class="modal-actions">
        <div class="spacer"></div>
        <button type="button" class="btn btn-sm btn-ghost" data-close-modal="sheetModal">cancel</button>
        <button type="button" id="confirmCreateSubBtn" class="btn btn-sm btn-primary">${lucide("plus", 13)} create & open</button>
      </div>`,
    onMount() {
      const titleIn = document.getElementById("newSubTitle");
      const slugIn = document.getElementById("newSubSlug");
      let slugDirty = false;
      titleIn?.focus();
      titleIn?.addEventListener("input", () => {
        if (slugDirty) return;
        slugIn.value = titleIn.value
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "-")
          .replace(/^-+|-+$/g, "")
          .slice(0, 36);
      });
      slugIn?.addEventListener("input", () => (slugDirty = true));

      document.querySelectorAll("[data-accent]").forEach((btn) => {
        btn.addEventListener("click", () => {
          chosenAccent = btn.getAttribute("data-accent");
          document.querySelectorAll("[data-accent]").forEach((b) => b.classList.toggle("active", b === btn));
        });
      });
      document.querySelectorAll("[data-icon-pick]").forEach((btn) => {
        btn.addEventListener("click", () => {
          chosenIcon = btn.getAttribute("data-icon-pick");
          document.querySelectorAll("[data-icon-pick]").forEach((b) => b.classList.toggle("active", b === btn));
        });
      });

      document.getElementById("confirmCreateSubBtn")?.addEventListener("click", async () => {
        const title = (titleIn?.value || "").trim();
        const slug = (slugIn?.value || "").trim().toLowerCase();
        const subtitle = (document.getElementById("newSubSub")?.value || "").trim();
        const category = (document.getElementById("newSubCat")?.value || "study track").trim();
        if (!slug) return showToast("enter a url slug first");

        const btn = document.getElementById("confirmCreateSubBtn");
        btn.disabled = true;
        try {
          const res = await fetch("/api/subjects/create", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ slug, short_name: slug, title: title || `${slug} study hub`, subtitle, category, accent: chosenAccent, icon: chosenIcon }),
          });
          const data = await res.json().catch(() => ({}));
          if (!res.ok) throw new Error(data.error || "failed to create workspace");
          subjects = data.subjects || subjects;
          closeSheetModal();
          const newIdx = subjects.findIndex((s) => s.slug === data.subject?.slug);
          selectIndex(newIdx >= 0 ? newIdx : 0, { sound: false });
          playNavTick("launch");
          showToast(`created /${data.subject?.slug}`);
        } catch (err) {
          btn.disabled = false;
          showToast(err.message);
        }
      });
    },
  });
}

function wireKeyboard() {
  window.addEventListener("keydown", (e) => {
    const modalOpen = !document.getElementById("sheetModal")?.classList.contains("hidden");
    if (modalOpen) {
      if (e.key === "Escape") closeSheetModal();
      return;
    }
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;

    if (e.key === "ArrowRight" || e.key.toLowerCase() === "d" || e.key.toLowerCase() === "l") {
      e.preventDefault();
      selectIndex(selectedIdx + 1, { direction: 1 });
    } else if (e.key === "ArrowLeft" || e.key.toLowerCase() === "a" || e.key.toLowerCase() === "h") {
      e.preventDefault();
      selectIndex(selectedIdx - 1, { direction: -1 });
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      launchSelected();
    } else if (e.key.toLowerCase() === "n") {
      e.preventDefault();
      selectIndex(subjects.length);
      openCreateWorkspaceModal();
    } else if (/^[1-9]$/.test(e.key)) {
      const idx = Number(e.key) - 1;
      if (idx < totalTiles()) {
        e.preventDefault();
        selectIndex(idx);
      }
    }
  });
}

async function init() {
  hydrateIcons(document);
  wireModalGlobals();
  syncSfxBtn();
  updateClock();
  setInterval(updateClock, 15000);
  wireKeyboard();

  document.getElementById("ps5SfxBtn")?.addEventListener("click", () => {
    const next = !isSfxMuted();
    setSfxMuted(next);
    syncSfxBtn();
    if (!next) playNavTick("move");
  });

  try {
    const [subRes, cfgRes] = await Promise.all([
      fetch("/api/subjects").then((r) => r.json()),
      fetch("/api/config").then((r) => r.json()),
    ]);
    subjects = subRes.subjects || [];

    const dot = document.getElementById("ps5ApiDot");
    const txt = document.getElementById("ps5ApiText");
    if (dot && txt) {
      dot.className = `status-dot ${cfgRes.has_api_key ? "dot-green" : "dot-amber"}`;
      txt.textContent = cfgRes.has_api_key ? `gemini (${(cfgRes.model || "").replace("gemini-", "")})` : "gemini disconnected";
    }
    const verPill = document.getElementById("ps5VersionPill");
    if (verPill && cfgRes.version) verPill.textContent = `v${cfgRes.version}`;
    const envPill = document.getElementById("ps5EnvPill");
    if (cfgRes.is_local) {
      envPill?.classList.remove("hidden");
      document.title = "[local] study hub — workspaces";
    }

    selectedIdx = 0;
    renderCarousel();
    renderHero();
  } catch (err) {
    document.getElementById("ps5Hero").innerHTML = `<p class="muted-text">failed to load workspaces: ${escapeHtml(err.message)}</p>`;
  }
}

init();
