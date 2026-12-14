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

export function downloadJson(filename, data) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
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
