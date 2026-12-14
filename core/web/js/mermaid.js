/* Lazy offline Mermaid.js loader, SVG diagram renderer, expand modal & copy helpers */

import { lucide } from "./icons.js";
import { escapeHtml, showToast } from "./components/ui.js";
import { openSheetModal } from "./components/modal.js";

let mermaidLoadPromise = null;
let mermaidCounter = 0;

const MERMAID_CONFIG = {
  startOnLoad: false,
  securityLevel: "strict",
  theme: "base",
  flowchart: {
    htmlLabels: true,
    curve: "basis",
  },
  themeVariables: {
    darkMode: true,
    background: "#141416",
    primaryColor: "#242426",
    primaryTextColor: "#f2f2f7",
    primaryBorderColor: "#0a84ff",
    lineColor: "#64d2ff",
    secondaryColor: "#1d1d20",
    tertiaryColor: "#1a1a1d",
    clusterBkg: "#19191c",
    clusterBorder: "rgba(255,255,255,0.16)",
    edgeLabelBackground: "#1c1c1e",
    fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif',
    fontSize: "13px",
  },
};

export function loadMermaid() {
  if (window.mermaid) {
    if (!window.__studyHubMermaidInit) {
      window.mermaid.initialize(MERMAID_CONFIG);
      window.__studyHubMermaidInit = true;
    }
    return Promise.resolve(window.mermaid);
  }
  if (mermaidLoadPromise) return mermaidLoadPromise;

  mermaidLoadPromise = new Promise((resolve, reject) => {
    const existing = document.querySelector('script[src="/core/vendor/mermaid/mermaid.min.js"]');
    if (existing) {
      existing.addEventListener("load", () => {
        if (window.mermaid && !window.__studyHubMermaidInit) {
          window.mermaid.initialize(MERMAID_CONFIG);
          window.__studyHubMermaidInit = true;
        }
        resolve(window.mermaid);
      });
      existing.addEventListener("error", () => reject(new Error("failed to load mermaid")));
      return;
    }
    const script = document.createElement("script");
    script.src = "/core/vendor/mermaid/mermaid.min.js";
    script.async = true;
    script.onload = () => {
      if (!window.mermaid) {
        reject(new Error("mermaid global unavailable after load"));
        return;
      }
      if (!window.__studyHubMermaidInit) {
        window.mermaid.initialize(MERMAID_CONFIG);
        window.__studyHubMermaidInit = true;
      }
      resolve(window.mermaid);
    };
    script.onerror = () => reject(new Error("failed to load mermaid bundle"));
    document.head.appendChild(script);
  });

  return mermaidLoadPromise;
}

function encodeSafeScriptBody(src) {
  return String(src || "").replace(/<\/script/gi, "<\\/script");
}

function readDiagramSource(box) {
  const scriptEl = box.querySelector("script.mermaid-src");
  if (scriptEl) return (scriptEl.textContent || "").trim();
  return (box.getAttribute("data-mermaid-raw") || "").trim();
}

export function renderMermaidCardHtml(diagram) {
  const title = diagram?.title || "concept diagram";
  const caption = diagram?.caption || "";
  const raw = String(diagram?.mermaid || "").trim();
  if (!raw) return "";

  return `
    <div class="mermaid-card">
      <div class="mermaid-card-head">
        <div class="mermaid-card-title">${lucide("git-branch", 13)} <span>${escapeHtml(title)}</span></div>
        <div class="mermaid-card-actions">
          <button type="button" class="btn btn-sm btn-ghost" data-mermaid-expand title="enlarge diagram">
            ${lucide("maximize-2", 11)} <span>expand</span>
          </button>
          <button type="button" class="btn btn-sm btn-ghost" data-mermaid-copy title="copy mermaid source">
            ${lucide("copy", 11)} <span>copy</span>
          </button>
        </div>
      </div>
      <div class="mermaid-diagram" data-mermaid-src="1">
        <script type="text/plain" class="mermaid-src">${encodeSafeScriptBody(raw)}</script>
        <div class="mermaid-canvas">
          <div class="mermaid-loading muted-text">rendering diagram…</div>
        </div>
      </div>
      ${caption ? `<div class="mermaid-caption">${escapeHtml(caption)}</div>` : ""}
    </div>`;
}

export async function renderMermaidInContainer(container) {
  if (!container) return;
  const boxes = Array.from(container.querySelectorAll("[data-mermaid-src]"));
  if (!boxes.length) return;

  container.querySelectorAll("[data-mermaid-copy]").forEach((btn) => {
    if (btn.dataset.mmBound) return;
    btn.dataset.mmBound = "1";
    btn.addEventListener("click", async () => {
      const card = btn.closest(".mermaid-card");
      const box = card?.querySelector("[data-mermaid-src]");
      const src = box ? readDiagramSource(box) : "";
      if (!src) return;
      try {
        await navigator.clipboard.writeText(src);
        showToast("mermaid source copied");
      } catch (_) {
        showToast("could not copy diagram source");
      }
    });
  });

  container.querySelectorAll("[data-mermaid-expand]").forEach((btn) => {
    if (btn.dataset.mmBound) return;
    btn.dataset.mmBound = "1";
    btn.addEventListener("click", () => {
      const card = btn.closest(".mermaid-card");
      const title = card?.querySelector(".mermaid-card-title span")?.textContent || "diagram";
      const caption = card?.querySelector(".mermaid-caption")?.textContent || "";
      const svgEl = card?.querySelector(".mermaid-canvas svg");
      const box = card?.querySelector("[data-mermaid-src]");
      const raw = box ? readDiagramSource(box) : "";

      const bodyHtml = svgEl
        ? `<div class="mermaid-modal-stage">${svgEl.outerHTML}</div>${caption ? `<p class="mermaid-modal-caption">${escapeHtml(caption)}</p>` : ""}`
        : `<pre class="mermaid-fallback"><code>${escapeHtml(raw)}</code></pre>${caption ? `<p class="mermaid-modal-caption">${escapeHtml(caption)}</p>` : ""}`;

      openSheetModal({
        icon: "git-branch",
        title,
        cardClass: "modal-card-wide",
        bodyHtml,
      });
    });
  });

  let mermaid;
  try {
    mermaid = await loadMermaid();
  } catch (err) {
    boxes.forEach((box) => {
      const raw = readDiagramSource(box);
      const canvas = box.querySelector(".mermaid-canvas");
      if (canvas) {
        canvas.innerHTML = `<pre class="mermaid-fallback"><code>${escapeHtml(raw)}</code></pre><div class="mermaid-err-note">diagram renderer unavailable: ${escapeHtml(err.message)}</div>`;
      }
    });
    return;
  }

  for (const box of boxes) {
    const raw = readDiagramSource(box);
    const canvas = box.querySelector(".mermaid-canvas");
    if (!canvas || !raw) continue;
    mermaidCounter += 1;
    const renderId = `mmd-svg-${mermaidCounter}`;
    try {
      const result = await mermaid.render(renderId, raw);
      const svg = typeof result === "string" ? result : result?.svg || "";
      canvas.innerHTML = svg;
      if (typeof result?.bindFunctions === "function") {
        result.bindFunctions(canvas);
      }
    } catch (err) {
      document.getElementById(renderId)?.remove();
      document.getElementById(`d${renderId}`)?.remove();
      canvas.innerHTML = `
        <pre class="mermaid-fallback"><code>${escapeHtml(raw)}</code></pre>
        <div class="mermaid-err-note">diagram syntax fallback (${escapeHtml(err?.message || "parse error")})</div>`;
    }
  }
}
