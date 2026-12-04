/* Universal reusable Problem Engine supporting MCQ, Multi-Select, Numerical, Symbolic Formula, Multi-Part & Proof Scratchpad */

import { lucide } from "../icons.js";
import { escapeHtml } from "./ui.js";
import { renderMath, renderTexPreview, checkNumericalAnswer, checkSymbolicAnswer, evaluateMathExpr } from "../math.js";

const LETTERS = ["a", "b", "c", "d", "e", "f"];

function renderSinglePartHtml(part, key, st) {
  const qtype = (part.qtype || "mcq").toLowerCase();
  const checked = Boolean(st.checked);
  const userVal = st.value;

  if (qtype === "mcq") {
    const choices = part.choices || [];
    const correctIdx = typeof part.correct_index === "number" ? part.correct_index : null;
    return `
      <div class="prob-choices">
        ${choices
          .map((ch, ci) => {
            const isSel = userVal === ci;
            let cls = "mcq-option";
            if (checked && correctIdx !== null) {
              if (ci === correctIdx) cls += " mcq-correct";
              else if (isSel) cls += " mcq-wrong";
            } else if (isSel) {
              cls += " mcq-selected";
            }
            return `
              <button type="button" class="${cls}" data-prob-mcq="${key}" data-ci="${ci}">
                <span class="mcq-letter">${LETTERS[ci] || ci + 1}</span>
                <span class="prob-choice-text">${escapeHtml(ch)}</span>
              </button>`;
          })
          .join("")}
      </div>`;
  }

  if (qtype === "multiselect") {
    const choices = part.choices || [];
    const selectedSet = new Set(Array.isArray(userVal) ? userVal : []);
    const correctSet = new Set(Array.isArray(part.correct_indices) ? part.correct_indices : []);
    return `
      <div class="prob-hint">select all that apply</div>
      <div class="prob-choices">
        ${choices
          .map((ch, ci) => {
            const isSel = selectedSet.has(ci);
            let cls = "mcq-option";
            if (checked && correctSet.size) {
              if (correctSet.has(ci)) cls += " mcq-correct";
              else if (isSel) cls += " mcq-wrong";
            } else if (isSel) {
              cls += " mcq-selected";
            }
            return `
              <button type="button" class="${cls}" data-prob-multi="${key}" data-ci="${ci}">
                <span class="prob-check-box">${isSel ? lucide("check-circle-2", 13) : ""}</span>
                <span class="prob-choice-text">${escapeHtml(ch)}</span>
              </button>`;
          })
          .join("")}
      </div>`;
  }

  if (qtype === "numerical") {
    const valStr = typeof userVal === "string" ? userVal : "";
    const evalRes = valStr ? evaluateMathExpr(valStr) : null;
    const tol = part.tolerance ?? 0.01;
    return `
      <div class="prob-input-row">
        <input type="text" class="text-input raw-case prob-math-input" data-prob-input="${key}" value="${escapeHtml(valStr)}"
          placeholder="enter number or expression (e.g. 3/8, 0.375, sqrt(2)/2)…" autocomplete="off" />
        <span class="prob-eval-chip" data-prob-eval="${key}">
          ${evalRes?.ok ? `= ${Number(evalRes.value.toPrecision(6))}` : `±${tol}`}
        </span>
      </div>`;
  }

  if (qtype === "formula") {
    const valStr = typeof userVal === "string" ? userVal : "";
    const vars = Array.isArray(part.variables) && part.variables.length ? `variables: ${part.variables.join(", ")}` : "algebraic expression";
    return `
      <div class="prob-input-row">
        <input type="text" class="text-input raw-case prob-math-input" data-prob-input="${key}" data-prob-formula="1" value="${escapeHtml(valStr)}"
          placeholder="enter formula (e.g. 1/(n*p), lambda^k * exp(-lambda)/k!)…" autocomplete="off" />
      </div>
      <div class="prob-formula-preview-row">
        <span class="weight-tag">${escapeHtml(vars)}</span>
        <span class="prob-tex-preview" data-prob-preview="${key}">${valStr ? renderTexPreview(valStr, false) : ""}</span>
      </div>`;
  }

  if (qtype === "proof") {
    const valStr = typeof userVal === "string" ? userVal : "";
    return `
      <textarea class="notes-textarea prob-proof-input" data-prob-input="${key}" data-prob-proof="1"
        placeholder="write your derivation or proof here (use $...$ or $$...$$ for latex math)…">${escapeHtml(valStr)}</textarea>
      <div class="prob-proof-preview" data-prob-proof-preview="${key}">${valStr ? escapeHtml(valStr) : "<span class='muted-text'>live latex preview appears as you type…</span>"}</div>`;
  }

  return "";
}

function evaluatePart(part, st) {
  const qtype = (part.qtype || "mcq").toLowerCase();
  if (qtype === "mcq") {
    if (typeof part.correct_index !== "number") return { graded: false, ok: null, feedback: "answer key not attached — check solution below" };
    const ok = st.value === part.correct_index;
    return { graded: true, ok, feedback: ok ? "correct" : `correct choice: ${LETTERS[part.correct_index] || part.correct_index + 1}` };
  }
  if (qtype === "multiselect") {
    const cSet = new Set(Array.isArray(part.correct_indices) ? part.correct_indices : []);
    if (!cSet.size) return { graded: false, ok: null, feedback: "check solution below" };
    const uSet = new Set(Array.isArray(st.value) ? st.value : []);
    const ok = uSet.size === cSet.size && [...cSet].every((x) => uSet.has(x));
    return { graded: true, ok, feedback: ok ? "all correct options selected" : `expected: ${[...cSet].map((i) => LETTERS[i]).join(", ")}` };
  }
  if (qtype === "numerical") {
    if (part.answer === undefined || part.answer === null || part.answer === "") {
      return { graded: false, ok: null, feedback: "no numeric key — review worked solution" };
    }
    const res = checkNumericalAnswer(st.value || "", part.answer, part.tolerance ?? 0.01);
    return {
      graded: true,
      ok: res.ok,
      feedback: res.ok ? `correct (${Number(res.evaluated.toPrecision(5))})` : res.error || `expected ≈ ${part.answer} (±${part.tolerance ?? 0.01})`,
    };
  }
  if (qtype === "formula") {
    if (!part.answer) return { graded: false, ok: null, feedback: "no formula key — review worked solution" };
    const res = checkSymbolicAnswer(st.value || "", part.answer, part.variables || []);
    return {
      graded: true,
      ok: res.ok,
      feedback: res.ok ? "equivalent expression — correct" : res.error || `expected equivalent to: ${part.answer}`,
    };
  }
  return { graded: false, ok: null, feedback: "click grade with gemini to evaluate your proof" };
}

export function renderProblemList(container, {
  problems = [],
  stateMap = {},
  onStateChange = () => {},
  onGradeProof = null,
  emptyHtml = '<div class="chat-empty">no problems in this set yet.</div>',
} = {}) {
  if (!container) return;
  if (!problems.length) {
    container.innerHTML = emptyHtml;
    return;
  }

  container.innerHTML = problems
    .map((prob, idx) => {
      const pid = prob.id || `prob-${idx}`;
      const parts = prob.qtype === "multipart" && Array.isArray(prob.parts) && prob.parts.length
        ? prob.parts
        : [{ ...prob, part_label: "" }];
      const pState = stateMap[pid] || { parts: {}, showSolution: false, proofEval: null };
      const typeLabel = prob.qtype === "multipart" ? `multi-part (${parts.length})` : prob.qtype || "mcq";
      const diffCls = prob.difficulty ? `diff-${prob.difficulty}` : "diff-applied";

      return `
        <article class="mcq-card prob-card" data-prob-card="${escapeHtml(pid)}">
          <div class="prob-header">
            <span class="prob-num">problem ${idx + 1}</span>
            <span class="diff-badge ${diffCls}">${escapeHtml(typeLabel)}</span>
            ${prob.concept_tag ? `<span class="tag-chip">${escapeHtml(prob.concept_tag)}</span>` : ""}
            ${prob.source_ref ? `<span class="weight-tag">${escapeHtml(prob.source_ref)}</span>` : ""}
          </div>
          ${prob.title ? `<div class="prob-title">${escapeHtml(prob.title)}</div>` : ""}
          ${prob.prompt_html ? `<div class="mcq-stem prob-stem md-body">${prob.prompt_html}</div>` : prob.question ? `<div class="mcq-stem">${escapeHtml(prob.question)}</div>` : ""}

          <div class="prob-parts">
            ${parts
              .map((pt, pi) => {
                const key = `${pid}::${pi}`;
                const pst = pState.parts?.[pi] || { value: null, checked: false, result: null };
                const partTag = parts.length > 1 ? `<div class="prob-part-label">part (${LETTERS[pi] || pi + 1})${pt.label ? ` · ${escapeHtml(pt.label)}` : ""}</div>` : "";
                const resHtml = pst.checked && pst.result
                  ? `<div class="prob-feedback ${pst.result.ok === true ? "ok" : pst.result.ok === false ? "err" : "neutral"}">${escapeHtml(pst.result.feedback)}</div>`
                  : "";
                return `
                  <div class="prob-part">
                    ${partTag}
                    ${pt.prompt && parts.length > 1 ? `<div class="prob-part-prompt">${escapeHtml(pt.prompt)}</div>` : ""}
                    ${renderSinglePartHtml(pt, escapeHtml(key), pst)}
                    ${resHtml}
                  </div>`;
              })
              .join("")}
          </div>

          <div class="prob-actions">
            ${
              parts.some((p) => (p.qtype || "mcq") !== "proof")
                ? `<button type="button" class="btn btn-sm btn-primary" data-prob-check="${escapeHtml(pid)}">${lucide("check-circle-2", 12)} check answer</button>`
                : ""
            }
            ${
              parts.some((p) => p.qtype === "proof") && typeof onGradeProof === "function"
                ? `<button type="button" class="btn btn-sm btn-primary" data-prob-grade-proof="${escapeHtml(pid)}">${lucide("sparkles", 12)} grade proof with gemini</button>`
                : ""
            }
            ${
              prob.solution_html || prob.explanation
                ? `<button type="button" class="btn btn-sm btn-ghost" data-prob-toggle-sol="${escapeHtml(pid)}">${lucide("eye", 12)} ${pState.showSolution ? "hide solution" : "show solution"}</button>`
                : ""
            }
          </div>

          ${
            pState.proofEval
              ? `<div class="mcq-explanation prob-solution"><strong>gemini evaluation (${pState.proofEval.score}/100):</strong> ${escapeHtml(pState.proofEval.summary || "")}</div>`
              : ""
          }

          ${
            pState.showSolution && (prob.solution_html || prob.explanation)
              ? `<div class="mcq-explanation prob-solution md-body">
                  <strong>worked solution:</strong>
                  <div>${prob.solution_html || escapeHtml(prob.explanation)}</div>
                </div>`
              : ""
          }
        </article>`;
    })
    .join("");

  renderMath(container);

  const ensureState = (pid) => {
    if (!stateMap[pid]) stateMap[pid] = { parts: {}, showSolution: false, proofEval: null };
    return stateMap[pid];
  };
  const rerender = () => renderProblemList(container, { problems, stateMap, onStateChange, onGradeProof, emptyHtml });

  container.querySelectorAll("[data-prob-mcq]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [pid, piStr] = btn.getAttribute("data-prob-mcq").split("::");
      const pi = Number(piStr);
      const st = ensureState(pid);
      st.parts[pi] = { ...(st.parts[pi] || {}), value: Number(btn.getAttribute("data-ci")), checked: false };
      onStateChange(pid, st);
      rerender();
    });
  });

  container.querySelectorAll("[data-prob-multi]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [pid, piStr] = btn.getAttribute("data-prob-multi").split("::");
      const pi = Number(piStr);
      const ci = Number(btn.getAttribute("data-ci"));
      const st = ensureState(pid);
      const cur = new Set(Array.isArray(st.parts[pi]?.value) ? st.parts[pi].value : []);
      if (cur.has(ci)) cur.delete(ci);
      else cur.add(ci);
      st.parts[pi] = { ...(st.parts[pi] || {}), value: [...cur].sort((a, b) => a - b), checked: false };
      onStateChange(pid, st);
      rerender();
    });
  });

  container.querySelectorAll("[data-prob-input]").forEach((inp) => {
    inp.addEventListener("input", () => {
      const key = inp.getAttribute("data-prob-input");
      const [pid, piStr] = key.split("::");
      const pi = Number(piStr);
      const st = ensureState(pid);
      st.parts[pi] = { ...(st.parts[pi] || {}), value: inp.value, checked: false };
      onStateChange(pid, st);

      const evalChip = container.querySelector(`[data-prob-eval="${CSS.escape(key)}"]`);
      if (evalChip) {
        const res = evaluateMathExpr(inp.value);
        evalChip.textContent = res.ok ? `= ${Number(res.value.toPrecision(6))}` : "…";
      }
      const prevEl = container.querySelector(`[data-prob-preview="${CSS.escape(key)}"]`);
      if (prevEl) {
        prevEl.innerHTML = inp.value ? renderTexPreview(inp.value, false) : "";
      }
      const proofEl = container.querySelector(`[data-prob-proof-preview="${CSS.escape(key)}"]`);
      if (proofEl) {
        proofEl.innerHTML = inp.value ? escapeHtml(inp.value) : "<span class='muted-text'>live latex preview appears as you type…</span>";
        if (inp.value) renderMath(proofEl);
      }
    });
  });

  container.querySelectorAll("[data-prob-check]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pid = btn.getAttribute("data-prob-check");
      const prob = problems.find((p, i) => (p.id || `prob-${i}`) === pid);
      if (!prob) return;
      const parts = prob.qtype === "multipart" && Array.isArray(prob.parts) && prob.parts.length ? prob.parts : [prob];
      const st = ensureState(pid);
      parts.forEach((pt, pi) => {
        if ((pt.qtype || "mcq") === "proof") return;
        const pst = st.parts[pi] || { value: null };
        st.parts[pi] = { ...pst, checked: true, result: evaluatePart(pt, pst) };
      });
      onStateChange(pid, st);
      rerender();
    });
  });

  container.querySelectorAll("[data-prob-toggle-sol]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pid = btn.getAttribute("data-prob-toggle-sol");
      const st = ensureState(pid);
      st.showSolution = !st.showSolution;
      rerender();
    });
  });

  container.querySelectorAll("[data-prob-grade-proof]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const pid = btn.getAttribute("data-prob-grade-proof");
      const prob = problems.find((p, i) => (p.id || `prob-${i}`) === pid);
      if (!prob || !onGradeProof) return;
      const st = ensureState(pid);
      const answerText = Object.values(st.parts || {})
        .map((p) => p?.value || "")
        .filter(Boolean)
        .join("\n\n");
      btn.disabled = true;
      btn.textContent = "grading…";
      try {
        st.proofEval = await onGradeProof(prob, answerText);
        rerender();
      } catch {
        btn.disabled = false;
        btn.textContent = "grade proof with gemini";
      }
    });
  });
}
