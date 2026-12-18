/* Backend API helpers and numeric/time formatters */

import { state } from "./state.js";

export function getActiveSlug() {
  if (state.slug) return state.slug;
  const seg = (window.location.pathname || "/").replace(/^\/+|\/+$/g, "").split("/")[0];
  return seg || "dp-750";
}

function resolveApiUrl(path) {
  if (
    path === "/api/subject" ||
    path === "/api/curriculum" ||
    path === "/api/study-notes" ||
    path === "/api/progress" ||
    path.startsWith("/api/progress/") ||
    path.startsWith("/api/plan/") ||
    path.startsWith("/api/cal/") ||
    path === "/api/import-feedback" ||
    path === "/api/notebooklm-pack" ||
    path.startsWith("/api/notebooklm-pack?") ||
    (path.startsWith("/api/gemini/") && path !== "/api/gemini/test")
  ) {
    return `/api/${encodeURIComponent(getActiveSlug())}${path.slice(4)}`;
  }
  return path;
}

export async function api(path, options = {}) {
  const res = await fetch(resolveApiUrl(path), {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `request failed (${res.status})`);
  return data;
}

export async function refreshUsage(onUpdated) {
  try {
    state.usage = await api("/api/usage");
    if (typeof onUpdated === "function") onUpdated();
  } catch (_) {}
}

export async function recordReread(itemId, unitId = "") {
  state.progress = await api("/api/progress/recall", {
    method: "POST",
    body: JSON.stringify({ item_id: itemId, unit_id: unitId, kind: "reread" }),
  });
  return state.progress;
}

export function downloadBlobFile(filename, blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    a.remove();
    URL.revokeObjectURL(url);
  }, 10000);
}

export function downloadJson(filename, data) {
  downloadBlobFile(filename, new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
}

export function isAppleTouchDevice() {
  if (typeof navigator === "undefined") return false;
  return (
    /iPad|iPhone|iPod/.test(navigator.userAgent || "") ||
    (navigator.platform === "MacIntel" && Number(navigator.maxTouchPoints || 0) > 1) ||
    Boolean(window.navigator?.standalone)
  );
}

function buildPrintableDocumentHtml(title, bodyHtml, filename) {
  const safeTitle = String(title || "study hub notes").replace(/[<>&"]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;" }[c]));
  const origin = typeof location !== "undefined" ? location.origin : "";
  const htmlFilename = String(filename || "study-notes.pdf").replace(/\.pdf$/i, "") + ".html";
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>${safeTitle}</title>
  <link rel="stylesheet" href="${origin}/core/vendor/katex/katex.min.css" />
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif; color: #111827; background: #ffffff; margin: 0; padding: 24px 20px 48px; line-height: 1.55; max-width: 860px; margin-inline: auto; }
    .print-bar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 10px 14px; margin-bottom: 20px; border-radius: 10px; background: #f3f4f6; border: 1px solid #e5e7eb; font-size: 13px; }
    .print-bar-btns { display: flex; gap: 8px; }
    .print-bar button { border: 1px solid #d1d5db; background: #ffffff; color: #111827; border-radius: 7px; padding: 6px 12px; font-size: 12.5px; font-weight: 600; cursor: pointer; }
    .print-bar button.primary { background: #0a84ff; border-color: #0a84ff; color: #ffffff; }
    h1, h2, h3, h4 { color: #111827; margin-top: 1.2em; margin-bottom: 0.4em; }
    pre, code { background: #f3f4f6; color: #111827; border-radius: 5px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    code { padding: 1px 5px; font-size: 0.9em; }
    pre { padding: 10px 12px; overflow-x: auto; border: 1px solid #e5e7eb; }
    table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 13px; }
    th, td { border: 1px solid #e5e7eb; padding: 6px 8px; text-align: left; }
    .unit-controls, .ai-menu-wrap, .module-tools-bar, .page-footer-nav, .vr-dock, .btn, button { display: none !important; }
    .print-bar, .print-bar button { display: inline-flex !important; }
    .print-bar { display: flex !important; }
    .exam-note-card, .ql-sheet, .vid-note-panel, .bn-section { border: 1px solid #e5e7eb; border-radius: 8px; padding: 10px 12px; margin-bottom: 10px; break-inside: avoid; }
    @media print { .no-print { display: none !important; } body { padding: 0; } }
  </style>
</head>
<body>
  <div class="print-bar no-print">
    <span><strong>${safeTitle}</strong> — tap <em>print / save pdf</em> (or safari share &rarr; print &rarr; save to files)</span>
    <div class="print-bar-btns">
      <button type="button" class="primary" onclick="window.print()">print / save pdf</button>
      <button type="button" id="dlHtmlFallbackBtn">download .html</button>
    </div>
  </div>
  ${bodyHtml}
  <script>
    document.getElementById("dlHtmlFallbackBtn")?.addEventListener("click", function () {
      var clone = document.documentElement.cloneNode(true);
      var bar = clone.querySelector(".print-bar");
      if (bar) bar.remove();
      var blob = new Blob(["<!DOCTYPE html>\\n" + clone.outerHTML], { type: "text/html;charset=utf-8" });
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = ${JSON.stringify(htmlFilename)};
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { a.remove(); URL.revokeObjectURL(url); }, 10000);
    });
  </script>
</body>
</html>`;
}

export function exportPrintablePdf({ title = "study hub notes", htmlBody = "", filename = "study-notes.pdf", onDesktopPrint = null } = {}) {
  if (!isAppleTouchDevice() && typeof onDesktopPrint === "function") {
    onDesktopPrint();
    return { mode: "desktop-print" };
  }
  const fullHtml = buildPrintableDocumentHtml(title, htmlBody, filename);
  const win = window.open("", "_blank");
  if (win) {
    win.document.open();
    win.document.write(fullHtml);
    win.document.close();
    setTimeout(() => {
      try {
        win.focus();
        win.print();
      } catch {
        // user can tap print / save pdf in the opened sheet
      }
    }, 350);
    return { mode: "popup" };
  }
  const htmlName = String(filename || "study-notes.pdf").replace(/\.pdf$/i, "") + ".html";
  downloadBlobFile(htmlName, new Blob([fullHtml], { type: "text/html;charset=utf-8" }));
  return { mode: "download" };
}

export function formatUsd(amount) {
  const n = Number(amount || 0);
  if (n === 0) return "$0.00";
  if (n < 0.01) return `$${n.toFixed(5)}`;
  if (n < 1) return `$${n.toFixed(4)}`;
  return `$${n.toFixed(2)}`;
}

export function formatNum(n) {
  return Number(n || 0).toLocaleString("en-US");
}

export function formatClock(totalSec) {
  const s = Math.max(0, Math.floor(totalSec || 0));
  const mm = String(Math.floor(s / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}
