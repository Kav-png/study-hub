/* Reusable NotebookLM Source Pack export modal & notebook URL linker (works for course, module, unit, or video) */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, getActiveSlug, formatNum } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { openSheetModal } from "../components/modal.js";

const NOTEBOOKLM_HOME = "https://notebooklm.google.com/";

function buildPackQuery({ scope, targetId = "", moduleId = "", unitId = "", videoTitle = "", videoIdx = 0, format = "download" }) {
  const params = new URLSearchParams();
  params.set("scope", scope);
  params.set("format", format);
  if (targetId) params.set("target_id", targetId);
  if (moduleId) params.set("module_id", moduleId);
  if (unitId) params.set("unit_id", unitId);
  if (videoTitle) params.set("video_title", videoTitle);
  if (videoIdx) params.set("video_idx", String(videoIdx));
  return `/api/${encodeURIComponent(getActiveSlug())}/notebooklm-pack?${params.toString()}`;
}

export async function openNotebookLmModal({
  scope = "module",
  targetId = "",
  moduleId = "",
  unitId = "",
  videoTitle = "",
  videoIdx = 0,
  title = "",
} = {}) {
  const linkKey = scope === "course" ? "course" : `${scope}:${targetId || unitId || moduleId}`;
  const savedUrl = state.progress?.notebooklm_links?.[linkKey] || "";
  const label = title || (scope === "course" ? state.subject?.title || getActiveSlug() : scope);

  openSheetModal({
    icon: "book-marked",
    title: "export for notebooklm",
    cardClass: "explain-modal-card",
    bodyHtml: `
      <div class="inline-icon-row muted-text" style="padding:14px 0;font-size:13px;">
        ${lucide("sparkles", 14)} <span>preparing clean markdown source pack (video transcripts, slides, formulas &amp; problems)…</span>
      </div>`,
  });

  try {
    const metaUrl = buildPackQuery({ scope, targetId, moduleId, unitId, videoTitle, videoIdx, format: "json" });
    const res = await fetch(metaUrl);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `export failed (${res.status})`);

    const st = data.stats || {};
    const dlUrl = buildPackQuery({ scope, targetId, moduleId, unitId, videoTitle, videoIdx, format: "download" });
    const isZip = Boolean(data.is_zip);
    const words = Number(st.words || 0);
    const fitsLimit = words <= 500000;

    openSheetModal({
      icon: "book-marked",
      title: isZip ? "notebooklm full course bundle" : "notebooklm source pack",
      cardClass: "explain-modal-card",
      bodyHtml: `
        <div style="font-size:13px;color:var(--text-secondary);margin-bottom:10px;">
          <strong style="color:var(--text-primary);">${escapeHtml(label)}</strong>
          <span class="weight-tag" style="margin-left:6px;">${escapeHtml(data.filename || "")}</span>
        </div>

        <div class="nlm-stats-grid">
          <div class="nlm-stat">
            <span class="nlm-stat-val">${formatNum(words)}</span>
            <span class="nlm-stat-lbl">words ${isZip ? `· ${st.modules || 0} files` : fitsLimit ? "· fits 500k cap" : "· split by unit"}</span>
          </div>
          <div class="nlm-stat">
            <span class="nlm-stat-val">${formatNum(st.videos || 0)}</span>
            <span class="nlm-stat-lbl">video transcripts</span>
          </div>
          <div class="nlm-stat">
            <span class="nlm-stat-val">${formatNum(st.slides || 0)}</span>
            <span class="nlm-stat-lbl">slide pages</span>
          </div>
          <div class="nlm-stat">
            <span class="nlm-stat-val">${formatNum(st.problems || 0)}</span>
            <span class="nlm-stat-lbl">problems</span>
          </div>
        </div>

        <div class="nlm-action-row">
          <a href="${escapeHtml(dlUrl)}" download="${escapeHtml(data.filename || "")}" class="btn btn-primary" id="nlmDownloadBtn">
            ${lucide("download", 13)} ${isZip ? `download .zip (${st.modules || 0} modules)` : "download .md"}
          </a>
          ${!isZip && data.markdown ? `<button type="button" class="btn" id="nlmCopyMdBtn">${lucide("copy", 13)} copy markdown</button>` : ""}
          <a href="${escapeHtml(savedUrl || NOTEBOOKLM_HOME)}" target="_blank" rel="noopener" class="btn" id="nlmOpenSiteBtn">
            ${lucide("external-link", 13)} ${savedUrl ? "open linked notebook" : "open notebooklm"}
          </a>
        </div>

        <div class="nlm-steps">
          <strong>quick workflow:</strong> ${
            isZip
              ? "unzip → open notebooklm → create notebook → drag all <code>.md</code> files into sources → generate audio overview podcasts or cross-lecture Q&amp;A."
              : "download <code>.md</code> (or copy markdown → <em>paste text</em>) into notebooklm sources to generate an audio overview podcast, mind map, or deep-dive Q&amp;A."
          }
        </div>

        <div class="nlm-link-box">
          <label class="form-label" for="nlmNotebookUrlInput" style="margin-top:0;">linked notebooklm url (optional)</label>
          <div class="inline-icon-row" style="gap:6px;">
            <input id="nlmNotebookUrlInput" class="text-input raw-case" type="url" placeholder="https://notebooklm.google.com/notebook/…" value="${escapeHtml(savedUrl)}" style="flex:1;" />
            <button type="button" id="nlmSaveLinkBtn" class="btn btn-sm">save link</button>
          </div>
        </div>

        <div class="modal-actions">
          <div class="spacer"></div>
          <button type="button" class="btn btn-sm btn-ghost" data-close-modal="sheetModal">done</button>
        </div>`,
      onMount() {
        document.getElementById("nlmCopyMdBtn")?.addEventListener("click", async () => {
          try {
            await navigator.clipboard.writeText(data.markdown || "");
            showToast("markdown copied — paste into notebooklm sources");
          } catch {
            showToast("clipboard blocked — use download .md instead");
          }
        });

        document.getElementById("nlmSaveLinkBtn")?.addEventListener("click", async () => {
          const input = document.getElementById("nlmNotebookUrlInput");
          const url = (input?.value || "").trim();
          try {
            state.progress = await api("/api/progress/notebooklm-link", {
              method: "POST",
              body: JSON.stringify({ key: linkKey, url }),
            });
            const openBtn = document.getElementById("nlmOpenSiteBtn");
            if (openBtn) {
              openBtn.href = url || NOTEBOOKLM_HOME;
              openBtn.innerHTML = `${lucide("external-link", 13)} ${url ? "open linked notebook" : "open notebooklm"}`;
            }
            showToast(url ? "notebooklm link saved" : "notebooklm link cleared");
          } catch (err) {
            showToast(err.message);
          }
        });
      },
    });
  } catch (err) {
    openSheetModal({
      icon: "book-marked",
      title: "export for notebooklm",
      cardClass: "explain-modal-card",
      bodyHtml: `<p class="muted-text" style="color:var(--red);">${escapeHtml(err.message)}</p>`,
    });
  }
}

export function wireNotebookLmTriggers(container) {
  container.querySelectorAll("[data-nlm-export]").forEach((btn) => {
    btn.addEventListener("click", () => {
      openNotebookLmModal({
        scope: btn.getAttribute("data-nlm-export") || "module",
        targetId: btn.getAttribute("data-nlm-target") || "",
        moduleId: btn.getAttribute("data-nlm-mod") || "",
        unitId: btn.getAttribute("data-nlm-unit") || "",
        videoTitle: btn.getAttribute("data-nlm-vtitle") || "",
        videoIdx: Number(btn.getAttribute("data-nlm-vidx") || 0),
        title: btn.getAttribute("data-nlm-title") || "",
      });
    });
  });
}
