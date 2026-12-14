/* Offline KaTeX math rendering + safe recursive-descent numeric & symbolic equivalence evaluator (zero eval) */

function looksLikeSqlOrCodeToken(inner) {
  const s = String(inner || "").trim();
  if (!s || s.includes("\\") || /[=<>+\-*/^(){}\[\]|]/.test(s)) return false;
  return /^[A-Z][A-Z0-9_]{1,}(?:\s+[A-Z0-9_]{2,})*$/.test(s);
}

function looksLikeInlineMath(inner) {
  const s = inner.trim();
  if (!s || s.length > 260) return false;
  if (looksLikeSqlOrCodeToken(s)) return false;
  // Reject currency-to-currency prose like "$1 if the sum ... Bob gets $3"
  if (/^\d+(?:[.,]\d+)?\s+[a-zA-Z]{2,}/.test(s)) return false;
  if (/[a-zA-Z]{2,}\s+[a-zA-Z]{2,}\s+[a-zA-Z]{2,}/.test(s) && !/\\[a-zA-Z]+/.test(s)) return false;
  // Accept explicit LaTeX commands, subscripts/superscripts, equations, or short symbolic tokens
  if (/\\[a-zA-Z]+|[_^{}=<>|]|\\,/.test(s)) return true;
  // Short math expressions like "x", "n", "k = 0", "X + Y", "p(1-p)", "1/2"
  return s.length <= 28 && !/\.\s+[A-Z]/.test(s);
}

export function repairLatexBraces(tex) {
  let s = String(tex || "").trim();
  if (!s) return s;
  // Strip accidental nested $...$ inside already-delimited math, and escape currency $ before digits/parens
  s = s.replace(/(?<!\\)\$([^$\n]+?)(?<!\\)\$/g, "$1");
  s = s.replace(/(?<!\\)\$(?=[\d(])/g, "\\$");
  // Common LLM typo: \overset{\text{i.i.d.}}{\sim \text{Bernoulli}(p)... -> close {\sim} before following tokens
  s = s.replace(/\\(overset|underset)\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}\s*\{\s*(\\[a-zA-Z]+|=|~|<|>)\s+(?=[\\a-zA-Z0-9])/g, "\\$1{$2}{$3} ");
  // Balance unclosed { or extra }
  let depth = 0;
  let out = "";
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (ch === "\\" && i + 1 < s.length) {
      out += ch + s[i + 1];
      i++;
      continue;
    }
    if (ch === "{") {
      depth++;
      out += ch;
    } else if (ch === "}") {
      if (depth > 0) {
        depth--;
        out += ch;
      }
    } else {
      out += ch;
    }
  }
  if (depth > 0) out += "}".repeat(depth);
  return out;
}

export function upgradeSafeInlineDollars(text) {
  if (!text || (!text.includes("$") && !text.includes("\\[") && !text.includes("\\("))) return text;
  // Single pass: repair braces/nested-$ inside existing delimiters BEFORE upgrading standalone single-$ math
  return text.replace(
    /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|(?<!\\)\$(?!\$)([^$\n]+?)(?<!\\)\$(?!\$)/g,
    (match, dispDollar, dispBracket, inlineParen, inlineDollar) => {
      if (dispDollar !== undefined) return `$$${repairLatexBraces(dispDollar)}$$`;
      if (dispBracket !== undefined) return `\\[${repairLatexBraces(dispBracket)}\\]`;
      if (inlineParen !== undefined) {
        return looksLikeSqlOrCodeToken(inlineParen) ? inlineParen.trim() : `\\(${repairLatexBraces(inlineParen)}\\)`;
      }
      if (looksLikeSqlOrCodeToken(inlineDollar)) return inlineDollar.trim();
      return looksLikeInlineMath(inlineDollar) ? `\\(${repairLatexBraces(inlineDollar)}\\)` : match;
    }
  );
}

function preprocessInlineMathNodes(root) {
  // Auto-wrap bare LaTeX inside .tb-formula-block if Gemini omitted delimiters
  if (root.querySelectorAll) {
    root.querySelectorAll(".tb-formula-block").forEach((el) => {
      if (el.querySelector(".katex")) return;
      const raw = (el.textContent || "").trim();
      if (raw && !raw.includes("$") && !raw.includes("\\[") && !raw.includes("\\(") && /\\[a-zA-Z]+|[_^=]/.test(raw)) {
        el.textContent = `$$${repairLatexBraces(raw)}$$`;
      }
    });
  }
  const SKIP = new Set(["SCRIPT", "NOSCRIPT", "STYLE", "TEXTAREA", "PRE", "CODE", "OPTION"]);
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      if (!node.nodeValue || (!node.nodeValue.includes("$") && !node.nodeValue.includes("\\[") && !node.nodeValue.includes("\\("))) {
        return NodeFilter.FILTER_REJECT;
      }
      let p = node.parentElement;
      while (p && p !== root) {
        if (SKIP.has(p.tagName) || p.classList?.contains("katex")) return NodeFilter.FILTER_REJECT;
        p = p.parentElement;
      }
      return NodeFilter.FILTER_ACCEPT;
    },
  });
  const nodes = [];
  let n;
  while ((n = walker.nextNode())) nodes.push(n);
  for (const tn of nodes) {
    const updated = upgradeSafeInlineDollars(tn.nodeValue);
    if (updated !== tn.nodeValue) tn.nodeValue = updated;
  }
}

const KATEX_MACROS = {
  "\\mbox": "\\text{#1}",
  "\\hbox": "\\text{#1}",
  "\\var": "\\operatorname{Var}",
  "\\Var": "\\operatorname{Var}",
  "\\cov": "\\operatorname{Cov}",
  "\\Cov": "\\operatorname{Cov}",
  "\\corr": "\\operatorname{Corr}",
  "\\E": "\\mathbb{E}",
  "\\P": "\\mathbb{P}",
  "\\R": "\\mathbb{R}",
  "\\N": "\\mathbb{N}",
  "\\Z": "\\mathbb{Z}",
  "\\argmax": "\\operatorname*{arg\\,max}",
  "\\argmin": "\\operatorname*{arg\\,min}",
  "\\indep": "\\perp\\!\\!\\!\\perp",
  "\\simiid": "\\overset{\\text{i.i.d.}}{\\sim}",
  "\\1": "\\mathbf{1}",
};

export function renderMath(root = document.body) {
  if (!root) return;
  if (typeof window.renderMathInElement !== "function") {
    // Retry once if deferred KaTeX script is still finishing initial parse
    setTimeout(() => {
      if (typeof window.renderMathInElement === "function") renderMath(root);
    }, 120);
    return;
  }
  try {
    preprocessInlineMathNodes(root);
    window.renderMathInElement(root, {
      delimiters: [
        { left: "$$", right: "$$", display: true },
        { left: "\\[", right: "\\]", display: true },
        { left: "\\(", right: "\\)", display: false },
      ],
      macros: KATEX_MACROS,
      ignoredTags: ["script", "noscript", "style", "textarea", "pre", "code", "option"],
      throwOnError: false,
      strict: "ignore",
    });
  } catch {
    // non-fatal math parse error
  }
}

export function renderTexPreview(tex, displayMode = false) {
  const clean = repairLatexBraces(tex);
  if (!clean) return "";
  if (typeof window.katex?.renderToString !== "function") return clean;
  try {
    return window.katex.renderToString(clean, { displayMode, macros: KATEX_MACROS, throwOnError: false, strict: "ignore" });
  } catch {
    return clean;
  }
}

/* --- Safe Math Expression Parser & Evaluator (supports LaTeX + plain algebra) --- */

function normalizeMathInput(raw) {
  let s = String(raw || "").trim();
  if (!s) return "";
  // Strip outer $ delimiters if pasted
  s = s.replace(/^\$\$|\$\$$/g, "").replace(/^\$|\$$/g, "").trim();
  // Convert nested exponent/subscript braces and LaTeX constructs into algebraic form
  for (let i = 0; i < 4; i++) {
    s = s.replace(/\^\s*\{([^{}]+)\}/g, "^($1)");
    s = s.replace(/\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}/g, "(($1)/($2))");
    s = s.replace(/\\sqrt\s*\{([^{}]+)\}/g, "sqrt($1)");
    s = s.replace(/\\binom\s*\{([^{}]+)\}\s*\{([^{}]+)\}/g, "choose($1,$2)");
  }
  s = s
    .replace(/\\left|\\right/g, "")
    .replace(/\\cdot|\\times/g, "*")
    .replace(/\\div/g, "/")
    .replace(/\\(pi|lambda|theta|mu|sigma|alpha|beta|gamma|delta|rho|tau|phi|psi|omega|epsilon|eta|xi|nu|kappa|zeta)\b/gi, "$1")
    .replace(/\\(exp|ln|log|sin|cos|tan|abs|sqrt)\b/gi, "$1")
    .replace(/\{([^{}]+)\}/g, "($1)")
    .replace(/\*\*/g, "^")
    .replace(/−/g, "-");
  return s;
}

const GREEK_WORDS = new Set(["pi", "lambda", "theta", "mu", "sigma", "alpha", "beta", "gamma", "delta", "rho", "tau", "phi", "psi", "omega", "epsilon", "eta", "xi", "nu", "kappa", "zeta", "inf", "var", "cov"]);

function tokenize(expr) {
  const tokens = [];
  let i = 0;
  while (i < expr.length) {
    const ch = expr[i];
    if (/\s/.test(ch)) {
      i++;
      continue;
    }
    if (/[0-9.]/.test(ch)) {
      let num = "";
      while (i < expr.length && /[0-9.]/.test(expr[i])) num += expr[i++];
      if (i < expr.length && /[eE]/.test(expr[i]) && /[0-9+-]/.test(expr[i + 1] || "")) {
        num += expr[i++];
        if (expr[i] === "+" || expr[i] === "-") num += expr[i++];
        while (i < expr.length && /[0-9]/.test(expr[i])) num += expr[i++];
      }
      const val = Number(num);
      if (!Number.isFinite(val)) throw new Error(`invalid number: ${num}`);
      tokens.push({ t: "num", v: val });
      continue;
    }
    if (/[a-zA-Z_]/.test(ch)) {
      let id = "";
      while (i < expr.length && /[a-zA-Z0-9_]/.test(expr[i])) id += expr[i++];
      const low = id.toLowerCase();
      if (low.length > 1 && !FUNCTIONS.has(low) && !GREEK_WORDS.has(low) && !low.includes("_") && /^[a-z]+$/.test(low)) {
        for (const c of low) tokens.push({ t: "id", v: c });
      } else {
        tokens.push({ t: "id", v: low });
      }
      continue;
    }
    if ("+-*/^(),!".includes(ch)) {
      tokens.push({ t: "op", v: ch });
      i++;
      continue;
    }
    throw new Error(`unexpected token: ${ch}`);
  }
  return insertImplicitMult(tokens);
}

const FUNCTIONS = new Set(["sqrt", "exp", "ln", "log", "log10", "abs", "sin", "cos", "tan", "floor", "ceil", "choose", "binomial", "fact", "factorial"]);
const CONSTANTS = { pi: Math.PI, e: Math.E };

function insertImplicitMult(tokens) {
  const out = [];
  for (let i = 0; i < tokens.length; i++) {
    const cur = tokens[i];
    const prev = out[out.length - 1];
    if (prev) {
      const prevEndsVal = prev.t === "num" || (prev.t === "id" && !FUNCTIONS.has(prev.v)) || (prev.t === "op" && (prev.v === ")" || prev.v === "!"));
      const curStartsVal = cur.t === "num" || cur.t === "id" || (cur.t === "op" && cur.v === "(");
      if (prevEndsVal && curStartsVal) {
        out.push({ t: "op", v: "*" });
      }
    }
    out.push(cur);
  }
  return out;
}

function factorial(n) {
  if (!Number.isFinite(n) || n < 0 || n > 170) return NaN;
  const k = Math.round(n);
  if (Math.abs(n - k) > 1e-6) return NaN;
  let r = 1;
  for (let i = 2; i <= k; i++) r *= i;
  return r;
}

function choose(n, k) {
  if (k < 0 || k > n) return 0;
  return factorial(n) / (factorial(k) * factorial(n - k));
}

function evalAst(tokens, env) {
  let pos = 0;
  const peek = () => tokens[pos];
  const consume = () => tokens[pos++];

  function parseExpr() {
    let left = parseTerm();
    while (peek()?.t === "op" && (peek().v === "+" || peek().v === "-")) {
      const op = consume().v;
      const right = parseTerm();
      left = op === "+" ? left + right : left - right;
    }
    return left;
  }

  function parseTerm() {
    let left = parseUnary();
    while (peek()?.t === "op" && (peek().v === "*" || peek().v === "/")) {
      const op = consume().v;
      const right = parseUnary();
      left = op === "*" ? left * right : left / right;
    }
    return left;
  }

  function parseUnary() {
    if (peek()?.t === "op" && (peek().v === "+" || peek().v === "-")) {
      const op = consume().v;
      const val = parseUnary();
      return op === "-" ? -val : val;
    }
    return parsePower();
  }

  function parsePower() {
    let base = parsePostfix();
    if (peek()?.t === "op" && peek().v === "^") {
      consume();
      const exp = parseUnary();
      base = Math.pow(base, exp);
    }
    return base;
  }

  function parsePostfix() {
    let val = parsePrimary();
    while (peek()?.t === "op" && peek().v === "!") {
      consume();
      val = factorial(val);
    }
    return val;
  }

  function parsePrimary() {
    const tok = peek();
    if (!tok) throw new Error("unexpected end of expression");
    if (tok.t === "num") {
      consume();
      return tok.v;
    }
    if (tok.t === "op" && tok.v === "(") {
      consume();
      const val = parseExpr();
      if (peek()?.v !== ")") throw new Error("missing closing parenthesis");
      consume();
      return val;
    }
    if (tok.t === "id") {
      consume();
      const name = tok.v;
      if (FUNCTIONS.has(name) && peek()?.t === "op" && peek().v === "(") {
        consume();
        const args = [];
        if (peek()?.v !== ")") {
          args.push(parseExpr());
          while (peek()?.v === ",") {
            consume();
            args.push(parseExpr());
          }
        }
        if (peek()?.v !== ")") throw new Error(`missing ')' for ${name}`);
        consume();
        if (name === "sqrt") return Math.sqrt(args[0]);
        if (name === "exp") return Math.exp(args[0]);
        if (name === "ln" || name === "log") return Math.log(args[0]);
        if (name === "log10") return Math.log10(args[0]);
        if (name === "abs") return Math.abs(args[0]);
        if (name === "sin") return Math.sin(args[0]);
        if (name === "cos") return Math.cos(args[0]);
        if (name === "tan") return Math.tan(args[0]);
        if (name === "floor") return Math.floor(args[0]);
        if (name === "ceil") return Math.ceil(args[0]);
        if (name === "fact" || name === "factorial") return factorial(args[0]);
        if (name === "choose" || name === "binomial") return choose(args[0], args[1]);
      }
      if (name in CONSTANTS) return CONSTANTS[name];
      if (name in env) return env[name];
      throw new Error(`unknown symbol: ${name}`);
    }
    throw new Error(`unexpected token: ${tok.v}`);
  }

  const out = parseExpr();
  if (pos < tokens.length) throw new Error(`unexpected trailing token: ${tokens[pos].v}`);
  return out;
}

export function extractVariables(rawExpr) {
  try {
    const tokens = tokenize(normalizeMathInput(rawExpr));
    const vars = new Set();
    tokens.forEach((t, i) => {
      if (t.t === "id" && !(t.v in CONSTANTS) && !(FUNCTIONS.has(t.v) && tokens[i + 1]?.v === "(")) {
        vars.add(t.v);
      }
    });
    return [...vars];
  } catch {
    return [];
  }
}

export function evaluateMathExpr(rawExpr, env = {}) {
  const norm = normalizeMathInput(rawExpr);
  if (!norm) return { ok: false, value: NaN, error: "empty expression" };
  try {
    const val = evalAst(tokenize(norm), env);
    if (!Number.isFinite(val)) return { ok: false, value: NaN, error: "non-finite result" };
    return { ok: true, value: val, error: "" };
  } catch (err) {
    return { ok: false, value: NaN, error: err.message };
  }
}

export function checkNumericalAnswer(userRaw, expectedVal, tolerance = 0.01) {
  const expNum = typeof expectedVal === "number" ? expectedVal : evaluateMathExpr(String(expectedVal)).value;
  const uRes = evaluateMathExpr(userRaw);
  if (!uRes.ok || !Number.isFinite(expNum)) {
    return { ok: false, evaluated: uRes.value, expected: expNum, error: uRes.error || "invalid number" };
  }
  const tol = Math.max(1e-6, Number(tolerance) || 0.01);
  const diff = Math.abs(uRes.value - expNum);
  const ok = diff <= tol || (Math.abs(expNum) > 1 && diff / Math.abs(expNum) <= tol);
  return { ok, evaluated: uRes.value, expected: expNum, error: "" };
}

export function checkSymbolicAnswer(userRaw, expectedRaw, extraVars = []) {
  const uNorm = normalizeMathInput(userRaw);
  const eNorm = normalizeMathInput(expectedRaw);
  if (!uNorm || !eNorm) return { ok: false, error: "enter an expression first" };
  if (uNorm.replace(/\s+/g, "").toLowerCase() === eNorm.replace(/\s+/g, "").toLowerCase()) {
    return { ok: true, error: "" };
  }

  let uToks, eToks;
  try {
    uToks = tokenize(uNorm);
    eToks = tokenize(eNorm);
  } catch (err) {
    return { ok: false, error: err.message };
  }

  const vars = [...new Set([...extractVariables(expectedRaw), ...extractVariables(userRaw), ...extraVars.map((v) => String(v).toLowerCase())])];
  // Deterministic pseudo-random positive probe points (integers for n,k,m so factorials work cleanly)
  const INT_VARS = new Set(["n", "k", "m", "r", "i", "j"]);
  let matches = 0;
  let tested = 0;

  for (let trial = 0; trial < 9; trial++) {
    const env = {};
    vars.forEach((v, vi) => {
      if (INT_VARS.has(v)) {
        env[v] = v === "k" || v === "r" ? 2 + ((trial + vi) % 3) : 6 + ((trial * 2 + vi) % 5);
      } else if (v === "p" || v === "q" || v === "alpha") {
        env[v] = 0.17 + ((trial * 13 + vi * 7) % 65) / 100; // probability in (0, 1)
      } else {
        env[v] = 0.65 + ((trial * 19 + vi * 11) % 31) * 0.11;
      }
    });
    let uVal, eVal;
    try {
      uVal = evalAst(uToks, env);
      eVal = evalAst(eToks, env);
    } catch {
      continue;
    }
    if (!Number.isFinite(uVal) || !Number.isFinite(eVal)) continue;
    tested++;
    const scale = Math.max(1, Math.abs(eVal));
    if (Math.abs(uVal - eVal) / scale <= 1e-4) matches++;
    else return { ok: false, error: "" };
  }

  return { ok: tested >= 3 && matches === tested, error: tested < 3 ? "could not evaluate expression across test points" : "" };
}
