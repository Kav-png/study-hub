/* Completion celebrations: Web Audio API chimes + 60fps Canvas confetti (zero dependencies) */

import { lucide } from "../icons.js";
import { showToast } from "../components/ui.js";

const SFX_STORAGE_KEY = "dp750_sfx_muted";
let audioCtx = null;

export function isSfxMuted() {
  try {
    return localStorage.getItem(SFX_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export function setSfxMuted(muted) {
  try {
    localStorage.setItem(SFX_STORAGE_KEY, muted ? "1" : "0");
  } catch {
    // ignore storage failures
  }
  syncSfxToggleUI();
}

export function syncSfxToggleUI() {
  const btn = document.getElementById("topbarSfxBtn");
  const iconEl = document.getElementById("topbarSfxIcon");
  const labelEl = document.getElementById("topbarSfxLabel");
  if (!btn || !iconEl) return;
  const muted = isSfxMuted();
  iconEl.innerHTML = lucide(muted ? "volume-x" : "volume-2", 14);
  if (labelEl) labelEl.textContent = muted ? "sfx off" : "sfx";
  btn.classList.toggle("muted", muted);
  btn.title = muted ? "sound effects muted — click to enable" : "sound effects on — click to mute";
}

export function wireSfxToggle() {
  syncSfxToggleUI();
  document.getElementById("topbarSfxBtn")?.addEventListener("click", () => {
    const next = !isSfxMuted();
    setSfxMuted(next);
    if (!next) playCompletionChime("unit");
    showToast(next ? "completion sounds muted" : "completion sounds enabled");
  });
}

function getAudioContext() {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) return null;
  if (!audioCtx) audioCtx = new Ctx();
  if (audioCtx.state === "suspended") audioCtx.resume().catch(() => {});
  return audioCtx;
}

export function playCompletionChime(level = "unit") {
  if (isSfxMuted()) return;
  const ctx = getAudioContext();
  if (!ctx) return;

  const now = ctx.currentTime + 0.015;
  // Warm macOS-inspired musical chimes: unit = major triad arpeggio, topic = bright rising fanfare chord
  const notes =
    level === "topic"
      ? [
          { freq: 523.25, t: 0.0, dur: 0.34, gain: 0.13, type: "triangle" }, // C5
          { freq: 659.25, t: 0.075, dur: 0.36, gain: 0.13, type: "triangle" }, // E5
          { freq: 783.99, t: 0.15, dur: 0.42, gain: 0.14, type: "sine" }, // G5
          { freq: 987.77, t: 0.225, dur: 0.48, gain: 0.12, type: "sine" }, // B5
          { freq: 1046.5, t: 0.3, dur: 0.65, gain: 0.16, type: "sine" }, // C6
          { freq: 261.63, t: 0.3, dur: 0.62, gain: 0.08, type: "sine" }, // C4 warmth
        ]
      : [
          { freq: 523.25, t: 0.0, dur: 0.24, gain: 0.11, type: "sine" }, // C5
          { freq: 659.25, t: 0.07, dur: 0.28, gain: 0.11, type: "sine" }, // E5
          { freq: 783.99, t: 0.14, dur: 0.42, gain: 0.13, type: "triangle" }, // G5
        ];

  const master = ctx.createGain();
  master.gain.setValueAtTime(0.85, now);
  master.connect(ctx.destination);

  for (const n of notes) {
    const osc = ctx.createOscillator();
    const env = ctx.createGain();
    osc.type = n.type;
    osc.frequency.setValueAtTime(n.freq, now + n.t);
    env.gain.setValueAtTime(0.0001, now + n.t);
    env.gain.exponentialRampToValueAtTime(n.gain, now + n.t + 0.018);
    env.gain.exponentialRampToValueAtTime(0.0001, now + n.t + n.dur);
    osc.connect(env);
    env.connect(master);
    osc.start(now + n.t);
    osc.stop(now + n.t + n.dur + 0.04);
  }
}

const CONFETTI_COLORS = ["#0a84ff", "#30d158", "#64d2ff", "#bf5af2", "#ffd60a", "#ff9f0a", "#ff375f"];

export function launchConfetti({ level = "unit", originEl = null } = {}) {
  const prefersReduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
  if (prefersReduced) return;

  const canvas = document.createElement("canvas");
  canvas.className = "confetti-canvas";
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = window.innerWidth;
  const h = window.innerHeight;
  canvas.width = Math.floor(w * dpr);
  canvas.height = Math.floor(h * dpr);
  canvas.style.width = `${w}px`;
  canvas.style.height = `${h}px`;
  document.body.appendChild(canvas);

  const ctx = canvas.getContext("2d");
  if (!ctx) return canvas.remove();
  ctx.scale(dpr, dpr);

  const particles = [];
  const spawnBurst = (ox, oy, count, spreadRad, baseAngle, powerMin, powerMax) => {
    for (let i = 0; i < count; i++) {
      const angle = baseAngle + (Math.random() - 0.5) * spreadRad;
      const speed = powerMin + Math.random() * (powerMax - powerMin);
      particles.push({
        x: ox,
        y: oy,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        w: 5 + Math.random() * 5,
        h: 3 + Math.random() * 4,
        color: CONFETTI_COLORS[i % CONFETTI_COLORS.length],
        rot: Math.random() * Math.PI * 2,
        vRot: (Math.random() - 0.5) * 0.28,
        tilt: Math.random() * Math.PI,
        vTilt: 0.08 + Math.random() * 0.14,
        shape: i % 5 === 0 ? "circle" : "rect",
        life: 1,
        decay: level === "topic" ? 0.0075 + Math.random() * 0.005 : 0.011 + Math.random() * 0.006,
      });
    }
  };

  if (level === "topic") {
    spawnBurst(w * 0.18, h * 0.72, 58, 0.9, -Math.PI * 0.36, 10, 20);
    spawnBurst(w * 0.82, h * 0.72, 58, 0.9, -Math.PI * 0.64, 10, 20);
    spawnBurst(w * 0.5, h * 0.35, 42, Math.PI * 1.4, -Math.PI / 2, 5, 13);
  } else {
    let ox = w * 0.55;
    let oy = h * 0.3;
    if (originEl?.getBoundingClientRect) {
      const r = originEl.getBoundingClientRect();
      if (r.width || r.height) {
        ox = Math.max(40, Math.min(w - 40, r.left + r.width / 2));
        oy = Math.max(40, Math.min(h - 40, r.top + r.height / 2));
      }
    }
    spawnBurst(ox, oy, 68, Math.PI * 1.25, -Math.PI / 2, 5.5, 13.5);
  }

  let raf = 0;
  const step = () => {
    ctx.clearRect(0, 0, w, h);
    let alive = 0;
    for (const p of particles) {
      if (p.life <= 0) continue;
      alive++;
      p.vx *= 0.985;
      p.vy = p.vy * 0.985 + 0.34;
      p.x += p.vx + Math.sin(p.tilt) * 0.6;
      p.y += p.vy;
      p.rot += p.vRot;
      p.tilt += p.vTilt;
      p.life -= p.decay;

      ctx.save();
      ctx.globalAlpha = Math.max(0, Math.min(1, p.life * 1.35));
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rot);
      ctx.fillStyle = p.color;
      if (p.shape === "circle") {
        ctx.beginPath();
        ctx.arc(0, 0, p.w * 0.42, 0, Math.PI * 2);
        ctx.fill();
      } else {
        const squash = Math.cos(p.tilt);
        ctx.fillRect(-p.w / 2, (-p.h * squash) / 2, p.w, p.h * Math.max(0.25, Math.abs(squash)));
      }
      ctx.restore();
    }
    if (alive > 0) raf = requestAnimationFrame(step);
    else {
      cancelAnimationFrame(raf);
      canvas.remove();
    }
  };
  raf = requestAnimationFrame(step);
}

export function celebrateCompletion({ level = "unit", originEl = null, message = "" } = {}) {
  playCompletionChime(level);
  launchConfetti({ level, originEl });
  if (message) showToast(message);
}
