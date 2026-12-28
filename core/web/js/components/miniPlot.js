/* Zero-dependency, offline interactive SVG function plotter for Study Hub (safe recursive-descent parser — no eval). */

import { lucide } from "../icons.js";
import { escapeHtml } from "./ui.js";

const PLOT_COLORS = ["#0a84ff", "#30d158", "#ff9f0a", "#bf5af2", "#64d2ff", "#ff453a"];

const FUNCS = {
  sin: Math.sin,
  cos: Math.cos,
  tan: Math.tan,
  exp: Math.exp,
  ln: Math.log,
  log: (v) => (Math.log10 ? Math.log10(v) : Math.log(v) / Math.LN10),
  sqrt: Math.sqrt,
  abs: Math.abs,
  floor: Math.floor,
  ceil: Math.ceil,
  min: Math.min,
  max: Math.max,
  pow: Math.pow,
};

function tokenize(expr) {
  const tokens = [];
  let i = 0;
  while (i < expr.length) {
    const ch = expr[i];
    if (/\s/.test(ch)) {
      i += 1;
      continue;
    }
    if (/[0-9.]/.test(ch)) {
      let num = "";
      while (i < expr.length && /[0-9.]/.test(expr[i])) {
        num += expr[i];
        i += 1;
      }
      const val = Number(num);
      if (!Number.isFinite(val)) return null;
      tokens.push({ t: "num", v: val });
      continue;
    }
    if (/[a-zA-Z_]/.test(ch)) {
      let id = "";
      while (i < expr.length && /[a-zA-Z0-9_]/.test(expr[i])) {
        id += expr[i];
        i += 1;
      }
      tokens.push({ t: "id", v: id.toLowerCase() });
      continue;
    }
    if ("+-*/^(),".includes(ch)) {
      tokens.push({ t: "op", v: ch });
      i += 1;
      continue;
    }
    return null;
  }
  return tokens;
}

/**
 * Compile a math expression string like "y = 0.04 + 0.05*x" or "max(x - 100, 0)" into (x) => number.
 * Uses a safe recursive-descent parser with implicit multiplication (e.g. 2x, 3(x+1)).
 */
export function compilePlotExpr(rawExpr) {
  let s = String(rawExpr || "").trim();
  if (!s) return null;
  // Strip optional leading "y =" or "f(x) ="
  s = s.replace(/^[a-zA-Z]\s*(?:\(\s*x\s*\))?\s*=\s*/, "");
  // Clean common unicode/latex forms
  s = s
    .replace(/×/g, "*")
    .replace(/−/g, "-")
    .replace(/\\cdot/g, "*")
    .replace(/\\times/g, "*")
    .replace(/\\pi/g, "pi")
    .replace(/\\sqrt\s*\{([^}]+)\}/g, "sqrt($1)");

  const rawTokens = tokenize(s);
  if (!rawTokens || !rawTokens.length) return null;

  // Insert implicit multiplication tokens (e.g. 2 x -> 2 * x, x ( -> x * (, ) x -> ) * x)
  const tokens = [];
  for (let i = 0; i < rawTokens.length; i++) {
    const cur = rawTokens[i];
    if (i > 0) {
      const prev = rawTokens[i - 1];
      const prevEndsVal =
        prev.t === "num" ||
        (prev.t === "op" && prev.v === ")") ||
        (prev.t === "id" && !FUNCS[prev.v]);
      const curStartsVal =
        cur.t === "num" || cur.t === "id" || (cur.t === "op" && cur.v === "(");
      if (prevEndsVal && curStartsVal) {
        tokens.push({ t: "op", v: "*" });
      }
    }
    tokens.push(cur);
  }

  return function evaluate(xVal) {
    let pos = 0;
    const peek = () => tokens[pos] || null;
    const consume = () => tokens[pos++] || null;

    function parseAddSub() {
      let left = parseMulDiv();
      while (peek()?.t === "op" && (peek().v === "+" || peek().v === "-")) {
        const op = consume().v;
        const right = parseMulDiv();
        left = op === "+" ? left + right : left - right;
      }
      return left;
    }

    function parseMulDiv() {
      let left = parseUnary();
      while (peek()?.t === "op" && (peek().v === "*" || peek().v === "/")) {
        const op = consume().v;
        const right = parseUnary();
        left = op === "*" ? left * right : left / right;
      }
      return left;
    }

    function parseUnary() {
      if (peek()?.t === "op" && peek().v === "+") {
        consume();
        return parseUnary();
      }
      if (peek()?.t === "op" && peek().v === "-") {
        consume();
        return -parseUnary();
      }
      return parsePower();
    }

    function parsePower() {
      const base = parsePrimary();
      if (peek()?.t === "op" && peek().v === "^") {
        consume();
        const exp = parseUnary();
        return Math.pow(base, exp);
      }
      return base;
    }

    function parsePrimary() {
      const tok = peek();
      if (!tok) return NaN;
      if (tok.t === "num") {
        consume();
        return tok.v;
      }
      if (tok.t === "id") {
        consume();
        if (tok.v === "x") return xVal;
        if (tok.v === "pi") return Math.PI;
        if (tok.v === "e") return Math.E;
        const fn = FUNCS[tok.v];
        if (fn && peek()?.t === "op" && peek().v === "(") {
          consume(); // '('
          const args = [];
          if (!(peek()?.t === "op" && peek().v === ")")) {
            args.push(parseAddSub());
            while (peek()?.t === "op" && peek().v === ",") {
              consume();
              args.push(parseAddSub());
            }
          }
          if (peek()?.t === "op" && peek().v === ")") consume();
          return fn(...args);
        }
        return NaN;
      }
      if (tok.t === "op" && tok.v === "(") {
        consume();
        const val = parseAddSub();
        if (peek()?.t === "op" && peek().v === ")") consume();
        return val;
      }
      return NaN;
    }

    const out = parseAddSub();
    return Number.isFinite(out) ? out : NaN;
  };
}

function guessInitialXRange(rawExprs) {
  const joined = rawExprs.join(" ");
  if (/\b(?:100|50|80|120)\b/.test(joined) && /max|min/.test(joined)) return [60, 140];
  if (/exp\s*\(\s*-\s*x\s*\^/.test(joined)) return [-4, 4];
  if (/\b0\.0\d|\b0\.\d\d/.test(joined) && /\bx\b/.test(joined)) return [0, 3];
  return [-5, 5];
}

function formatTick(v) {
  if (!Number.isFinite(v)) return "";
  if (Math.abs(v) < 1e-9) return "0";
  if (Math.abs(v) >= 100 || Math.abs(v) < 0.01) return v.toPrecision(2);
  return Number(v.toFixed(2)).toString();
}

export function renderMiniPlotCardHtml({ title = "interactive graph", exprs = [] }) {
  const list = (Array.isArray(exprs) ? exprs : []).map((e) => String(e || "").trim()).filter(Boolean);
  if (!list.length) return "";
  const encoded = escapeHtml(JSON.stringify(list));
  return `
    <div class="local-plot-card" data-local-plot="${encoded}">
      <div class="local-plot-head">
        <span class="exam-note-kicker">${lucide("trending-up", 11)} ${escapeHtml(title)}</span>
        <div class="local-plot-actions">
          <button type="button" class="btn btn-sm btn-ghost" data-plot-zoom="in" title="zoom in">+</button>
          <button type="button" class="btn btn-sm btn-ghost" data-plot-zoom="out" title="zoom out">−</button>
          <button type="button" class="btn btn-sm btn-ghost" data-plot-zoom="reset" title="reset view">reset</button>
          <span class="local-plot-readout" data-plot-readout>hover curve</span>
        </div>
      </div>
      <div class="local-plot-stage" data-plot-stage></div>
      <div class="local-plot-legend">
        ${list
          .map(
            (expr, i) => `
            <span class="local-plot-legend-item">
              <span class="local-plot-swatch" style="background:${PLOT_COLORS[i % PLOT_COLORS.length]}"></span>
              <code>${escapeHtml(expr)}</code>
            </span>`
          )
          .join("")}
      </div>
    </div>`;
}

function drawPlot(card, state) {
  const stage = card.querySelector("[data-plot-stage]");
  if (!stage) return;
  const W = 600;
  const H = 220;
  const pad = { l: 46, r: 18, t: 14, b: 28 };
  const pw = W - pad.l - pad.r;
  const ph = H - pad.t - pad.b;

  const [xMin, xMax] = state.xRange;
  const steps = 160;
  const series = state.compiled.map((fn, i) => {
    const pts = [];
    for (let s = 0; s <= steps; s++) {
      const x = xMin + ((xMax - xMin) * s) / steps;
      const y = fn(x);
      if (Number.isFinite(y) && Math.abs(y) < 1e6) pts.push([x, y]);
      else pts.push([x, null]);
    }
    return { color: PLOT_COLORS[i % PLOT_COLORS.length], pts };
  });

  let yMin = Infinity;
  let yMax = -Infinity;
  for (const s of series) {
    for (const [, y] of s.pts) {
      if (y !== null) {
        if (y < yMin) yMin = y;
        if (y > yMax) yMax = y;
      }
    }
  }
  if (!Number.isFinite(yMin) || !Number.isFinite(yMax)) {
    stage.innerHTML = `<div class="muted-text" style="padding:18px;font-size:12px;">unable to plot expression over [${formatTick(xMin)}, ${formatTick(xMax)}].</div>`;
    return;
  }
  if (Math.abs(yMax - yMin) < 1e-6) {
    yMin -= 1;
    yMax += 1;
  } else {
    const margin = (yMax - yMin) * 0.12;
    yMin -= margin;
    yMax += margin;
  }

  const sx = (x) => pad.l + ((x - xMin) / (xMax - xMin)) * pw;
  const sy = (y) => pad.t + ph - ((y - yMin) / (yMax - yMin)) * ph;

  // Grid lines (4 x-divisions, 4 y-divisions)
  const grid = [];
  for (let i = 0; i <= 4; i++) {
    const xv = xMin + ((xMax - xMin) * i) / 4;
    const xp = sx(xv).toFixed(1);
    grid.push(`<line x1="${xp}" y1="${pad.t}" x2="${xp}" y2="${pad.t + ph}" class="lp-grid" />`);
    grid.push(`<text x="${xp}" y="${H - 8}" class="lp-tick" text-anchor="middle">${formatTick(xv)}</text>`);
  }
  for (let i = 0; i <= 4; i++) {
    const yv = yMin + ((yMax - yMin) * i) / 4;
    const yp = sy(yv).toFixed(1);
    grid.push(`<line x1="${pad.l}" y1="${yp}" x2="${pad.l + pw}" y2="${yp}" class="lp-grid" />`);
    grid.push(`<text x="${pad.l - 6}" y="${Number(yp) + 3.5}" class="lp-tick" text-anchor="end">${formatTick(yv)}</text>`);
  }

  // Zero axes when in view
  const axes = [];
  if (xMin <= 0 && xMax >= 0) {
    const x0 = sx(0).toFixed(1);
    axes.push(`<line x1="${x0}" y1="${pad.t}" x2="${x0}" y2="${pad.t + ph}" class="lp-axis" />`);
  }
  if (yMin <= 0 && yMax >= 0) {
    const y0 = sy(0).toFixed(1);
    axes.push(`<line x1="${pad.l}" y1="${y0}" x2="${pad.l + pw}" y2="${y0}" class="lp-axis" />`);
  }

  // Curve paths
  const paths = series.map((s) => {
    let d = "";
    let penDown = false;
    for (const [x, y] of s.pts) {
      if (y === null) {
        penDown = false;
        continue;
      }
      d += `${penDown ? "L" : "M"}${sx(x).toFixed(1)},${sy(y).toFixed(1)} `;
      penDown = true;
    }
    return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />`;
  });

  stage.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" class="lp-svg" role="img" aria-label="interactive function plot">
      ${grid.join("")}
      ${axes.join("")}
      ${paths.join("")}
      <line x1="0" y1="${pad.t}" x2="0" y2="${pad.t + ph}" class="lp-crosshair hidden" data-lp-cross />
    </svg>`;

  const svg = stage.querySelector("svg");
  const cross = stage.querySelector("[data-lp-cross]");
  const readout = card.querySelector("[data-plot-readout]");

  svg?.addEventListener("mousemove", (e) => {
    const rect = svg.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * W;
    const clampedX = Math.max(pad.l, Math.min(pad.l + pw, relX));
    const xVal = xMin + ((clampedX - pad.l) / pw) * (xMax - xMin);
    if (cross) {
      cross.setAttribute("x1", clampedX.toFixed(1));
      cross.setAttribute("x2", clampedX.toFixed(1));
      cross.classList.remove("hidden");
    }
    if (readout && state.compiled.length) {
      const vals = state.compiled
        .map((fn) => {
          const y = fn(xVal);
          return Number.isFinite(y) ? formatTick(y) : "n/a";
        })
        .join(" · ");
      readout.textContent = `x=${formatTick(xVal)}  y=${vals}`;
    }
  });
  svg?.addEventListener("mouseleave", () => {
    cross?.classList.add("hidden");
    if (readout) readout.textContent = "hover curve";
  });
}

export function renderMiniPlotsInContainer(container) {
  if (!container) return;
  container.querySelectorAll("[data-local-plot]").forEach((card) => {
    if (card.dataset.plotBound === "1") return;
    card.dataset.plotBound = "1";
    let exprs = [];
    try {
      exprs = JSON.parse(card.getAttribute("data-local-plot") || "[]");
    } catch {
      return;
    }
    const compiled = exprs.map((e) => compilePlotExpr(e)).filter(Boolean);
    if (!compiled.length) return;
    const initRange = guessInitialXRange(exprs);
    const plotState = { compiled, xRange: [...initRange], initRange: [...initRange] };
    drawPlot(card, plotState);

    card.querySelectorAll("[data-plot-zoom]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const action = btn.getAttribute("data-plot-zoom");
        const [a, b] = plotState.xRange;
        const mid = (a + b) / 2;
        const half = (b - a) / 2;
        if (action === "in") plotState.xRange = [mid - half * 0.65, mid + half * 0.65];
        else if (action === "out") plotState.xRange = [mid - half * 1.5, mid + half * 1.5];
        else plotState.xRange = [...plotState.initRange];
        drawPlot(card, plotState);
      });
    });
  });
}
