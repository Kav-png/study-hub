/* Floating Per-Unit Voice Dock: Voice Reflect + Voice Ask + Lock-on-Click + TTS Model Switcher */

import { lucide } from "../icons.js";
import { state } from "../state.js";
import { api, refreshUsage } from "../api.js";
import { escapeHtml, renderSimpleMarkdown, showToast } from "../components/ui.js";
import { renderMath } from "../math.js";
import { renderSidebar } from "./shell.js";
import { isEligibleContentUnit } from "../domain.js";

const STORAGE_TTS_MODEL = "study_hub_vr_tts_model";
const STORAGE_TTS_VOICE = "study_hub_vr_tts_voice";
const GEMINI_TTS_VOICES = ["Kore", "Puck", "Charon", "Aoede", "Fenrir", "Leda"];

function loadPref(key, fallback) {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

function savePref(key, val) {
  try {
    localStorage.setItem(key, String(val));
  } catch {
    // ignore
  }
}

const vrState = {
  unitId: "",
  moduleId: "",
  locked: false,
  tab: "reflect", // "reflect" | "ask"
  reflectSessionId: "",
  askSessionId: "",
  open: false,
  recordingMode: "", // "" | "reflect" | "ask"
  busyMode: "", // "" | "reflect" | "ask"
  ttsModel: loadPref(STORAGE_TTS_MODEL, "browser"),
  ttsVoice: loadPref(STORAGE_TTS_VOICE, ""),
  speakingKey: "",
  audioEl: null,
  mediaRecorder: null,
  stream: null,
  chunks: [],
  cleanupTracking: null,
};

function getContentUnits(mod) {
  const units = mod?.units || [];
  const content = units.filter(isEligibleContentUnit);
  return content.length ? content : units;
}

function getSessions(kind, unitId) {
  const key = kind === "ask" ? "voice_asks" : "voice_reflections";
  const list = state.progress?.[key]?.[unitId];
  return Array.isArray(list) ? list : [];
}

function levelLabel(lvl) {
  if (lvl === "solid") return ["solid understanding", "vr-lvl-solid"];
  if (lvl === "starting") return ["getting started", "vr-lvl-starting"];
  return ["getting there", "vr-lvl-mid"];
}

function getBrowserVoices() {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return [];
  const all = window.speechSynthesis.getVoices() || [];
  const en = all.filter((v) => /^en/i.test(v.lang));
  return en.length ? en : all;
}

function stopSpeaking() {
  vrState.speakingKey = "";
  if (vrState.audioEl) {
    try {
      vrState.audioEl.pause();
      vrState.audioEl.src = "";
    } catch {
      // ignore
    }
    vrState.audioEl = null;
  }
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // ignore
    }
  }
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
  stopSpeaking();
  if (typeof vrState.cleanupTracking === "function") {
    vrState.cleanupTracking();
    vrState.cleanupTracking = null;
  }
  if (vrState.mediaRecorder && vrState.recordingMode) {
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
  vrState.recordingMode = "";
  vrState.busyMode = "";
  vrState.chunks = [];
}

function buildSpeakTextForReflect(fb) {
  const parts = [];
  if (fb.summary) parts.push(fb.summary);
  if (fb.covered_well?.length) parts.push(`Covered well: ${fb.covered_well.join(". ")}.`);
  if (fb.missed_points?.length) parts.push(`Work on: ${fb.missed_points.join(". ")}.`);
  if (fb.next_prompt) parts.push(`Try next: ${fb.next_prompt}`);
  return parts.join(" ");
}

function renderTtsBarHtml() {
  const isBrowser = vrState.ttsModel === "browser";
  const browserVoices = isBrowser ? getBrowserVoices() : [];
  const voiceOptions = isBrowser
    ? browserVoices.length
      ? browserVoices
          .slice(0, 20)
          .map((v) => {
            const sel = vrState.ttsVoice === v.voiceURI ? "selected" : "";
            return `<option value="${escapeHtml(v.voiceURI)}" ${sel}>${escapeHtml(v.name.replace(/microsoft |google /i, "").slice(0, 24))}</option>`;
          })
          .join("")
      : `<option value="">default voice</option>`
    : GEMINI_TTS_VOICES.map((v) => {
        const cur = GEMINI_TTS_VOICES.includes(vrState.ttsVoice) ? vrState.ttsVoice : "Kore";
        return `<option value="${v}" ${cur === v ? "selected" : ""}>${v.toLowerCase()}</option>`;
      }).join("");

  return `
    <div class="vr-tts-bar">
      <span class="vr-tts-label">${lucide("volume-2", 11)} tts</span>
      <select id="vrTtsModelSelect" class="vr-tts-select" aria-label="text to speech model">
        <option value="browser" ${vrState.ttsModel === "browser" ? "selected" : ""}>browser speech (free)</option>
        <option value="gemini-2.5-flash-preview-tts" ${vrState.ttsModel === "gemini-2.5-flash-preview-tts" ? "selected" : ""}>gemini 2.5 flash tts</option>
        <option value="gemini-2.5-pro-preview-tts" ${vrState.ttsModel === "gemini-2.5-pro-preview-tts" ? "selected" : ""}>gemini 2.5 pro tts</option>
      </select>
      <select id="vrTtsVoiceSelect" class="vr-tts-select vr-tts-voice" aria-label="text to speech voice">
        ${voiceOptions}
      </select>
    </div>`;
}

function renderPopoverHtml(mod) {
  if (!vrState.open) return "";
  const units = getContentUnits(mod);
  const activeUnit = units.find((u) => u.id === vrState.unitId) || units[0];
  if (!activeUnit) return "";

  const isAsk = vrState.tab === "ask";
  const sessions = getSessions(vrState.tab, activeUnit.id);
  const curId = isAsk ? vrState.askSessionId : vrState.reflectSessionId;
  const activeSession = curId ? sessions.find((s) => s.id === curId) : sessions[0] || null;
  const turns = activeSession?.turns || [];

  return `
    <div class="vr-popover" role="dialog" aria-label="voice assistant">
      <div class="vr-pop-head">
        <div class="vr-pop-title-wrap">
          <div class="vr-pop-kicker-row">
            <span class="vr-pop-kicker">unit ${activeUnit.index}</span>
            ${
              vrState.locked
                ? `<button type="button" class="vr-lock-badge" id="vrUnlockBtn" title="locked to unit ${activeUnit.index} — click to follow hover/scroll again">${lucide("lock", 10)} locked · unlock</button>`
                : `<span class="vr-follow-badge">auto-following</span>`
            }
          </div>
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
          <button type="button" class="btn btn-sm btn-ghost" id="vrNewSessionBtn" title="start a fresh session">
            ${lucide("plus", 12)} fresh
          </button>
          <button type="button" class="icon-btn vr-close-btn" id="vrCloseBtn" aria-label="close">
            ${lucide("x", 13)}
          </button>
        </div>
      </div>

      <div class="vr-tabs-row">
        <button type="button" class="vr-tab-btn ${!isAsk ? "is-active" : ""}" data-vr-tab="reflect">
          ${lucide("mic", 11)} reflect (${getSessions("reflect", activeUnit.id).length})
        </button>
        <button type="button" class="vr-tab-btn ${isAsk ? "is-active" : ""}" data-vr-tab="ask">
          ${lucide("sparkles", 11)} voice ask (${getSessions("ask", activeUnit.id).length})
        </button>
      </div>

      ${renderTtsBarHtml()}

      ${
        sessions.length
          ? `<div class="vr-sessions-bar">
              ${sessions
                .slice(0, 8)
                .map((s, idx) => {
                  const isCur = activeSession?.id === s.id;
                  const n = s.turns?.length || 0;
                  const lastLvl = s.turns?.[s.turns.length - 1]?.feedback?.understanding_level || "getting_there";
                  const [, lvlCls] = levelLabel(lastLvl);
                  return `
                    <button type="button" class="vr-session-pill ${isCur ? "is-active" : ""}" data-vr-session="${escapeHtml(s.id)}">
                      ${!isAsk ? `<span class="vr-dot ${lvlCls}"></span>` : ""}
                      <span>#${sessions.length - idx} (${n})</span>
                    </button>`;
                })
                .join("")}
            </div>`
          : ""
      }

      <div class="vr-pop-body" id="vrPopBody">
        ${
          vrState.recordingMode
            ? `<div class="vr-empty-msg">${vrState.recordingMode === "ask" ? "listening to your question…" : "listening to your reflection…"} tap the glowing button again when done.</div>`
            : vrState.busyMode
            ? `<div class="vr-empty-msg">${vrState.busyMode === "ask" ? "answering your spoken question…" : "listening to your reflection and checking what you covered…"}</div>`
            : !turns.length
            ? `<div class="vr-empty-msg">${
                isAsk
                  ? `tap the <strong>ask</strong> button below to ask a question out loud about <strong>u${activeUnit.index}</strong> — it locks to this unit automatically.`
                  : `tap the <strong>mic</strong> icon below to explain what you just read in <strong>u${activeUnit.index}</strong>. no transcript — just feedback, missed points, and follow-up questions.`
              }</div>`
            : isAsk
            ? turns
                .slice()
                .reverse()
                .map((t, revIdx) => {
                  const spKey = `ask:${activeSession.id}:${revIdx}`;
                  const isSpk = vrState.speakingKey === spKey;
                  const fups = t.followups || [];
                  return `
                    <div class="vr-turn-card ${revIdx === 0 ? "is-latest" : ""}">
                      <div class="vr-turn-head">
                        <span class="vr-ask-q">${escapeHtml(t.question || "spoken question")}</span>
                        <button type="button" class="vr-speak-btn ${isSpk ? "is-speaking" : ""}" data-vr-speak="${escapeHtml(spKey)}" data-vr-speak-text="${escapeHtml(t.answer || "")}" title="${isSpk ? "stop speaking" : "listen"}">
                          ${lucide(isSpk ? "square" : "volume-2", 11)}
                        </button>
                      </div>
                      <div class="chat-md vr-ask-ans">${renderSimpleMarkdown(t.answer || "")}</div>
                      ${
                        fups.length
                          ? `<div class="vr-fup-chips">
                              ${fups.map((q) => `<button type="button" class="vr-fup-chip" data-vr-fup-ask="${escapeHtml(q)}">${lucide("sparkles", 10)}<span>${escapeHtml(q)}</span></button>`).join("")}
                            </div>`
                          : ""
                      }
                    </div>`;
                })
                .join("")
            : turns
                .slice()
                .reverse()
                .map((t, revIdx) => {
                  const tryNum = turns.length - revIdx;
                  const fb = t.feedback || {};
                  const [lbl, lvlCls] = levelLabel(fb.understanding_level);
                  const covered = fb.covered_well || [];
                  const missed = fb.missed_points || [];
                  const fups = fb.followups || [];
                  const spKey = `ref:${activeSession.id}:${revIdx}`;
                  const isSpk = vrState.speakingKey === spKey;
                  return `
                    <div class="vr-turn-card ${revIdx === 0 ? "is-latest" : ""}">
                      <div class="vr-turn-head">
                        <span class="vr-try-tag">attempt ${tryNum}</span>
                        <div class="inline-icon-row" style="gap:6px;">
                          <button type="button" class="vr-speak-btn ${isSpk ? "is-speaking" : ""}" data-vr-speak="${escapeHtml(spKey)}" data-vr-speak-text="${escapeHtml(buildSpeakTextForReflect(fb))}" title="${isSpk ? "stop speaking" : "listen to feedback"}">
                            ${lucide(isSpk ? "square" : "volume-2", 11)}
                          </button>
                          <span class="vr-level-pill ${lvlCls}">${escapeHtml(lbl)}</span>
                        </div>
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
                        fups.length
                          ? `<div class="vr-fb-group">
                              <div class="vr-fb-label" style="color:var(--accent);">${lucide("sparkles", 11)} follow-up questions (tap to explore)</div>
                              <div class="vr-fup-chips">
                                ${fups.map((q) => `<button type="button" class="vr-fup-chip" data-vr-fup-ask="${escapeHtml(q)}">${lucide("sparkles", 10)}<span>${escapeHtml(q)}</span></button>`).join("")}
                              </div>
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
    vrState.reflectSessionId = getSessions("reflect", vrState.unitId)[0]?.id || "";
    vrState.askSessionId = getSessions("ask", vrState.unitId)[0]?.id || "";
  }
  vrState.moduleId = mod.id;

  const activeUnit = units.find((u) => u.id === vrState.unitId) || units[0];
  const refCount = getSessions("reflect", activeUnit.id)[0]?.turns?.length || 0;
  const askCount = getSessions("ask", activeUnit.id)[0]?.turns?.length || 0;
  const totalCount = refCount + askCount;

  const rec = vrState.recordingMode;
  const busy = vrState.busyMode;
  const refCls = rec === "reflect" ? "is-recording" : busy === "reflect" ? "is-busy" : "";
  const askCls = rec === "ask" ? "is-recording-ask" : busy === "ask" ? "is-busy" : "";

  return `
    <div class="vr-dock" id="vrDock">
      ${renderPopoverHtml(mod)}
      <div class="vr-controls">
        <button type="button" class="vr-pill-btn ${vrState.open ? "is-open" : ""} ${vrState.locked ? "is-locked" : ""}" id="vrToggleBtn" title="active unit u${activeUnit.index}${vrState.locked ? " (locked)" : ""}">
          ${vrState.locked ? lucide("lock", 10) : ""}
          <span>u${activeUnit.index}</span>
          ${totalCount ? `<span class="vr-count-dot">${totalCount}</span>` : ""}
        </button>
        <button type="button" class="vr-mic-btn vr-ask-btn ${askCls}" id="vrAskBtn" aria-label="ask question by voice on u${activeUnit.index}" title="${rec === "ask" ? "tap to stop & ask" : `ask a question out loud (u${activeUnit.index})`}" ${busy || rec === "reflect" ? "disabled" : ""}>
          ${lucide("sparkles", 15)}
        </button>
        <button type="button" class="vr-mic-btn ${refCls}" id="vrMicBtn" aria-label="reflect out loud on u${activeUnit.index}" title="${rec === "reflect" ? "tap to stop & get feedback" : `reflect out loud (u${activeUnit.index})`}" ${busy || rec === "ask" ? "disabled" : ""}>
          ${lucide("mic", 16)}
        </button>
      </div>
    </div>`;
}

export function wireVoiceReflectDock(container, mod) {
  cleanupVoiceReflect();
  vrState.locked = false;

  const rerenderDock = () => {
    const existing = container.querySelector("#vrDock");
    if (!existing) return;
    existing.outerHTML = renderVoiceReflectDockHtml(mod);
    const popBody = container.querySelector("#vrPopBody");
    if (popBody) renderMath(popBody);
    bindDockEvents();
  };

  const stopTracks = () => {
    if (vrState.stream) {
      vrState.stream.getTracks().forEach((t) => t.stop());
      vrState.stream = null;
    }
  };

  const setActiveUnit = (nextId, { lock = false } = {}) => {
    if (!nextId) return;
    const changed = nextId !== vrState.unitId;
    vrState.unitId = nextId;
    if (lock) vrState.locked = true;
    if (changed) {
      vrState.reflectSessionId = getSessions("reflect", nextId)[0]?.id || "";
      vrState.askSessionId = getSessions("ask", nextId)[0]?.id || "";
    }
    if (changed || lock) rerenderDock();
  };

  const speakText = async (key, rawText) => {
    if (vrState.speakingKey === key) {
      stopSpeaking();
      rerenderDock();
      return;
    }
    stopSpeaking();
    const cleanText = String(rawText || "").replace(/[`*_#$\\]/g, " ").replace(/\s+/g, " ").trim();
    if (!cleanText) return;
    vrState.speakingKey = key;
    rerenderDock();

    if (vrState.ttsModel === "browser") {
      if (!("speechSynthesis" in window)) {
        showToast("browser speech is unavailable — switch to a gemini tts model");
        stopSpeaking();
        rerenderDock();
        return;
      }
      const utt = new SpeechSynthesisUtterance(cleanText.slice(0, 2000));
      const voices = getBrowserVoices();
      const chosen = voices.find((v) => v.voiceURI === vrState.ttsVoice) || voices[0];
      if (chosen) utt.voice = chosen;
      utt.onend = () => {
        vrState.speakingKey = "";
        rerenderDock();
      };
      utt.onerror = () => {
        vrState.speakingKey = "";
        rerenderDock();
      };
      window.speechSynthesis.speak(utt);
      return;
    }

    try {
      const voice = GEMINI_TTS_VOICES.includes(vrState.ttsVoice) ? vrState.ttsVoice : "Kore";
      const res = await api("/api/gemini/tts", {
        method: "POST",
        body: JSON.stringify({ text: cleanText.slice(0, 2200), model: vrState.ttsModel, voice }),
      });
      refreshUsage(renderSidebar);
      const audio = new Audio(`data:${res.mime_type || "audio/wav"};base64,${res.audio_base64}`);
      vrState.audioEl = audio;
      audio.onended = () => {
        vrState.speakingKey = "";
        vrState.audioEl = null;
        rerenderDock();
      };
      audio.onerror = () => {
        vrState.speakingKey = "";
        vrState.audioEl = null;
        rerenderDock();
      };
      await audio.play();
    } catch (err) {
      refreshUsage(renderSidebar);
      showToast(err.message);
      stopSpeaking();
      rerenderDock();
    }
  };

  const submitAudio = async (mode, blob, mimeType) => {
    vrState.busyMode = mode;
    vrState.tab = mode;
    rerenderDock();
    try {
      const audioBase64 = await blobToBase64(blob);
      const endpoint = mode === "ask" ? "/api/gemini/voice-ask" : "/api/gemini/voice-reflect";
      const sessionId = mode === "ask" ? vrState.askSessionId : vrState.reflectSessionId;
      const res = await api(endpoint, {
        method: "POST",
        body: JSON.stringify({
          module_id: mod.id,
          unit_id: vrState.unitId,
          session_id: sessionId || "",
          audio_base64: audioBase64,
          mime_type: mimeType || "audio/webm",
        }),
      });
      state.progress = res.progress;
      if (mode === "ask") vrState.askSessionId = res.session?.id || "";
      else vrState.reflectSessionId = res.session?.id || "";
      vrState.open = true;
      refreshUsage(renderSidebar);
    } catch (err) {
      refreshUsage(renderSidebar);
      showToast(err.message);
    } finally {
      vrState.busyMode = "";
      rerenderDock();
    }
  };

  const submitFollowupQuestion = async (question) => {
    const q = String(question || "").trim();
    if (!q || vrState.busyMode || vrState.recordingMode) return;
    vrState.locked = true;
    vrState.tab = "ask";
    vrState.busyMode = "ask";
    vrState.open = true;
    rerenderDock();
    try {
      const res = await api("/api/gemini/voice-ask", {
        method: "POST",
        body: JSON.stringify({
          module_id: mod.id,
          unit_id: vrState.unitId,
          session_id: vrState.askSessionId || "",
          question: q,
        }),
      });
      state.progress = res.progress;
      vrState.askSessionId = res.session?.id || "";
      refreshUsage(renderSidebar);
    } catch (err) {
      refreshUsage(renderSidebar);
      showToast(err.message);
    } finally {
      vrState.busyMode = "";
      rerenderDock();
    }
  };

  const toggleRecording = async (mode) => {
    if (vrState.busyMode) return;
    if (vrState.recordingMode === mode && vrState.mediaRecorder) {
      vrState.recordingMode = "";
      try {
        vrState.mediaRecorder.stop();
      } catch {
        stopTracks();
      }
      rerenderDock();
      return;
    }
    if (vrState.recordingMode) return;

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      showToast("voice recording is not supported in this browser");
      return;
    }

    // Lock to whichever unit the user is currently hovering/viewing when clicking the voice button
    vrState.locked = true;
    vrState.tab = mode;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      vrState.stream = stream;
      vrState.mediaRecorder = recorder;
      vrState.chunks = [];
      vrState.recordingMode = mode;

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
        submitAudio(mode, blob, finalMime);
      };

      recorder.start();
      rerenderDock();
    } catch (err) {
      stopTracks();
      vrState.recordingMode = "";
      showToast(err?.name === "NotAllowedError" ? "microphone permission denied" : "could not start microphone");
      rerenderDock();
    }
  };

  function bindDockEvents() {
    container.querySelector("#vrMicBtn")?.addEventListener("click", () => toggleRecording("reflect"));
    container.querySelector("#vrAskBtn")?.addEventListener("click", () => toggleRecording("ask"));
    container.querySelector("#vrToggleBtn")?.addEventListener("click", () => {
      vrState.open = !vrState.open;
      rerenderDock();
    });
    container.querySelector("#vrCloseBtn")?.addEventListener("click", () => {
      vrState.open = false;
      rerenderDock();
    });
    container.querySelector("#vrUnlockBtn")?.addEventListener("click", () => {
      vrState.locked = false;
      detectUnitFromScroll();
      rerenderDock();
    });
    container.querySelector("#vrNewSessionBtn")?.addEventListener("click", () => {
      if (vrState.tab === "ask") vrState.askSessionId = "";
      else vrState.reflectSessionId = "";
      vrState.open = true;
      rerenderDock();
      showToast(`fresh ${vrState.tab} session ready — tap the ${vrState.tab === "ask" ? "ask" : "mic"} button`);
    });
    container.querySelector("#vrUnitSelect")?.addEventListener("change", (e) => {
      setActiveUnit(e.target.value, { lock: true });
    });
    container.querySelectorAll("[data-vr-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        vrState.tab = btn.getAttribute("data-vr-tab") || "reflect";
        rerenderDock();
      });
    });
    container.querySelectorAll("[data-vr-session]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = btn.getAttribute("data-vr-session") || "";
        if (vrState.tab === "ask") vrState.askSessionId = sid;
        else vrState.reflectSessionId = sid;
        rerenderDock();
      });
    });
    container.querySelectorAll("[data-vr-fup-ask]").forEach((btn) => {
      btn.addEventListener("click", () => submitFollowupQuestion(btn.getAttribute("data-vr-fup-ask")));
    });
    container.querySelectorAll("[data-vr-speak]").forEach((btn) => {
      btn.addEventListener("click", () => {
        speakText(btn.getAttribute("data-vr-speak"), btn.getAttribute("data-vr-speak-text"));
      });
    });
    container.querySelector("#vrTtsModelSelect")?.addEventListener("change", (e) => {
      stopSpeaking();
      vrState.ttsModel = e.target.value;
      savePref(STORAGE_TTS_MODEL, vrState.ttsModel);
      rerenderDock();
    });
    container.querySelector("#vrTtsVoiceSelect")?.addEventListener("change", (e) => {
      stopSpeaking();
      vrState.ttsVoice = e.target.value;
      savePref(STORAGE_TTS_VOICE, vrState.ttsVoice);
    });
  }

  const unitEls = [...container.querySelectorAll('.unit-section[data-is-content="1"]')];
  const scroller = document.getElementById("contentLayout");

  function detectUnitFromScroll() {
    if (vrState.locked || vrState.recordingMode || vrState.busyMode || !unitEls.length) return;
    const anchorY = 180;
    let best = unitEls[0];
    let bestDist = Infinity;
    for (const el of unitEls) {
      const r = el.getBoundingClientRect();
      if (r.top <= anchorY && r.bottom >= anchorY) {
        best = el;
        break;
      }
      const dist = Math.abs(r.top - anchorY);
      if (dist < bestDist) {
        bestDist = dist;
        best = el;
      }
    }
    if (best?.id && best.id !== vrState.unitId) {
      setActiveUnit(best.id);
    }
  }

  const onPointerOver = (e) => {
    if (vrState.locked || vrState.recordingMode || vrState.busyMode) return;
    const sec = e.target?.closest?.('.unit-section[data-is-content="1"]');
    if (sec?.id && sec.id !== vrState.unitId) {
      setActiveUnit(sec.id);
    }
  };

  container.addEventListener("pointerover", onPointerOver);
  scroller?.addEventListener("scroll", detectUnitFromScroll, { passive: true });
  vrState.cleanupTracking = () => {
    container.removeEventListener("pointerover", onPointerOver);
    scroller?.removeEventListener("scroll", detectUnitFromScroll);
  };

  bindDockEvents();
  detectUnitFromScroll();
}
