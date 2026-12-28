/* Zero-AI-credit guided read-aloud using browser Web Speech API with boxed focus & live progression */

import { lucide } from "../icons.js";
import { escapeHtml, showToast } from "../components/ui.js";

const RATE_STEPS = [0.85, 1.0, 1.15, 1.25, 1.5];
const STORAGE_RATE = "dp750_tts_rate";
const STORAGE_VOICE = "dp750_tts_voice";

const PREFERRED_VOICE_PATTERNS = [
  /samantha/i,
  /ava\b/i,
  /allison/i,
  /alex\b/i,
  /daniel/i,
  /karen/i,
  /moira/i,
  /google us english/i,
  /google uk english/i,
  /natural/i,
  /enhanced/i,
  /premium/i,
];

const tts = {
  active: false,
  paused: false,
  mode: null, // "unit" | "topic" | "selection"
  scopeId: null, // unitId when mode === "unit", or "topic"
  queue: [], // { el, text, unitId, unitIndex, unitTitle, isLastInUnit }
  index: 0,
  runId: 0,
  rate: loadSavedRate(),
  voiceURI: loadSavedVoice(),
  voices: [],
  activeEl: null,
  visualFallback: false,
  pacerTimer: null,
  fallbackStartMs: 0,
  fallbackElapsedMs: 0,
  onUnitFinish: null,
  onTopicFinish: null,
};

function loadSavedRate() {
  try {
    const n = parseFloat(localStorage.getItem(STORAGE_RATE) || "1.0");
    return Number.isFinite(n) && n >= 0.7 && n <= 2.0 ? n : 1.0;
  } catch {
    return 1.0;
  }
}

function loadSavedVoice() {
  try {
    return localStorage.getItem(STORAGE_VOICE) || "";
  } catch {
    return "";
  }
}

function savePref(key, val) {
  try {
    localStorage.setItem(key, String(val));
  } catch {
    // ignore
  }
}

function scoreVoice(v) {
  let score = 0;
  if (/^en(-|_|$)/i.test(v.lang)) score += 100;
  if (/^en-US/i.test(v.lang)) score += 15;
  if (/^en-GB/i.test(v.lang)) score += 12;
  if (v.localService) score += 8;
  PREFERRED_VOICE_PATTERNS.forEach((rx, i) => {
    if (rx.test(v.name)) score += 40 - i * 2;
  });
  if (/compact|espeak|fred|zarvox|trinoids|bubbles|bells|boing|albert|whisper/i.test(v.name)) score -= 60;
  return score;
}

function refreshVoices() {
  if (!("speechSynthesis" in window)) return [];
  const all = window.speechSynthesis.getVoices() || [];
  const english = all.filter((v) => /^en/i.test(v.lang));
  const pool = english.length ? english : all;
  tts.voices = [...pool].sort((a, b) => scoreVoice(b) - scoreVoice(a));
  if (!tts.voiceURI && tts.voices[0]) tts.voiceURI = tts.voices[0].voiceURI;
  return tts.voices;
}

function pickVoice() {
  if (!tts.voices.length) refreshVoices();
  return tts.voices.find((v) => v.voiceURI === tts.voiceURI) || tts.voices[0] || null;
}

if (typeof window !== "undefined" && "speechSynthesis" in window) {
  refreshVoices();
  window.speechSynthesis.addEventListener?.("voiceschanged", () => {
    refreshVoices();
    if (tts.active) renderDock();
  });
}

function cleanReadableText(el) {
  const clone = el.cloneNode(true);
  clone.querySelectorAll("button, .fc-add-inline-btn, .fc-inline-btn, .code-block-header, pre, code.skip-tts, svg").forEach((n) => n.remove());
  return (clone.textContent || "").replace(/\s+/g, " ").trim();
}

function collectBlocksFromUnit(unitEl) {
  const unitId = unitEl.id || "";
  const unitIndex = Number(unitEl.getAttribute("data-unit-index") || 0);
  const unitTitle = unitEl.getAttribute("data-unit-title") || unitEl.querySelector(".unit-header-title")?.textContent?.trim() || "unit";
  const items = [];

  const titleEl = unitEl.querySelector(".unit-header-title");
  if (titleEl) {
    items.push({ el: titleEl, text: `unit ${unitIndex}. ${unitTitle}`, unitId, unitIndex, unitTitle });
  }

  const mdBody = unitEl.querySelector(".md-body");
  if (mdBody) {
    const candidates = mdBody.querySelectorAll("h2, h3, h4, p, li, blockquote, .callout-body, tbody tr");
    const seen = new Set();
    candidates.forEach((el) => {
      if (el.closest(".code-block, .unit-quiz-wrap, .ql-sheet, pre")) return;
      // Avoid double-reading paragraphs nested inside callouts or list items already queued
      if (el.tagName === "P" && el.closest(".callout-body, li, blockquote")) return;
      if (el.tagName === "LI" && el.querySelector("ul, ol")) {
        // Read only direct text if nested list has its own child LIs
        const clone = el.cloneNode(true);
        clone.querySelectorAll("ul, ol, button, .fc-add-inline-btn, svg").forEach((n) => n.remove());
        const txt = (clone.textContent || "").replace(/\s+/g, " ").trim();
        if (txt.length >= 2 && !seen.has(el)) {
          seen.add(el);
          items.push({ el, text: txt, unitId, unitIndex, unitTitle });
        }
        return;
      }
      if (seen.has(el)) return;
      const txt = cleanReadableText(el);
      if (txt.length < 2) return;
      seen.add(el);
      items.push({ el, text: txt, unitId, unitIndex, unitTitle });
    });
  }

  if (items.length) items[items.length - 1].isLastInUnit = true;
  return items;
}

function collectBlocksFromObjective(pageEl) {
  const items = [];
  const titleEl = pageEl.querySelector(".notion-page-title");
  if (titleEl) {
    items.push({ el: titleEl, text: titleEl.textContent.trim(), unitId: "objective", unitIndex: 0, unitTitle: titleEl.textContent.trim() });
  }
  pageEl.querySelectorAll(".skill-todo").forEach((el) => {
    const txt = (el.querySelector("span")?.textContent || el.textContent || "").replace(/\s+/g, " ").trim();
    if (txt.length >= 2) {
      items.push({ el, text: txt, unitId: "objective", unitIndex: 0, unitTitle: "official exam skills" });
    }
  });
  return items;
}

function clearCssHighlights() {
  try {
    if (typeof CSS !== "undefined" && CSS.highlights) {
      CSS.highlights.delete("tts-word");
    }
  } catch {
    // ignore unsupported environments
  }
}

function highlightWordInElement(el, spokenText, charIndex, charLength) {
  if (!el || typeof CSS === "undefined" || !CSS.highlights || typeof Highlight === "undefined") return;
  try {
    const word = spokenText.slice(charIndex, charIndex + (charLength || 1)).trim();
    if (!word || word.length < 1) return;

    // Build flat text map of visible text nodes inside el (excluding buttons)
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        if (node.parentElement?.closest("button, .fc-add-inline-btn, svg")) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const segments = [];
    let full = "";
    let n;
    while ((n = walker.nextNode())) {
      const start = full.length;
      full += n.nodeValue;
      segments.push({ node: n, start, end: full.length });
    }
    if (!full) return;

    // Locate word near proportional position in full DOM text
    const approx = Math.floor((charIndex / Math.max(1, spokenText.length)) * full.length);
    const searchFrom = Math.max(0, approx - 28);
    let pos = full.toLowerCase().indexOf(word.toLowerCase(), searchFrom);
    if (pos === -1) pos = full.toLowerCase().indexOf(word.toLowerCase());
    if (pos === -1) return;

    const endPos = pos + word.length;
    const startSeg = segments.find((s) => pos >= s.start && pos < s.end);
    const endSeg = segments.find((s) => endPos > s.start && endPos <= s.end);
    if (!startSeg || !endSeg) return;

    const range = document.createRange();
    range.setStart(startSeg.node, pos - startSeg.start);
    range.setEnd(endSeg.node, endPos - endSeg.start);
    CSS.highlights.set("tts-word", new Highlight(range));
  } catch {
    // non-fatal highlight miss
  }
}

function clearBlockClasses() {
  document.querySelectorAll(".tts-active-block, .tts-done-block").forEach((el) => {
    el.classList.remove("tts-active-block", "tts-done-block");
    el.style.removeProperty("--tts-pct");
  });
  clearCssHighlights();
  tts.activeEl = null;
}

export function syncReadButtons() {
  document.querySelectorAll("[data-tts-unit]").forEach((btn) => {
    const uid = btn.getAttribute("data-tts-unit");
    const isThis = tts.active && tts.mode === "unit" && tts.scopeId === uid;
    btn.classList.toggle("btn-primary", isThis);
    btn.classList.toggle("btn-ghost", !isThis);
    btn.setAttribute("title", isThis ? "stop reading aloud" : "read this unit aloud with boxed progression (free browser speech)");
    btn.setAttribute("aria-label", isThis ? "stop reading aloud" : "read aloud");
    btn.innerHTML = lucide(isThis ? "square" : "volume-2", 13);
  });

  const topicBtn = document.getElementById("readTopicBtn");
  if (topicBtn) {
    const isTopic = tts.active && tts.mode === "topic";
    topicBtn.classList.toggle("btn-primary", isTopic);
    topicBtn.innerHTML = `${lucide(isTopic ? "square" : "audio-lines", 12)} <span>${isTopic ? "stop reading" : "read topic"}</span>`;
  }
}

function renderDock(snippetWordOffset = -1, snippetWordLen = 0) {
  const dock = document.getElementById("ttsDock");
  if (!dock) return;
  if (!tts.active || !tts.queue.length) {
    dock.classList.add("hidden");
    dock.innerHTML = "";
    return;
  }

  const item = tts.queue[tts.index] || tts.queue[0];
  const progressLabel =
    tts.mode === "selection"
      ? "selection"
      : item.unitIndex
      ? `unit ${item.unitIndex} · ${tts.index + 1}/${tts.queue.length}`
      : `${tts.index + 1}/${tts.queue.length}`;

  const rawText = item.text || "";
  let previewHtml = "";
  if (snippetWordOffset >= 0 && snippetWordLen > 0) {
    const winStart = Math.max(0, snippetWordOffset - 36);
    const winEnd = Math.min(rawText.length, snippetWordOffset + snippetWordLen + 48);
    const before = rawText.slice(winStart, snippetWordOffset);
    const word = rawText.slice(snippetWordOffset, snippetWordOffset + snippetWordLen);
    const after = rawText.slice(snippetWordOffset + snippetWordLen, winEnd);
    previewHtml = `${winStart > 0 ? "…" : ""}${escapeHtml(before)}<mark class="tts-dock-word">${escapeHtml(word)}</mark>${escapeHtml(after)}${winEnd < rawText.length ? "…" : ""}`;
  } else {
    previewHtml = escapeHtml(rawText.length > 96 ? rawText.slice(0, 96) + "…" : rawText);
  }

  const voices = tts.voices.length ? tts.voices : refreshVoices();
  const voiceOptions = voices
    .slice(0, 14)
    .map((v) => `<option value="${escapeHtml(v.voiceURI)}" ${v.voiceURI === tts.voiceURI ? "selected" : ""}>${escapeHtml(v.name.replace(/microsoft |google /i, "").slice(0, 26))}</option>`)
    .join("");

  dock.classList.remove("hidden");
  dock.innerHTML = `
    <div class="tts-dock-meta">
      <span class="tts-dock-badge">${lucide("audio-lines", 12)} <span>${escapeHtml(progressLabel)}</span></span>
      <span class="tts-dock-preview" id="ttsDockPreview">${previewHtml}</span>
    </div>
    <div class="tts-dock-controls">
      <button type="button" class="icon-btn" id="ttsPrevBtn" title="previous block" ${tts.index <= 0 ? "disabled" : ""}>${lucide("skip-back", 14)}</button>
      <button type="button" class="btn btn-sm btn-primary" id="ttsPlayPauseBtn" title="${tts.paused ? "resume" : "pause"}">
        ${lucide(tts.paused ? "play" : "pause", 13)} <span>${tts.paused ? "resume" : "pause"}</span>
      </button>
      <button type="button" class="icon-btn" id="ttsNextBtn" title="next block" ${tts.index >= tts.queue.length - 1 ? "disabled" : ""}>${lucide("skip-forward", 14)}</button>
      <button type="button" class="btn btn-sm btn-ghost" id="ttsRateBtn" title="cycle speaking speed">${tts.rate.toFixed(2).replace(/\.00$/, ".0")}x</button>
      ${voices.length ? `<select id="ttsVoiceSel" class="tts-voice-select" title="speech voice">${voiceOptions}</select>` : ""}
      <button type="button" class="icon-btn" id="ttsStopBtn" title="stop reading">${lucide("x", 14)}</button>
    </div>
  `;

  document.getElementById("ttsPrevBtn")?.addEventListener("click", () => jumpToBlock(tts.index - 1));
  document.getElementById("ttsNextBtn")?.addEventListener("click", () => jumpToBlock(tts.index + 1));
  document.getElementById("ttsPlayPauseBtn")?.addEventListener("click", togglePause);
  document.getElementById("ttsRateBtn")?.addEventListener("click", cycleRate);
  document.getElementById("ttsStopBtn")?.addEventListener("click", stopReadAloud);
  document.getElementById("ttsVoiceSel")?.addEventListener("change", (e) => {
    tts.voiceURI = e.target.value;
    savePref(STORAGE_VOICE, tts.voiceURI);
    if (tts.active && !tts.paused) speakCurrentBlock();
  });
}

function updateDockPreview(charIndex, charLength) {
  const preview = document.getElementById("ttsDockPreview");
  const item = tts.queue[tts.index];
  if (!preview || !item) return;
  const raw = item.text || "";
  const winStart = Math.max(0, charIndex - 36);
  const winEnd = Math.min(raw.length, charIndex + Math.max(1, charLength) + 48);
  const before = raw.slice(winStart, charIndex);
  const word = raw.slice(charIndex, charIndex + Math.max(1, charLength));
  const after = raw.slice(charIndex + Math.max(1, charLength), winEnd);
  preview.innerHTML = `${winStart > 0 ? "…" : ""}${escapeHtml(before)}<mark class="tts-dock-word">${escapeHtml(word)}</mark>${escapeHtml(after)}${winEnd < raw.length ? "…" : ""}`;
}

function clearPacerTimer() {
  if (tts.pacerTimer) {
    clearInterval(tts.pacerTimer);
    tts.pacerTimer = null;
  }
}

function finishBlock(item, runId) {
  if (runId !== tts.runId || !tts.active) return;
  clearPacerTimer();
  if (item.el && item.el.isConnected) {
    item.el.style.setProperty("--tts-pct", "100%");
    item.el.classList.remove("tts-active-block");
    item.el.classList.add("tts-done-block");
  }
  if (item.isLastInUnit && tts.onUnitFinish) {
    tts.onUnitFinish(item.unitId, item.el);
  }
  if (tts.index + 1 < tts.queue.length) {
    tts.index += 1;
    speakCurrentBlock();
  } else {
    const doneMode = tts.mode;
    const doneCb = tts.onTopicFinish;
    stopReadAloud();
    if (doneMode === "topic" && doneCb) doneCb();
    else if (doneMode === "unit") showToast("finished reading unit");
  }
}

function runVisualPacer(item, runId, startOffsetMs = 0) {
  clearPacerTimer();
  const words = [];
  const re = /\S+/g;
  let m;
  while ((m = re.exec(item.text))) words.push({ start: m.index, len: m[0].length });
  if (!words.length) return finishBlock(item, runId);

  const msPerWord = Math.max(120, Math.round(350 / Math.max(0.5, tts.rate)));
  const totalMs = Math.max(900, words.length * msPerWord);
  tts.fallbackStartMs = performance.now() - startOffsetMs;
  tts.fallbackElapsedMs = startOffsetMs;

  const tick = () => {
    if (runId !== tts.runId || !tts.active || tts.paused) return;
    const elapsed = performance.now() - tts.fallbackStartMs;
    tts.fallbackElapsedMs = elapsed;
    if (elapsed >= totalMs) {
      return finishBlock(item, runId);
    }
    const idx = Math.min(words.length - 1, Math.floor((elapsed / totalMs) * words.length));
    const w = words[idx];
    const pct = Math.min(99, Math.max(5, Math.round(((idx + 1) / words.length) * 100)));
    if (item.el && item.el.isConnected) {
      item.el.style.setProperty("--tts-pct", `${pct}%`);
      highlightWordInElement(item.el, item.text, w.start, w.len);
    }
    updateDockPreview(w.start, w.len);
  };
  tick();
  tts.pacerTimer = setInterval(tick, 90);
}

function speakCurrentBlock() {
  if (!tts.active || tts.index < 0 || tts.index >= tts.queue.length) {
    return stopReadAloud();
  }

  const runId = ++tts.runId;
  clearPacerTimer();
  clearCssHighlights();

  const hasSpeech = "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined";
  const wasSpeaking = hasSpeech && (window.speechSynthesis.speaking || window.speechSynthesis.pending);
  if (wasSpeaking) window.speechSynthesis.cancel();

  // Mark previous blocks done, active block boxed
  tts.queue.forEach((entry, i) => {
    if (!entry.el || !entry.el.isConnected) return;
    entry.el.classList.toggle("tts-done-block", i < tts.index);
    entry.el.classList.toggle("tts-active-block", i === tts.index);
    if (i !== tts.index) entry.el.style.removeProperty("--tts-pct");
  });

  const item = tts.queue[tts.index];
  tts.activeEl = item.el || null;
  if (item.el && item.el.isConnected) {
    item.el.style.setProperty("--tts-pct", "4%");
    item.el.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  tts.paused = false;
  tts.fallbackElapsedMs = 0;
  renderDock();
  syncReadButtons();

  if (!hasSpeech || tts.visualFallback) {
    return runVisualPacer(item, runId, 0);
  }

  // Split very long blocks into ~220-char sentence chunks to prevent Chromium's long-utterance stall
  const chunks = splitIntoChunks(item.text, 220);
  const startSpeech = () => {
    if (runId !== tts.runId || !tts.active) return;
    speakChunks(item, chunks, 0, runId);
  };
  // Brief tick after cancel() avoids Safari/Chrome firing a stale onend on the new utterance
  if (wasSpeaking) setTimeout(startSpeech, 35);
  else startSpeech();
}

function splitIntoChunks(text, maxLen) {
  if (text.length <= maxLen) return [{ text, offset: 0 }];
  const chunks = [];
  const sentences = text.match(/[^.!?]+[.!?]*\s*/g) || [text];
  let buf = "";
  let bufStart = 0;
  let cursor = 0;

  for (const s of sentences) {
    if (buf.length + s.length > maxLen && buf.trim()) {
      chunks.push({ text: buf.trim(), offset: bufStart });
      buf = s;
      bufStart = cursor;
    } else {
      if (!buf) bufStart = cursor;
      buf += s;
    }
    cursor += s.length;
  }
  if (buf.trim()) chunks.push({ text: buf.trim(), offset: bufStart });
  return chunks.length ? chunks : [{ text, offset: 0 }];
}

function speakChunks(item, chunks, chunkIdx, runId) {
  if (runId !== tts.runId || !tts.active) return;
  if (chunkIdx >= chunks.length) {
    return finishBlock(item, runId);
  }

  const chunk = chunks[chunkIdx];
  const utt = new SpeechSynthesisUtterance(chunk.text);
  const voice = pickVoice();
  if (voice) utt.voice = voice;
  utt.lang = voice?.lang || "en-US";
  utt.rate = tts.rate;
  utt.pitch = 1.0;

  const startedAt = performance.now();
  let gotBoundary = false;

  // Smooth progress estimator for voices (e.g. remote Google voices) that don't emit onboundary
  clearPacerTimer();
  const estMs = Math.max(800, (chunk.text.split(/\s+/).length * 360) / Math.max(0.5, tts.rate));
  tts.pacerTimer = setInterval(() => {
    if (runId !== tts.runId || !tts.active || tts.paused || gotBoundary) return;
    const frac = Math.min(0.95, (performance.now() - startedAt) / estMs);
    const estChar = chunk.offset + Math.floor(frac * chunk.text.length);
    const pct = Math.min(98, Math.max(5, Math.round((estChar / Math.max(1, item.text.length)) * 100)));
    if (item.el && item.el.isConnected) item.el.style.setProperty("--tts-pct", `${pct}%`);
  }, 120);

  utt.onboundary = (ev) => {
    if (runId !== tts.runId || !tts.active) return;
    gotBoundary = true;
    const globalChar = chunk.offset + (ev.charIndex || 0);
    const wordLen = ev.charLength || inferWordLen(chunk.text, ev.charIndex || 0);
    const pct = Math.min(99, Math.max(5, Math.round(((globalChar + wordLen) / Math.max(1, item.text.length)) * 100)));
    if (item.el && item.el.isConnected) {
      item.el.style.setProperty("--tts-pct", `${pct}%`);
      highlightWordInElement(item.el, item.text, globalChar, wordLen);
    }
    updateDockPreview(globalChar, wordLen);
  };

  utt.onend = () => {
    if (runId !== tts.runId || !tts.active) return;
    clearPacerTimer();
    const elapsed = performance.now() - startedAt;
    // Guard against environments without an active TTS daemon where speak() resolves instantaneously (<80ms)
    if (!gotBoundary && elapsed < 80 && chunk.text.length > 10) {
      tts.visualFallback = true;
      showToast("guided visual reading mode (speech audio unavailable in this window)");
      return runVisualPacer(item, runId, 0);
    }
    speakChunks(item, chunks, chunkIdx + 1, runId);
  };

  utt.onerror = (ev) => {
    if (runId !== tts.runId || !tts.active) return;
    clearPacerTimer();
    if (ev.error === "interrupted" || ev.error === "canceled") return;
    tts.visualFallback = true;
    runVisualPacer(item, runId, 0);
  };

  window.speechSynthesis.speak(utt);
}

function inferWordLen(text, start) {
  const slice = text.slice(start);
  const m = slice.match(/^[^\s.,;:!?()[\]]+/);
  return m ? m[0].length : 1;
}

function jumpToBlock(nextIdx) {
  if (!tts.active) return;
  const clamped = Math.max(0, Math.min(tts.queue.length - 1, nextIdx));
  tts.index = clamped;
  speakCurrentBlock();
}

function togglePause() {
  if (!tts.active) return;
  if (tts.visualFallback || !("speechSynthesis" in window)) {
    tts.paused = !tts.paused;
    if (tts.paused) clearPacerTimer();
    else runVisualPacer(tts.queue[tts.index], tts.runId, tts.fallbackElapsedMs);
    return renderDock();
  }
  if (tts.paused) {
    tts.paused = false;
    window.speechSynthesis.resume();
    // Safari sometimes drops resumed utterance — restart current block if not speaking
    setTimeout(() => {
      if (tts.active && !tts.paused && !window.speechSynthesis.speaking) speakCurrentBlock();
    }, 180);
  } else {
    tts.paused = true;
    window.speechSynthesis.pause();
  }
  renderDock();
}

function cycleRate() {
  const idx = RATE_STEPS.findIndex((r) => Math.abs(r - tts.rate) < 0.01);
  tts.rate = RATE_STEPS[(idx + 1) % RATE_STEPS.length];
  savePref(STORAGE_RATE, tts.rate);
  if (tts.active && !tts.paused) speakCurrentBlock();
  else renderDock();
}

export function stopReadAloud() {
  tts.runId += 1;
  clearPacerTimer();
  tts.active = false;
  tts.paused = false;
  tts.mode = null;
  tts.scopeId = null;
  tts.queue = [];
  tts.index = 0;
  tts.onUnitFinish = null;
  tts.onTopicFinish = null;
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    if (window.speechSynthesis.speaking || window.speechSynthesis.pending) {
      window.speechSynthesis.cancel();
    }
  }
  clearBlockClasses();
  renderDock();
  syncReadButtons();
}

export function readUnit(unitEl, { onUnitFinish = null } = {}) {
  if (!unitEl) return;
  if (!("speechSynthesis" in window)) {
    return showToast("browser text-to-speech is not supported in this browser");
  }
  const uid = unitEl.id;
  if (tts.active && tts.mode === "unit" && tts.scopeId === uid) {
    return stopReadAloud();
  }
  stopReadAloud();
  const blocks = collectBlocksFromUnit(unitEl);
  if (!blocks.length) return showToast("no readable text in this unit");

  tts.active = true;
  tts.mode = "unit";
  tts.scopeId = uid;
  tts.queue = blocks;
  tts.index = 0;
  tts.onUnitFinish = onUnitFinish;
  speakCurrentBlock();
}

export function readTopic(pageEl, { readUnits = {}, onUnitFinish = null, onTopicFinish = null } = {}) {
  if (!pageEl) return;
  if (!("speechSynthesis" in window)) {
    return showToast("browser text-to-speech is not supported in this browser");
  }
  if (tts.active && tts.mode === "topic") {
    return stopReadAloud();
  }
  stopReadAloud();

  const unitEls = [...pageEl.querySelectorAll("section.unit-section")];
  let blocks = [];
  if (unitEls.length) {
    // Start from the first unread unit if any, otherwise from unit 1
    const firstUnreadIdx = unitEls.findIndex((el) => !readUnits[el.id]);
    const startIdx = firstUnreadIdx >= 0 ? firstUnreadIdx : 0;
    for (let i = startIdx; i < unitEls.length; i++) {
      blocks.push(...collectBlocksFromUnit(unitEls[i]));
    }
  } else {
    blocks = collectBlocksFromObjective(pageEl);
  }
  if (!blocks.length) return showToast("no readable content on this page");

  tts.active = true;
  tts.mode = "topic";
  tts.scopeId = "topic";
  tts.queue = blocks;
  tts.index = 0;
  tts.onUnitFinish = onUnitFinish;
  tts.onTopicFinish = onTopicFinish;
  speakCurrentBlock();
}

export function readSelection(text, anchorEl = null, label = "selection") {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  if (!clean) return;
  if (!("speechSynthesis" in window)) {
    return showToast("browser text-to-speech is not supported in this browser");
  }
  stopReadAloud();

  const boxEl = anchorEl?.closest?.("p, li, h2, h3, h4, .callout-body, blockquote, tr, .skill-todo") || anchorEl;
  tts.active = true;
  tts.mode = "selection";
  tts.scopeId = "selection";
  tts.queue = [{ el: boxEl, text: clean, unitId: "", unitIndex: 0, unitTitle: label }];
  tts.index = 0;
  speakCurrentBlock();
}
