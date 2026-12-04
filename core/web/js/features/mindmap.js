/* Interactive NotebookLM-style module mindmap rendered at the top of the units page */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { renderMath } from "../math.js";
import { renderSidebar } from "./shell.js";
import { findTextRangeInRoot } from "./highlights.js";

const BRANCH_COLORS = ["#0a84ff", "#bf5af2", "#30d158", "#ff9f0a", "#64d2ff", "#ff375f", "#ffd60a"];
const viewStates = new Map();

function getViewState(modId, root) {
  let vs = viewStates.get(modId);
  if (!vs) {
    const collapsed = new Set();
    // Start with root + level-1 branches expanded, deeper levels collapsed for scannability
    (root?.children || []).forEach((b) => {
      (b.children || []).forEach((c) => {
        if (c.children?.length) collapsed.add(c.id);
      });
    });
    vs = { collapsed, selectedId: root?.id || "root", panX: 28, panY: 28, scale: 1, isFullscreen: false };
    viewStates.set(modId, vs);
  }
  return vs;
}

function findNode(node, id) {
  if (!node) return null;
  if (node.id === id) return node;
  for (const ch of node.children || []) {
    const hit = findNode(ch, id);
    if (hit) return hit;
  }
  return null;
}

function collectAllExpandable(node, out = []) {
  if (!node) return out;
  if (node.children?.length) {
    if (node.id !== "root") out.push(node.id);
    node.children.forEach((c) => collectAllExpandable(c, out));
  }
  return out;
}

function layoutTree(root, collapsed) {
  const nodes = [];
  const edges = [];
  const ROW_H = 54;
  const COL_W = 248;
  const NODE_W = 192;

  function measure(node, depth, branchIdx) {
    const isCollapsed = collapsed.has(node.id);
    const visChildren = isCollapsed ? [] : node.children || [];
    if (!visChildren.length) {
      return { node, depth, branchIdx, height: 1, children: [] };
    }
    const kids = visChildren.map((ch, idx) =>
      measure(ch, depth + 1, depth === 0 ? idx : branchIdx)
    );
    const height = kids.reduce((sum, k) => sum + k.height, 0);
    return { node, depth, branchIdx, height, children: kids };
  }

  let cursorY = 0;
  function place(item, parentPos = null) {
    const startY = cursorY;
    if (!item.children.length) {
      const y = cursorY * ROW_H + 26;
      cursorY += 1;
      const x = item.depth * COL_W;
      const pos = { ...item, x, y };
      nodes.push(pos);
      if (parentPos) edges.push({ from: parentPos, to: pos, branchIdx: item.branchIdx });
      return pos;
    }
    const placedKids = item.children.map((k) => place(k, null));
    const endY = cursorY;
    const midY = ((startY + endY - 1) / 2) * ROW_H + 26;
    const x = item.depth * COL_W;
    const pos = { ...item, x, y: midY };
    nodes.push(pos);
    placedKids.forEach((kp) => edges.push({ from: pos, to: kp, branchIdx: kp.branchIdx }));
    return pos;
  }

  const tree = measure(root, 0, -1);
  place(tree);
  const maxDepth = nodes.reduce((m, n) => Math.max(m, n.depth), 0);
  const width = (maxDepth + 1) * COL_W + NODE_W;
  const height = Math.max(220, cursorY * ROW_H + 36);
  return { nodes, edges, width, height, nodeW: NODE_W };
}

export function renderMindmapPanelHtml(modId) {
  const isBusy = state.busyMindmap?.has(modId);
  const isOpen = state.mindmapOpen?.has(modId);
  const saved = state.progress?.mindmaps?.[modId];

  if (isBusy) {
    return `
      <div class="mm-panel">
        <div class="inline-icon-row muted-text" style="font-size:12.5px;padding:6px 2px;">
          ${lucide("sparkles", 14)} <span>mapping all units &amp; concepts into an interactive mindmap…</span>
        </div>
      </div>`;
  }
  if (!isOpen || !saved?.root) return "";

  const vs = getViewState(modId, saved.root);
  const selected = findNode(saved.root, vs.selectedId) || saved.root;

  return `
    <div class="mm-panel ${vs.isFullscreen ? "is-fullscreen" : ""}" data-mm-panel="${escapeHtml(modId)}">
      <div class="mm-head">
        <div class="inline-icon-row" style="gap:8px;flex-wrap:wrap;">
          <span class="mm-badge">${lucide("git-branch", 12)} mindmap</span>
          <span class="weight-tag">${escapeHtml(saved.model || "gemini")} · click nodes to inspect, +/- to expand</span>
        </div>
        <div class="mm-toolbar">
          <button type="button" class="btn btn-sm btn-ghost" data-mm-expand="${escapeHtml(modId)}" title="expand all branches">expand all</button>
          <button type="button" class="btn btn-sm btn-ghost" data-mm-collapse="${escapeHtml(modId)}" title="collapse branches">collapse</button>
          <button type="button" class="btn btn-sm btn-ghost" data-mm-zoom="-0.15" data-mm-id="${escapeHtml(modId)}" title="zoom out">${lucide("minus", 11)}</button>
          <button type="button" class="btn btn-sm btn-ghost" data-mm-zoom="0.15" data-mm-id="${escapeHtml(modId)}" title="zoom in">${lucide("plus", 11)}</button>
          <button type="button" class="btn btn-sm btn-ghost" data-mm-fit="${escapeHtml(modId)}" title="reset view">fit</button>
          <button type="button" class="btn btn-sm btn-ghost ${vs.isFullscreen ? "btn-primary" : ""}" data-mm-fullscreen="${escapeHtml(modId)}" title="${vs.isFullscreen ? "exit full screen" : "full screen"}">${lucide("maximize-2", 11)}</button>
          <button type="button" class="btn btn-sm btn-ghost" data-mm-regen="${escapeHtml(modId)}" title="regenerate mindmap">${lucide("rotate-ccw", 11)} regen</button>
          <button type="button" class="btn btn-sm btn-ghost" data-mm-close="${escapeHtml(modId)}" title="close mindmap">${lucide("x", 11)}</button>
        </div>
      </div>
      <div class="mm-viewport" data-mm-viewport="${escapeHtml(modId)}">
        <div class="mm-stage" data-mm-stage="${escapeHtml(modId)}"></div>
      </div>
      <div class="mm-inspector" data-mm-inspector="${escapeHtml(modId)}">
        <div class="mm-inspector-copy">
          <div class="mm-inspector-title">${escapeHtml(selected.label || "")}</div>
          <div class="mm-inspector-summary">${escapeHtml(selected.summary || "click any node to view its summary.")}</div>
        </div>
        ${
          selected.unit_id
            ? `<button type="button" class="btn btn-sm btn-primary" data-mm-jump="${escapeHtml(selected.unit_id)}">${lucide("arrow-down", 11)} jump to unit</button>`
            : ""
        }
      </div>
    </div>`;
}

function paintMindmapStage(panel, modId) {
  const saved = state.progress?.mindmaps?.[modId];
  if (!saved?.root) return;
  const vs = getViewState(modId, saved.root);
  const stage = panel.querySelector(`[data-mm-stage="${CSS.escape(modId)}"]`);
  if (!stage) return;

  const { nodes, edges, width, height, nodeW } = layoutTree(saved.root, vs.collapsed);
  stage.style.width = `${width}px`;
  stage.style.height = `${height}px`;
  stage.style.transform = `translate(${vs.panX}px, ${vs.panY}px) scale(${vs.scale})`;

  const svgPaths = edges
    .map(({ from, to, branchIdx }) => {
      const color = BRANCH_COLORS[Math.max(0, branchIdx) % BRANCH_COLORS.length];
      const x1 = from.x + nodeW;
      const y1 = from.y;
      const x2 = to.x;
      const y2 = to.y;
      const mx = (x1 + x2) / 2;
      return `<path d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}" fill="none" stroke="${color}" stroke-opacity="0.45" stroke-width="2" />`;
    })
    .join("");

  const nodesHtml = nodes
    .map((item) => {
      const n = item.node;
      const hasKids = Boolean(n.children?.length);
      const isCol = vs.collapsed.has(n.id);
      const isSel = vs.selectedId === n.id;
      const color = item.depth === 0 ? "var(--accent)" : BRANCH_COLORS[Math.max(0, item.branchIdx) % BRANCH_COLORS.length];
      const toggleLabel = isCol ? `+${n.children.length}` : "−";
      return `
        <div class="mm-node ${item.depth === 0 ? "is-root" : ""} ${isSel ? "is-selected" : ""}"
          data-mm-node="${escapeHtml(n.id)}"
          style="left:${item.x}px;top:${item.y}px;width:${nodeW}px;--mm-color:${color};">
          <button type="button" class="mm-node-btn" data-mm-select="${escapeHtml(n.id)}">
            <span class="mm-node-dot"></span>
            <span class="mm-node-label">${escapeHtml(n.label)}</span>
          </button>
          ${
            hasKids
              ? `<button type="button" class="mm-node-toggle" data-mm-toggle="${escapeHtml(n.id)}" title="${isCol ? "expand" : "collapse"}">${toggleLabel}</button>`
              : ""
          }
        </div>`;
    })
    .join("");

  stage.innerHTML = `<svg class="mm-svg" width="${width}" height="${height}">${svgPaths}</svg>${nodesHtml}`;

  stage.querySelectorAll("[data-mm-select]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      vs.selectedId = btn.getAttribute("data-mm-select");
      paintMindmapStage(panel, modId);
      updateInspector(panel, modId);
    });
  });

  stage.querySelectorAll("[data-mm-toggle]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const nid = btn.getAttribute("data-mm-toggle");
      if (vs.collapsed.has(nid)) vs.collapsed.delete(nid);
      else vs.collapsed.add(nid);
      paintMindmapStage(panel, modId);
    });
  });
}

function collectNodeLineRefs(node, out = []) {
  if (!node) return out;
  for (const ln of node.line_refs || []) {
    if (!out.includes(ln)) out.push(ln);
    if (out.length >= 10) return out;
  }
  if (!out.length) {
    for (const ch of node.children || []) {
      collectNodeLineRefs(ch, out);
      if (out.length >= 10) break;
    }
  }
  return out;
}

function clearMindmapHighlight() {
  if (typeof CSS !== "undefined" && CSS.highlights) {
    CSS.highlights.delete("mm-focus");
  }
}

function highlightMindmapNodeOnPage(modId, node, { scrollToFirst = false } = {}) {
  const saved = state.progress?.mindmaps?.[modId];
  const lineMap = saved?.lines || {};
  const refs = collectNodeLineRefs(node);
  const page = document.getElementById("pageContainer");
  if (!page || !refs.length) {
    clearMindmapHighlight();
    return 0;
  }
  const ranges = [];
  for (const ln of refs) {
    const info = lineMap[String(ln)];
    if (!info?.text) continue;
    const unitSec = info.unit_id ? page.querySelector(`section.unit-section#${CSS.escape(info.unit_id)}`) : null;
    const r = findTextRangeInRoot(unitSec || page, info.text);
    if (r) ranges.push(r);
  }
  if (typeof CSS !== "undefined" && CSS.highlights && typeof Highlight !== "undefined") {
    if (ranges.length) CSS.highlights.set("mm-focus", new Highlight(...ranges));
    else CSS.highlights.delete("mm-focus");
  }
  if (scrollToFirst && ranges.length) {
    const first = ranges[0];
    const el = first.startContainer.nodeType === 3 ? first.startContainer.parentElement : first.startContainer;
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
  }
  return ranges.length;
}

function updateInspector(panel, modId) {
  const saved = state.progress?.mindmaps?.[modId];
  const insp = panel.querySelector(`[data-mm-inspector="${CSS.escape(modId)}"]`);
  if (!saved?.root || !insp) return;
  const vs = getViewState(modId, saved.root);
  const selected = findNode(saved.root, vs.selectedId) || saved.root;
  const matchCount = vs.selectedId === saved.root.id ? 0 : highlightMindmapNodeOnPage(modId, selected);
  insp.innerHTML = `
    <div class="mm-inspector-copy">
      <div class="mm-inspector-title">${escapeHtml(selected.label || "")}${matchCount ? ` <span class="weight-tag">· ${matchCount} ${matchCount === 1 ? "line" : "lines"} highlighted</span>` : ""}</div>
      <div class="mm-inspector-summary">${escapeHtml(selected.summary || "")}</div>
    </div>
    <div class="inline-icon-row" style="gap:6px;flex-wrap:wrap;">
      ${
        matchCount
          ? `<button type="button" class="btn btn-sm btn-primary" data-mm-jump-hl="${escapeHtml(selected.id)}">${lucide("arrow-down", 11)} jump to text</button>
             <button type="button" class="btn btn-sm btn-ghost" data-mm-clear-hl="${escapeHtml(modId)}">clear</button>`
          : selected.unit_id
          ? `<button type="button" class="btn btn-sm btn-primary" data-mm-jump="${escapeHtml(selected.unit_id)}">${lucide("arrow-down", 11)} jump to unit</button>`
          : ""
      }
    </div>`;
  renderMath(insp);
  insp.querySelector("[data-mm-jump-hl]")?.addEventListener("click", () => {
    if (vs.isFullscreen) {
      vs.isFullscreen = false;
      panel.classList.remove("is-fullscreen");
    }
    highlightMindmapNodeOnPage(modId, selected, { scrollToFirst: true });
  });
  insp.querySelector("[data-mm-clear-hl]")?.addEventListener("click", () => {
    clearMindmapHighlight();
    updateInspector(panel, modId);
  });
  insp.querySelector("[data-mm-jump]")?.addEventListener("click", () => {
    if (vs.isFullscreen) {
      vs.isFullscreen = false;
      panel.classList.remove("is-fullscreen");
    }
    const target = document.getElementById(selected.unit_id);
    if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
  });
}

export function wireMindmapInContainer(container) {
  if (!state.mindmapOpen) state.mindmapOpen = new Set();
  if (!state.busyMindmap) state.busyMindmap = new Set();

  function syncTriggerBtn(modId) {
    const btn = container.querySelector(`[data-mm-trigger="${CSS.escape(modId)}"]`);
    if (!btn) return;
    const has = Boolean(state.progress?.mindmaps?.[modId]);
    const open = state.mindmapOpen.has(modId);
    btn.classList.toggle("btn-primary", open);
    const span = btn.querySelector("span");
    if (span) span.textContent = has ? (open ? "hide mindmap" : "mindmap") : "mindmap";
  }

  function rerender(modId) {
    const host = container.querySelector(`[data-mm-host="${CSS.escape(modId)}"]`);
    if (!host) return;
    host.innerHTML = renderMindmapPanelHtml(modId);
    syncTriggerBtn(modId);
    const panel = host.querySelector(`[data-mm-panel="${CSS.escape(modId)}"]`);
    if (!panel) return;
    paintMindmapStage(panel, modId);
    updateInspector(panel, modId);
    bindPanel(panel, modId);
  }

  async function generate(modId) {
    if (state.busyMindmap.has(modId)) return;
    state.busyMindmap.add(modId);
    state.mindmapOpen.add(modId);
    rerender(modId);
    try {
      const res = await api("/api/gemini/mindmap", {
        method: "POST",
        body: JSON.stringify({ module_id: modId }),
      });
      state.progress = res.progress;
      viewStates.delete(modId);
      refreshUsage(renderSidebar);
      showToast("interactive mindmap ready");
    } catch (err) {
      refreshUsage(renderSidebar);
      showToast(err.message);
      if (!state.progress?.mindmaps?.[modId]) state.mindmapOpen.delete(modId);
    } finally {
      state.busyMindmap.delete(modId);
      rerender(modId);
    }
  }

  function bindPanel(panel, modId) {
    const saved = state.progress?.mindmaps?.[modId];
    if (!saved?.root) return;
    const vs = getViewState(modId, saved.root);

    panel.querySelector("[data-mm-expand]")?.addEventListener("click", () => {
      vs.collapsed.clear();
      paintMindmapStage(panel, modId);
    });
    panel.querySelector("[data-mm-collapse]")?.addEventListener("click", () => {
      vs.collapsed = new Set(collectAllExpandable(saved.root));
      paintMindmapStage(panel, modId);
    });
    panel.querySelectorAll("[data-mm-zoom]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const delta = Number(btn.getAttribute("data-mm-zoom") || 0);
        vs.scale = Math.max(0.45, Math.min(1.8, Number((vs.scale + delta).toFixed(2))));
        paintMindmapStage(panel, modId);
      });
    });
    panel.querySelector("[data-mm-fit]")?.addEventListener("click", () => {
      vs.panX = 28;
      vs.panY = 28;
      vs.scale = 1;
      paintMindmapStage(panel, modId);
    });
    panel.querySelector("[data-mm-fullscreen]")?.addEventListener("click", () => {
      vs.isFullscreen = !vs.isFullscreen;
      panel.classList.toggle("is-fullscreen", vs.isFullscreen);
      const fsBtn = panel.querySelector("[data-mm-fullscreen]");
      fsBtn?.classList.toggle("btn-primary", vs.isFullscreen);
      if (fsBtn) fsBtn.title = vs.isFullscreen ? "exit full screen" : "full screen";
    });
    panel.querySelector("[data-mm-regen]")?.addEventListener("click", () => generate(modId));
    panel.querySelector("[data-mm-close]")?.addEventListener("click", () => {
      vs.isFullscreen = false;
      clearMindmapHighlight();
      state.mindmapOpen.delete(modId);
      rerender(modId);
    });

    // Pan (1 pointer) & pinch-to-zoom (2 pointers) on viewport
    const viewport = panel.querySelector(`[data-mm-viewport="${CSS.escape(modId)}"]`);
    if (viewport) {
      const pointers = new Map();
      let panStart = null;
      let pinchStart = null;
      const applyTransform = () => {
        const stage = panel.querySelector(`[data-mm-stage="${CSS.escape(modId)}"]`);
        if (stage) stage.style.transform = `translate(${vs.panX}px, ${vs.panY}px) scale(${vs.scale})`;
      };

      viewport.addEventListener("pointerdown", (e) => {
        if (e.target.closest(".mm-node")) return;
        pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
        viewport.setPointerCapture?.(e.pointerId);
        if (pointers.size === 1) {
          panStart = { x: e.clientX, y: e.clientY, panX: vs.panX, panY: vs.panY };
          pinchStart = null;
        } else if (pointers.size === 2) {
          const [a, b] = [...pointers.values()];
          const rect = viewport.getBoundingClientRect();
          pinchStart = {
            dist: Math.max(10, Math.hypot(b.x - a.x, b.y - a.y)),
            scale: vs.scale,
            panX: vs.panX,
            panY: vs.panY,
            midX: (a.x + b.x) / 2 - rect.left,
            midY: (a.y + b.y) / 2 - rect.top,
          };
          panStart = null;
        }
      });

      viewport.addEventListener("pointermove", (e) => {
        if (!pointers.has(e.pointerId)) return;
        pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (pointers.size === 2 && pinchStart) {
          const [a, b] = [...pointers.values()];
          const dist = Math.max(10, Math.hypot(b.x - a.x, b.y - a.y));
          const nextScale = Math.max(0.4, Math.min(2.2, pinchStart.scale * (dist / pinchStart.dist)));
          const ratio = nextScale / pinchStart.scale;
          vs.scale = Number(nextScale.toFixed(3));
          vs.panX = pinchStart.midX - (pinchStart.midX - pinchStart.panX) * ratio;
          vs.panY = pinchStart.midY - (pinchStart.midY - pinchStart.panY) * ratio;
          applyTransform();
        } else if (pointers.size === 1 && panStart) {
          vs.panX = panStart.panX + (e.clientX - panStart.x);
          vs.panY = panStart.panY + (e.clientY - panStart.y);
          applyTransform();
        }
      });

      const endPointer = (e) => {
        pointers.delete(e.pointerId);
        if (pointers.size < 2) pinchStart = null;
        if (pointers.size === 1) {
          const [rem] = [...pointers.values()];
          panStart = { x: rem.x, y: rem.y, panX: vs.panX, panY: vs.panY };
        } else if (pointers.size === 0) {
          panStart = null;
        }
      };
      viewport.addEventListener("pointerup", endPointer);
      viewport.addEventListener("pointercancel", endPointer);
    }
  }

  container.querySelectorAll("[data-mm-trigger]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const modId = btn.getAttribute("data-mm-trigger");
      if (!modId) return;
      if (state.progress?.mindmaps?.[modId]) {
        if (state.mindmapOpen.has(modId)) state.mindmapOpen.delete(modId);
        else state.mindmapOpen.add(modId);
        rerender(modId);
      } else {
        generate(modId);
      }
    });
  });

  container.querySelectorAll("[data-mm-panel]").forEach((panel) => {
    const modId = panel.getAttribute("data-mm-panel");
    if (modId) {
      paintMindmapStage(panel, modId);
      updateInspector(panel, modId);
      bindPanel(panel, modId);
    }
  });
}
