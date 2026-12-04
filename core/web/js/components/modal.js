/* Reusable macOS sheet modal, lightbox, and global modal dismissal */

import { lucide } from "../icons.js";
import { renderMath } from "../math.js";

let modalGlobalsWired = false;

export function openSheetModal({ icon = "sparkles", title = "", bodyHtml = "", cardClass = "", onMount = null } = {}) {
  const modal = document.getElementById("sheetModal");
  const card = document.getElementById("sheetModalCard");
  const iconEl = document.getElementById("sheetModalIcon");
  const titleEl = document.getElementById("sheetModalTitle");
  const bodyEl = document.getElementById("sheetModalBody");
  if (!modal || !bodyEl) return;

  if (card) card.className = cardClass ? `modal-card ${cardClass}` : "modal-card";
  if (iconEl) iconEl.innerHTML = lucide(icon, 15);
  if (titleEl) titleEl.textContent = title;
  bodyEl.innerHTML = bodyHtml;
  renderMath(bodyEl);
  modal.classList.remove("hidden");

  if (typeof onMount === "function") onMount(bodyEl, modal);
}

export function closeSheetModal() {
  document.getElementById("sheetModal")?.classList.add("hidden");
}

export function openLightbox(src, caption = "") {
  const modal = document.getElementById("lightboxModal");
  const img = document.getElementById("lightboxImg");
  const cap = document.getElementById("lightboxCaption");
  if (!modal || !img) return;
  img.src = src;
  img.alt = caption;
  if (cap) cap.textContent = caption;
  modal.classList.remove("hidden");
}

export function closeAllModals() {
  document.querySelectorAll(".modal-overlay").forEach((m) => m.classList.add("hidden"));
}

export function wireModalGlobals() {
  if (modalGlobalsWired) return;
  modalGlobalsWired = true;

  for (const id of ["sheetModal", "searchModal", "lightboxModal"]) {
    const overlay = document.getElementById(id);
    if (!overlay) continue;
    overlay.addEventListener("click", (e) => {
      if (e.target === overlay) overlay.classList.add("hidden");
    });
  }

  document.addEventListener("click", (e) => {
    const btn = e.target?.closest?.("[data-close-modal]");
    if (!btn) return;
    const targetId = btn.getAttribute("data-close-modal");
    const target = targetId ? document.getElementById(targetId) : btn.closest(".modal-overlay");
    target?.classList.add("hidden");
  });
}
