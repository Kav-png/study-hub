"""Handlers for all subject-scoped /api/<slug>/gemini/* and shared /api/gemini/test endpoints."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from http import HTTPStatus
from typing import Any

from core.backend.config import ApiError, get_model_cost_info, load_config, require_api_key, resolve_cheapest_model, utc_now
from core.backend.gemini import call_gemini_api, call_gemini_json, call_gemini_tts, load_conversations, upsert_conversation
from core.backend.progress import _record_assessment_in_place, _s, compute_bullet_retention, load_progress, parse_feedback_payload, update_progress
from core.backend.prompts import (
    _is_near_duplicate, build_ai_flashcard_prompts, build_ask_selection_system_prompt, build_checklist_mcq_prompts,
    build_explain_prompts, build_flashcard_draft_prompts, build_free_chat_system_prompt, build_grader_prompt, build_mcq_grader_prompt,
    build_mindmap_prompts, build_practice_prompts, build_proof_grader_prompt, build_quick_learn_prompts,
    build_recap_generate_prompts, build_recap_reteach_prompts,
    build_reschedule_plan_prompts, build_study_note_prompts, build_textbook_prompts, build_tutor_prompt,
    build_unit_checklist_prompts, build_unit_mcq_prompts, build_video_note_prompts, build_voice_ask_prompts, build_voice_reflection_prompts,
    clean_str_list, extract_structured_paragraphs, gather_item_context, require_item, require_unit, strip_html_tags,
)


def _user_msg(text: str) -> list[dict[str, Any]]:
    return [{"role": "user", "parts": [{"text": text}]}]


def _ask_json(api_key: str, sys_p: str, user_p: str, *, action: str, subject: str = "", item_id: str = "", item_title: str = "", temp: float = 0.4, err: str = "gemini request failed", model_override: str = "") -> tuple[dict[str, Any], str]:
    model = model_override or load_config()["model"]
    return call_gemini_json(error_prefix=err, api_key=api_key, model=model, system_instruction=sys_p, contents=_user_msg(user_p), temperature=temp, action=action, subject=subject, item_id=item_id, item_title=item_title), model


def _gather_user_sources_text(prog: dict[str, Any], item_id: str, max_chars: int = 14000) -> str:
    parts: list[str] = []
    sources = [s for s in ((prog.get("source_materials") or {}).get(item_id) or []) if isinstance(s, dict) and s.get("enabled", True)]
    used = 0
    for src in sources:
        title = str(src.get("title") or "uploaded material").strip()
        content = str(src.get("content") or "").strip()
        if not content:
            continue
        block = f"### {title}\n{content}"
        if used + len(block) > max_chars:
            remain = max(0, max_chars - used)
            if remain > 120:
                parts.append(block[:remain])
            break
        parts.append(block)
        used += len(block) + 2
    personal_note = str((prog.get("notes") or {}).get(item_id) or "").strip()
    if personal_note and used < max_chars:
        note_block = f"### Personal Notes\n{personal_note[:max(0, max_chars - used)]}"
        parts.append(note_block)
    return "\n\n".join(parts)


def _gather_item_error_log_text(prog: dict[str, Any], item_id: str, max_items: int = 10) -> str:
    entries = [e for e in (prog.get("error_log") or []) if isinstance(e, dict) and not e.get("resolved")]
    matched = [e for e in entries if e.get("module_id") == item_id]
    if len(matched) < 3:
        matched.extend(e for e in entries if e.get("module_id") != item_id)
    lines = []
    for e in matched[:max_items]:
        topic = f"[{e.get('topic')}] " if e.get("topic") else ""
        lines.append(f"- {topic}Trap: {e.get('trap', '')} | Fix: {e.get('fix', '')}")
    return "\n".join(lines)


def handle_chat(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key("No GEMINI_API_KEY configured. Open Settings to add your Gemini API key, or use the Copy Prompt tab.")
    short = str(ctx.manifest.get("short_name") or ctx.slug)
    item_id, user_msg = _s(body, "item_id"), _s(body, "message") or f"Start my interactive {short} mastery review for this topic. Ask me Question 1 now."
    kind, item = require_item(ctx.curriculum, item_id)
    prog_now = load_progress(ctx.progress_path)
    history = [] if bool(body.get("reset")) else list(prog_now["chats"].get(item_id) or [])
    history.append({"role": "user", "text": user_msg, "ts": utc_now()})
    contents = [{"role": "model" if t["role"] == "model" else "user", "parts": [{"text": t["text"]}]} for t in history[-20:]]
    sys_prompt = build_tutor_prompt(ctx.curriculum, kind, item, ctx.manifest)
    if user_src := _gather_user_sources_text(prog_now, item_id, max_chars=8000):
        sys_prompt += f"\n\nLearner Uploaded/Pasted Reference Notes:\n{user_src}"
    try:
        reply = call_gemini_api(
            api_key=api_key, model=load_config()["model"], system_instruction=sys_prompt,
            contents=contents, json_mode=False, temperature=0.5, action="chat", subject=ctx.slug, item_id=item_id, item_title=item["title"],
        )
    except RuntimeError as exc:
        raise ApiError(HTTPStatus.BAD_GATEWAY, str(exc)) from exc
    history.append({"role": "model", "text": reply, "ts": utc_now()})
    update_progress(ctx.progress_path, lambda p: p["chats"].__setitem__(item_id, history))
    return {"reply": reply, "chat_history": history}


def handle_grade(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key("No GEMINI_API_KEY configured. Open Settings to add your key, or use the Copy Prompt tab.")
    item_id = _s(body, "item_id")
    kind, item = require_item(ctx.curriculum, item_id)
    prog = load_progress(ctx.progress_path)
    chat, drafts, extra = prog["chats"].get(item_id) or [], prog["draft_answers"].get(item_id) or {}, _s(body, "extra_answers")

    evidence: list[str] = []
    if chat:
        evidence.append("### Interactive Review Transcript\n" + "\n".join(f"{'LEARNER' if t['role'] == 'user' else 'COACH'}: {t['text']}" for t in chat[-24:]))
    qs = item.get("study_questions") or []
    answered = [
        f"Q: {qs[q_i] if 0 <= (q_i := int(i) if i.isdigit() else -1) < len(qs) else f'Question {i}'}\nA: {a.strip()}"
        for i, a in sorted(drafts.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 999) if a.strip()
    ]
    if answered:
        evidence.append("### Learner Written Self-Check Answers\n" + "\n\n".join(answered))
    if extra:
        evidence.append(f"### Additional Learner Explanation\n{extra}")
    if not evidence:
        raise ApiError(HTTPStatus.BAD_REQUEST, "No answers to grade yet! Answer at least one question in the Gemini Tutor chat or Self-Check section first.")

    try:
        raw = call_gemini_api(
            api_key=api_key, model=load_config()["model"], system_instruction=build_grader_prompt(ctx.curriculum, kind, item, ctx.manifest),
            contents=_user_msg("\n\n".join(evidence) + "\n\nGrade the learner out of 100 and return the JSON object."),
            json_mode=True, temperature=0.2, action="grade", subject=ctx.slug, item_id=item_id, item_title=item["title"],
        )
        parsed_fb = parse_feedback_payload(raw)
    except (RuntimeError, ValueError) as exc:
        raise ApiError(HTTPStatus.BAD_GATEWAY, str(exc)) from exc
    prog_out, entry = update_progress(ctx.progress_path, lambda p: _record_assessment_in_place(p, item_id, parsed_fb, "gemini_api"))
    return {"assessment": entry, "progress": prog_out}


def handle_generate_practice(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    item_id, mode = _s(body, "item_id"), _s(body, "mode", "mcq").lower()
    count, replace = max(3, min(15, int(body.get("count") or 6))), bool(body.get("replace"))
    style = _s(body, "style", "exam_mix").lower()
    if style not in ("exam_mix", "calculation", "conceptual", "formulas"):
        style = "exam_mix"
    difficulty = _s(body, "difficulty", "mixed").lower()
    if difficulty not in ("mixed", "foundation", "applied", "exam-hard"):
        difficulty = "mixed"
    source_scope = _s(body, "source_scope", "all").lower()
    if source_scope not in ("all", "sources_only", "curriculum_only"):
        source_scope = "all"
    focus_prompt = _s(body, "focus_prompt")[:400]
    include_error_log = bool(body.get("include_error_log"))

    kind, item = require_item(ctx.curriculum, item_id)
    prog_now = load_progress(ctx.progress_path)
    skills, context_text = gather_item_context(ctx.curriculum, kind, item)
    user_src = "" if source_scope == "curriculum_only" else _gather_user_sources_text(prog_now, item_id, max_chars=14000)
    if source_scope == "sources_only" and not user_src.strip():
        raise ApiError(HTTPStatus.BAD_REQUEST, "upload or paste study material first, or switch source scope to 'my notes + LOs'.")

    error_log_text = _gather_item_error_log_text(prog_now, item_id) if include_error_log else ""
    existing_custom = list((prog_now.get("custom_mcqs") or {}).get(item_id) or [])
    existing_stems = [
        s for s in (
            [_s(q, "question") for q in (item.get("quiz_questions") or [])]
            + ([_s(q, "question") for q in existing_custom] if not replace else [])
        ) if s
    ]

    sys_p, user_p = build_practice_prompts(
        mode, item, skills, context_text, count, ctx.manifest,
        style=style,
        difficulty=difficulty,
        focus_prompt=focus_prompt,
        existing_stems=existing_stems,
        user_sources_text=user_src,
        source_scope=source_scope,
        error_log_text=error_log_text,
    )
    ts_tag = datetime.now(timezone.utc).strftime("%H%M%S")
    default_skill = str(ctx.manifest.get("short_name") or ctx.slug)

    if mode == "flashcards":
        parsed, _ = _ask_json(api_key, sys_p, user_p, action="generate_flashcards", subject=ctx.slug, item_id=item_id, item_title=item["title"], temp=0.5, err="failed to generate flashcards")
        added = [{"id": f"gfc-{item_id}-{ts_tag}-{i}", "front": f, "back": b, "tag": _s(c, "tag", "gemini"), "generated": True} for i, c in enumerate(parsed.get("flashcards") or [], 1) if (f := _s(c, "front")) and (b := _s(c, "back"))]
        prog, _ = update_progress(ctx.progress_path, lambda p: p["custom_flashcards"].__setitem__(item_id, (([] if replace else list(p["custom_flashcards"].get(item_id) or [])) + added)[-120:]))
        return {"added": added, "progress": prog}

    parsed, _ = _ask_json(api_key, sys_p, user_p, action="generate_mcq", subject=ctx.slug, item_id=item_id, item_title=item["title"], temp=0.45, err="failed to generate mcqs")
    seen_stems = list(existing_stems)
    added_qs: list[dict[str, Any]] = []
    for i, q in enumerate(parsed.get("questions") or [], 1):
        stem = _s(q, "question")
        ch = clean_str_list(q.get("choices"))
        if not stem or len(ch) < 3:
            continue
        if _is_near_duplicate(stem, seen_stems):
            continue
        seen_stems.append(stem)
        q_diff = d if (d := _s(q, "difficulty", difficulty if difficulty != "mixed" else "applied").lower()) in ("foundation", "applied", "exam-hard") else "applied"
        added_qs.append({
            "id": f"gmcq-{item_id}-{ts_tag}-{i}",
            "question": stem,
            "choices": ch[:4],
            "correct_index": max(0, min(len(ch) - 1, int(q.get("correct_index") or 0))),
            "difficulty": q_diff,
            "style": style,
            "from_sources": bool(user_src),
            "explanation": _s(q, "explanation"),
            "skill": _s(q, "skill", default_skill),
        })
    if not added_qs:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "gemini returned only duplicate or invalid questions — try adjusting your focus or generating again.")
    prog, _ = update_progress(ctx.progress_path, lambda p: p["custom_mcqs"].__setitem__(item_id, (([] if replace else list(p["custom_mcqs"].get(item_id) or [])) + added_qs)[-60:]))
    return {"added": added_qs, "progress": prog}


def _gather_module_checklist_points(
    ctx: Any, prog: dict[str, Any], kind: str, item: dict[str, Any], *, focus: str = "all"
) -> list[dict[str, Any]]:
    unit_checklists = prog.get("unit_checklists") or {}
    now_dt = datetime.now(timezone.utc)
    if kind == "objective":
        units = [u for m in (item.get("linked_modules") or []) for u in (m.get("units") or [])]
    else:
        units = list(item.get("units") or [])

    pts: list[dict[str, Any]] = []
    for u in units:
        uid = u.get("id") or ""
        cl = unit_checklists.get(uid) or {}
        for pt in (cl.get("points") or []):
            if not isinstance(pt, dict) or not _s(pt, "text"):
                continue
            ret = compute_bullet_retention(pt, now_dt=now_dt)
            pts.append({
                "id": pt.get("id") or "",
                "text": _s(pt, "text"),
                "objective": _s(pt, "objective") or _s(u, "title"),
                "status": _s(pt, "status", "untested"),
                "decay": int(ret.get("decay") or 0),
            })

    if not pts:
        for u in units:
            utitle = _s(u, "title")
            for lo in (u.get("lo_items") or []):
                txt = _s(lo, "text") if isinstance(lo, dict) else str(lo or "").strip()
                if txt:
                    pts.append({"id": "", "text": txt, "objective": utitle, "status": "lo", "decay": 0})
        return pts

    if focus == "untested_and_weak":
        priority = [
            p for p in pts
            if p["status"] in ("untested", "incorrect") or (p["status"] == "correct" and p["decay"] >= 5)
        ]
        return priority or pts
    return pts


def _gather_existing_flashcard_fronts(ctx: Any, prog: dict[str, Any], item_id: str) -> list[str]:
    fronts: list[str] = []
    for c in ((prog.get("custom_flashcards") or {}).get(item_id) or []):
        if isinstance(c, dict) and (f := _s(c, "front")):
            fronts.append(f)
    for p in ((ctx.study_notes or {}).get("paths") or []):
        for m in (p.get("modules") or []):
            if m.get("module_id") == item_id or item_id in (m.get("objective_ids") or []):
                for c in (m.get("flashcards") or []):
                    if isinstance(c, dict) and (f := _s(c, "front")):
                        fronts.append(f)
    return fronts


def handle_draft_flashcards(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    item_id = _s(body, "item_id")
    if not item_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id is required")
    kind, item = require_item(ctx.curriculum, item_id)
    count = max(3, min(20, int(body.get("count") or 8)))
    style = s if (s := _s(body, "style", "high_yield").lower()) in ("high_yield", "checklist_coverage", "formulas", "traps") else "high_yield"
    source_scope = sc if (sc := _s(body, "source_scope", "checklist_and_notes").lower()) in ("checklist_and_notes", "checklist_only", "notes_only") else "checklist_and_notes"
    checklist_focus = cf if (cf := _s(body, "checklist_focus", "all").lower()) in ("all", "untested_and_weak") else "all"
    focus_prompt = _s(body, "focus_prompt")[:400]
    include_error_log = bool(body.get("include_error_log", True))

    prog_now = load_progress(ctx.progress_path)
    skills, context_text = gather_item_context(ctx.curriculum, kind, item)
    cl_pts = [] if source_scope == "notes_only" else _gather_module_checklist_points(ctx, prog_now, kind, item, focus=checklist_focus)
    user_src = "" if source_scope == "checklist_only" else _gather_user_sources_text(prog_now, item_id, max_chars=14000)
    if source_scope == "notes_only" and not user_src.strip():
        raise ApiError(HTTPStatus.BAD_REQUEST, "upload or paste study notes first, or switch source to 'checklist + my notes'.")

    err_txt = _gather_item_error_log_text(prog_now, item_id) if include_error_log else ""
    existing_fronts = _gather_existing_flashcard_fronts(ctx, prog_now, item_id)

    sys_p, user_p = build_flashcard_draft_prompts(
        item, cl_pts, skills, context_text, count, ctx.manifest,
        style=style,
        source_scope=source_scope,
        user_sources_text=user_src,
        error_log_text=err_txt,
        focus_prompt=focus_prompt,
        existing_fronts=existing_fronts,
    )
    parsed, model = _ask_json(
        api_key, sys_p, user_p, action="draft_flashcards", subject=ctx.slug,
        item_id=item_id, item_title=item["title"], temp=0.35, err="failed to draft flashcards",
    )

    seen_fronts = list(existing_fronts)
    drafts: list[dict[str, Any]] = []
    skipped = 0
    ts_tag = datetime.now(timezone.utc).strftime("%H%M%S")
    for idx, c in enumerate(parsed.get("flashcards") or [], 1):
        front, back = _s(c, "front")[:600], _s(c, "back")[:1500]
        if not front or not back:
            continue
        if _is_near_duplicate(front, seen_fronts):
            skipped += 1
            continue
        seen_fronts.append(front)
        ctype = ct if (ct := _s(c, "card_type", "concept").lower()) in ("concept", "formula", "trap", "compare") else "concept"
        drafts.append({
            "id": f"dfc-{item_id}-{ts_tag}-{idx}",
            "front": front,
            "back": back,
            "tag": _s(c, "tag", "concept")[:60],
            "card_type": ctype,
            "source_ref": _s(c, "source_ref")[:160],
        })

    if not drafts:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "gemini returned only duplicate or empty flashcards — try adjusting your focus.")

    return {
        "drafts": drafts,
        "meta": {
            "checklist_points_used": len(cl_pts),
            "user_sources_used": bool(user_src),
            "error_log_used": bool(err_txt),
            "skipped_duplicates": skipped,
            "model": model,
        },
    }


def handle_grade_mcqs(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    item_id, responses = _s(body, "item_id"), body.get("responses") or []
    if not item_id or not responses:
        raise ApiError(HTTPStatus.BAD_REQUEST, "select answers for the questions first.")
    kind, item = require_item(ctx.curriculum, item_id)
    _, context_text = gather_item_context(ctx.curriculum, kind, item)
    parsed, _ = _ask_json(api_key, build_mcq_grader_prompt(ctx.manifest), json.dumps({"topic": item["title"], "reference_excerpts": context_text[:3000], "questions": responses}, ensure_ascii=False), action="grade_mcqs", subject=ctx.slug, item_id=item_id, item_title=item["title"], temp=0.1, err="failed to grade mcqs")

    results_raw = parsed.get("results") or []
    res_by_idx = {int(r.get("q_index", -1)): r for r in results_raw}
    correct, detailed, official = 0, [], {}
    for pos, resp in enumerate(responses):
        q_idx, selected = int(resp.get("q_index", pos)), resp.get("selected_index")
        r = res_by_idx.get(q_idx) or (results_raw[pos] if pos < len(results_raw) else {})
        c_idx, expl = int(r.get("correct_index", 0)), _s(r, "explanation")
        is_ok = selected is not None and int(selected) == c_idx
        correct += int(is_ok)
        if resp.get("is_official"):
            official[str(q_idx)] = {"correct_index": c_idx, "explanation": expl}
        detailed.append({"q_index": q_idx, "correct_index": c_idx, "selected_index": selected, "is_correct": is_ok, "explanation": expl})

    score = int(round((correct / max(1, len(responses))) * 100))
    fb = {
        "score": score, "summary": _s(parsed, "summary") or f"scored {correct}/{len(responses)} ({score}/100) on multiple-choice quiz.",
        "strengths": clean_str_list(parsed.get("strengths")), "gaps": clean_str_list(parsed.get("gaps")), "next_steps": clean_str_list(parsed.get("next_steps")),
    }
    def persist(p: dict[str, Any]) -> dict[str, Any]:
        p["mcq_keys"][item_id] = {**(p["mcq_keys"].get(item_id) or {}), **official}
        return _record_assessment_in_place(p, item_id, fb, "mcq_quiz")
    prog, entry = update_progress(ctx.progress_path, persist)
    return {"score": score, "correct": correct, "total": len(responses), "results": detailed, "assessment": entry, "progress": prog}


def select_priority_points(
    pool: list[dict[str, Any]], count: int, focus: str = "auto", now_dt: datetime | None = None
) -> list[dict[str, Any]]:
    """Select up to `count` checklist points prioritized by: Untested -> Incorrect -> Lowest-Retention Decayed."""
    now = now_dt or datetime.now(timezone.utc)
    untested: list[dict[str, Any]] = []
    incorrect: list[dict[str, Any]] = []
    correct_pool: list[dict[str, Any]] = []

    for pt in pool:
        ret = compute_bullet_retention(pt, now_dt=now)
        enriched = {**pt, "retention": ret}
        st = str(pt.get("status") or "untested")
        if st == "incorrect":
            incorrect.append({**enriched, "priority_reason": "incorrect"})
        elif st == "correct":
            correct_pool.append({**enriched, "priority_reason": "decayed"})
        else:
            untested.append({**enriched, "priority_reason": "untested"})

    incorrect.sort(key=lambda x: (-int(x.get("wrong_count") or 0), str(x.get("last_tested_at") or "")))
    correct_pool.sort(key=lambda x: (int(x["retention"].get("effective_score") or 0), str(x.get("last_recalled_at") or "")))

    f = (focus or "auto").lower()
    if f == "untested":
        if not untested:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no untested checklist points remaining — switch focus to auto or decayed.")
        return untested[:count]
    if f == "incorrect":
        if not incorrect:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no incorrect points right now — switch focus to auto or decayed.")
        return incorrect[:count]
    if f == "decayed":
        if not correct_pool:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no previously answered correct points to refresh yet — test untested points first.")
        return correct_pool[:count]

    ordered = [*untested, *incorrect, *correct_pool]
    return ordered[:count]


_NON_CONTENT_UNIT_TITLES = frozenset({"introduction", "summary"})


def _is_eligible_content_unit(u: dict[str, Any]) -> bool:
    if u.get("is_quiz") or u.get("is_exercise"):
        return False
    return str(u.get("title") or "").strip().lower() not in _NON_CONTENT_UNIT_TITLES


def _generate_and_save_unit_checklist(
    ctx: Any, api_key: str, mod: dict[str, Any], unit: dict[str, Any], *, force: bool = False
) -> tuple[dict[str, Any], dict[str, Any]]:
    unit_id = unit["id"]
    prog_now = load_progress(ctx.progress_path)
    existing = (prog_now.get("unit_checklists") or {}).get(unit_id)
    if existing and existing.get("points") and not force:
        return existing, prog_now

    sys_p, user_p = build_unit_checklist_prompts(ctx.curriculum, mod, unit, ctx.manifest)
    parsed, model = _ask_json(
        api_key, sys_p, user_p, action="unit_checklist", subject=ctx.slug,
        item_id=mod["id"], item_title=f"{mod['title']} · u{unit['index']} checklist"[:120],
        temp=0.25, err="failed to generate unit learning-objective checklist",
    )
    raw_pts = parsed.get("points") or []
    ts = utc_now()
    points: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_pts, 1):
        txt = _s(item, "text") if isinstance(item, dict) else str(item or "").strip()
        if not txt:
            continue
        obj = _s(item, "objective") if isinstance(item, dict) else ""
        points.append({
            "id": f"pt-{unit_id}-{idx:02d}",
            "index": len(points) + 1,
            "text": txt[:420],
            "objective": obj[:120] or unit["title"][:120],
            "status": "untested",
            "right_count": 0,
            "wrong_count": 0,
            "stability_days": 4.0,
        })
    if not points:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "gemini returned an empty checklist — try again.")

    entry = {
        "unit_id": unit_id,
        "module_id": mod["id"],
        "unit_title": unit["title"],
        "points": points,
        "model": model,
        "updated_at": ts,
    }
    prog_out = update_progress(ctx.progress_path, lambda p: p["unit_checklists"].__setitem__(unit_id, entry))[0]
    return entry, prog_out


def handle_unit_checklist(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    module_id, unit_id, force = _s(body, "module_id"), _s(body, "unit_id"), bool(body.get("force", True))
    mod, unit = require_unit(ctx.curriculum, module_id, unit_id)
    if not _is_eligible_content_unit(unit):
        raise ApiError(HTTPStatus.BAD_REQUEST, "checklists are skipped for intro, summary, exercise, and assessment units.")
    entry, prog = _generate_and_save_unit_checklist(ctx, api_key, mod, unit, force=force)
    return {"checklist": entry, "progress": prog}


def handle_module_checklist(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    module_id, force = _s(body, "module_id"), bool(body.get("force", False))
    mod = next((m for m in (ctx.curriculum.get("modules") or []) if m["id"] == module_id), None)
    if not mod:
        raise ApiError(HTTPStatus.NOT_FOUND, f"unknown module: {module_id}")
    eligible = [u for u in (mod.get("units") or []) if _is_eligible_content_unit(u)]
    if not eligible:
        raise ApiError(HTTPStatus.BAD_REQUEST, "no content units found in this module.")

    built_units = 0
    prog_out = load_progress(ctx.progress_path)
    for u in eligible:
        existing = (prog_out.get("unit_checklists") or {}).get(u["id"])
        if existing and existing.get("points") and not force:
            continue
        _entry, prog_out = _generate_and_save_unit_checklist(ctx, api_key, mod, u, force=force)
        built_units += 1

    total_points = sum(len(((prog_out.get("unit_checklists") or {}).get(u["id"]) or {}).get("points") or []) for u in eligible)
    return {"built_units": built_units, "eligible_units": len(eligible), "total_points": total_points, "progress": prog_out}


def _parse_mcq_batch(
    raw_questions: list[Any], target_points: list[dict[str, Any]], seen_stems: list[str],
    default_unit_id: str, default_unit_title: str, default_unit_index: int | None,
    id_prefix: str, batch_id: str, ts: str,
) -> tuple[list[dict[str, Any]], int, dict[str, int]]:
    pt_by_id = {pt["id"]: pt for pt in target_points}
    new_qs: list[dict[str, Any]] = []
    skipped = 0
    diff_counts: dict[str, int] = {}

    for idx, q in enumerate(raw_questions or [], 1):
        stem, choices = _s(q, "question"), clean_str_list(q.get("choices"))
        if not stem or len(choices) < 3:
            continue
        if _is_near_duplicate(stem, seen_stems):
            skipped += 1
            continue
        seen_stems.append(stem)
        pid = _s(q, "point_id")
        matched_pt = pt_by_id.get(pid) or (target_points[idx - 1] if (idx - 1) < len(target_points) else None)
        diff = d if (d := _s(q, "difficulty", "applied").lower()) in ("foundation", "applied", "exam-hard") else "applied"
        diff_counts[diff] = diff_counts.get(diff, 0) + 1
        new_qs.append({
            "id": f"{id_prefix}-{batch_id}-{idx}",
            "question": stem,
            "choices": choices[:4],
            "correct_index": max(0, min(len(choices) - 1, int(q.get("correct_index") or 0))),
            "difficulty": diff,
            "concept_tag": (_s(q, "concept_tag") or (matched_pt.get("objective") if matched_pt else "") or default_unit_title)[:60],
            "point_id": matched_pt["id"] if matched_pt else "",
            "point_text": matched_pt["text"] if matched_pt else "",
            "priority_reason": matched_pt.get("priority_reason", "untested") if matched_pt else "untested",
            "unit_id": (matched_pt.get("unit_id") if matched_pt else "") or default_unit_id,
            "unit_index": (matched_pt.get("unit_index") if matched_pt else None) or default_unit_index,
            "unit_title": (matched_pt.get("unit_title") if matched_pt else "") or default_unit_title,
            "explanation": _s(q, "explanation"),
            "batch_id": batch_id,
            "created_at": ts,
        })
    return new_qs, skipped, diff_counts


def handle_generate_unit_mcqs(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    module_id, unit_id = _s(body, "module_id"), _s(body, "unit_id")
    mode = m if (m := _s(body, "mode", "replace").lower()) in ("replace", "append") else "replace"
    focus = f if (f := _s(body, "focus", "auto").lower()) in ("auto", "untested", "incorrect", "decayed") else "auto"
    difficulty = d if (d := _s(body, "difficulty", "balanced").lower()) in ("easy", "balanced", "kaplan", "exam-hard") else "balanced"
    mod, unit = require_unit(ctx.curriculum, module_id, unit_id)

    checklist, prog_now = _generate_and_save_unit_checklist(ctx, api_key, mod, unit, force=False)
    pts = [{**pt, "unit_id": unit_id, "unit_index": unit.get("index"), "unit_title": unit.get("title")} for pt in (checklist.get("points") or [])]

    max_batch = 20 if difficulty == "easy" else 12
    raw_count = body.get("count")
    if str(raw_count or "").lower() in ("all", "entire"):
        if difficulty == "easy":
            count = max(2, min(max_batch, len(pts) or 8))
        else:
            remaining = sum(1 for pt in pts if pt.get("status") in ("untested", "incorrect"))
            count = max(2, min(max_batch, remaining if remaining > 0 else len(pts)))
    else:
        count = max(1, min(max_batch, int(raw_count or 5)))

    target_points = select_priority_points(pts, count, focus=focus)
    uq_snap = dict((prog_now.get("unit_quizzes") or {}).get(unit_id) or {})
    prior = list(dict.fromkeys(
        s for s in ([_s(q, "question") for q in (uq_snap.get("active_questions") or [])] + [s.strip() for s in (uq_snap.get("retired_stems") or [])] + [_s(q, "question") for q in (mod.get("quiz_questions") or [])]) if s
    ))
    sys_p, user_p = build_unit_mcq_prompts(
        ctx.curriculum, mod, unit, len(target_points), prior,
        dict(uq_snap.get("concept_stats") or {}), ctx.manifest, target_points=target_points,
        difficulty=difficulty,
    )
    if user_src := _gather_user_sources_text(prog_now, mod["id"], max_chars=8000):
        user_p += f"\n\nLearner Uploaded/Pasted Notes (incorporate into realistic applied questions):\n{user_src}"
    parsed, model = _ask_json(api_key, sys_p, user_p, action="generate_unit_mcq", subject=ctx.slug, item_id=mod["id"], item_title=f"{mod['title']} · u{unit['index']} {unit['title']}", temp=0.45, err="failed to generate unit questions")

    ts, batch_id = utc_now(), f"ub-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    seen = list(prior)
    new_qs, skipped, diff_counts = _parse_mcq_batch(
        parsed.get("questions") or [], target_points, seen, unit_id, unit.get("title", ""), unit.get("index"),
        f"umcq-{unit_id}", batch_id, ts,
    )
    if not new_qs:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "gemini returned only duplicate or invalid questions — try generating again.")

    def persist(p: dict[str, Any]) -> dict[str, Any]:
        uq = dict(p["unit_quizzes"].get(unit_id) or {})
        active, retired = list(uq.get("active_questions") or []), list(uq.get("retired_stems") or [])
        if mode == "replace":
            retired.extend(s for old_q in active if (s := _s(old_q, "question")) and s not in retired)
        hist = [{
            "id": batch_id, "type": "generated", "ts": ts, "model": model, "count": len(new_qs), "mode": mode, "focus": focus,
            "difficulty": difficulty, "difficulties": diff_counts, "skipped_duplicates": skipped, "concepts": list(dict.fromkeys(q["concept_tag"] for q in new_qs))[:6],
        }, *(uq.get("history") or [])][:40]
        uq.update({"active_questions": (new_qs if mode == "replace" else active + new_qs)[-30:], "retired_stems": retired[-120:], "concept_stats": dict(uq.get("concept_stats") or {}), "history": hist})
        p["unit_quizzes"][unit_id] = uq
        return uq

    prog_out, uq_out = update_progress(ctx.progress_path, persist)
    return {"added": new_qs, "skipped_duplicates": skipped, "unit_quiz": uq_out, "checklist": checklist, "progress": prog_out}


def handle_generate_checklist_mcqs(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    module_id = _s(body, "module_id")
    mode = m if (m := _s(body, "mode", "replace").lower()) in ("replace", "append") else "replace"
    focus = f if (f := _s(body, "focus", "auto").lower()) in ("auto", "untested", "incorrect", "decayed") else "auto"
    mod = next((m for m in (ctx.curriculum.get("modules") or []) if m["id"] == module_id), None)
    if not mod:
        raise ApiError(HTTPStatus.NOT_FOUND, f"unknown module: {module_id}")

    prog_now = load_progress(ctx.progress_path)
    checklists = prog_now.get("unit_checklists") or {}
    pool: list[dict[str, Any]] = []
    for u in (mod.get("units") or []):
        if not _is_eligible_content_unit(u):
            continue
        cl = checklists.get(u["id"]) or {}
        for pt in (cl.get("points") or []):
            pool.append({**pt, "unit_id": u["id"], "unit_index": u.get("index"), "unit_title": u.get("title")})

    if not pool:
        raise ApiError(HTTPStatus.BAD_REQUEST, "build unit checklists for this module first before generating combined questions.")

    raw_count = body.get("count")
    if str(raw_count or "").lower() == "all":
        remaining = sum(1 for pt in pool if pt.get("status") in ("untested", "incorrect"))
        count = max(3, min(15, remaining if remaining > 0 else len(pool)))
    else:
        count = max(2, min(15, int(raw_count or 6)))

    target_points = select_priority_points(pool, count, focus=focus)
    cq_snap = dict((prog_now.get("checklist_quizzes") or {}).get(module_id) or {})
    prior = list(dict.fromkeys(
        s for s in (
            [_s(q, "question") for q in (cq_snap.get("active_questions") or [])]
            + [s.strip() for s in (cq_snap.get("retired_stems") or [])]
            + [_s(q, "question") for q in (mod.get("quiz_questions") or [])]
        ) if s
    ))

    sys_p, user_p = build_checklist_mcq_prompts(ctx.curriculum, mod, target_points, prior, ctx.manifest)
    if user_src := _gather_user_sources_text(prog_now, module_id, max_chars=8000):
        user_p += f"\n\nLearner Uploaded/Pasted Notes (incorporate into realistic applied questions):\n{user_src}"
    parsed, model = _ask_json(
        api_key, sys_p, user_p, action="generate_checklist_mcq", subject=ctx.slug,
        item_id=module_id, item_title=f"{mod['title']} · master checklist"[:120], temp=0.45,
        err="failed to generate combined checklist questions",
    )
    ts, batch_id = utc_now(), f"cb-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    seen = list(prior)
    new_qs, skipped, diff_counts = _parse_mcq_batch(
        parsed.get("questions") or [], target_points, seen, "", mod["title"], None,
        f"cmcq-{module_id}", batch_id, ts,
    )
    if not new_qs:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "gemini returned only duplicate or invalid questions — try generating again.")

    def persist(p: dict[str, Any]) -> dict[str, Any]:
        cq = dict(p["checklist_quizzes"].get(module_id) or {})
        active, retired = list(cq.get("active_questions") or []), list(cq.get("retired_stems") or [])
        if mode == "replace":
            retired.extend(s for old_q in active if (s := _s(old_q, "question")) and s not in retired)
        hist = [{
            "id": batch_id, "type": "generated", "ts": ts, "model": model, "count": len(new_qs), "mode": mode, "focus": focus,
            "difficulties": diff_counts, "skipped_duplicates": skipped,
        }, *(cq.get("history") or [])][:40]
        cq.update({"active_questions": (new_qs if mode == "replace" else active + new_qs)[-35:], "retired_stems": retired[-160:], "history": hist})
        p["checklist_quizzes"][module_id] = cq
        return cq

    prog_out, cq_out = update_progress(ctx.progress_path, persist)
    return {"added": new_qs, "skipped_duplicates": skipped, "checklist_quiz": cq_out, "progress": prog_out}


def handle_quick_learn(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    scope, target_id, module_id = _s(body, "scope", "unit").lower(), _s(body, "target_id"), _s(body, "module_id")
    sys_p, user_p, title, usage_id = build_quick_learn_prompts(ctx.curriculum, scope, target_id, module_id, ctx.manifest)
    prog_now = load_progress(ctx.progress_path)
    src_item_id = module_id if scope == "unit" and module_id else target_id
    if user_src := _gather_user_sources_text(prog_now, src_item_id, max_chars=8000):
        user_p += f"\n\nLearner Uploaded/Pasted Notes:\n{user_src}"
    parsed, model = _ask_json(api_key, sys_p, user_p, action=f"quick_learn_{scope}", subject=ctx.slug, item_id=usage_id, item_title=title, temp=0.3, err="failed to generate quick learn summary")
    ql = {
        "scope": scope, "target_id": target_id, "title": title, "tldr": _s(parsed, "tldr"),
        "main_concepts": [{"term": t, "explanation": _s(c, "explanation"), "exam_tip": _s(c, "exam_tip")} for c in (parsed.get("main_concepts") or []) if (t := _s(c, "term"))],
        "key_commands": [{"label": _s(k, "label"), "snippet": sn} for k in (parsed.get("key_commands") or []) if (sn := _s(k, "snippet"))],
        "exam_traps": clean_str_list(parsed.get("exam_traps")), "memory_hooks": clean_str_list(parsed.get("memory_hooks")),
        "model": model, "ts": utc_now(),
    }
    return {"quick_learn": ql, "progress": update_progress(ctx.progress_path, lambda p: p["quick_learns"].__setitem__(target_id, ql))[0]}


def handle_explain(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    if not (selected := _s(body, "selected_text")[:1800]):
        raise ApiError(HTTPStatus.BAD_REQUEST, "highlight some text first.")
    mod_id, mod_title, unit_title, diff = _s(body, "module_id"), _s(body, "module_title"), _s(body, "unit_title"), bool(body.get("different_analogy"))
    sys_p, user_p = build_explain_prompts(selected, mod_title, unit_title, _s(body, "surrounding_context")[:1800], diff, ctx.manifest)
    label = " · ".join(x for x in (mod_title, unit_title) if x) or selected[:50]
    parsed, model = _ask_json(api_key, sys_p, user_p, action="explain_selection", subject=ctx.slug, item_id=mod_id, item_title=label[:120], temp=0.65 if diff else 0.45, err="failed to explain selection")
    applied = _s(parsed, "applied_example") or _s(parsed, "databricks_example")
    return {"explanation": {
        "title": _s(parsed, "title") or "concept explanation", "laymans_terms": _s(parsed, "laymans_terms"),
        "visual_analogy": _s(parsed, "visual_analogy"), "applied_example": applied,
        "databricks_example": applied, "takeaway": _s(parsed, "takeaway"), "model": model,
    }}


def handle_textbook(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    module_id, unit_id = _s(body, "module_id"), _s(body, "unit_id")
    mod, unit = require_unit(ctx.curriculum, module_id, unit_id)
    sys_p, user_p = build_textbook_prompts(ctx.curriculum, mod, unit, ctx.manifest)
    title = f"{mod['title']} · u{unit['index']} {unit['title']}"
    parsed, model = _ask_json(api_key, sys_p, user_p, action="textbook_chapter", subject=ctx.slug, item_id=mod["id"], item_title=title[:120], temp=0.35, err="failed to generate textbook notes")
    tb = {
        "unit_id": unit_id,
        "title": title,
        "intuition": _s(parsed, "intuition"),
        "definitions": [
            {"name": n, "formula": _s(d, "formula"), "explanation": _s(d, "explanation"), "ref": _s(d, "ref")}
            for d in (parsed.get("definitions") or []) if (n := _s(d, "name"))
        ],
        "sections": [
            {"heading": h, "body": _s(s, "body"), "formula": _s(s, "formula"), "ref": _s(s, "ref")}
            for s in (parsed.get("sections") or []) if (h := _s(s, "heading"))
        ],
        "worked_examples": [
            {"problem": pr, "steps": clean_str_list(e.get("steps")), "answer": _s(e, "answer")}
            for e in (parsed.get("worked_examples") or []) if (pr := _s(e, "problem"))
        ],
        "pitfalls": clean_str_list(parsed.get("pitfalls")),
        "model": model,
        "ts": utc_now(),
    }
    prog = update_progress(ctx.progress_path, lambda p: p["textbooks"].__setitem__(unit_id, tb))[0]
    return {"textbook": tb, "progress": prog}


def handle_grade_proof(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    answer = _s(body, "answer")
    if len(answer) < 6:
        raise ApiError(HTTPStatus.BAD_REQUEST, "write your derivation or proof before grading.")
    problem = body.get("problem") or {}
    sys_p, user_p = build_proof_grader_prompt(problem, answer, ctx.manifest)
    parsed, model = _ask_json(api_key, sys_p, user_p, action="grade_proof", subject=ctx.slug, item_title=_s(problem, "title")[:100] or "proof", temp=0.2, err="failed to grade proof")
    score = max(0, min(100, int(round(float(parsed.get("score") or 0)))))
    return {
        "evaluation": {
            "score": score,
            "summary": _s(parsed, "summary"),
            "strengths": clean_str_list(parsed.get("strengths")),
            "gaps": clean_str_list(parsed.get("gaps")),
            "model": model,
        }
    }


def handle_video_note(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    video_key = _s(body, "video_key")
    mode = m if (m := _s(body, "mode", "summary").lower()) in ("summary", "key_points", "formulas") else "summary"
    module_id, unit_id = _s(body, "module_id"), _s(body, "unit_id")
    video_title = _s(body, "video_title", "lecture video")
    transcript_text = _s(body, "transcript_text")[:11000]
    cues_snippet = _s(body, "cues_snippet")[:11000]
    unit_title = _s(body, "unit_title")

    if not video_key:
        raise ApiError(HTTPStatus.BAD_REQUEST, "video_key is required")
    # Pull transcript from curriculum if caller didn't send it
    if not transcript_text and not cues_snippet and unit_id:
        _, unit = require_unit(ctx.curriculum, module_id, unit_id)
        unit_title = unit_title or unit.get("title", "")
        all_vids = [*(unit.get("videos") or []), *(v for s in (unit.get("sections") or []) for v in (s.get("videos") or []))]
        for v in all_vids:
            if v.get("title") == video_title or not transcript_text:
                cues = v.get("transcript_cues") or []
                cues_snippet = "\n".join(f"[{c.get('ts_label', '')}] {c.get('text', '')}" for c in cues[:220])[:11000]
                transcript_text = str(v.get("transcript_text") or "")[:11000]
                if v.get("title") == video_title:
                    break
    if not transcript_text and not cues_snippet:
        raise ApiError(HTTPStatus.BAD_REQUEST, "no transcript available for this video yet.")

    sys_p, user_p = build_video_note_prompts(mode, video_title, transcript_text, cues_snippet, unit_title, ctx.manifest)
    parsed, model = _ask_json(
        api_key, sys_p, user_p, action=f"video_{mode}", subject=ctx.slug,
        item_id=module_id, item_title=f"{video_title} ({mode})"[:120], temp=0.3, err=f"failed to generate video {mode}",
    )
    entry: dict[str, Any] = {"mode": mode, "video_key": video_key, "video_title": video_title, "model": model, "ts": utc_now()}
    if mode == "summary":
        entry.update({"headline": _s(parsed, "headline"), "summary": _s(parsed, "summary"), "example": _s(parsed, "example")})
    elif mode == "key_points":
        entry["points"] = [
            {"ts": _s(pt, "ts"), "title": t, "detail": _s(pt, "detail")}
            for pt in (parsed.get("points") or []) if (t := _s(pt, "title"))
        ]
    else:
        entry["items"] = [
            {"name": n, "formula": _s(it, "formula"), "meaning": _s(it, "meaning"), "memory_hook": _s(it, "memory_hook")}
            for it in (parsed.get("items") or []) if (n := _s(it, "name"))
        ]

    def persist(p: dict[str, Any]) -> None:
        vn = dict(p["video_notes"].get(video_key) or {})
        vn[mode] = entry
        p["video_notes"][video_key] = vn

    prog = update_progress(ctx.progress_path, persist)[0]
    return {"note": entry, "progress": prog}


def _collect_unit_source_text(unit: dict[str, Any], limit: int = 12000, preserve_paragraphs: bool = False) -> str:
    secs = unit.get("sections") or []
    parts: list[str] = []
    extract_fn = extract_structured_paragraphs if preserve_paragraphs else strip_html_tags
    if h := extract_fn(unit.get("html") or ""):
        parts.append(h)
    for sec in secs:
        sec_title = str(sec.get("title") or "").strip()
        if sec_title:
            parts.append(f"## {sec_title}")
        if sh := extract_fn(sec.get("html") or ""):
            parts.append(sh)
        for v in (sec.get("videos") or []):
            if vt := str(v.get("transcript_text") or "").strip():
                parts.append(f"[Video: {v.get('title', 'lecture')}] {vt[:2200]}")
    for v in (unit.get("videos") or []):
        if vt := str(v.get("transcript_text") or "").strip():
            parts.append(f"[Video: {v.get('title', 'lecture')}] {vt[:2200]}")
    for sl in [*(unit.get("slides") or []), *(s for sec in secs for s in (sec.get("slides") or []))][:2]:
        pg_txt = " ".join(f"Slide {pg.get('page')}: {str(pg.get('text') or '')[:220]}" for pg in (sl.get("pages") or [])[:15])
        if pg_txt.strip():
            parts.append(f"[Slides] {pg_txt}")
    return "\n\n".join(parts)[:limit]


def _normalize_bullet_sections(raw_sections: Any) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    for sec in (raw_sections or []):
        if not isinstance(sec, dict):
            continue
        heading = _s(sec, "heading") or _s(sec, "topic") or "notes"
        bullets: list[dict[str, Any]] = []
        for raw_b in (sec.get("bullets") or sec.get("points") or [])[:80]:
            if isinstance(raw_b, dict):
                point = _s(raw_b, "point") or _s(raw_b, "text") or _s(raw_b, "title")
                subpoints = clean_str_list(raw_b.get("subpoints"))[:12]
            else:
                point = str(raw_b or "").strip()
                subpoints = []
            if point:
                bullets.append({"point": point, "subpoints": subpoints})
        if bullets:
            sections.append({"heading": heading, "bullets": bullets})
    return sections


def handle_study_note(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    scope = "module" if _s(body, "scope", "unit").lower() == "module" else "unit"
    mode = m if (m := _s(body, "mode", "summary").lower()) in ("summary", "key_points", "formulas", "exam_notes", "bullet_notes", "learn_mode") else "summary"
    target_id = _s(body, "target_id")
    module_id = _s(body, "module_id") or (target_id if scope == "module" else "")
    preserve_paragraphs = mode in ("bullet_notes", "learn_mode")

    if scope == "unit":
        mod, unit = require_unit(ctx.curriculum, module_id, target_id)
        title = f"{mod['title']} · unit {unit['index']}: {unit['title']}"
        unit_limit = 32000 if mode in ("bullet_notes", "learn_mode") else (22000 if mode == "exam_notes" else 13000)
        source_text = _collect_unit_source_text(unit, limit=unit_limit, preserve_paragraphs=preserve_paragraphs)
        item_id = mod["id"]
    else:
        _, mod = require_item(ctx.curriculum, target_id or module_id)
        target_id = mod["id"]
        title = mod["title"]
        max_chars = 36000 if mode in ("bullet_notes", "learn_mode") else (24000 if mode == "exam_notes" else 16000)
        per_unit = 6000 if mode in ("bullet_notes", "learn_mode") else (3600 if mode == "exam_notes" else 2600)
        chunks = [f"### Unit {u['index']}: {u['title']}\n{_collect_unit_source_text(u, limit=per_unit, preserve_paragraphs=preserve_paragraphs)}" for u in (mod.get("units") or [])]
        source_text = "\n\n".join(chunks)[:max_chars]
        if not source_text.strip():
            source_text = gather_item_context(ctx.curriculum, "module", mod, max_chars=max_chars)
        item_id = mod["id"]

    if not source_text.strip():
        raise ApiError(HTTPStatus.BAD_REQUEST, "no readable content available for this target.")

    sys_p, user_p = build_study_note_prompts(mode, scope, title, source_text, ctx.manifest)
    parsed, model = _ask_json(
        api_key, sys_p, user_p, action=f"{scope}_{mode}", subject=ctx.slug,
        item_id=item_id, item_title=f"{title} ({mode})"[:120], temp=0.3,
        err=f"failed to generate {scope} {mode}",
    )

    note_key = f"{scope}:{target_id}"
    entry: dict[str, Any] = {"mode": mode, "scope": scope, "target_id": target_id, "title": title, "model": model, "ts": utc_now()}
    if mode == "summary":
        entry.update({"headline": _s(parsed, "headline"), "summary": _s(parsed, "summary"), "example": _s(parsed, "example")})
    elif mode == "key_points":
        entry["points"] = [
            {"ref": _s(pt, "ref"), "title": _s(pt, "title"), "detail": _s(pt, "detail")}
            for pt in (parsed.get("points") or []) if _s(pt, "title") or _s(pt, "detail")
        ]
    elif mode == "exam_notes":
        entry["sections"] = [
            {
                "topic": t,
                "what_it_is": _s(sec, "what_it_is"),
                "points": clean_str_list(sec.get("points"))[:40],
                "exam_trap": _s(sec, "exam_trap"),
            }
            for sec in (parsed.get("sections") or []) if (t := _s(sec, "topic"))
        ]
    elif mode == "bullet_notes":
        entry["sections"] = _normalize_bullet_sections(parsed.get("sections"))
    elif mode == "learn_mode":
        entry["big_picture"] = _s(parsed, "big_picture")
        entry["lessons"] = [
            {
                "bullet": b,
                "plain_english": _s(it, "plain_english"),
                "derivation": _s(it, "derivation"),
                "example": _s(it, "example"),
                "memory_hook": _s(it, "memory_hook"),
                "mermaid": _s(it, "mermaid"),
                "desmos_label": _s(it, "desmos_label"),
                "desmos_exprs": clean_str_list(it.get("desmos_exprs"))[:6],
            }
            for it in (parsed.get("lessons") or [])
            if isinstance(it, dict) and (b := _s(it, "bullet"))
        ]
    else:
        entry["items"] = [
            {"name": n, "formula": _s(it, "formula"), "meaning": _s(it, "meaning"), "memory_hook": _s(it, "memory_hook")}
            for it in (parsed.get("items") or []) if (n := _s(it, "name"))
        ]

    def persist_study(p: dict[str, Any]) -> None:
        sn = dict(p["study_notes"].get(note_key) or {})
        sn[mode] = entry
        p["study_notes"][note_key] = sn

    prog = update_progress(ctx.progress_path, persist_study)[0]
    return {"note": entry, "progress": prog}


def _sanitize_mindmap_node(
    raw: Any,
    fallback_id: str,
    valid_unit_ids: set[str],
    valid_lines: set[int],
    used_lines: set[int],
    depth: int = 0,
) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    label = _s(raw, "label")
    if not label:
        return None
    uid = _s(raw, "unit_id")
    if uid not in valid_unit_ids:
        uid = ""
    line_refs: list[int] = []
    for ref in (raw.get("line_refs") or [])[:6]:
        try:
            ln = int(ref)
        except (TypeError, ValueError):
            continue
        if ln in valid_lines and ln not in line_refs:
            line_refs.append(ln)
            used_lines.add(ln)
    children: list[dict[str, Any]] = []
    if depth < 3:
        for i, ch in enumerate((raw.get("children") or [])[:8]):
            sanitized = _sanitize_mindmap_node(ch, f"{fallback_id}-{i + 1}", valid_unit_ids, valid_lines, used_lines, depth + 1)
            if sanitized:
                children.append(sanitized)
    return {
        "id": _s(raw, "id", fallback_id) or fallback_id,
        "label": label[:80],
        "summary": _s(raw, "summary")[:500],
        "unit_id": uid,
        "line_refs": line_refs,
        "children": children,
    }


def _build_numbered_mindmap_source(mod: dict[str, Any], units: list[dict[str, Any]], max_chars: int = 16000) -> tuple[str, dict[int, dict[str, str]]]:
    lines_out: list[str] = []
    line_map: dict[int, dict[str, str]] = {}
    ln = 1
    total_chars = 0
    for u in units:
        header = f"### Unit {u['index']}: {u['title']}"
        lines_out.append(header)
        total_chars += len(header) + 1
        raw_txt = _collect_unit_source_text(u, limit=2600)
        for para in raw_txt.splitlines():
            clean = para.strip()
            if len(clean) < 16 or clean.startswith("##"):
                continue
            snippet = clean[:220]
            tagged = f"[L{ln}] {snippet}"
            if total_chars + len(tagged) + 1 > max_chars:
                break
            lines_out.append(tagged)
            line_map[ln] = {"unit_id": u["id"], "text": snippet}
            total_chars += len(tagged) + 1
            ln += 1
        if total_chars >= max_chars:
            break
    return "\n".join(lines_out), line_map


def handle_mindmap(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    module_id = _s(body, "module_id")
    _, mod = require_item(ctx.curriculum, module_id)
    units = [u for u in (mod.get("units") or []) if not u.get("is_quiz")]
    units_meta = [{"id": u["id"], "index": u.get("index"), "title": u.get("title", "")} for u in units]
    valid_unit_ids = {u["id"] for u in units}
    source_text, line_map = _build_numbered_mindmap_source(mod, units, max_chars=16000)
    if not source_text.strip():
        source_text = gather_item_context(ctx.curriculum, "module", mod, max_chars=16000)
    if not source_text.strip():
        raise ApiError(HTTPStatus.BAD_REQUEST, "no readable content available for this module.")

    sys_p, user_p = build_mindmap_prompts(mod["title"], units_meta, source_text, ctx.manifest)
    parsed, model = _ask_json(
        api_key, sys_p, user_p, action="module_mindmap", subject=ctx.slug,
        item_id=mod["id"], item_title=f"{mod['title']} (mindmap)"[:120], temp=0.3,
        err="failed to generate module mindmap",
    )
    root_raw = parsed.get("root") if isinstance(parsed, dict) else None
    if not isinstance(root_raw, dict):
        root_raw = parsed if isinstance(parsed, dict) and parsed.get("label") else {}
    used_lines: set[int] = set()
    root = _sanitize_mindmap_node(root_raw, "root", valid_unit_ids, set(line_map.keys()), used_lines, depth=0)
    if not root:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "mindmap response had no root node.")

    referenced_lines = {str(k): line_map[k] for k in sorted(used_lines) if k in line_map}
    entry = {"module_id": mod["id"], "title": mod["title"], "root": root, "lines": referenced_lines, "model": model, "ts": utc_now()}

    def persist_mindmap(p: dict[str, Any]) -> None:
        p["mindmaps"][mod["id"]] = entry

    prog = update_progress(ctx.progress_path, persist_mindmap)[0]
    return {"mindmap": entry, "progress": prog}


def handle_reschedule_plan(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    from datetime import date, timedelta
    api_key, _ = require_api_key()
    today_str = _s(body, "today") or date.today().isoformat()
    exam_date_str = _s(body, "exam_date") or str(ctx.manifest.get("exam_date") or "").strip()
    if not exam_date_str:
        raise ApiError(HTTPStatus.BAD_REQUEST, "exam_date is required")
    daily_target = max(1, min(10, int(body.get("daily_target") or ctx.manifest.get("daily_target") or 2)))
    delay_today = bool(body.get("delay_today"))

    try:
        today_dt = date.fromisoformat(today_str)
        exam_dt = date.fromisoformat(exam_date_str)
    except ValueError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid date format (expected YYYY-MM-DD)") from exc

    start_dt = today_dt + timedelta(days=1) if delay_today and today_dt < exam_dt else today_dt
    prog_now = load_progress(ctx.progress_path)
    read_units = prog_now.get("read_units") or {}

    remaining: list[dict[str, Any]] = []
    for mod in (ctx.curriculum.get("modules") or []):
        units = mod.get("units") or []
        unread = sum(1 for u in units if not read_units.get(u["id"]))
        if unread > 0:
            remaining.append({
                "id": mod["id"],
                "title": mod["title"],
                "unread_units": unread,
                "total_units": len(units),
            })

    if not remaining:
        plan = {"exam_date": exam_date_str, "daily_target": daily_target, "days": [], "strategy": "all modules completed!", "updated_at": utc_now()}
        prog = update_progress(ctx.progress_path, lambda p: p.__setitem__("study_plan", plan))[0]
        return {"study_plan": plan, "progress": prog}

    sys_p, user_p = build_reschedule_plan_prompts(
        ctx.manifest.get("title", ctx.slug), start_dt.isoformat(), exam_dt.isoformat(), daily_target, remaining, ctx.manifest
    )
    parsed, model = _ask_json(
        api_key, sys_p, user_p, action="reschedule_plan", subject=ctx.slug,
        item_id="study_plan", item_title="reschedule study plan", temp=0.25,
        err="failed to reschedule study plan",
    )

    valid_ids = {m["id"] for m in remaining}
    assigned: set[str] = set()
    days_clean: list[dict[str, Any]] = []
    for d in (parsed.get("days") or []):
        if not isinstance(d, dict) or not _s(d, "date"):
            continue
        mids = [mid for mid in (d.get("module_ids") or []) if mid in valid_ids and mid not in assigned]
        if mids:
            assigned.update(mids)
            days_clean.append({"date": _s(d, "date"), "module_ids": mids, "note": _s(d, "note")[:140]})

    # Ensure every remaining module is scheduled even if Gemini missed one
    leftover = [m["id"] for m in remaining if m["id"] not in assigned]
    if leftover:
        if not days_clean:
            days_clean.append({"date": start_dt.isoformat(), "module_ids": [], "note": "catch-up"})
        for idx, mid in enumerate(leftover):
            days_clean[idx % len(days_clean)]["module_ids"].append(mid)

    plan = {
        "exam_date": exam_date_str,
        "daily_target": daily_target,
        "days": sorted(days_clean, key=lambda x: x["date"]),
        "strategy": _s(parsed, "strategy")[:300],
        "model": model,
        "updated_at": utc_now(),
    }
    prog = update_progress(ctx.progress_path, lambda p: p.__setitem__("study_plan", plan))[0]
    return {"study_plan": plan, "progress": prog}


_FOLLOWUPS_RE = re.compile(r"\[\[FOLLOWUPS\]\]\s*(\[[\s\S]*?\])\s*\[\[/FOLLOWUPS\]\]\s*$", re.IGNORECASE)


def _extract_followups_from_reply(raw_reply: str) -> tuple[str, list[str]]:
    text = str(raw_reply or "").strip()
    m = _FOLLOWUPS_RE.search(text)
    if not m:
        return text, []
    cleaned = text[:m.start()].strip()
    try:
        parsed = json.loads(m.group(1))
    except json.JSONDecodeError:
        return cleaned, []
    if not isinstance(parsed, list):
        return cleaned, []
    followups = [q[:120] for item in parsed if (q := str(item or "").strip())][:4]
    return cleaned, followups


def handle_ask_selection(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    question = _s(body, "question")[:2000]
    if not question:
        raise ApiError(HTTPStatus.BAD_REQUEST, "type a question first.")

    conv_id = _s(body, "conversation_id")
    existing = next((c for c in load_conversations() if c.get("id") == conv_id), None) if conv_id else None

    if existing:
        free_chat = bool(existing.get("free_chat")) or not str(existing.get("selected_text") or "").strip()
        selected = "" if free_chat else str(existing.get("selected_text") or "")
        mod_id = "" if free_chat else str(existing.get("item_id") or "")
        mod_title = "" if free_chat else str(existing.get("module_title") or "")
        unit_title = "" if free_chat else str(existing.get("unit_title") or "")
        unit_index = None if free_chat else existing.get("unit_index")
        surrounding = "" if free_chat else str(existing.get("surrounding_context") or "")
        turns = list(existing.get("turns") or [])
    else:
        free_chat = bool(body.get("free_chat"))
        selected = "" if free_chat else _s(body, "selected_text")[:1800]
        if not free_chat and not selected:
            raise ApiError(HTTPStatus.BAD_REQUEST, "highlight some text first.")
        mod_id = "" if free_chat else _s(body, "module_id")
        mod_title = "" if free_chat else _s(body, "module_title")
        unit_title = "" if free_chat else _s(body, "unit_title")
        unit_index = None if free_chat else body.get("unit_index")
        surrounding = "" if free_chat else _s(body, "surrounding_context")[:1800]
        prefix = "chat" if free_chat else "ask"
        conv_id = f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{abs(hash(selected + question)) % 10000:04d}"
        turns = []

    turns.append({"role": "user", "text": question, "ts": utc_now()})
    contents = [{"role": "model" if t["role"] == "model" else "user", "parts": [{"text": t["text"]}]} for t in turns[-18:]]
    model = load_config()["model"]
    sys_p = build_free_chat_system_prompt() if free_chat else build_ask_selection_system_prompt(selected, mod_title, unit_title, surrounding, ctx.manifest)
    label = question[:60] if free_chat else (" · ".join(x for x in (mod_title, unit_title) if x) or selected[:50])

    try:
        reply = call_gemini_api(
            api_key=api_key, model=model, system_instruction=sys_p, contents=contents,
            json_mode=False, temperature=0.5 if free_chat else 0.45,
            action="free_chat" if free_chat else "ask_selection",
            subject="global" if free_chat else ctx.slug,
            item_id=mod_id, item_title=label[:120],
        )
    except RuntimeError as exc:
        raise ApiError(HTTPStatus.BAD_GATEWAY, str(exc)) from exc

    ts_now = utc_now()
    reply_clean, followups = _extract_followups_from_reply(reply)
    turns.append({"role": "model", "text": reply_clean, "ts": ts_now, **({"followups": followups} if followups else {})})
    conv_record = {
        "id": conv_id,
        "free_chat": free_chat,
        "subject": "free chat" if free_chat else ctx.slug,
        "subject_name": "free chat" if free_chat else str(ctx.manifest.get("short_name") or ctx.slug),
        "item_id": mod_id,
        "module_title": mod_title,
        "unit_title": unit_title,
        "unit_index": unit_index,
        "selected_text": selected,
        "surrounding_context": surrounding[:1200],
        "model": model,
        "created_at": existing.get("created_at") if existing else ts_now,
        "updated_at": ts_now,
        "followups": followups,
        "turns": turns[-30:],
    }
    upsert_conversation(conv_record)
    return {"conversation": conv_record, "reply": reply_clean, "followups": followups}


def handle_ai_flashcard(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    selected = _s(body, "selected_text")[:1800]
    if not selected:
        raise ApiError(HTTPStatus.BAD_REQUEST, "highlight some text first.")
    mod_id = _s(body, "module_id")
    mod_title = _s(body, "module_title")
    unit_title = _s(body, "unit_title")
    surrounding = _s(body, "surrounding_context")[:1200]
    cheap_model = resolve_cheapest_model(api_key)
    sys_p, user_p = build_ai_flashcard_prompts(selected, mod_title, unit_title, surrounding, ctx.manifest)
    label = " · ".join(x for x in (mod_title, unit_title) if x) or selected[:50]
    parsed, model = _ask_json(
        api_key, sys_p, user_p, action="ai_flashcard", subject=ctx.slug,
        item_id=mod_id, item_title=label[:120], temp=0.3,
        err="failed to draft ai flashcard", model_override=cheap_model,
    )
    info = get_model_cost_info(model)
    return {
        "flashcard": {
            "front": _s(parsed, "front") or f"explain: {selected[:72]}",
            "back": _s(parsed, "back") or selected[:420],
            "tag": _s(parsed, "tag") or unit_title or "concept",
            "model": model,
            "cost_tier": info["cost_tier"],
        }
    }


def handle_test(_body: dict[str, Any]) -> dict[str, Any]:
    api_key, source = require_api_key("No GEMINI_API_KEY configured yet.", extra={"ok": False})
    model = load_config()["model"]
    try:
        reply = call_gemini_api(api_key=api_key, model=model, system_instruction="Respond with only the word OK.", contents=_user_msg("Ping"), json_mode=False, temperature=0.0, action="test", subject="global", item_title="api connection test")
    except RuntimeError as exc:
        raise ApiError(HTTPStatus.BAD_GATEWAY, str(exc), extra={"ok": False}) from exc
    return {"ok": True, "model": model, "source": source, "reply": reply[:40]}


def handle_voice_reflect(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    module_id, unit_id = _s(body, "module_id"), _s(body, "unit_id")
    session_id = _s(body, "session_id")
    audio_b64 = str(body.get("audio_base64") or "").strip()
    raw_mime = _s(body, "mime_type", "audio/webm").split(";")[0].strip().lower()
    if not audio_b64:
        raise ApiError(HTTPStatus.BAD_REQUEST, "record a voice explanation first.")
    if len(audio_b64) > 14_000_000:
        raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "voice recording is too long; keep each reflection under a few minutes.")
    if not raw_mime.startswith("audio/"):
        raw_mime = "audio/webm"

    mod, unit = require_unit(ctx.curriculum, module_id, unit_id)
    unit_title = f"{mod['title']} · unit {unit['index']}: {unit['title']}"
    unit_content = _collect_unit_source_text(unit, limit=16000, preserve_paragraphs=True)
    if not unit_content.strip():
        unit_content = gather_item_context(ctx.curriculum, "module", mod, max_chars=12000)

    prog_now = load_progress(ctx.progress_path)
    unit_sessions = [s for s in ((prog_now.get("voice_reflections") or {}).get(unit_id) or []) if isinstance(s, dict)]
    existing_session = next((s for s in unit_sessions if s.get("id") == session_id), None) if session_id else None
    prior_turns = list(existing_session.get("turns") or []) if existing_session else []

    sys_p, user_p = build_voice_reflection_prompts(unit_title, unit_content, prior_turns, ctx.manifest)
    model = load_config()["model"]
    contents = [{"role": "user", "parts": [{"inline_data": {"mime_type": raw_mime, "data": audio_b64}}, {"text": user_p}]}]
    parsed = call_gemini_json(
        error_prefix="failed to evaluate voice reflection",
        api_key=api_key,
        model=model,
        system_instruction=sys_p,
        contents=contents,
        temperature=0.35,
        action="voice_reflect",
        subject=ctx.slug,
        item_id=mod["id"],
        item_title=unit_title[:120],
    )

    lvl = _s(parsed, "understanding_level", "getting_there").lower()
    if lvl not in ("starting", "getting_there", "solid"):
        lvl = "getting_there"
    feedback = {
        "summary": _s(parsed, "summary"),
        "covered_well": clean_str_list(parsed.get("covered_well"))[:8],
        "missed_points": clean_str_list(parsed.get("missed_points"))[:8],
        "followups": clean_str_list(parsed.get("followups"))[:4],
        "next_prompt": _s(parsed, "next_prompt"),
        "understanding_level": lvl,
    }
    ts_now = utc_now()
    turn = {"ts": ts_now, "model": model, "feedback": feedback}

    def persist(p: dict[str, Any]) -> dict[str, Any]:
        vr = dict(p.get("voice_reflections") or {})
        sessions = [s for s in (vr.get(unit_id) or []) if isinstance(s, dict)]
        target = next((s for s in sessions if s.get("id") == session_id), None) if session_id else None
        if target:
            updated = {
                **target,
                "updated_at": ts_now,
                "turns": [*(target.get("turns") or []), turn][-20:],
            }
            sessions = [updated, *[s for s in sessions if s.get("id") != session_id]]
        else:
            new_id = f"vr-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
            updated = {
                "id": new_id,
                "unit_id": unit_id,
                "module_id": mod["id"],
                "unit_title": unit["title"],
                "created_at": ts_now,
                "updated_at": ts_now,
                "turns": [turn],
            }
            sessions = [updated, *sessions]
        vr[unit_id] = sessions[:25]
        p["voice_reflections"] = vr
        return updated

    prog, saved_session = update_progress(ctx.progress_path, persist)
    return {"session": saved_session, "turn": turn, "progress": prog}


def handle_voice_ask(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    module_id, unit_id = _s(body, "module_id"), _s(body, "unit_id")
    session_id = _s(body, "session_id")
    question_text = _s(body, "question")[:1600]
    audio_b64 = str(body.get("audio_base64") or "").strip()
    raw_mime = _s(body, "mime_type", "audio/webm").split(";")[0].strip().lower()
    if not audio_b64 and not question_text:
        raise ApiError(HTTPStatus.BAD_REQUEST, "speak or type a question first.")
    if len(audio_b64) > 14_000_000:
        raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "voice recording is too long; keep each question under a few minutes.")
    if not raw_mime.startswith("audio/"):
        raw_mime = "audio/webm"

    mod, unit = require_unit(ctx.curriculum, module_id, unit_id)
    unit_title = f"{mod['title']} · unit {unit['index']}: {unit['title']}"
    unit_content = _collect_unit_source_text(unit, limit=16000, preserve_paragraphs=True)
    if not unit_content.strip():
        unit_content = gather_item_context(ctx.curriculum, "module", mod, max_chars=12000)

    prog_now = load_progress(ctx.progress_path)
    unit_sessions = [s for s in ((prog_now.get("voice_asks") or {}).get(unit_id) or []) if isinstance(s, dict)]
    existing_session = next((s for s in unit_sessions if s.get("id") == session_id), None) if session_id else None
    prior_turns = list(existing_session.get("turns") or []) if existing_session else []

    sys_p, user_p = build_voice_ask_prompts(unit_title, unit_content, prior_turns, ctx.manifest)
    model = load_config()["model"]
    parts: list[dict[str, Any]] = []
    if audio_b64:
        parts.append({"inline_data": {"mime_type": raw_mime, "data": audio_b64}})
    parts.append({"text": f"{user_p}\n\nLearner typed question: {question_text}" if question_text else user_p})

    parsed = call_gemini_json(
        error_prefix="failed to answer voice question",
        api_key=api_key,
        model=model,
        system_instruction=sys_p,
        contents=[{"role": "user", "parts": parts}],
        temperature=0.4,
        action="voice_ask",
        subject=ctx.slug,
        item_id=mod["id"],
        item_title=unit_title[:120],
    )
    heard_q = question_text or _s(parsed, "heard_question") or "spoken question"
    answer = _s(parsed, "answer")
    followups = clean_str_list(parsed.get("followups"))[:4]
    ts_now = utc_now()
    turn = {"ts": ts_now, "model": model, "question": heard_q, "answer": answer, "followups": followups}

    def persist(p: dict[str, Any]) -> dict[str, Any]:
        va = dict(p.get("voice_asks") or {})
        sessions = [s for s in (va.get(unit_id) or []) if isinstance(s, dict)]
        target = next((s for s in sessions if s.get("id") == session_id), None) if session_id else None
        if target:
            updated = {**target, "updated_at": ts_now, "turns": [*(target.get("turns") or []), turn][-20:]}
            sessions = [updated, *[s for s in sessions if s.get("id") != session_id]]
        else:
            new_id = f"va-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
            updated = {
                "id": new_id,
                "unit_id": unit_id,
                "module_id": mod["id"],
                "unit_title": unit["title"],
                "created_at": ts_now,
                "updated_at": ts_now,
                "turns": [turn],
            }
            sessions = [updated, *sessions]
        va[unit_id] = sessions[:25]
        p["voice_asks"] = va
        return updated

    prog, saved_session = update_progress(ctx.progress_path, persist)
    return {"session": saved_session, "turn": turn, "progress": prog}


_ALLOWED_TTS_MODELS = ("gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts")
_ALLOWED_TTS_VOICES = ("Kore", "Puck", "Charon", "Aoede", "Fenrir", "Leda")


def handle_tts(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    text = _s(body, "text")[:2400]
    if not text:
        raise ApiError(HTTPStatus.BAD_REQUEST, "text is required for speech")
    req_model = _s(body, "model", _ALLOWED_TTS_MODELS[0])
    model = req_model if req_model in _ALLOWED_TTS_MODELS else _ALLOWED_TTS_MODELS[0]
    req_voice = _s(body, "voice", "Kore")
    voice = req_voice if req_voice in _ALLOWED_TTS_VOICES else "Kore"
    try:
        audio = call_gemini_tts(
            api_key=api_key,
            model=model,
            text=text,
            voice_name=voice,
            action="tts",
            subject=ctx.slug,
            item_title=text[:80],
        )
    except RuntimeError as exc:
        raise ApiError(HTTPStatus.BAD_GATEWAY, str(exc)) from exc
    return {**audio, "model": model, "voice": voice}


_RECAP_ANGLES = ("definition", "comparison", "direction / formula", "example / scenario", "cause & effect", "exam trap")


def handle_recap_generate(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key("No GEMINI_API_KEY configured. Open Settings to add your Gemini API key.")
    raw_ids = body.get("topic_ids") or []
    topic_ids = [str(x).strip() for x in raw_ids if str(x).strip()]
    if not topic_ids:
        raise ApiError(HTTPStatus.BAD_REQUEST, "select at least one topic to recap.")
    count = max(3, min(15, int(body.get("count") or 8)))
    focus = _s(body, "focus", "balanced").lower()
    if focus not in ("balanced", "missed"):
        focus = "balanced"
    focus_bullets = [x for x in (body.get("focus_bullets") or []) if isinstance(x, dict)]

    mod_by_id = {str(m.get("id")): m for m in (ctx.curriculum.get("modules") or [])}
    selected_mods = [mod_by_id[tid] for tid in topic_ids if tid in mod_by_id]
    if not selected_mods:
        raise ApiError(HTTPStatus.BAD_REQUEST, "no matching modules found for selected topic_ids.")

    prog = load_progress(ctx.progress_path)
    recap_scores = prog.get("recap_scores") or {}
    angle_history: dict[str, list[dict[str, Any]]] = {}
    notes_by_mod: dict[str, str] = {}
    for m in selected_mods:
        mid = str(m.get("id"))
        seen = (recap_scores.get(mid) or {}).get("bullets_seen") or []
        if isinstance(seen, list) and seen:
            angle_history[mid] = seen[:16]
        note_txt = str((prog.get("notes") or {}).get(mid) or "").strip()
        if note_txt:
            notes_by_mod[mid] = note_txt

    sys_p, user_p = build_recap_generate_prompts(
        selected_mods,
        ctx.manifest,
        count=count,
        focus=focus,
        angle_history=angle_history,
        focus_bullets=focus_bullets,
        notes_by_module=notes_by_mod,
    )
    titles_label = ", ".join(str(m.get("title") or m.get("id"))[:32] for m in selected_mods[:3])
    if len(selected_mods) > 3:
        titles_label += f" +{len(selected_mods) - 3}"
    parsed, model = _ask_json(
        api_key, sys_p, user_p,
        action="recap_generate",
        subject=ctx.slug,
        item_id=selected_mods[0]["id"],
        item_title=f"recap: {titles_label}",
        temp=0.45,
        err="failed to generate recap questions",
    )
    raw_qs = parsed.get("questions") if isinstance(parsed, dict) else []
    valid_ids = {str(m.get("id")) for m in selected_mods}
    cleaned: list[dict[str, Any]] = []
    for idx, q in enumerate(raw_qs or []):
        if not isinstance(q, dict):
            continue
        q_text = str(q.get("question") or "").strip()
        opts = [str(o or "").strip() for o in (q.get("options") or [])][:4]
        if not q_text or len(opts) < 2:
            continue
        while len(opts) < 4:
            opts.append("None of the above")
        c_idx = q.get("correct_index", 0)
        try:
            c_idx = int(c_idx)
        except (TypeError, ValueError):
            c_idx = 0
        c_idx = max(0, min(len(opts) - 1, c_idx))
        tid = str(q.get("topic_id") or "").strip()
        if tid not in valid_ids:
            tid = selected_mods[idx % len(selected_mods)]["id"]
        angle = str(q.get("angle") or "definition").strip().lower()
        if angle not in _RECAP_ANGLES:
            angle = _RECAP_ANGLES[idx % len(_RECAP_ANGLES)]
        cleaned.append({
            "id": str(q.get("id") or f"rq-{idx + 1}"),
            "topic_id": tid,
            "topic_title": str(q.get("topic_title") or mod_by_id.get(tid, {}).get("title") or tid).strip(),
            "bullet": str(q.get("bullet") or "").strip(),
            "angle": angle,
            "question": q_text,
            "options": opts,
            "correct_index": c_idx,
            "explanation": str(q.get("explanation") or "").strip(),
            "reteach": str(q.get("reteach") or "").strip(),
        })
    if not cleaned:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "gemini returned no valid recap questions — try again.")
    return {"questions": cleaned, "model": model}


def handle_recap_reteach(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key("No GEMINI_API_KEY configured. Open Settings to add your Gemini API key.")
    raw_results = body.get("results") or []
    results = [r for r in raw_results if isinstance(r, dict)]
    if not results:
        raise ApiError(HTTPStatus.BAD_REQUEST, "results list is required to reteach.")
    sys_p, user_p = build_recap_reteach_prompts(results, ctx.manifest)
    first_tid = str(results[0].get("topic_id") or "")
    parsed, model = _ask_json(
        api_key, sys_p, user_p,
        action="recap_reteach",
        subject=ctx.slug,
        item_id=first_tid,
        item_title="recap reteach",
        temp=0.4,
        err="failed to generate personalized reteach",
    )
    if not isinstance(parsed, dict):
        raise ApiError(HTTPStatus.BAD_GATEWAY, "gemini returned invalid reteach format.")
    return {
        "summary": str(parsed.get("summary") or "").strip(),
        "missed_reteach": [x for x in (parsed.get("missed_reteach") or []) if isinstance(x, dict)],
        "right_reinforce": [x for x in (parsed.get("right_reinforce") or []) if isinstance(x, dict)],
        "cross_connections": clean_str_list(parsed.get("cross_connections"))[:4],
        "model": model,
    }
