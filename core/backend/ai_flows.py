"""Handlers for all subject-scoped /api/<slug>/gemini/* and shared /api/gemini/test endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from http import HTTPStatus
from typing import Any

from core.backend.config import ApiError, get_model_cost_info, load_config, require_api_key, resolve_cheapest_model, utc_now
from core.backend.gemini import call_gemini_api, call_gemini_json, load_conversations, upsert_conversation
from core.backend.progress import _record_assessment_in_place, _s, load_progress, parse_feedback_payload, update_progress
from core.backend.prompts import (
    _is_near_duplicate, build_ai_flashcard_prompts, build_ask_selection_system_prompt, build_explain_prompts,
    build_free_chat_system_prompt, build_grader_prompt, build_mcq_grader_prompt, build_mindmap_prompts,
    build_practice_prompts, build_proof_grader_prompt, build_quick_learn_prompts, build_study_note_prompts,
    build_textbook_prompts, build_tutor_prompt, build_unit_mcq_prompts, build_video_note_prompts,
    clean_str_list, gather_item_context, require_item, require_unit, strip_html_tags,
)


def _user_msg(text: str) -> list[dict[str, Any]]:
    return [{"role": "user", "parts": [{"text": text}]}]


def _ask_json(api_key: str, sys_p: str, user_p: str, *, action: str, subject: str = "", item_id: str = "", item_title: str = "", temp: float = 0.4, err: str = "gemini request failed", model_override: str = "") -> tuple[dict[str, Any], str]:
    model = model_override or load_config()["model"]
    return call_gemini_json(error_prefix=err, api_key=api_key, model=model, system_instruction=sys_p, contents=_user_msg(user_p), temperature=temp, action=action, subject=subject, item_id=item_id, item_title=item_title), model


def handle_chat(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key("No GEMINI_API_KEY configured. Open Settings to add your Gemini API key, or use the Copy Prompt tab.")
    short = str(ctx.manifest.get("short_name") or ctx.slug)
    item_id, user_msg = _s(body, "item_id"), _s(body, "message") or f"Start my interactive {short} mastery review for this topic. Ask me Question 1 now."
    kind, item = require_item(ctx.curriculum, item_id)
    history = [] if bool(body.get("reset")) else list(load_progress(ctx.progress_path)["chats"].get(item_id) or [])
    history.append({"role": "user", "text": user_msg, "ts": utc_now()})
    contents = [{"role": "model" if t["role"] == "model" else "user", "parts": [{"text": t["text"]}]} for t in history[-20:]]
    try:
        reply = call_gemini_api(
            api_key=api_key, model=load_config()["model"], system_instruction=build_tutor_prompt(ctx.curriculum, kind, item, ctx.manifest),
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
    count, replace = max(3, min(10, int(body.get("count") or 6))), bool(body.get("replace"))
    kind, item = require_item(ctx.curriculum, item_id)
    skills, context_text = gather_item_context(ctx.curriculum, kind, item)
    sys_p, user_p = build_practice_prompts(mode, item, skills, context_text, count, ctx.manifest)
    ts_tag = datetime.now(timezone.utc).strftime("%H%M%S")
    default_skill = str(ctx.manifest.get("short_name") or ctx.slug)

    if mode == "flashcards":
        parsed, _ = _ask_json(api_key, sys_p, user_p, action="generate_flashcards", subject=ctx.slug, item_id=item_id, item_title=item["title"], temp=0.5, err="failed to generate flashcards")
        added = [{"id": f"gfc-{item_id}-{ts_tag}-{i}", "front": f, "back": b, "tag": _s(c, "tag", "gemini"), "generated": True} for i, c in enumerate(parsed.get("flashcards") or [], 1) if (f := _s(c, "front")) and (b := _s(c, "back"))]
        prog, _ = update_progress(ctx.progress_path, lambda p: p["custom_flashcards"].__setitem__(item_id, (([] if replace else list(p["custom_flashcards"].get(item_id) or [])) + added)[-30:]))
        return {"added": added, "progress": prog}

    parsed, _ = _ask_json(api_key, sys_p, user_p, action="generate_mcq", subject=ctx.slug, item_id=item_id, item_title=item["title"], temp=0.45, err="failed to generate mcqs")
    added_qs = [
        {"id": f"gmcq-{item_id}-{ts_tag}-{i}", "question": stem, "choices": ch[:4], "correct_index": max(0, min(len(ch) - 1, int(q.get("correct_index") or 0))), "explanation": _s(q, "explanation"), "skill": _s(q, "skill", default_skill)}
        for i, q in enumerate(parsed.get("questions") or [], 1) if (stem := _s(q, "question")) and len(ch := clean_str_list(q.get("choices"))) >= 3
    ]
    prog, _ = update_progress(ctx.progress_path, lambda p: p["custom_mcqs"].__setitem__(item_id, (([] if replace else list(p["custom_mcqs"].get(item_id) or [])) + added_qs)[-24:]))
    return {"added": added_qs, "progress": prog}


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


def handle_generate_unit_mcqs(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    module_id, unit_id = _s(body, "module_id"), _s(body, "unit_id")
    count, mode = max(2, min(8, int(body.get("count") or 5))), m if (m := _s(body, "mode", "replace").lower()) in ("replace", "append") else "replace"
    mod, unit = require_unit(ctx.curriculum, module_id, unit_id)

    uq_snap = dict(load_progress(ctx.progress_path)["unit_quizzes"].get(unit_id) or {})
    prior = list(dict.fromkeys(
        s for s in ([_s(q, "question") for q in (uq_snap.get("active_questions") or [])] + [s.strip() for s in (uq_snap.get("retired_stems") or [])] + [_s(q, "question") for q in (mod.get("quiz_questions") or [])]) if s
    ))
    sys_p, user_p = build_unit_mcq_prompts(ctx.curriculum, mod, unit, count, prior, dict(uq_snap.get("concept_stats") or {}), ctx.manifest)
    parsed, model = _ask_json(api_key, sys_p, user_p, action="generate_unit_mcq", subject=ctx.slug, item_id=mod["id"], item_title=f"{mod['title']} · u{unit['index']} {unit['title']}", temp=0.5, err="failed to generate unit questions")

    ts, batch_id = utc_now(), f"ub-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    seen, new_qs, skipped, diff_counts = list(prior), [], 0, {}
    for idx, q in enumerate(parsed.get("questions") or [], 1):
        stem, choices = _s(q, "question"), clean_str_list(q.get("choices"))
        if not stem or len(choices) < 3:
            continue
        if _is_near_duplicate(stem, seen):
            skipped += 1; continue
        seen.append(stem)
        diff = d if (d := _s(q, "difficulty", "applied").lower()) in ("foundation", "applied", "exam-hard") else "applied"
        diff_counts[diff] = diff_counts.get(diff, 0) + 1
        new_qs.append({
            "id": f"umcq-{unit_id}-{batch_id}-{idx}", "question": stem, "choices": choices[:4],
            "correct_index": max(0, min(len(choices) - 1, int(q.get("correct_index") or 0))),
            "difficulty": diff, "concept_tag": (_s(q, "concept_tag") or unit["title"])[:60],
            "explanation": _s(q, "explanation"), "batch_id": batch_id, "created_at": ts,
        })
    if not new_qs:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "gemini returned only duplicate or invalid questions — try generating again.")

    def persist(p: dict[str, Any]) -> dict[str, Any]:
        uq = dict(p["unit_quizzes"].get(unit_id) or {})
        active, retired = list(uq.get("active_questions") or []), list(uq.get("retired_stems") or [])
        if mode == "replace":
            retired.extend(s for old_q in active if (s := _s(old_q, "question")) and s not in retired)
        hist = [{
            "id": batch_id, "type": "generated", "ts": ts, "model": model, "count": len(new_qs), "mode": mode,
            "difficulties": diff_counts, "skipped_duplicates": skipped, "concepts": list(dict.fromkeys(q["concept_tag"] for q in new_qs))[:6],
        }, *(uq.get("history") or [])][:40]
        uq.update({"active_questions": (new_qs if mode == "replace" else active + new_qs)[-30:], "retired_stems": retired[-120:], "concept_stats": dict(uq.get("concept_stats") or {}), "history": hist})
        p["unit_quizzes"][unit_id] = uq
        return uq

    prog_out, uq_out = update_progress(ctx.progress_path, persist)
    return {"added": new_qs, "skipped_duplicates": skipped, "unit_quiz": uq_out, "progress": prog_out}


def handle_quick_learn(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    scope, target_id, module_id = _s(body, "scope", "unit").lower(), _s(body, "target_id"), _s(body, "module_id")
    sys_p, user_p, title, usage_id = build_quick_learn_prompts(ctx.curriculum, scope, target_id, module_id, ctx.manifest)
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


def _collect_unit_source_text(unit: dict[str, Any], limit: int = 12000) -> str:
    secs = unit.get("sections") or []
    parts: list[str] = []
    if h := strip_html_tags(unit.get("html") or ""):
        parts.append(h)
    for sec in secs:
        sec_title = str(sec.get("title") or "").strip()
        if sec_title:
            parts.append(f"## {sec_title}")
        if sh := strip_html_tags(sec.get("html") or ""):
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


def handle_study_note(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    api_key, _ = require_api_key()
    scope = "module" if _s(body, "scope", "unit").lower() == "module" else "unit"
    mode = m if (m := _s(body, "mode", "summary").lower()) in ("summary", "key_points", "formulas", "exam_notes") else "summary"
    target_id = _s(body, "target_id")
    module_id = _s(body, "module_id") or (target_id if scope == "module" else "")

    if scope == "unit":
        mod, unit = require_unit(ctx.curriculum, module_id, target_id)
        title = f"{mod['title']} · unit {unit['index']}: {unit['title']}"
        source_text = _collect_unit_source_text(unit, limit=22000 if mode == "exam_notes" else 13000)
        item_id = mod["id"]
    else:
        _, mod = require_item(ctx.curriculum, target_id or module_id)
        target_id = mod["id"]
        title = mod["title"]
        max_chars = 24000 if mode == "exam_notes" else 16000
        per_unit = 3600 if mode == "exam_notes" else 2600
        chunks = [f"### Unit {u['index']}: {u['title']}\n{_collect_unit_source_text(u, limit=per_unit)}" for u in (mod.get("units") or [])]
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
    turns.append({"role": "model", "text": reply, "ts": ts_now})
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
        "turns": turns[-30:],
    }
    upsert_conversation(conv_record)
    return {"conversation": conv_record, "reply": reply}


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
