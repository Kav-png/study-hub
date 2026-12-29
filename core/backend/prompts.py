"""Universal curriculum lookup helpers, text utilities, and subject-parameterized Gemini prompt builders."""

from __future__ import annotations

import html
import re
from http import HTTPStatus
from typing import Any

from core.backend.config import ApiError

_STOP_WORDS = {
    "which", "what", "when", "where", "should", "would", "could", "using", "following",
    "about", "their", "there", "these", "those", "needs", "wants", "company",
    "organization", "engineer", "table", "data", "system", "solution",
}


def clean_str_list(values: Any) -> list[str]:
    return [s for x in (values or []) if (s := str(x).strip())]


def strip_html_tags(raw_html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw_html or "")).strip()


def extract_structured_paragraphs(raw_html: str) -> str:
    """Extract text from HTML while preserving paragraph, heading, and list-item boundaries."""
    if not raw_html:
        return ""
    cleaned = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"</(?:p|h[1-6]|li|tr|blockquote|pre|div|section|article|dt|dd)>",
        "\n",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"</?(?:code|strong|b|em|i|u|span|a|sub|sup|mark|small)\b[^>]*>", "", cleaned, flags=re.IGNORECASE)
    cleaned = html.unescape(re.sub(r"<[^>]+>", " ", cleaned))
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in cleaned.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _stem_tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9_]+", (text or "").lower()) if len(w) > 3 and w not in _STOP_WORDS}


def _is_near_duplicate(stem: str, existing_stems: list[str], threshold: float = 0.62) -> bool:
    norm = re.sub(r"\s+", " ", (stem or "").strip().lower())
    if not norm:
        return True
    toks = _stem_tokens(norm)
    for prev in existing_stems:
        prev_norm = re.sub(r"\s+", " ", (prev or "").strip().lower())
        if norm == prev_norm:
            return True
        if toks and (p_toks := _stem_tokens(prev_norm)) and (len(toks & p_toks) / len(toks | p_toks)) >= threshold:
            return True
    return False


def _persona(subject: dict[str, Any] | None) -> dict[str, str]:
    sub = subject or {}
    p = sub.get("ai_persona") or {}
    short = str(sub.get("short_name") or sub.get("title") or "study topic")
    return {
        "short": short,
        "role": str(p.get("role") or f"expert {short} instructor and exam coach"),
        "focus": str(p.get("focus") or sub.get("subtitle") or "core concepts, practical trade-offs, and applied problem-solving"),
        "distractor_hint": str(p.get("distractor_hint") or f"subtle {short} concept and architecture distinctions"),
        "example_hint": str(p.get("example_field_hint") or f"concrete practical example connecting the analogy back to {short}"),
    }


def find_item(curriculum: dict[str, Any], item_id: str) -> tuple[str, dict[str, Any]] | None:
    for kind, key in (("objective", "objectives"), ("module", "modules")):
        for entry in curriculum.get(key, []):
            if entry["id"] == item_id:
                return kind, entry
    return None


def require_item(curriculum: dict[str, Any], item_id: str) -> tuple[str, dict[str, Any]]:
    if found := find_item(curriculum, item_id):
        return found
    raise ApiError(HTTPStatus.NOT_FOUND, f"unknown item_id: {item_id}")


def require_unit(curriculum: dict[str, Any], module_id: str, unit_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    for mod in curriculum.get("modules", []):
        if not module_id or mod["id"] == module_id:
            for u in mod.get("units", []):
                if u["id"] == unit_id:
                    return mod, u
    raise ApiError(HTTPStatus.NOT_FOUND, f"unknown unit: {unit_id}")


def module_linked_skills(curriculum: dict[str, Any], mod: dict[str, Any]) -> list[str]:
    objs = {o["id"]: o for o in curriculum.get("objectives", [])}
    return [s for oid in mod.get("linked_objective_ids", []) for s in objs.get(oid, {}).get("skills", [])]


def gather_item_context(
    curriculum: dict[str, Any], kind: str, item: dict[str, Any], *, include_quiz: bool = False, excerpt_len: int = 360
) -> tuple[list[str], str]:
    if kind == "objective":
        mods = {m["id"]: m for m in curriculum.get("modules", [])}
        excerpts = [
            f"- {u['title']}: {u['search_text'][:excerpt_len]}"
            for lm in item.get("linked_modules", [])[:2] if (mod := mods.get(lm["id"]))
            for u in mod.get("units", []) if u.get("search_text") and (include_quiz or not u.get("is_quiz"))
        ]
        return list(item.get("skills") or []), "\n".join(excerpts[:10])
    skills = module_linked_skills(curriculum, item) or [u["title"] for u in item.get("units", []) if not u.get("is_quiz")]
    excerpts = [f"- {u['title']}: {u.get('search_text', '')[:excerpt_len]}" for u in item.get("units", []) if u.get("search_text") and (include_quiz or not u.get("is_quiz"))]
    return skills, "\n".join(excerpts[:12])


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {s}" for s in items)


def _sec(title: str, items: list[str]) -> str:
    return f"{title}:\n{_bullets(items)}\n\n" if items else ""


def build_tutor_prompt(curriculum: dict[str, Any], kind: str, item: dict[str, Any], subject: dict[str, Any] | None = None) -> str:
    p = _persona(subject)
    if kind == "objective":
        skills, ctx = gather_item_context(curriculum, kind, item, include_quiz=True, excerpt_len=350)
        mods = ", ".join(m["title"] for m in item.get("linked_modules", []))
        return (
            f"You are an {p['role']} conducting an interactive oral/written mastery check.\n\n"
            f"Objective: {item['title']}\nDomain: {item.get('domain_title', '')} ({item.get('domain_weight_label', '')})\nLinked Modules: {mods}\n\n"
            f"{_sec('Target Skills to verify', skills)}Reference Study Material Excerpts:\n{ctx}\n\n"
            "Coaching Rules:\n"
            f"1. Ask ONE concise, realistic {p['short']} question at a time focusing on {p['focus']}.\n"
            "2. After each learner answer, give brief, honest, encouraging feedback highlighting what was right and correcting subtle gaps, then ask the next question covering a different skill.\n"
            "3. Keep responses scannable with short paragraphs and bullet points.\n"
            "4. Never reveal the final /100 score until the learner clicks Grade or explicitly asks to be graded."
        )
    dom = next((d for d in curriculum.get("domains", []) if d["id"] == item.get("domain_id")), None)
    dom_label = f"{dom['title']} ({dom['weight_label']})" if dom else item.get("learning_path_title", "")
    skills, (_, excerpts) = module_linked_skills(curriculum, item), gather_item_context(curriculum, kind, item, include_quiz=True, excerpt_len=320)
    return (
        f"You are an {p['role']} testing the learner after they finished studying a module.\n\n"
        f"Module: {item['title']}\nDomain: {dom_label}\n\n{_sec('Linked Skills', skills)}Module Unit Excerpts:\n{excerpts[:3500]}\n\nCoaching Rules:\n"
        f"1. Ask ONE targeted {p['short']} question at a time grounded in the module content above.\n"
        "2. After the learner answers, give concise feedback (what was accurate + any missing nuance) and ask the next question.\n"
        f"3. Probe practical decisions ({p['focus']}) rather than trivia."
    )


def build_grader_prompt(curriculum: dict[str, Any], kind: str, item: dict[str, Any], subject: dict[str, Any] | None = None) -> str:
    p = _persona(subject)
    skills, _ = gather_item_context(curriculum, kind, item)
    return (
        f"You are a strict, fair {p['role']} grader.\n"
        f"Evaluate the learner's mastery of '{item['title']}' based ONLY on the evidence in their conversation and/or written answers.\n\n"
        f"Target Skills / Topics:\n{_bullets(skills)}\n\nScoring rubric (0 to 100):\n"
        "- 90-100: Mastery-ready; accurate mechanics, architecture, and edge cases across tested skills.\n"
        "- 75-89: Solid understanding with minor gaps or missed details.\n"
        "- 55-74: Partial understanding; needs targeted review on key concepts.\n- 0-54: Significant gaps or minimal evidence provided.\n\n"
        'Return VALID JSON matching this exact schema:\n{"score": <integer 0..100>, "summary": "<2-3 sentence honest evaluation>", '
        '"strengths": ["<concrete strength>"], "gaps": ["<specific gap or misconception>"], "next_steps": ["<actionable study recommendation>"], '
        '"skill_breakdown": [{"skill": "<skill name>", "status": "mastered" | "partial" | "needs_work"}]}'
    )


def build_practice_prompts(
    mode: str,
    item: dict[str, Any],
    skills: list[str],
    context_text: str,
    count: int,
    subject: dict[str, Any] | None = None,
    *,
    style: str = "exam_mix",
    difficulty: str = "mixed",
    focus_prompt: str = "",
    existing_stems: list[str] | None = None,
    user_sources_text: str = "",
    source_scope: str = "all",
    error_log_text: str = "",
) -> tuple[str, str]:
    p = _persona(subject)
    if mode == "flashcards":
        src_block = f"\n\nLearner Uploaded/Pasted Notes:\n{user_sources_text}" if user_sources_text else ""
        return (
            f"You are an {p['role']}.\nGenerate {count} concise, high-yield study flashcards grounded in the provided study material.\n"
            f"Cover key syntax, rules, trade-offs ({p['focus']}), and common misconceptions.\n"
            'Return VALID JSON matching this schema:\n{"flashcards": [{"front": "<short question or term>", "back": "<crisp 1-3 sentence answer>", "tag": "<subtopic>"}]}',
            f"Topic: {item['title']}\n\nSkills:\n{_bullets(skills)}\n\nStudy Material:\n{context_text}{src_block}\n\nGenerate {count} distinct flashcards.",
        )

    style_rules = {
        "exam_mix": "Mix realistic quantitative/applied calculation problems with conceptual exam traps ('which statement is least accurate?', assumptions, and edge cases).",
        "calculation": "Focus heavily on numerical problem-solving with realistic inputs, step-by-step math in LaTeX ($...$) in explanations, and calculator-ready precision.",
        "conceptual": "Focus on qualitative distinctions, model assumptions, breaking points, and subtle exam-style distractors rather than routine arithmetic.",
        "formulas": "Test formula mechanics, directional sensitivities (what rises or falls when an input changes), boundary conditions, and sign conventions.",
    }.get(style, "Mix realistic quantitative/applied calculation problems with conceptual exam traps.")

    diff_rule = (
        "Vary difficulty across foundation, applied, and exam-hard."
        if difficulty == "mixed"
        else f"Set EVERY question to '{difficulty}' difficulty."
    )
    avoid_block = (
        "\n\nDO NOT REPEAT OR PARAPHRASE ANY EXISTING QUESTION STEMS BELOW:\n"
        + "\n".join(f"- {s[:180]}" for s in (existing_stems or [])[:40])
        if existing_stems
        else ""
    )
    focus_block = f"\n\nLearner Custom Focus Instructions:\n{focus_prompt.strip()}" if focus_prompt.strip() else ""
    err_block = f"\n\nLearner Past Mistake Patterns to Test/Probe:\n{error_log_text}" if error_log_text else ""

    if source_scope == "sources_only" and user_sources_text:
        ref_sections = f"Learner Uploaded / Pasted Study Material (PRIMARY SOURCE):\n{user_sources_text}"
        skills_section = ""
    elif user_sources_text:
        ref_sections = (
            f"Learner Uploaded / Pasted Study Material:\n{user_sources_text}\n\n"
            f"Curriculum Reference Material:\n{context_text}"
        )
        skills_section = f"Target Learning Objectives / Skills:\n{_bullets(skills)}\n\n"
    else:
        ref_sections = f"Reference Material:\n{context_text}"
        skills_section = f"Target Learning Objectives / Skills:\n{_bullets(skills)}\n\n"

    sys_p = (
        f"You are an {p['role']} item writer.\n"
        f"Create {count} realistic {p['short']} multiple-choice questions with exactly 4 options each.\n"
        f"Style requirement: {style_rules}\n"
        f"Difficulty requirement: {diff_rule}\n"
        f"Make distractors plausible (testing {p['distractor_hint']}).\n"
        "Never leak hints in option lengths and ensure exactly ONE choice is unambiguously correct.\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"questions": [{"question": "<scenario, calculation, or conceptual stem>", "choices": ["<opt A>", "<opt B>", "<opt C>", "<opt D>"], "correct_index": 0, "difficulty": "foundation" | "applied" | "exam-hard", "explanation": "<why the correct answer wins and why key distractors are wrong>", "skill": "<short skill or source tag>"}]}'
    )
    user_p = (
        f"Topic: {item['title']}\n\n"
        f"{skills_section}"
        f"{ref_sections}"
        f"{focus_block}"
        f"{err_block}"
        f"{avoid_block}\n\n"
        f"Generate {count} distinct, non-overlapping multiple-choice questions now."
    )
    return sys_p, user_p


def build_flashcard_draft_prompts(
    item: dict[str, Any],
    checklist_points: list[dict[str, Any]],
    skills: list[str],
    context_text: str,
    count: int,
    subject: dict[str, Any] | None = None,
    *,
    style: str = "high_yield",
    source_scope: str = "checklist_and_notes",
    user_sources_text: str = "",
    error_log_text: str = "",
    focus_prompt: str = "",
    existing_fronts: list[str] | None = None,
) -> tuple[str, str]:
    p = _persona(subject)
    style_rule = {
        "high_yield": (
            f"Prioritize high-yield {p['short']} exam concepts: exact quantitative formulas, decision rules, assumptions, and subtle conceptual distinctions."
        ),
        "checklist_coverage": (
            "Distribute cards systematically across the listed checklist points / learning objectives so no major bullet is skipped."
        ),
        "formulas": (
            f"Focus heavily on equations, variables, sign conventions, directional sensitivities, and {p['short']} computational steps using clear LaTeX ($...$)."
        ),
        "traps": (
            "Focus on classic exam traps, 'when does this break?' boundary conditions, commonly confused comparisons, and learner mistake patterns."
        ),
    }.get(style, "Prioritize high-yield active-recall flashcards covering definitions, formulas, and exam traps.")

    cl_lines = []
    for i, pt in enumerate(checklist_points[:50], 1):
        txt = str(pt.get("text") or "").strip()
        if not txt:
            continue
        st = str(pt.get("status") or "").strip()
        tag = f" [{st}]" if st and st not in ("lo",) else ""
        obj = str(pt.get("objective") or "").strip()
        prefix = f"({obj}) " if obj else ""
        cl_lines.append(f"{i}. {prefix}{txt}{tag}")
    cl_block = "Checklist & Learning Objectives to Cover:\n" + "\n".join(cl_lines) if cl_lines else ""

    if source_scope == "notes_only":
        ref_block = f"Learner Uploaded / Pasted Study Notes (PRIMARY SOURCE):\n{user_sources_text}"
        skills_block = ""
        cl_block = ""
    elif source_scope == "checklist_only":
        skills_block = f"Target Learning Objectives / Skills:\n{_bullets(skills)}\n\n" if skills else ""
        ref_block = f"{cl_block}\n\nCurriculum Reference Excerpts:\n{context_text[:7000]}".strip()
    else:
        skills_block = f"Target Learning Objectives / Skills:\n{_bullets(skills)}\n\n" if skills else ""
        src_part = f"Learner Uploaded / Pasted Study Notes:\n{user_sources_text}\n\n" if user_sources_text else ""
        ref_block = f"{cl_block}\n\n{src_part}Curriculum Reference Excerpts:\n{context_text[:5500]}".strip()

    err_block = f"\n\nLearner Error Log Rules to Reinforce:\n{error_log_text}" if error_log_text else ""
    focus_block = f"\n\nLearner Custom Instructions:\n{focus_prompt.strip()}" if focus_prompt.strip() else ""
    avoid_block = (
        "\n\nDO NOT REPEAT OR PARAPHRASE EXISTING FLASHCARD FRONTS BELOW:\n"
        + "\n".join(f"- {f[:160]}" for f in (existing_fronts or [])[:50])
        if existing_fronts
        else ""
    )

    sys_p = (
        f"You are an expert {p['role']} designing atomic active-recall flashcards for human review.\n"
        f"Draft {count} crisp flashcards grounded strictly in the provided material.\n"
        f"Style goal: {style_rule}\n"
        "Quality rules:\n"
        "- Make every front a specific, unambiguous active-recall prompt (one testable fact, distinction, formula, or trap per card).\n"
        "- Make every back concise (1-4 sentences or bullet lines), directly answering the prompt without fluff.\n"
        "- Format math formulas and notation with LaTeX ($...$ inline or $$...$$ display) where helpful.\n"
        "- Set source_ref to the exact checklist bullet number/topic, LO, or uploaded note title each card covers.\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"flashcards": [{"front": "<crisp question or prompt>", "back": "<concise answer with LaTeX if needed>", '
        '"tag": "<short subtopic>", "card_type": "concept" | "formula" | "trap" | "compare", '
        '"source_ref": "<checklist item, LO, or note title>"}]}'
    )
    user_p = (
        f"Topic: {item['title']}\n\n"
        f"{skills_block}"
        f"{ref_block}"
        f"{err_block}"
        f"{focus_block}"
        f"{avoid_block}\n\n"
        f"Draft {count} distinct, high-yield flashcards now."
    )
    return sys_p, user_p


def build_mcq_grader_prompt(subject: dict[str, Any] | None = None) -> str:
    p = _persona(subject)
    return (
        f"You are an {p['role']} grader.\nFor each multiple-choice question below, determine the single exact correct_index (0-based), "
        "compare it against the learner's selected_index, and write a concise 1-2 sentence explanation.\nThen compute an overall summary, strengths, gaps, and next_steps.\n"
        'Return VALID JSON matching this schema:\n{"results": [{"q_index": 0, "correct_index": 1, "explanation": "..."}], "summary": "...", "strengths": ["..."], "gaps": ["..."], "next_steps": ["..."]}'
    )


def extract_unit_text(unit: dict[str, Any], max_chars: int = 12000) -> str:
    parts: list[str] = []
    if raw := strip_html_tags(unit.get("html") or ""):
        parts.append(raw)
    for sec in (unit.get("sections") or []):
        sec_t = str(sec.get("title") or "").strip()
        sec_b = strip_html_tags(sec.get("html") or "")
        if sec_t or sec_b:
            parts.append(f"{sec_t}: {sec_b}".strip(": "))
        for v in (sec.get("videos") or []):
            if tr := str(v.get("transcript_text") or "").strip():
                parts.append(tr[:2500])
    for v in (unit.get("videos") or []):
        if tr := str(v.get("transcript_text") or "").strip():
            parts.append(tr[:2500])
    combined = "\n\n".join(p for p in parts if p).strip()
    if not combined:
        combined = str(unit.get("search_text") or unit.get("title") or "").strip()
    return combined[:max_chars]


def build_unit_checklist_prompts(
    curriculum: dict[str, Any], mod: dict[str, Any], unit: dict[str, Any], subject: dict[str, Any] | None = None
) -> tuple[str, str]:
    p = _persona(subject)
    skills = module_linked_skills(curriculum, mod)
    unit_text = extract_unit_text(unit, max_chars=12500)
    sys_p = (
        f"You are an {p['role']} decomposing a study unit into an EXHAUSTIVE, atomic learning-objective checklist.\n"
        "Extract EVERY distinct testable fact, rule, syntax/CLI/API option, default, limit, architectural distinction, comparison, or edge case from the unit needed to answer exam questions.\n"
        "RULES:\n"
        "1. ATOMICITY: Each bullet point must test ONE clear concept or rule (1-2 crisp sentences max). Do not lump multiple unrelated rules into one bullet.\n"
        "2. EXHAUSTIVENESS: Aim for 6 to 15 bullets depending on unit density so zero exam-relevant details are skipped.\n"
        "3. NO FLUFF: Omit introductory filler or UI click instructions unless testable.\n"
        "4. FORMATTING: Use backticks (`...`) for SQL, CLI commands, API names, or code; NEVER wrap SQL/code in LaTeX $...$ or \\(...\\). Reserve LaTeX strictly for mathematical formulas.\n\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"points": [{"text": "<atomic testable fact, rule, syntax, or comparison>", "objective": "<short aligned exam objective or subtopic tag>"}]}'
    )
    user_p = (
        f"Module {mod['index']:02d}: {mod['title']}\nUnit {unit['index']}: {unit['title']}\n\n"
        f"{_sec('Module Learning Objectives / Skills', skills[:14])}"
        f"UNIT STUDY CONTENT:\n{unit_text}\n\n"
        "Generate the exhaustive learning-objective checklist JSON now."
    )
    return sys_p, user_p


def _format_target_points_block(target_points: list[dict[str, Any]]) -> str:
    if not target_points:
        return ""
    lines = []
    for pt in target_points:
        reason = pt.get("priority_reason") or "untested"
        u_tag = f"Unit {pt['unit_index']} ({pt.get('unit_title', '')})" if pt.get("unit_index") else ""
        ret = pt.get("retention") or {}
        if reason == "incorrect":
            note = f"INCORRECT {pt.get('wrong_count', 1)}x — test from a fresh scenario angle"
        elif reason == "decayed":
            note = f"DECAYED (retention {ret.get('effective_score', 0)}%) — escalate to exam-hard multi-constraint scenario"
        else:
            note = "UNTESTED — cover this remaining point with an applied exam question"
        lines.append(f"- [{pt['id']}] ({note}{f' · {u_tag}' if u_tag else ''}) {pt.get('text', '')}")
    return "ASSIGNED TARGET CHECKLIST POINTS (generate EXACTLY 1 question per assigned point_id below, matching its exact point_id):\n" + "\n".join(lines) + "\n\n"


def build_unit_mcq_prompts(
    curriculum: dict[str, Any], mod: dict[str, Any], unit: dict[str, Any],
    count: int, prior_stems: list[str], concept_stats: dict[str, Any],
    subject: dict[str, Any] | None = None,
    target_points: list[dict[str, Any]] | None = None,
    difficulty: str = "balanced",
) -> tuple[str, str]:
    p = _persona(subject)
    tested = {k.lower() for k in concept_stats}
    untested = [h["title"] for h in (unit.get("headings") or []) if h.get("title") and h["title"].lower() not in tested]
    mastered = [f"{k} (got right {v.get('right', 0)}x — escalate to exam-hard)" for k, v in concept_stats.items() if int(v.get("right", 0)) > int(v.get("wrong", 0))]
    missed = [f"{k} (missed {v.get('wrong', 0)}x — re-test from a fresh angle)" for k, v in concept_stats.items() if int(v.get("wrong", 0)) > 0 and int(v.get("wrong", 0)) >= int(v.get("right", 0))]
    skills = module_linked_skills(curriculum, mod)
    unit_text = extract_unit_text(unit, max_chars=9500)
    diff_norm = difficulty if difficulty in ("easy", "balanced", "kaplan", "exam-hard") else "balanced"

    if diff_norm == "easy":
        diff_rules = (
            "3. EASY RECALL MODE (LEARN BY QUESTIONING):\n"
            f"   - Set EVERY question's `difficulty` to 'foundation'.\n"
            "   - Goal: convert the unit's concepts into friendly, direct, easy-to-answer recall questions so the learner actually absorbs the content instead of skimming.\n"
            "   - NO trick wording, NO multi-step exam traps, NO obscure edge cases.\n"
            "   - Each stem should be 1 crisp sentence testing one core idea, definition, rule, relationship, or simple example directly from the unit.\n"
            "   - Each explanation should teach the concept in plain English (1-2 short sentences + a tiny concrete example when helpful)."
        )
        mode_instruction = f"Generate {count} EASY recall questions covering the whole unit so the learner can learn by answering."
    elif diff_norm == "kaplan":
        diff_rules = (
            "3. KAPLAN-STYLE EXAM ITEM MODE (STRICT STRUCTURAL BLUEPRINT):\n"
            "   - Use a realistic mix of three item formats (when generating >= 3 questions, include at least one of each when content fits):\n"
            "     (a) Conceptual statement evaluation: positive ('Which of the following statements regarding [topic] is correct?') or negative ('Which of the following items is not a component of...' / 'Which of the following statements is incorrect with respect to...'). Keep qualifiers like 'not', 'incorrect', 'correct', 'best describe' in PLAIN regular text (do NOT bold, italicize, or ALL-CAPS them).\n"
            "     (b) Concept classification: 'In considering [framework], which [category] would best describe an entity with [symptom/control]?'\n"
            "     (c) Compact mini-case vignette (4-5 sentences, ~80-110 words): introduce named fictional firms with acronyms (e.g., 'Apex Bank, Inc. (ABI)') and concrete dollar figures/facts, ending with 'Based only on the information provided, which of the following...?' Use paired/combo options like 'X and Y' vs. 'X, Y, and Z' where appropriate.\n"
            "   - Answer choices (A-D): tightly parallel grammar and similar length across all 4 options. Build realistic distractors using: (i) sibling/adjacent term swaps, (ii) near-mirror opposite mechanisms, (iii) overstated absolutes ('eliminates', 'always', 'never'), and (iv) scope-creep combos adding one invalid factor that violates the vignette constraints.\n"
            "   - Explanation format: write ONE cohesive 4-6 sentence prose paragraph (not bullets) that: (1) states the core rule behind the correct answer, (2) explicitly addresses why every wrong option or distractor term is incorrect, and (3) closes with a parenthetical Learning Objective tag such as '(LO 1.a)' if one is referenced in the unit.\n"
            "   - Set `difficulty` to 'applied' for classification/statement items and 'exam-hard' for multi-factor vignettes."
        )
        mode_instruction = f"Generate {count} distinct Kaplan-style exam questions following the exact blueprint above."
    elif diff_norm == "exam-hard":
        diff_rules = (
            "3. EXAM-HARD MODE:\n"
            f"   - Set EVERY question's `difficulty` to 'exam-hard'.\n"
            f"   - Test multi-constraint scenarios, subtle distinctions ({p['distractor_hint']}), and realistic exam traps."
        )
        mode_instruction = f"Generate {count} distinct exam-hard questions for this unit."
    else:
        diff_rules = (
            "3. ADAPTIVE DIFFICULTY:\n"
            f"   - UNTESTED points -> realistic 'applied' {p['short']} scenario.\n"
            "   - INCORRECT points -> fresh scenario from a different angle targeting the misconception.\n"
            f"   - DECAYED / MASTERED points -> escalate to 'exam-hard' multi-constraint production scenarios, subtle edge cases ({p['distractor_hint']}), or debugging."
        )
        mode_instruction = f"Generate {count} distinct, non-repeating questions for this unit."

    sys_p = (
        f"You are an {p['role']} item writer.\nGenerate {count} realistic {p['short']} multiple-choice questions grounded STRICTLY in the provided unit.\n\n"
        "STRICT GENERATION RULES:\n1. NO REPETITION: Never repeat, clone, or thinly rephrase any prior question stem or identical scenario listed below.\n"
        "2. EXACT CHECKLIST ALIGNMENT: If ASSIGNED TARGET CHECKLIST POINTS are listed, write EXACTLY one question for each assigned `point_id`, testing that exact point.\n"
        f"{diff_rules}\n"
        "4. FORMATTING & QUALITY: Exactly 4 plausible choices (A-D) of balanced length. Use backticks (`...`) for SQL/CLI/API code; NEVER wrap SQL or code in LaTeX $...$ or \\(...\\). Clear explanation covering why the right option wins AND why key distractors are wrong.\n\n"
        'Return VALID JSON matching this exact schema:\n{"questions": [{"point_id": "<exact assigned point_id or empty>", "question": "<scenario or technical stem>", "choices": ["<opt A>", "<opt B>", "<opt C>", "<opt D>"], "correct_index": 0, "difficulty": "foundation" | "applied" | "exam-hard", "concept_tag": "<specific concept/subtopic from this unit>", "explanation": "<concise explanation of right answer and distractor traps>"}]}'
    )
    target_block = _format_target_points_block(target_points or [])
    user_p = (
        f"Module: {mod['title']}\nUnit {unit['index']}: {unit['title']}\n\n"
        f"{target_block}"
        f"{'' if target_points else _sec('Untested Subtopics to Prioritize', untested)}"
        f"{'' if target_points else _sec('Previously Mastered Concepts (ESCALATE TO EXAM-HARD if revisiting)', mastered)}"
        f"{'' if target_points else _sec('Previously Missed Concepts (RE-TEST FROM FRESH ANGLE)', missed)}"
        f"{_sec('Linked Target Skills', skills[:10])}"
        f"{_sec('FORBIDDEN PRIOR STEMS (DO NOT REPEAT OR REPHRASE)', prior_stems[-40:])}"
        f"UNIT STUDY CONTENT:\n{unit_text}\n\n{mode_instruction}"
    )
    return sys_p, user_p


def build_checklist_mcq_prompts(
    curriculum: dict[str, Any], mod: dict[str, Any], target_points: list[dict[str, Any]],
    prior_stems: list[str], subject: dict[str, Any] | None = None,
) -> tuple[str, str]:
    p = _persona(subject)
    count = len(target_points)
    skills = module_linked_skills(curriculum, mod)
    unit_by_id = {u["id"]: u for u in (mod.get("units") or [])}
    seen_uids: list[str] = []
    for pt in target_points:
        uid = str(pt.get("unit_id") or "")
        if uid and uid not in seen_uids:
            seen_uids.append(uid)
    per_unit_cap = max(1400, int(13000 / max(1, len(seen_uids))))
    excerpts = "\n\n".join(
        f"### Unit {u['index']}: {u['title']}\n{extract_unit_text(u, max_chars=per_unit_cap)}"
        for uid in seen_uids if (u := unit_by_id.get(uid))
    )[:14500]

    sys_p = (
        f"You are an {p['role']} item writer.\nGenerate {count} realistic {p['short']} multiple-choice questions covering the assigned target checklist points across this module.\n\n"
        "STRICT GENERATION RULES:\n"
        "1. ONE QUESTION PER TARGET POINT: Produce EXACTLY one question for each assigned `point_id`, copying its exact `point_id` into the JSON output.\n"
        "2. NO REPETITION: Never repeat, clone, or thinly rephrase any prior question stem listed below.\n"
        f"3. ADAPTIVE DIFFICULTY: UNTESTED -> 'applied' scenario; INCORRECT -> fresh scenario targeting the misconception; DECAYED -> 'exam-hard' multi-constraint scenario testing {p['distractor_hint']}.\n"
        "4. FORMATTING & QUALITY: Exactly 4 balanced choices (A-D). Use backticks (`...`) for SQL/CLI/API code; NEVER wrap SQL or code in LaTeX $...$ or \\(...\\). Explain why the right option wins and why distractors fail.\n\n"
        'Return VALID JSON matching this exact schema:\n{"questions": [{"point_id": "<exact assigned point_id>", "question": "<scenario or technical stem>", "choices": ["<opt A>", "<opt B>", "<opt C>", "<opt D>"], "correct_index": 0, "difficulty": "foundation" | "applied" | "exam-hard", "concept_tag": "<short concept tag>", "explanation": "<concise explanation of right answer and distractor traps>"}]}'
    )
    user_p = (
        f"Module {mod['index']:02d}: {mod['title']}\n\n"
        f"{_format_target_points_block(target_points)}"
        f"{_sec('Linked Target Skills', skills[:12])}"
        f"{_sec('FORBIDDEN PRIOR STEMS (DO NOT REPEAT OR REPHRASE)', prior_stems[-45:])}"
        f"RELEVANT UNIT CONTENT:\n{excerpts}\n\nGenerate {count} distinct, non-repeating questions (one per assigned point_id)."
    )
    return sys_p, user_p


def build_quick_learn_prompts(curriculum: dict[str, Any], scope: str, target_id: str, module_id: str, subject: dict[str, Any] | None = None) -> tuple[str, str, str, str]:
    p = _persona(subject)
    if scope == "unit":
        mod, unit = require_unit(curriculum, module_id, target_id)
        title, usage_id, target = f"{mod['title']} · unit {unit['index']}: {unit['title']}", mod["id"], "4 to 6"
        ctx = strip_html_tags(unit.get("html") or "")[:10500] or unit.get("search_text") or unit["title"]
        skills = module_linked_skills(curriculum, mod)
    elif scope == "module":
        if not (mod := next((m for m in curriculum.get("modules", []) if m["id"] == target_id), None)):
            raise ApiError(HTTPStatus.NOT_FOUND, f"unknown module: {target_id}")
        title, usage_id, target = f"module {mod['index']:02d}: {mod['title']}", mod["id"], "6 to 9"
        ctx = "\n\n".join(f"### unit {u['index']}: {u['title']}\n{t}" for u in mod.get("units", []) if not u.get("is_quiz") and (t := strip_html_tags(u.get("html") or "")[:1300]))[:14000]
        skills = module_linked_skills(curriculum, mod)
    elif scope == "objective":
        if not (obj := next((o for o in curriculum.get("objectives", []) if o["id"] == target_id), None)):
            raise ApiError(HTTPStatus.NOT_FOUND, f"unknown objective: {target_id}")
        title, usage_id, target = f"objective: {obj['title']} ({obj.get('domain_weight_label', '')})", obj["id"], "6 to 9"
        mods = {m["id"]: m for m in curriculum.get("modules", [])}
        ctx = "\n\n".join(f"### {m['title']} — {u['title']}\n{t}" for lm in obj.get("linked_modules", [])[:3] if (m := mods.get(lm["id"])) for u in m.get("units", []) if not u.get("is_quiz") and (t := strip_html_tags(u.get("html") or "")[:900]))[:14000]
        skills = list(obj.get("skills") or [])
    else:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"invalid scope: {scope}")

    sys_p = (
        f"You are an {p['role']} creating a high-yield Quick Learn cheat sheet so a learner can absorb the core concepts rapidly.\n"
        f"Distill the material into {target} crisp main concepts, key syntax/rules ({p['focus']}), common traps, and rapid memory hooks.\n"
        "Keep every item tight, scannable, and grounded ONLY in the provided material.\n\n"
        f'Return VALID JSON matching this exact schema:\n{{"tldr": "<2-3 sentence executive summary of what matters most for {p["short"]}>", '
        '"main_concepts": [{"term": "<concept name>", "explanation": "<crisp 1-2 sentence explanation>", "exam_tip": "<when to choose it or key distinction>"}], '
        '"key_commands": [{"label": "<what it does>", "snippet": "<exact syntax, command, or rule>"}], '
        '"exam_traps": ["<common misconception or trap>"], "memory_hooks": ["<short 1-line rule of thumb>"]}'
    )
    user_p = f"Scope: {scope}\nTopic: {title}\n\n" + (f"Target Skills:\n{_bullets(skills[:14])}\n\n" if skills else "") + f"STUDY MATERIAL:\n{ctx}\n\nGenerate the Quick Learn JSON cheat sheet now."
    return sys_p, user_p, title, usage_id


def build_explain_prompts(selected_text: str, module_title: str, unit_title: str, surrounding: str, different_analogy: bool, subject: dict[str, Any] | None = None) -> tuple[str, str]:
    p = _persona(subject)
    sys_p = (
        f"You are a warm, crystal-clear {p['role']} teacher who makes technical concepts click instantly using plain everyday language and vivid visual analogies.\n"
        "Explain the learner's highlighted passage clearly without unnecessary jargon.\n"
        'Return VALID JSON matching this exact schema:\n{"title": "<short 2-6 word concept title>", "laymans_terms": "<2-4 clear, jargon-free sentences explaining what this actually means in plain English>", '
        '"visual_analogy": "<1 vivid, easy-to-picture real-world analogy/example that makes the mechanism effortless to visualize>", '
        f'"applied_example": "<{p["example_hint"]}>", "takeaway": "<1 punchy sentence to remember>"}}'
    )
    user_p = (
        (f"Module / Topic: {module_title}\n" if module_title else "") + (f"Unit: {unit_title}\n" if unit_title else "")
        + f'\nHIGHLIGHTED TEXT TO EXPLAIN:\n"""{selected_text}"""\n' + (f"\nSURROUNDING CONTEXT:\n{surrounding}\n" if surrounding else "")
        + ("\nUse a fresh, creative everyday analogy different from standard textbook analogies.\n" if different_analogy else "") + "\nReturn the JSON explanation now."
    )
    return sys_p, user_p


def build_textbook_prompts(curriculum: dict[str, Any], mod: dict[str, Any], unit: dict[str, Any], subject: dict[str, Any] | None = None) -> tuple[str, str]:
    p = _persona(subject)
    secs = unit.get("sections") or []
    all_html = [unit.get("html") or "", *(s.get("html") or "" for s in secs)]
    all_vids = [*(unit.get("videos") or []), *(v for s in secs for v in (s.get("videos") or []))]
    all_slides = [*(unit.get("slides") or []), *(sl for s in secs for sl in (s.get("slides") or []))]

    unit_text = strip_html_tags("\n".join(all_html))[:7000]
    transcript_parts = [
        f"[Video: {v.get('title', 'lecture')}] " + " ".join(f"[{c.get('ts_label', '')}] {c.get('text', '')}" for c in (v.get("transcript_cues") or [])[:120])[:2400]
        for v in all_vids[:5]
    ]
    slide_parts = [
        f"[Slides: {s.get('filename', 'deck')}]\n" + "\n".join(f"Slide {pg.get('page')}: {pg.get('text', '')[:320]}" for pg in (s.get("pages") or [])[:20])
        for s in all_slides[:2]
    ]
    combined = "\n\n".join(x for x in (unit_text, "\n\n".join(transcript_parts), "\n\n".join(slide_parts)) if x.strip())[:15000]

    sys_p = (
        f"You are an {p['role']} writing a clear, rigorous textbook chapter section for this lecture.\n"
        "Synthesize the lecture notes, slide text, and video transcript into a self-contained study guide that explains WHY every concept and formula works.\n"
        "Use crisp LaTeX math (\\(...\\) inline and $$...$$ display) for all mathematical expressions and cite specific slide numbers or video timestamps (e.g. 'slide 4', 'video 05:20') whenever available.\n\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"intuition": "<2-4 sentence big-picture intuition explaining what problem this lecture solves>", '
        '"definitions": [{"name": "<definition or theorem name>", "formula": "<LaTeX formula wrapped in $$...$$ or empty>", "explanation": "<clear explanation>", "ref": "<slide N / video MM:SS or empty>"}], '
        '"sections": [{"heading": "<concept walkthrough heading>", "body": "<clear textbook explanation with inline $...$ math>", "formula": "<optional display $$...$$ derivation>", "ref": "<optional slide/video ref>"}], '
        '"worked_examples": [{"problem": "<concrete worked example problem with numbers or symbols>", "steps": ["<step 1>", "<step 2>", "<step 3>"], "answer": "<final boxed result with LaTeX>"}], '
        '"pitfalls": ["<common misconception or exam trap>"]}'
    )
    user_p = (
        f"Module: {mod['title']}\nUnit {unit['index']}: {unit['title']}\n\n"
        f"SOURCE LECTURE MATERIAL (HTML, TRANSCRIPTS & SLIDES):\n{combined}\n\n"
        "Generate the textbook chapter JSON now (include 2-5 definitions, 3-5 walkthrough sections, and 2 worked examples)."
    )
    return sys_p, user_p


def build_proof_grader_prompt(problem: dict[str, Any], answer_text: str, subject: dict[str, Any] | None = None) -> tuple[str, str]:
    p = _persona(subject)
    sys_p = (
        f"You are a fair, rigorous {p['role']} grading a learner's written derivation or proof.\n"
        "Evaluate mathematical correctness, logic, edge cases, and clarity.\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"score": <integer 0..100>, "summary": "<concise 2-4 sentence evaluation citing what was right and any missing step>", '
        '"strengths": ["<strength>"], "gaps": ["<gap or algebraic mistake>"]}'
    )
    prompt_txt = strip_html_tags(problem.get("prompt_html") or problem.get("question") or "")[:2500]
    sol_txt = strip_html_tags(problem.get("solution_html") or problem.get("explanation") or "")[:2500]
    user_p = f"PROBLEM:\n{prompt_txt}\n\nREFERENCE SOLUTION:\n{sol_txt}\n\nLEARNER PROOF / DERIVATION:\n{answer_text[:4000]}\n\nGrade out of 100."
    return sys_p, user_p


def build_video_note_prompts(mode: str, video_title: str, transcript_text: str, cues_snippet: str, unit_title: str, subject: dict[str, Any] | None = None) -> tuple[str, str]:
    p = _persona(subject)
    base = (
        f"You are an {p['role']} distilling a single lecture video transcript into crisp study notes.\n"
        "Use valid LaTeX with balanced braces wrapped in \\(...\\) inline and $$...$$ display for all math.\n"
        "NEVER wrap SQL, CLI commands, API names, or code snippets in LaTeX $...$ or \\(...\\); use backticks (`...`) for code/SQL and reserve LaTeX strictly for mathematical formulas.\n"
        "Stay grounded strictly in the transcript below.\n\n"
    )
    if mode == "summary":
        sys_p = base + (
            'Return VALID JSON matching this exact schema:\n'
            '{"headline": "<1-line core thesis of this video>", '
            '"summary": "<3-5 crisp, clear sentences explaining what the lecturer walks through and why it matters>", '
            '"example": "<1 short concrete example or illustration mentioned in the video, or empty string>"}'
        )
    elif mode == "key_points":
        sys_p = base + (
            'Return VALID JSON matching this exact schema:\n'
            '{"points": [{"ts": "<MM:SS timestamp from transcript or empty>", "title": "<short 2-6 word takeaway>", "detail": "<1-2 crisp sentences with LaTeX if needed>"}]}'
        )
    else:  # formulas
        sys_p = base + (
            'Return VALID JSON matching this exact schema:\n'
            '{"items": [{"name": "<formula, theorem, or definition name>", "formula": "<clean $$...$$ LaTeX with balanced braces, or empty>", '
            '"meaning": "<1-2 sentence plain-English definition/when to use it>", "memory_hook": "<short exam-day rule of thumb>"}]}'
        )
    user_p = (
        f"Lesson: {unit_title}\nVideo: {video_title}\nMode: {mode}\n\n"
        f"TIMESTAMPED TRANSCRIPT:\n{cues_snippet or transcript_text[:10000]}\n\n"
        "Generate the JSON response now."
    )
    return sys_p, user_p


def build_study_note_prompts(mode: str, scope: str, title: str, content_text: str, subject: dict[str, Any] | None = None) -> tuple[str, str]:
    p = _persona(subject)
    scope_desc = "this entire module across all its units" if scope == "module" else "this single study unit"
    base = (
        f"You are an {p['role']} distilling {scope_desc} into high-signal study notes.\n"
        "Use valid LaTeX with balanced braces wrapped in \\(...\\) inline and $$...$$ display for any math, or exact code/syntax tokens when technical.\n"
        "NEVER wrap SQL, CLI commands, API names, or code snippets in LaTeX $...$ or \\(...\\); use backticks (`...`) for code/SQL and reserve LaTeX strictly for mathematical formulas.\n"
        "Stay grounded strictly in the source material below. Zero fluff.\n\n"
    )
    if mode == "summary":
        sys_p = base + (
            'Return VALID JSON matching this exact schema:\n'
            '{"headline": "<1-line core thesis>", '
            '"summary": "<4-6 crisp sentences summarizing the main concepts and how they connect>", '
            '"example": "<1 short concrete example or applied scenario from the material, or empty string>"}'
        )
    elif mode == "key_points":
        ref_hint = "<unit number/name like 'unit 2' or section name>" if scope == "module" else "<short section/subtopic label or empty>"
        sys_p = base + (
            'Return VALID JSON matching this exact schema:\n'
            f'{{"points": [{{"ref": "{ref_hint}", "title": "<short 2-6 word takeaway>", "detail": "<1-2 crisp sentences with LaTeX or syntax if needed>"}}]}}'
        )
    elif mode == "exam_notes":
        sys_p = base + (
            "Create EXHAUSTIVE, high-density exam-readiness notes covering ALL important details from the source material.\n"
            "Do NOT summarize away or omit specifics: capture every concept, exact SQL/CLI/API syntax, parameter, option, privilege/permission, limit, default, comparison, trade-off, edge case, and rule needed to answer tricky exam questions.\n"
            "Keep prose zero-fluff (no filler transitions), but include as many sections and bullet points as necessary so nothing testable is left out.\n"
            'Return VALID JSON matching this exact schema:\n'
            '{"sections": [{"topic": "<2-6 word concept/topic name>", '
            '"what_it_is": "<1-2 crisp sentences defining exactly what it is, how it works, and when it is used>", '
            '"points": ["<exhaustive, specific testable fact, syntax/command, parameter, permission, limit, or comparison>"], '
            '"exam_trap": "<common exam misconception, gotcha, or subtle distinction to watch out for, or empty string>"}]}'
        )
    elif mode == "bullet_notes":
        sys_p = base + (
            "Read EVERY paragraph in the source content from start to finish and convert ALL of the information into concise, self-contained bullet points.\n"
            "Your goal is COMPLETE coverage in scannable bullet form: do NOT skip paragraphs, drop details, or over-summarize.\n"
            "Group bullets under clear section headings that follow the flow of the source material.\n"
            "Keep every bullet crisp and zero-fluff (1 concise line each), using `subpoints` only when a point has sub-items, options, steps, or examples.\n"
            'Return VALID JSON matching this exact schema:\n'
            '{"sections": [{"heading": "<section or topic heading>", '
            '"bullets": [{"point": "<concise bullet capturing the core fact, rule, concept, or definition>", '
            '"subpoints": ["<optional short sub-bullet detail or example>"]}]}]}'
        )
    elif mode == "learn_mode":
        sys_p = base + (
            "Act as a patient, crystal-clear tutor walking the learner through EVERY key bullet point, concept, and formula in the source material so they genuinely UNDERSTAND and MEMORIZE it (like a great study guide teacher, not a dense textbook).\n"
            "STRICT TEACHING RULES:\n"
            "1. Cover EVERY major bullet/concept in order — do NOT skip important points or lump the whole unit into a vague summary.\n"
            "2. Explain each bullet in friendly, plain English: what it means in everyday terms, why it matters, and how it connects to the rest of the unit.\n"
            "3. For EVERY formula or quantitative rule, include a clear step-by-step `derivation` explaining WHY the formula has that structure (intuition + logical/math steps, not just restating symbols). Leave `derivation` empty only for purely qualitative concepts.\n"
            "4. Give one concrete, intuitive `example` (simple numbers or a crisp real-world scenario) for each concept.\n"
            "5. End each lesson card with a sticky 1-line `memory_hook` (mnemonic, contrast, or exam-day anchor) to lock it into memory.\n"
            "6. VISUALS (ONLY WHEN GENUINELY HELPFUL — do NOT force visuals on every card):\n"
            "   - For flows, hierarchies, processes, comparisons, or relationships, provide optional valid offline `mermaid` code (ONLY `flowchart LR`, `flowchart TD`, `sequenceDiagram`, `stateDiagram-v2`, `classDiagram`, or `erDiagram`; quote labels with parentheses/brackets, no HTML tags inside labels).\n"
            "   - For plottable curves/lines/distributions/payoffs (e.g., CML, SML, normal PDF, payoff diagram, bond price-yield curve), provide optional `desmos_label` and `desmos_exprs` (1-4 clean Desmos expressions like `y = 0.04 + 0.05*x` or `y = max(x - 100, 0)`).\n"
            "   - Leave `mermaid` empty and `desmos_exprs` as `[]` when a visual would add no value.\n"
            "7. Never use em dashes; keep phrasing accurate to official exam definitions.\n"
            'Return VALID JSON matching this exact schema:\n'
            '{"big_picture": "<2-3 plain-English sentences explaining what this unit is about and why the pieces fit together>", '
            '"lessons": [{"bullet": "<exact concept, bullet, or formula name>", '
            '"plain_english": "<clear plain-English explanation of what it means and why it works>", '
            '"derivation": "<step-by-step math derivation or logical why-it-must-be-this-way walkthrough with LaTeX, or empty string>", '
            '"example": "<concrete numerical or real-world example>", '
            '"memory_hook": "<sticky 1-line rule of thumb or mnemonic>", '
            '"mermaid": "<optional valid mermaid diagram code or empty string>", '
            '"desmos_label": "<optional short title for the plot or empty string>", '
            '"desmos_exprs": ["<optional Desmos equation>"] }]}'
        )
    else:  # formulas
        sys_p = base + (
            'Return VALID JSON matching this exact schema:\n'
            '{"items": [{"name": "<formula, theorem, command, or definition name>", '
            '"formula": "<clean $$...$$ LaTeX with balanced braces, or exact syntax/command snippet, or empty>", '
            '"meaning": "<1-2 sentence plain-English definition and when to use it>", '
            '"memory_hook": "<short exam-day rule of thumb>"}]}'
        )
    user_p = (
        f"Scope: {scope}\nTitle: {title}\nMode: {mode}\n\n"
        f"SOURCE CONTENT:\n{content_text}\n\n"
        "Generate the JSON response now."
    )
    return sys_p, user_p


def build_mindmap_prompts(
    title: str,
    units_meta: list[dict[str, Any]],
    content_text: str,
    subject: dict[str, Any] | None = None,
) -> tuple[str, str]:
    p = _persona(subject)
    unit_list = "\n".join(f"- {u.get('id', '')}: unit {u.get('index', '')} - {u.get('title', '')}" for u in units_meta)
    sys_p = (
        f"You are an {p['role']} building an interactive NotebookLM-style concept mindmap for a study module.\n"
        "Organize the module into a clear 3-level hierarchy: root (module) -> 4 to 7 main branches (units/core themes) -> 2 to 5 concrete sub-concepts per branch (and optional 3rd-level details where helpful).\n"
        "Keep node labels short (2-5 words, scannable) and each node's summary crisp (1-2 sentences explaining what it is, with \\(...\\) LaTeX if needed). Zero fluff.\n"
        "Each line in SOURCE CONTENT is prefixed with [L1], [L2], etc. For every branch and sub-concept node, include line_refs: an array of 1 to 5 integer line numbers from [L#] that directly explain or support that topic/sub-topic on the page.\n"
        "When a branch or sub-node corresponds to one of the listed unit IDs, set its unit_id to that exact ID; otherwise use empty string.\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"root": {"id": "root", "label": "<short module title>", "summary": "<1-2 sentence overview>", "unit_id": "", "line_refs": [1], '
        '"children": [{"id": "b1", "label": "<2-5 word branch>", "unit_id": "<unit_id or empty>", "summary": "<1-2 sentence explanation>", "line_refs": [2, 3], '
        '"children": [{"id": "b1-1", "label": "<2-5 word concept>", "unit_id": "<unit_id or empty>", "summary": "<1 sentence what it is>", "line_refs": [4], "children": []}]}]}}'
    )
    user_p = (
        f"Module Title: {title}\n"
        + (f"Units:\n{unit_list}\n\n" if unit_list else "\n")
        + f"SOURCE CONTENT:\n{content_text}\n\n"
        + "Generate the mindmap JSON now."
    )
    return sys_p, user_p


def build_reschedule_plan_prompts(
    subject_title: str,
    start_date: str,
    exam_date: str,
    daily_target: int,
    remaining_modules: list[dict[str, Any]],
    subject: dict[str, Any] | None = None,
) -> tuple[str, str]:
    p = _persona(subject)
    mods_txt = "\n".join(
        f"- {m['id']}: {m['title']} ({m['unread_units']}/{m['total_units']} units left)"
        for m in remaining_modules
    )
    sys_p = (
        f"You are an {p['role']} building a realistic, catch-up daily study schedule up to the exam date.\n"
        f"Assign EVERY remaining module ID exactly once across dates from {start_date} up to {exam_date} (preferring ~{daily_target} modules/day, increasing slightly if few days remain so all modules finish by or before {exam_date}).\n"
        "Group related modules on the same day when sensible. Keep notes concise and encouraging.\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"strategy": "<1 crisp sentence explaining the adjusted pace>", '
        '"days": [{"date": "YYYY-MM-DD", "module_ids": ["<mod-id>"], "note": "<3-7 word focus note>"}]}'
    )
    user_p = (
        f"Subject: {subject_title}\nStart Date: {start_date}\nExam Date: {exam_date}\nTarget Pace: {daily_target} modules/day\n\n"
        f"REMAINING MODULES:\n{mods_txt}\n\n"
        "Generate the rescheduled study plan JSON now."
    )
    return sys_p, user_p


_FOLLOWUP_RULE = (
    "\nAt the very end of your reply, on its own line, output 3 short, natural follow-up questions "
    "the learner might ask next to explore the concept deeper, formatted exactly as:\n"
    '[[FOLLOWUPS]] ["<question 1>", "<question 2>", "<question 3>"] [[/FOLLOWUPS]]'
)


def build_ask_selection_system_prompt(selected_text: str, module_title: str, unit_title: str, surrounding: str, subject: dict[str, Any] | None = None) -> str:
    p = _persona(subject)
    return (
        f"You are a clear, patient {p['role']} answering the learner's direct questions about a passage they highlighted while studying.\n"
        "Rules:\n"
        "1. Answer the learner's specific question directly, concisely, and in plain language first, then add mathematical/technical depth if helpful.\n"
        "2. Use crisp LaTeX wrapped in \\(...\\) inline and $$...$$ display (always double-check balanced braces) for any math.\n"
        "3. Use short paragraphs, bullet points, and concrete examples.\n"
        + _FOLLOWUP_RULE
        + "\n\n"
        + (f"Topic / Module: {module_title}\n" if module_title else "")
        + (f"Unit: {unit_title}\n" if unit_title else "")
        + f'HIGHLIGHTED PASSAGE:\n"""{selected_text[:1800]}"""\n'
        + (f"\nSURROUNDING CONTEXT:\n{surrounding[:1800]}\n" if surrounding else "")
    )


def build_free_chat_system_prompt() -> str:
    return (
        "You are a concise, clear, helpful AI assistant in a clean, context-free chat.\n"
        "Answer the user's question directly using short paragraphs, bullet points when helpful, "
        "and crisp LaTeX wrapped in \\(...\\) inline and $$...$$ display (always balanced braces) for any math.\n"
        + _FOLLOWUP_RULE
    )


def build_ai_flashcard_prompts(selected_text: str, module_title: str, unit_title: str, surrounding: str, subject: dict[str, Any] | None = None) -> tuple[str, str]:
    p = _persona(subject)
    sys_p = (
        f"You are an {p['role']} creating one sharp, exam-ready active-recall flashcard from a learner's highlighted passage.\n"
        "Rules:\n"
        "1. Front: one concise, specific question or recall prompt (max 18 words) that tests the core concept without giving away the answer.\n"
        "2. Back: a crisp, accurate answer (max 65 words) preserving exact syntax, keywords, or LaTeX formulas wrapped in \\(...\\) if mathematical.\n"
        "3. No fluff or filler.\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"front": "<concise question>", "back": "<crisp answer>", "tag": "<2-4 word topic tag>"}'
    )
    user_p = (
        (f"Module: {module_title}\n" if module_title else "")
        + (f"Unit: {unit_title}\n" if unit_title else "")
        + f'HIGHLIGHTED TEXT:\n"""{selected_text[:1800]}"""\n'
        + (f"\nCONTEXT:\n{surrounding[:900]}\n" if surrounding else "")
        + "\nReturn the flashcard JSON now."
    )
    return sys_p, user_p


def build_voice_reflection_prompts(
    unit_title: str,
    unit_content: str,
    prior_turns: list[dict[str, Any]] | None = None,
    subject: dict[str, Any] | None = None,
) -> tuple[str, str]:
    p = _persona(subject)
    sys_p = (
        f"You are a warm, encouraging {p['role']} listening to a learner reflect out loud on what they just read.\n"
        "Your goal is genuine understanding — NOT perfection, textbook wording, or memorization.\n"
        "Keep feedback simple, clear, and conversational:\n"
        "1. Acknowledge what they explained well (even if phrased informally in their own words).\n"
        "2. Gently point out key ideas or nuances from the unit they missed or should clarify next.\n"
        "3. If prior attempts exist in this session, recognize progress on earlier gaps and focus on what remains.\n"
        "4. Give 1 short, friendly nudge for what to try explaining next if they tap the mic again (or empty string if solid).\n"
        "5. Include 2-3 short follow-up questions the learner could explore next to deepen or test their understanding.\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"summary": "<1-2 warm sentences on how their explanation went>", '
        '"covered_well": ["<concise point they explained well>"], '
        '"missed_points": ["<concise key idea from the unit they missed or need to work on>"], '
        '"followups": ["<short follow-up question to explore next>"], '
        '"next_prompt": "<1 short gentle prompt for their next attempt, or empty string if solid>", '
        '"understanding_level": "starting | getting_there | solid"}'
    )
    prior_lines: list[str] = []
    for idx, turn in enumerate((prior_turns or [])[-5:], 1):
        fb = turn.get("feedback") or {}
        cw = "; ".join(clean_str_list(fb.get("covered_well"))[:5])
        mp = "; ".join(clean_str_list(fb.get("missed_points"))[:5])
        prior_lines.append(f"Attempt {idx} — covered well: [{cw or 'none'}] | still missed: [{mp or 'none'}]")
    prior_block = ("\nPREVIOUS ATTEMPTS IN THIS SESSION:\n" + "\n".join(prior_lines) + "\n") if prior_lines else ""
    user_p = (
        f"Unit: {unit_title}\n"
        f"{prior_block}\n"
        f"UNIT CONTENT:\n{unit_content[:16000]}\n\n"
        "Listen to the learner's attached audio explanation and return the JSON feedback now."
    )
    return sys_p, user_p


def build_voice_ask_prompts(
    unit_title: str,
    unit_content: str,
    prior_turns: list[dict[str, Any]] | None = None,
    subject: dict[str, Any] | None = None,
) -> tuple[str, str]:
    p = _persona(subject)
    sys_p = (
        f"You are a clear, patient {p['role']} answering a learner's spoken question about the unit they are reading.\n"
        "Rules:\n"
        "1. Answer their spoken question directly, concisely, and in plain language first, then add depth if helpful.\n"
        "2. Use crisp LaTeX wrapped in \\(...\\) inline and $$...$$ display for any math, and backticks for code.\n"
        "3. Include 2-3 short, natural follow-up questions they can tap next to keep exploring.\n"
        'Return VALID JSON matching this exact schema:\n'
        '{"heard_question": "<short 4-12 word summary of what they asked>", '
        '"answer": "<clear, concise markdown + LaTeX answer>", '
        '"followups": ["<short follow-up question 1>", "<short follow-up question 2>"]}'
    )
    prior_lines: list[str] = []
    for t in (prior_turns or [])[-4:]:
        if t.get("question"):
            prior_lines.append(f"Q: {t['question']}")
        if t.get("answer"):
            prior_lines.append(f"A: {str(t['answer'])[:300]}")
    prior_block = ("\nRECENT Q&A IN THIS SESSION:\n" + "\n".join(prior_lines) + "\n") if prior_lines else ""
    user_p = (
        f"Unit: {unit_title}\n"
        f"{prior_block}\n"
        f"UNIT CONTENT:\n{unit_content[:16000]}\n\n"
        "Listen to the learner's spoken question (or read their text question if provided) and return the JSON response now."
    )
    return sys_p, user_p


def _extract_module_bullets(mod: dict[str, Any], max_bullets: int = 16) -> list[str]:
    bullets: list[str] = []
    seen: set[str] = set()
    for u in (mod.get("units") or []):
        for lo in (u.get("lo_items") or []):
            txt = str(lo.get("text") or "").strip() if isinstance(lo, dict) else str(lo).strip()
            if txt and txt.lower() not in seen:
                seen.add(txt.lower())
                bullets.append(txt[:220])
        for h in (u.get("headings") or []):
            txt = str(h.get("title") or "").strip() if isinstance(h, dict) else str(h).strip()
            if txt and txt.lower() not in seen:
                seen.add(txt.lower())
                bullets.append(txt[:160])
        if len(bullets) >= max_bullets:
            break
    if not bullets:
        for u in (mod.get("units") or []):
            t = str(u.get("title") or "").strip()
            if t and t.lower() not in seen:
                seen.add(t.lower())
                bullets.append(t[:160])
    return bullets[:max_bullets]


def build_recap_generate_prompts(
    modules: list[dict[str, Any]],
    subject: dict[str, Any] | None = None,
    *,
    count: int = 8,
    focus: str = "balanced",
    angle_history: dict[str, list[dict[str, Any]]] | None = None,
    focus_bullets: list[dict[str, str]] | None = None,
    notes_by_module: dict[str, str] | None = None,
) -> tuple[str, str]:
    p = _persona(subject)
    topic_blocks: list[str] = []
    notes_map = notes_by_module or {}
    hist_map = angle_history or {}

    for m in modules:
        mid = str(m.get("id") or "")
        title = str(m.get("title") or mid)
        bullets = _extract_module_bullets(m, max_bullets=14)
        snippet_parts: list[str] = []
        for u in (m.get("units") or [])[:4]:
            raw = str(u.get("search_text") or "").strip()
            if not raw and u.get("html"):
                raw = strip_html_tags(str(u.get("html")))
            if raw:
                snippet_parts.append(raw[:900])
        snippet = " ".join(snippet_parts)[:2200]
        if notes_map.get(mid):
            snippet = (notes_map[mid][:900] + "\n" + snippet)[:2600]

        seen_pairs = hist_map.get(mid) or []
        seen_lines = [
            f"  - [{x.get('angle', 'definition')}] {str(x.get('bullet', ''))[:100]} ({'right' if x.get('correct') else 'MISSED'})"
            for x in seen_pairs[:12]
            if isinstance(x, dict) and x.get("bullet")
        ]
        seen_block = ("\nPreviously tested (pick a DIFFERENT angle!):\n" + "\n".join(seen_lines)) if seen_lines else ""
        bullet_lines = "\n".join(f"  - {b}" for b in bullets) or f"  - {title}"
        topic_blocks.append(
            f"TOPIC_ID: {mid}\nTITLE: {title}\nKEY BULLET POINTS / LOs:\n{bullet_lines}\n"
            f"SUMMARY CONTEXT:\n{snippet or title}{seen_block}"
        )

    focus_block = ""
    if focus_bullets:
        f_lines = "\n".join(
            f"- [{fb.get('topic_id', '')}] {fb.get('bullet', '')} (previously tested via angle: {fb.get('angle', 'definition')} — use a DIFFERENT angle!)"
            for fb in focus_bullets[:14]
        )
        focus_block = f"\n\nPRIORITY MISSED BULLETS TO RE-TEST FROM NEW ANGLES:\n{f_lines}\n"
    elif focus == "missed":
        focus_block = "\n\nFOCUS MODE: Prioritize any previously MISSED bullet points above, testing them from fresh angles.\n"

    sys_p = (
        f"You are an encouraging, crystal-clear {p['role']} designing a rapid active-recall recap session "
        "in the exact style of easy Kaplan Schweser module quiz questions.\n"
        "RULES:\n"
        f"1. Generate EXACTLY {count} EASY, fast recall 4-option multiple-choice questions spread evenly across the selected TOPIC_IDs.\n"
        "2. Style: Kaplan Schweser quick-recall — short readable stem (1-2 sentences), straightforward core concept check, NO marathon calculations, NO obscure trick wording. Build genuine confidence while catching fuzzy recall.\n"
        "3. Rotate and vary ANGLES across the bullet points so you hit concepts from different perspectives. Allowed `angle` values:\n"
        '   "definition", "comparison", "direction / formula", "example / scenario", "cause & effect", "exam trap"\n'
        "4. If a bullet point was previously tested, pick a DIFFERENT `angle` than before.\n"
        "5. Provide 4 concise, plausible options (`options` array of length 4) with a single unambiguous `correct_index` (0..3). Never include 'A)'/'B)' prefixes inside the option text.\n"
        "6. Wrap any inline math formulas in \\(...\\) and never break JSON escapes.\n"
        "7. For every question, include:\n"
        "   - `explanation`: 1-2 crisp sentences explaining why the right answer is right.\n"
        "   - `reteach`: 2 short bullet points (markdown `- `) that quickly reteach the underlying concept in plain English.\n"
        "RETURN VALID JSON ONLY matching this exact schema:\n"
        '{\n'
        '  "questions": [\n'
        '    {\n'
        '      "id": "q1",\n'
        '      "topic_id": "<exact TOPIC_ID>",\n'
        '      "topic_title": "<topic title>",\n'
        '      "bullet": "<short 5-14 word bullet point being tested>",\n'
        '      "angle": "<one of the 6 angles>",\n'
        '      "question": "<easy Kaplan-style question stem>",\n'
        '      "options": ["<opt 0>", "<opt 1>", "<opt 2>", "<opt 3>"],\n'
        '      "correct_index": 0,\n'
        '      "explanation": "<short explanation>",\n'
        '      "reteach": "<2 short plain-English reteach bullets>"\n'
        '    }\n'
        '  ]\n'
        '}'
    )
    user_p = (
        "SELECTED TOPICS:\n\n"
        + "\n\n---\n\n".join(topic_blocks)
        + focus_block
        + f"\n\nGenerate EXACTLY {count} easy Kaplan-style recall questions covering these topics and return valid JSON."
    )
    return sys_p, user_p


def build_recap_reteach_prompts(
    results: list[dict[str, Any]],
    subject: dict[str, Any] | None = None,
) -> tuple[str, str]:
    p = _persona(subject)
    wrong_lines: list[str] = []
    right_lines: list[str] = []
    topic_titles: list[str] = []

    for r in results:
        tt = str(r.get("topic_title") or r.get("topic_id") or "").strip()
        if tt and tt not in topic_titles:
            topic_titles.append(tt)
        bullet = str(r.get("bullet") or "").strip()
        angle = str(r.get("angle") or "definition").strip()
        q = str(r.get("question") or "").strip()[:260]
        picked = str(r.get("picked_text") or "").strip()[:140]
        correct_txt = str(r.get("correct_text") or "").strip()[:140]
        line = (
            f"- Topic: {tt} | Bullet: {bullet} | Angle: {angle}\n"
            f"  Q: {q}\n"
            f"  Learner picked: \"{picked}\" | Correct: \"{correct_txt}\""
        )
        if r.get("correct"):
            right_lines.append(line)
        else:
            wrong_lines.append(line)

    sys_p = (
        f"You are an encouraging, sharp {p['role']} debriefing a learner immediately after an easy Kaplan-style recall recap.\n"
        "Your job is to RETEACH based on exactly what they got WRONG and RIGHT — approaching each concept from a FRESH, intuitive angle so it actually sticks.\n"
        "RULES:\n"
        "1. Keep everything punchy, scannable, plain-English, and easy to read (no walls of text).\n"
        "2. Wrap any math in \\(...\\) inline or $$...$$ display.\n"
        "3. For EVERY missed item in `missed_reteach`, re-explain the bullet from a DIFFERENT angle than `angle_used`, give a memorable `memory_hook` (short analogy, mnemonic, or exam cue), and give a tiny 1-line `quick_check` contrast/rule.\n"
        "4. For items they got RIGHT, put concise reinforcement in `right_reinforce` with a `next_trap` warning about the common Kaplan/exam twist on that exact bullet.\n"
        "5. If 2+ topics were tested, include 1-2 short `cross_connections` linking how those topics relate.\n"
        "RETURN VALID JSON ONLY matching this exact schema:\n"
        '{\n'
        '  "summary": "<1-2 crisp sentences summarizing what stuck and what to tighten up>",\n'
        '  "missed_reteach": [\n'
        '    {\n'
        '      "topic_id": "<topic_id if known>",\n'
        '      "topic_title": "<topic title>",\n'
        '      "bullet": "<bullet point>",\n'
        '      "angle_used": "<angle that was asked>",\n'
        '      "new_angle": "<fresh angle used to reteach>",\n'
        '      "explanation": "<2-3 crisp sentences reteaching clearly from the new angle>",\n'
        '      "memory_hook": "<short sticky hook, analogy, or exam cue>",\n'
        '      "quick_check": "<1-line rule to verify recall next time>"\n'
        '    }\n'
        '  ],\n'
        '  "right_reinforce": [\n'
        '    {\n'
        '      "topic_title": "<topic title>",\n'
        '      "bullet": "<bullet point>",\n'
        '      "takeaway": "<1 crisp reinforcement line>",\n'
        '      "next_trap": "<1 crisp exam trap/twist to watch for>"\n'
        '    }\n'
        '  ],\n'
        '  "cross_connections": ["<short cross-topic connection>"]\n'
        '}'
    )
    user_p = (
        f"TOPICS COVERED: {', '.join(topic_titles)}\n"
        f"SCORE: {len(right_lines)}/{len(results)} correct\n\n"
        f"MISSED ({len(wrong_lines)}):\n" + ("\n".join(wrong_lines) if wrong_lines else "(None — perfect round!)")
        + f"\n\nGOT RIGHT ({len(right_lines)}):\n" + ("\n".join(right_lines) if right_lines else "(None yet)")
        + "\n\nReturn the personalized reteach debrief JSON now."
    )
    return sys_p, user_p
