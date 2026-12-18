/* Floating Voice Reflection Mic & Iterative Understanding Feedback (no transcript) */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, showToast } from "../components/ui.js";
import { renderSidebar } from "./shell.js";

const vrState = {
  unitId: "",
  moduleId: "",
  sessionId: "",
  open: false,
  recording: false,
  busy: false,
  mediaRecorder: null,
  stream: null,
  chunks: [],
  observer: null,
};

function getContentUnits(mod) {
  const units = mod?.units || [];
  const content = units.filter((u) => !u.is_quiz && !u.is_exercise && u.title?.toLowerCase() !== "summary");
  return content.length ? content : units;
}

function getSessionsForUnit(unitId) {
  const list = state.progress?.voice_reflections?.[unitId];
  return Array.isArray(list) ? list : [];
}

function levelLabel(lvl) {
  if (lvl === "solid") return ["solid understanding", "vr-lvl-solid"];
  if (lvl === "starting") return ["getting started", "vr-lvl-starting"];
  return ["getting there", "vr-lvl-mid"];
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const res = String(reader.result || "");
      const idx = res.indexOf(",");
      resolve(idx >= 0 ? res.slice(idx + 1) : res);
    };
    reader.onerror = () => reject(new Error("failed to read recorded audio"));
    reader.readAsDataURL(blob);
  });
}

export function cleanupVoiceReflect() {
  if (vrState.observer) {
    vrState.observer.disconnect();
    vrState.observer = null;
  }
  if (vrState.mediaRecorder && vrState.recording) {
    try {
      vrState.mediaRecorder.onstop = null;
      vrState.mediaRecorder.stop();
    } catch {
      // ignore
    }
  }
  if (vrState.stream) {
    vrState.stream.getTracks().forEach((t) => t.stop());
    vrState.stream = null;
  }
  vrState.mediaRecorder = null;
  vrState.recording = false;
  vrState.busy = false;
  vrState.chunks = [];
}

function renderPopoverHtml(mod) {
  if (!vrState.open) return "";
  const units = getContentUnits(mod);
  const activeUnit = units.find((u) => u.id === vrState.unitId) || units[0];
  if (!activeUnit) return "";
  const sessions = getSessionsForUnit(activeUnit.id);
  const activeSession = vrState.sessionId ? sessions.find((s) => s.id === vrState.sessionId) : sessions[0] || null;
  const turns = activeSession?.turns || [];

  return `
    <div class="vr-popover" role="dialog" aria-label="voice reflection feedback">
      <div class="vr-pop-head">
        <div class="vr-pop-title-wrap">
          <span class="vr-pop-kicker">voice reflection</span>
          <select id="vrUnitSelect" class="vr-unit-select" aria-label="select unit">
            ${units
              .map(
                (u) =>
                  `<option value="${escapeHtml(u.id)}" ${u.id === activeUnit.id ? "selected" : ""}>u${u.index}: ${escapeHtml(u.title)}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="vr-pop-actions">
          <button type="button" class="btn btn-sm btn-ghost" id="vrNewSessionBtn" title="start a fresh reflection session">
            ${lucide("plus", 12)} fresh
          </button>
          <button type="button" class="icon-btn vr-close-btn" id="vrCloseBtn" aria-label="close">
            ${lucide("x", 13)}
          </button>
        </div>
      </div>

      ${
        sessions.length
          ? `<div class="vr-sessions-bar">
              ${sessions
                .slice(0, 8)
                .map((s, idx) => {
                  const isCur = activeSession?.id === s.id;
                  const lastLvl = s.turns?.[s.turns.length - 1]?.feedback?.understanding_level || "getting_there";
                  const [, lvlCls] = levelLabel(lastLvl);
                  const n = s.turns?.length || 0;
                  return `
                    <button type="button" class="vr-session-pill ${isCur ? "is-active" : ""}" data-vr-session="${escapeHtml(s.id)}">
                      <span class="vr-dot ${lvlCls}"></span>
                      <span>#${sessions.length - idx} (${n})</span>
                    </button>`;
                })
                .join("")}
            </div>`
          : ""
      }

      <div class="vr-pop-body">
        ${
          vrState.recording
            ? `<div class="vr-empty-msg">listening… tap the mic icon again when you finish explaining.</div>`
            : vrState.busy
            ? `<div class="vr-empty-msg">listening to your reflection and checking what you covered…</div>`
            : !turns.length
            ? `<div class="vr-empty-msg">
                tap the mic icon below and explain what you just read in <strong>u${activeUnit.index}</strong> in your own words.
                no transcript — just quick feedback on what you nailed and what you missed.
              </div>`
            : turns
                .slice()
                .reverse()
                .map((t, revIdx) => {
                  const tryNum = turns.length - revIdx;
                  const fb = t.feedback || {};
                  const [lbl, lvlCls] = levelLabel(fb.understanding_level);
                  const covered = fb.covered_well || [];
                  const missed = fb.missed_points || [];
                  return `
                    <div class="vr-turn-card ${revIdx === 0 ? "is-latest" : ""}">
                      <div class="vr-turn-head">
                        <span class="vr-try-tag">attempt ${tryNum}</span>
                        <span class="vr-level-pill ${lvlCls}">${escapeHtml(lbl)}</span>
                      </div>
                      ${fb.summary ? `<p class="vr-summary">${escapeHtml(fb.summary)}</p>` : ""}
                      ${
                        covered.length
                          ? `<div class="vr-fb-group">
                              <div class="vr-fb-label is-good">${lucide("check-circle-2", 11)} covered well</div>
                              <ul class="vr-fb-list">${covered.map((c) => `<li>${escapeHtml(c)}</li>`).join("")}</ul>
                            </div>`
                          : ""
                      }
                      ${
                        missed.length
                          ? `<div class="vr-fb-group">
                              <div class="vr-fb-label is-work">${lucide("alert-triangle", 11)} work on / missed</div>
                              <ul class="vr-fb-list">${missed.map((m) => `<li>${escapeHtml(m)}</li>`).join("")}</ul>
                            </div>`
                          : ""
                      }
                      ${
                        fb.next_prompt && revIdx === 0
                          ? `<div class="vr-next-nudge"><strong>tap mic to try:</strong> ${escapeHtml(fb.next_prompt)}</div>`
                          : ""
                      }
                    </div>`;
                })
                .join("")
        }
      </div>
    </div>`;
}

export function renderVoiceReflectDockHtml(mod) {
  const units = getContentUnits(mod);
  if (!units.length) return "";
  if (!vrState.unitId || !units.some((u) => u.id === vrState.unitId)) {
    vrState.unitId = units[0].id;
    vrState.sessionId = getSessionsForUnit(vrState.unitId)[0]?.id || "";
  }
  vrState.moduleId = mod.id;

  const activeUnit = units.find((u) => u.id === vrState.unitId) || units[0];
  const sessions = getSessionsForUnit(activeUnit.id);
  const micCls = vrState.recording ? "is-recording" : vrState.busy ? "is-busy" : "";
  const micTitle = vrState.recording
    ? "tap to stop & get feedback"
    : vrState.busy
    ? "evaluating your reflection…"
    : `reflect out loud on u${activeUnit.index}`;

  return `
    <div class="vr-dock" id="vrDock">
      ${renderPopoverHtml(mod)}
      <div class="vr-controls">
        ${
          sessions.length || vrState.open
            ? `<button type="button" class="vr-pill-btn ${vrState.open ? "is-open" : ""}" id="vrToggleBtn" title="view voice reflection feedback">
                <span>u${activeUnit.index}</span>
                ${sessions.length ? `<span class="vr-count-dot">${sessions[0]?.turns?.length || 0}</span>` : ""}
              </button>`
            : ""
        }
        <button type="button" class="vr-mic-btn ${micCls}" id="vrMicBtn" aria-label="${escapeHtml(micTitle)}" title="${escapeHtml(micTitle)}" ${vrState.busy ? "disabled" : ""}>
          ${lucide("mic", 17)}
        </button>
      </div>
    </div>`;
}

export function wireVoiceReflectDock(container, mod) {
  cleanupVoiceReflect();

  const rerenderDock = () => {
    const existing = container.querySelector("#vrDock");
    if (!existing) return;
    existing.outerHTML = renderVoiceReflectDockHtml(mod);
    bindDockEvents();
  };

  const stopTracks = () => {
    if (vrState.stream) {
      vrState.stream.getTracks().forEach((t) => t.stop());
      vrState.stream = null;
    }
  };

  const submitRecording = async (blob, mimeType) => {
    vrState.busy = true;
    rerenderDock();
    try {
      const audioBase64 = await blobToBase64(blob);
      const res = await api("/api/gemini/voice-reflect", {
        method: "POST",
        body: JSON.stringify({
          module_id: mod.id,
          unit_id: vrState.unitId,
          session_id: vrState.sessionId || "",
          audio_base64: audioBase64,
          mime_type: mimeType || "audio/webm",
        }),
      });
      state.progress = res.progress;
      vrState.sessionId = res.session?.id || "";
      vrState.open = true;
      refreshUsage(renderSidebar);
    } catch (err) {
      refreshUsage(renderSidebar);
      showToast(err.message);
    } finally {
      vrState.busy = false;
      rerenderDock();
    }
  };

  const toggleRecording = async () => {
    if (vrState.busy) return;
    if (vrState.recording && vrState.mediaRecorder) {
      vrState.recording = false;
      try {
        vrState.mediaRecorder.stop();
      } catch {
        stopTracks();
      }
      rerenderDock();
      return;
    }

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      showToast("voice recording is not supported in this browser");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      vrState.stream = stream;
      vrState.mediaRecorder = recorder;
      vrState.chunks = [];
      vrState.recording = true;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) vrState.chunks.push(ev.data);
      };
      recorder.onstop = () => {
        const finalMime = recorder.mimeType || mimeType || "audio/webm";
        const blob = new Blob(vrState.chunks, { type: finalMime });
        vrState.chunks = [];
        vrState.mediaRecorder = null;
        stopTracks();
        if (blob.size < 400) {
          showToast("recording was too short — try speaking for a few seconds");
          rerenderDock();
          return;
        }
        submitRecording(blob, finalMime);
      };

      recorder.start();
      rerenderDock();
    } catch (err) {
      stopTracks();
      vrState.recording = false;
      showToast(err?.name === "NotAllowedError" ? "microphone permission denied" : "could not start microphone");
      rerenderDock();
    }
  };

  function bindDockEvents() {
    container.querySelector("#vrMicBtn")?.addEventListener("click", toggleRecording);
    container.querySelector("#vrToggleBtn")?.addEventListener("click", () => {
      vrState.open = !vrState.open;
      rerenderDock();
    });
    container.querySelector("#vrCloseBtn")?.addEventListener("click", () => {
      vrState.open = false;
      rerenderDock();
    });
    container.querySelector("#vrNewSessionBtn")?.addEventListener("click", () => {
      vrState.sessionId = "";
      vrState.open = true;
      rerenderDock();
      showToast("fresh reflection session ready — tap the mic to start");
    });
    container.querySelector("#vrUnitSelect")?.addEventListener("change", (e) => {
      vrState.unitId = e.target.value;
      vrState.sessionId = getSessionsForUnit(vrState.unitId)[0]?.id || "";
      rerenderDock();
    });
    container.querySelectorAll("[data-vr-session]").forEach((btn) => {
      btn.addEventListener("click", () => {
        vrState.sessionId = btn.getAttribute("data-vr-session") || "";
        rerenderDock();
      });
    });
  }

  bindDockEvents();

  const unitEls = [...container.querySelectorAll('.unit-section[data-is-content="1"]')];
  if (unitEls.length && typeof IntersectionObserver !== "undefined") {
    vrState.observer = new IntersectionObserver(
      (entries) => {
        if (vrState.recording || vrState.busy || vrState.open) return;
        const visible = entries.filter((e) => e.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible[0]) {
          const nextId = visible[0].target.id;
          if (nextId && nextId !== vrState.unitId) {
            vrState.unitId = nextId;
            vrState.sessionId = getSessionsForUnit(nextId)[0]?.id || "";
            rerenderDock();
          }
        }
      },
      { threshold: [0.25, 0.55] }
    );
    unitEls.forEach((el) => vrState.observer.observe(el));
  }
}
