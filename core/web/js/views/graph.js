/* Obsidian Interactive Force-Directed Knowledge Graph View (#graph) */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api } from "../api.js";
import { buildGraphModel, getRootNodeId } from "../domain.js";
import { escapeHtml, showToast, scorePillHtml, renderFilterTabs } from "../components/ui.js";
import { navigate } from "../features/shell.js";

const FILTER_CHIPS = [
  ["domain", "#bf5af2", "domains"],
  ["objective", "#0a84ff", "objectives"],
  ["module", "#64d2ff", "modules"],
  ["concept", "#ff9f0a", "concepts"],
  ["custom", "#30d158", "my links"],
];

export function renderGraphView() {
  const layout = document.getElementById("contentLayout");
  const page = document.getElementById("pageContainer");
  layout.classList.add("graph-mode");
  page.classList.add("graph-full");
  document.getElementById("tocRail").classList.add("hidden");

  const { nodes: allNodes, edges: allEdges } = buildGraphModel();
  const f = state.graphFilters;

  const visibleNodes = allNodes.filter((n) => f[n.type] !== false);
  const visSet = new Set(visibleNodes.map((n) => n.id));
  const visibleEdges = allEdges.filter((e) => visSet.has(e.source) && visSet.has(e.target) && (e.kind !== "custom" || f.custom));

  const nodeMap = new Map();
  const distByType = { domain: 120, concept: 175, objective: 250, module: 330 };
  const rootId = getRootNodeId();
  visibleNodes.forEach((n, i) => {
    const angle = (i / Math.max(1, visibleNodes.length)) * Math.PI * 2;
    const dist = n.id === rootId ? 0 : distByType[n.type] || 210;
    nodeMap.set(n.id, {
      ...n,
      x: Math.cos(angle) * dist + Math.sin(i * 12.7) * 18,
      y: Math.sin(angle) * dist + Math.cos(i * 9.3) * 18,
      vx: 0,
      vy: 0,
    });
  });

  const simNodes = Array.from(nodeMap.values());
  const simEdges = visibleEdges.map((e) => ({ ...e, s: nodeMap.get(e.source), t: nodeMap.get(e.target) }));
  let draggedNode = null;

  function stepPhysics(alpha) {
    const nLen = simNodes.length;
    for (let i = 0; i < nLen; i++) {
      const a = simNodes[i];
      for (let j = i + 1; j < nLen; j++) {
        const b = simNodes[j];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const d2 = dx * dx + dy * dy + 0.01;
        const d = Math.sqrt(d2);
        const rep = (2400 / d2) * alpha;
        const fx = (dx / d) * rep;
        const fy = (dy / d) * rep;
        a.vx -= fx; a.vy -= fy;
        b.vx += fx; b.vy += fy;
      }
    }
    for (const e of simEdges) {
      const dx = e.t.x - e.s.x;
      const dy = e.t.y - e.s.y;
      const d = Math.sqrt(dx * dx + dy * dy) || 1;
      const targetLen = e.kind === "hierarchy" ? 105 : e.kind === "crosslink" ? 85 : e.kind === "custom" ? 110 : 140;
      const force = (d - targetLen) * (e.kind === "concept" ? 0.018 : 0.038) * alpha;
      const fx = (dx / d) * force;
      const fy = (dy / d) * force;
      e.s.vx += fx; e.s.vy += fy;
      e.t.vx -= fx; e.t.vy -= fy;
    }
    for (const n of simNodes) {
      n.vx -= n.x * 0.004 * alpha;
      n.vy -= n.y * 0.004 * alpha;
      if (n !== draggedNode) {
        n.vx *= 0.84; n.vy *= 0.84;
        n.x += n.vx; n.y += n.vy;
      }
    }
  }

  for (let k = 0; k < 140; k++) stepPhysics(1.0);

  page.innerHTML = `
    <div class="graph-shell" id="graphShell">
      <canvas id="graphCanvas" class="graph-canvas"></canvas>

      <div class="graph-toolbar">
        <div class="graph-panel">
          <input id="graphSearchInput" class="graph-search-input" type="text" placeholder="filter graph…" value="${escapeHtml(state.graphSearch)}" />
          ${FILTER_CHIPS.map(
            ([key, color, label]) =>
              `<button type="button" class="graph-filter-chip ${f[key] ? "on" : ""}" data-gf="${key}"><span class="node-dot" style="background:${color};"></span> ${label}</button>`
          ).join("")}
        </div>
        <div class="graph-panel">
          ${renderFilterTabs(
            [
              { id: "type", label: "by type" },
              { id: "score", label: "by score" },
            ],
            state.graphColorMode,
            "data-gcolor"
          )}
          <button type="button" id="graphZoomInBtn" class="icon-btn" title="zoom in">${lucide("plus", 14)}</button>
          <button type="button" id="graphZoomOutBtn" class="icon-btn" title="zoom out">${lucide("minus", 14)}</button>
          <button type="button" id="graphFitBtn" class="icon-btn" title="fit graph">${lucide("maximize-2", 14)}</button>
        </div>
      </div>

      <div id="graphLinkBanner" class="link-banner ${state.graphLinkFromId ? "" : "hidden"}">
        ${lucide("link", 14)}
        <span id="graphLinkBannerText">click any other node to connect it</span>
        <button type="button" id="cancelLinkModeBtn" class="icon-btn" style="color:#fff;width:22px;height:22px;">${lucide("x", 13)}</button>
      </div>

      <div id="graphInspector" class="graph-inspector hidden"></div>

      <div class="graph-legend">
        <span>drag node to move</span><span>drag canvas to pan</span><span>scroll to zoom</span><span>click to inspect · double-click to open</span>
      </div>
    </div>`;

  const canvas = document.getElementById("graphCanvas");
  const ctx = canvas.getContext("2d");
  let dpr = window.devicePixelRatio || 1;
  let width = 800, height = 600, camX = 0, camY = 0, camZoom = 0.92;
  let hoveredNode = null, isPanning = false, panStartX = 0, panStartY = 0, dragMoved = false, simEnergy = 0.35, rafId = null;

  function resize() {
    const rect = canvas.parentElement.getBoundingClientRect();
    width = rect.width;
    height = rect.height;
    dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.floor(width * dpr));
    canvas.height = Math.max(1, Math.floor(height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function fitView(focusNode = null) {
    if (focusNode) {
      camX = -focusNode.x; camY = -focusNode.y; camZoom = 1.25;
      return;
    }
    if (!simNodes.length) return;
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const n of simNodes) {
      if (n.x < minX) minX = n.x;
      if (n.x > maxX) maxX = n.x;
      if (n.y < minY) minY = n.y;
      if (n.y > maxY) maxY = n.y;
    }
    camZoom = Math.max(0.35, Math.min(1.35, Math.min(width / Math.max(200, maxX - minX + 140), height / Math.max(200, maxY - minY + 140))));
    camX = -(minX + maxX) / 2;
    camY = -(minY + maxY) / 2;
  }

  const screenToWorld = (sx, sy) => ({ x: (sx - width / 2) / camZoom - camX, y: (sy - height / 2) / camZoom - camY });

  function nodeColor(n) {
    if (state.graphColorMode === "score") {
      if (typeof n.score !== "number") return "#58585e";
      return n.score >= 80 ? "#30d158" : n.score >= 60 ? "#ff9f0a" : "#ff453a";
    }
    return { domain: "#bf5af2", objective: "#0a84ff", module: "#64d2ff", concept: "#ff9f0a" }[n.type] || "#98989f";
  }

  function getNeighbors(nodeId) {
    const neigh = new Set([nodeId]);
    for (const e of simEdges) {
      if (e.s.id === nodeId) neigh.add(e.t.id);
      else if (e.t.id === nodeId) neigh.add(e.s.id);
    }
    return neigh;
  }

  function findNodeAt(sx, sy) {
    const w = screenToWorld(sx, sy);
    let best = null, bestD = Infinity;
    for (const n of simNodes) {
      const d = Math.hypot(n.x - w.x, n.y - w.y);
      if (d <= n.radius + 7 / camZoom && d < bestD) { best = n; bestD = d; }
    }
    return best;
  }

  function renderInspector() {
    const box = document.getElementById("graphInspector");
    const node = state.graphSelectedId ? nodeMap.get(state.graphSelectedId) : null;
    if (!node) return box.classList.add("hidden");
    box.classList.remove("hidden");

    const connected = simEdges
      .filter((e) => e.s.id === node.id || e.t.id === node.id)
      .map((e) => ({ other: e.s.id === node.id ? e.t : e.s, kind: e.kind, customId: e.customId }));

    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
        <div>
          <span class="tag-chip" style="margin-bottom:6px;">${escapeHtml(node.type)}</span>
          <h3>${escapeHtml(node.label)}</h3>
          <div style="font-size:12px;color:var(--text-muted);">${escapeHtml(node.sub || "")}</div>
        </div>
        <button type="button" id="closeInspectorBtn" class="icon-btn">${lucide("x", 14)}</button>
      </div>
      ${typeof node.score === "number" ? `<div style="margin-top:10px;font-size:12.5px;color:var(--text-secondary);">mastery score: ${scorePillHtml(node.score)}</div>` : ""}
      <div style="display:flex;gap:6px;margin-top:12px;flex-wrap:wrap;">
        ${node.href ? `<a href="${node.href}" class="btn btn-sm btn-primary">open page ${lucide("arrow-right", 12)}</a>` : ""}
        <button type="button" id="startLinkFromNodeBtn" class="btn btn-sm">${lucide("link", 12)} link to node</button>
      </div>
      <div style="margin-top:14px;font-size:11.5px;color:var(--text-muted);font-weight:600;">connected (${connected.length})</div>
      <div class="graph-inspector-links">
        ${connected
          .map(
            (c) => `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
              <button type="button" class="nav-item" style="padding:4px 6px;font-size:12px;" data-focus-node="${escapeHtml(c.other.id)}">
                <span class="node-dot" style="background:${nodeColor(c.other)};"></span>
                <span class="nav-item-text">${escapeHtml(c.other.label)}</span>
                ${c.kind === "custom" ? `<span class="weight-tag">my link</span>` : ""}
              </button>
              ${c.customId ? `<button type="button" class="icon-btn" style="width:22px;height:22px;" data-del-link="${escapeHtml(c.customId)}" title="remove custom link">${lucide("trash-2", 12)}</button>` : ""}
            </div>`
          )
          .join("")}
      </div>`;

    document.getElementById("closeInspectorBtn")?.addEventListener("click", () => {
      state.graphSelectedId = null;
      renderInspector();
    });
    document.getElementById("startLinkFromNodeBtn")?.addEventListener("click", () => {
      state.graphLinkFromId = node.id;
      document.getElementById("graphLinkBannerText").textContent = `linking from "${node.label}" — click any target node`;
      document.getElementById("graphLinkBanner").classList.remove("hidden");
    });
    box.querySelectorAll("[data-focus-node]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nid = btn.getAttribute("data-focus-node");
        const target = nodeMap.get(nid);
        if (target) { state.graphSelectedId = nid; fitView(target); renderInspector(); }
      });
    });
    box.querySelectorAll("[data-del-link]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        state.progress = await api("/api/progress/link-remove", {
          method: "POST",
          body: JSON.stringify({ id: btn.getAttribute("data-del-link") }),
        });
        showToast("custom link removed");
        renderGraphView();
      });
    });
  }

  function draw() {
    if (simEnergy > 0.008 || draggedNode) {
      stepPhysics(draggedNode ? 0.28 : simEnergy);
      simEnergy *= 0.985;
    }

    ctx.clearRect(0, 0, width, height);
    ctx.save();
    ctx.translate(width / 2, height / 2);
    ctx.scale(camZoom, camZoom);
    ctx.translate(camX, camY);

    const activeFocus = hoveredNode?.id || state.graphSelectedId || null;
    const focusNeighbors = activeFocus ? getNeighbors(activeFocus) : null;
    const searchQ = state.graphSearch.trim().toLowerCase();

    for (const e of simEdges) {
      const isLit = !focusNeighbors || e.s.id === activeFocus || e.t.id === activeFocus;
      const alpha = focusNeighbors ? (isLit ? 0.72 : 0.06) : e.kind === "concept" ? 0.16 : 0.28;
      ctx.beginPath();
      ctx.moveTo(e.s.x, e.s.y);
      ctx.lineTo(e.t.x, e.t.y);
      if (e.kind === "custom") {
        ctx.setLineDash([5, 4]);
        ctx.strokeStyle = `rgba(48, 209, 88, ${isLit ? 0.85 : 0.18})`;
        ctx.lineWidth = (isLit ? 1.8 : 1.1) / camZoom;
      } else {
        ctx.setLineDash([]);
        ctx.strokeStyle = e.kind === "crosslink" ? `rgba(10, 132, 255, ${alpha})` : `rgba(242, 242, 247, ${alpha})`;
        ctx.lineWidth = (isLit ? (e.kind === "crosslink" ? 1.5 : 1.3) : (e.kind === "crosslink" ? 1 : 0.8)) / camZoom;
      }
      ctx.stroke();
      ctx.setLineDash([]);
    }

    for (const n of simNodes) {
      const matchesSearch = !searchQ || n.label.toLowerCase().includes(searchQ);
      const isLit = (!focusNeighbors || focusNeighbors.has(n.id)) && matchesSearch;
      const isPrimary = n.id === activeFocus || n.id === state.graphLinkFromId;

      ctx.globalAlpha = isLit ? 1.0 : 0.14;
      ctx.beginPath();
      ctx.arc(n.x, n.y, isPrimary ? n.radius + 2.2 : n.radius, 0, Math.PI * 2);
      ctx.fillStyle = nodeColor(n);
      ctx.fill();
      if (isPrimary) {
        ctx.lineWidth = 2.2 / camZoom;
        ctx.strokeStyle = "#ffffff";
        ctx.stroke();
      }

      if (isPrimary || focusNeighbors?.has(n.id) || (searchQ && matchesSearch) || n.type === "domain" || n.type === "concept" || camZoom >= 0.92) {
        const fontSize = Math.max(9.5, Math.min(13, 11.5 / Math.sqrt(camZoom)));
        ctx.font = `${isPrimary ? "600 " : "400 "}${fontSize}px -apple-system, BlinkMacSystemFont, sans-serif`;
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillStyle = isPrimary ? "#ffffff" : "rgba(242, 242, 247, 0.82)";
        ctx.fillText((n.shortLabel || n.label).toLowerCase(), n.x, n.y + n.radius + 5);
      }
    }

    ctx.globalAlpha = 1;
    ctx.restore();
    rafId = requestAnimationFrame(draw);
  }

  function onPointerDown(e) {
    const rect = canvas.getBoundingClientRect();
    const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
    const hit = findNodeAt(sx, sy);
    dragMoved = false;
    if (hit) { draggedNode = hit; simEnergy = 0.25; }
    else { isPanning = true; panStartX = sx; panStartY = sy; }
    canvas.classList.add("dragging");
  }

  function onPointerMove(e) {
    const rect = canvas.getBoundingClientRect();
    const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
    if (draggedNode) {
      const w = screenToWorld(sx, sy);
      draggedNode.x = w.x; draggedNode.y = w.y; draggedNode.vx = 0; draggedNode.vy = 0;
      dragMoved = true;
    } else if (isPanning) {
      const dx = (sx - panStartX) / camZoom, dy = (sy - panStartY) / camZoom;
      if (Math.abs(dx) > 1 || Math.abs(dy) > 1) dragMoved = true;
      camX += dx; camY += dy; panStartX = sx; panStartY = sy;
    } else {
      hoveredNode = findNodeAt(sx, sy);
      canvas.style.cursor = hoveredNode ? "pointer" : "grab";
    }
  }

  async function onPointerUp(e) {
    const rect = canvas.getBoundingClientRect();
    const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
    const wasDrag = dragMoved;
    draggedNode = null; isPanning = false;
    canvas.classList.remove("dragging");

    if (!wasDrag) {
      const hit = findNodeAt(sx, sy);
      if (hit && state.graphLinkFromId) {
        if (hit.id === state.graphLinkFromId) return showToast("pick a different node to link");
        const fromId = state.graphLinkFromId;
        state.graphLinkFromId = null;
        document.getElementById("graphLinkBanner")?.classList.add("hidden");
        state.progress = await api("/api/progress/link-add", { method: "POST", body: JSON.stringify({ source: fromId, target: hit.id }) });
        state.graphSelectedId = hit.id;
        showToast("linked nodes together");
        renderGraphView();
        return;
      }
      state.graphSelectedId = hit ? hit.id : null;
      renderInspector();
    }
  }

  function onDblClick(e) {
    const rect = canvas.getBoundingClientRect();
    const hit = findNodeAt(e.clientX - rect.left, e.clientY - rect.top);
    if (hit?.href) navigate(hit.href);
  }

  function onWheel(e) {
    e.preventDefault();
    camZoom = Math.max(0.3, Math.min(2.6, camZoom * (e.deltaY < 0 ? 1.12 : 0.89)));
  }

  canvas.addEventListener("pointerdown", onPointerDown);
  window.addEventListener("pointermove", onPointerMove);
  window.addEventListener("pointerup", onPointerUp);
  canvas.addEventListener("dblclick", onDblClick);
  canvas.addEventListener("wheel", onWheel, { passive: false });
  window.addEventListener("resize", resize);

  document.getElementById("graphSearchInput").addEventListener("input", (e) => (state.graphSearch = e.target.value));
  document.querySelectorAll("[data-gf]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const k = btn.getAttribute("data-gf");
      state.graphFilters[k] = !state.graphFilters[k];
      renderGraphView();
    });
  });
  document.querySelectorAll("[data-gcolor]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.graphColorMode = btn.getAttribute("data-gcolor");
      document.querySelectorAll("[data-gcolor]").forEach((b) => b.classList.toggle("active", b === btn));
    });
  });
  document.getElementById("graphZoomInBtn").addEventListener("click", () => (camZoom = Math.min(2.6, camZoom * 1.2)));
  document.getElementById("graphZoomOutBtn").addEventListener("click", () => (camZoom = Math.max(0.3, camZoom * 0.82)));
  document.getElementById("graphFitBtn").addEventListener("click", () => fitView(null));
  document.getElementById("cancelLinkModeBtn").addEventListener("click", () => {
    state.graphLinkFromId = null;
    document.getElementById("graphLinkBanner").classList.add("hidden");
  });

  resize();
  fitView(state.graphSelectedId ? nodeMap.get(state.graphSelectedId) : null);
  renderInspector();
  draw();

  state.graphCleanup = () => {
    if (rafId) cancelAnimationFrame(rafId);
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("pointerup", onPointerUp);
    window.removeEventListener("resize", resize);
    layout.classList.remove("graph-mode");
    page.classList.remove("graph-full");
  };
}
