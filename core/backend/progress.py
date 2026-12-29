"""Per-subject progress persistence, Ebbinghaus spaced-repetition decay, pace scoring, and handlers."""

from __future__ import annotations

import base64, json, math, re, threading, uuid
from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable

from core.backend.config import ApiError, atomic_write_json, utc_now
from core.backend.prompts import clean_str_list

_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[Path, threading.Lock] = {}
PROGRESS_DICT_KEYS = (
    "read_units", "checked_skills", "notes", "draft_answers", "assessments", "chats",
    "flashcard_status", "custom_flashcards", "custom_mcqs", "mcq_keys", "unit_quizzes", "unit_checklists", "checklist_quizzes",
    "unit_challenges", "quick_learns", "textbooks", "video_notes", "study_notes", "mindmaps", "text_highlights", "study_plan", "notebooklm_links",
    "source_materials", "voice_reflections", "voice_asks", "recap_scores",
)
_RECALL_RULES = {"reread": (0.78, 1.18, 1.04), "flashcard": (1.0, 1.32, 1.06), "unit_quiz": (1.0, 1.45, 1.08)}


def _lock_for(path: Path) -> threading.Lock:
    resolved = path.resolve()
    with _LOCKS_GUARD:
        lock = _PATH_LOCKS.get(resolved)
        if lock is None:
            lock = threading.Lock()
            _PATH_LOCKS[resolved] = lock
        return lock


def _s(body: dict[str, Any], key: str, default: str = "") -> str:
    return str(body.get(key) or default).strip()


def default_progress() -> dict[str, Any]:
    return {
        "updated_at": utc_now(),
        **{k: {} for k in PROGRESS_DICT_KEYS},
        "custom_links": [],
        "deadlines": [],
        "deadlines_seeded": False,
        "gcal_last_pushed_at": "",
        "study_sessions": [],
        "error_log": [],
    }


def _read_unlocked(path: Path) -> dict[str, Any]:
    if not path.exists():
        prog = default_progress()
        atomic_write_json(path, prog)
        return prog
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        raw = {}
    return {**default_progress(), **(raw if isinstance(raw, dict) else {})}


def _write_unlocked(path: Path, prog: dict[str, Any]) -> dict[str, Any]:
    prog["updated_at"] = utc_now()
    atomic_write_json(path, prog)
    return prog


def load_progress(path: Path) -> dict[str, Any]:
    with _lock_for(path):
        return _read_unlocked(path)


def save_progress(path: Path, prog: dict[str, Any]) -> dict[str, Any]:
    with _lock_for(path):
        return _write_unlocked(path, prog)


def update_progress(path: Path, fn: Callable[[dict[str, Any]], Any]) -> tuple[dict[str, Any], Any]:
    with _lock_for(path):
        prog = _read_unlocked(path)
        result = fn(prog)
        _write_unlocked(path, prog)
        return prog, result


def _parse_utc(ts_str: str | None) -> datetime | None:
    if not ts_str:
        return None
    try:
        return datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def compute_decayed_score(
    base_score: int | float | None, last_recalled_at: str | None,
    stability_days: float = 4.0, now_dt: datetime | None = None,
) -> dict[str, Any]:
    if base_score is None:
        return {"effective_score": None, "base_score": None, "decay": 0, "days_since": 0.0, "stability_days": stability_days, "state": "unscored"}
    base = max(0, min(100, int(round(float(base_score)))))
    stab = max(1.5, min(60.0, float(stability_days or 4.0)))
    dt = _parse_utc(last_recalled_at)
    days = max(0.0, ((now_dt or datetime.now(timezone.utc)) - dt).total_seconds() / 86400.0) if dt else 0.0
    eff = base if days <= 1.0 else max(0, min(100, int(round(base * (0.25 + 0.75 * math.exp(-(days - 1.0) / stab))))))
    decay = max(0, base - eff)
    st = "fresh" if (decay == 0 and days <= 1.5) else "good" if decay <= 10 else "fading" if decay <= 22 else "due"
    return {"effective_score": eff, "base_score": base, "decay": decay, "days_since": round(days, 2), "stability_days": round(stab, 1), "state": st}


def _round_half_up(val: float) -> int:
    return int(math.floor(val + 0.5))


def compute_bullet_retention(pt: dict[str, Any], now_dt: datetime | None = None) -> dict[str, Any]:
    now = now_dt or datetime.now(timezone.utc)
    status = str(pt.get("status") or "untested")
    if status == "correct":
        dec = compute_decayed_score(
            100,
            pt.get("last_recalled_at") or pt.get("last_tested_at"),
            float(pt.get("stability_days") or 4.0),
            now_dt=now,
        )
        return {**dec, "tested": True}
    if status == "incorrect":
        dt = _parse_utc(pt.get("last_tested_at") or pt.get("last_recalled_at"))
        days = max(0.0, (now - dt).total_seconds() / 86400.0) if dt else 0.0
        stab = round(max(1.5, min(60.0, float(pt.get("stability_days") or 2.5))), 1)
        return {
            "tested": True, "effective_score": 0, "base_score": 0, "decay": 0,
            "days_since": round(days, 2), "stability_days": stab, "state": "incorrect",
        }
    return {
        "tested": False, "effective_score": 0, "base_score": 0, "decay": 0,
        "days_since": 0.0, "stability_days": 4.0, "state": "untested",
    }


def compute_checklist_stats(points: list[dict[str, Any]], now_dt: datetime | None = None) -> dict[str, Any]:
    now = now_dt or datetime.now(timezone.utc)
    total = len(points)
    if total == 0:
        return {
            "total": 0, "covered_count": 0, "covered_pct": 0,
            "correct_count": 0, "incorrect_count": 0, "untested_count": 0,
            "decayed_count": 0, "fresh_count": 0,
            "effective_score": None, "base_score": None, "decay": 0,
            "days_since": 0.0, "stability_days": 4.0, "state": "unscored",
        }
    rets = [compute_bullet_retention(pt, now_dt=now) for pt in points]
    correct_count = sum(1 for pt in points if pt.get("status") == "correct")
    incorrect_count = sum(1 for pt in points if pt.get("status") == "incorrect")
    untested_count = total - correct_count - incorrect_count
    covered_count = correct_count + incorrect_count
    covered_pct = _round_half_up((covered_count * 100.0) / total)
    decayed_count = sum(1 for pt, r in zip(points, rets) if pt.get("status") == "correct" and r["decay"] >= 5)
    fresh_count = correct_count - decayed_count

    if covered_count == 0:
        return {
            "total": total, "covered_count": 0, "covered_pct": 0,
            "correct_count": 0, "incorrect_count": 0, "untested_count": untested_count,
            "decayed_count": 0, "fresh_count": 0,
            "effective_score": None, "base_score": None, "decay": 0,
            "days_since": 0.0, "stability_days": 4.0, "state": "unscored",
        }

    effective_score = max(0, min(100, _round_half_up(sum(int(r["effective_score"] or 0) for r in rets) / total)))
    base_score = max(0, min(100, _round_half_up((correct_count * 100.0) / total)))
    decay = max(0, base_score - effective_score)
    tested_days = [r["days_since"] for r in rets if r["tested"]]
    days_since = round(min(tested_days) if tested_days else 0.0, 2)
    correct_stabs = [r["stability_days"] for pt, r in zip(points, rets) if pt.get("status") == "correct"]
    stability_days = round(sum(correct_stabs) / len(correct_stabs), 1) if correct_stabs else 4.0
    st = "fresh" if (decay == 0 and days_since <= 1.5) else "good" if decay <= 10 else "fading" if decay <= 22 else "due"
    return {
        "total": total, "covered_count": covered_count, "covered_pct": covered_pct,
        "correct_count": correct_count, "incorrect_count": incorrect_count, "untested_count": untested_count,
        "decayed_count": decayed_count, "fresh_count": fresh_count,
        "effective_score": effective_score, "base_score": base_score, "decay": decay,
        "days_since": days_since, "stability_days": stability_days, "state": st,
    }


def compute_unit_decayed_score(
    unit_id: str, prog: dict[str, Any], now_dt: datetime | None = None
) -> dict[str, Any]:
    now = now_dt or datetime.now(timezone.utc)
    cl = (prog.get("unit_checklists") or {}).get(unit_id) or {}
    pts = cl.get("points") or []
    if pts:
        st = compute_checklist_stats(pts, now_dt=now)
        if st["effective_score"] is not None:
            return st
    uq = (prog.get("unit_quizzes") or {}).get(unit_id)
    if uq and isinstance(uq.get("latest_score"), (int, float)):
        return compute_decayed_score(
            uq.get("latest_score"),
            uq.get("last_recalled_at") or uq.get("updated_at"),
            float(uq.get("stability_days") or 4.0),
            now_dt=now,
        )
    return compute_decayed_score(None, None, 4.0, now_dt=now)


def compute_module_decayed_score(
    mod: dict[str, Any], prog: dict[str, Any], now_dt: datetime | None = None
) -> dict[str, Any]:
    """50/50 combined module score (50% combined checklist / units avg + 50% end test; provisional when one half exists)."""
    now = now_dt or datetime.now(timezone.utc)
    assessments = prog.get("assessments") or {}
    unit_checklists = prog.get("unit_checklists") or {}
    a = assessments.get(mod["id"])
    end_dec = (
        compute_decayed_score(a.get("score"), a.get("last_recalled_at") or a.get("updated_at"), float(a.get("stability_days") or 4.0), now_dt=now)
        if (a and isinstance(a.get("score"), (int, float)))
        else compute_decayed_score(None, None, 4.0, now_dt=now)
    )

    combined_pts = [
        pt
        for u in (mod.get("units") or [])
        for pt in ((unit_checklists.get(u["id"]) or {}).get("points") or [])
    ]
    cl_stats = compute_checklist_stats(combined_pts, now_dt=now) if combined_pts else None

    if cl_stats and cl_stats["effective_score"] is not None:
        has_units = True
        units_eff = float(cl_stats["effective_score"])
        units_base = float(cl_stats["base_score"])
        units_min_days = float(cl_stats["days_since"])
        units_avg_stab = float(cl_stats["stability_days"])
    else:
        unit_decs = []
        for u in (mod.get("units") or []):
            ud = compute_unit_decayed_score(u["id"], prog, now_dt=now)
            if ud["effective_score"] is not None:
                unit_decs.append(ud)
        has_units = len(unit_decs) > 0
        units_eff = (sum(d["effective_score"] for d in unit_decs) / len(unit_decs)) if has_units else None
        units_base = (sum(d["base_score"] for d in unit_decs) / len(unit_decs)) if has_units else None
        units_min_days = min(d["days_since"] for d in unit_decs) if has_units else 0.0
        units_avg_stab = (sum(d["stability_days"] for d in unit_decs) / len(unit_decs)) if has_units else 4.0

    has_end = end_dec["effective_score"] is not None
    if not has_units and not has_end:
        return end_dec

    if has_units and has_end:
        eff = _round_half_up(0.5 * units_eff + 0.5 * end_dec["effective_score"])
        base = _round_half_up(0.5 * units_base + 0.5 * end_dec["base_score"])
        days = min(end_dec["days_since"], units_min_days)
        stab = round((end_dec["stability_days"] + units_avg_stab) / 2.0, 1)
    elif has_units:
        eff = _round_half_up(units_eff)
        base = _round_half_up(units_base)
        days = units_min_days
        stab = round(units_avg_stab, 1)
    else:
        return end_dec

    decay = max(0, base - eff)
    st = "fresh" if (decay == 0 and days <= 1.5) else "good" if decay <= 10 else "fading" if decay <= 22 else "due"
    return {"effective_score": eff, "base_score": base, "decay": decay, "days_since": round(days, 2), "stability_days": stab, "state": st}


def next_stability_days(prev: dict[str, Any], score: int, *, strict: bool = True, now_dt: datetime | None = None) -> float:
    prev_stab = float(prev.get("stability_days") or 4.0)
    prev_dt = _parse_utc(prev.get("last_recalled_at") or prev.get("updated_at"))
    elapsed = (((now_dt or datetime.now(timezone.utc)) - prev_dt).total_seconds() / 86400.0) if prev_dt else 0.0
    if strict:
        if not prev:
            return 4.5 if score >= 80 else 3.5 if score >= 60 else 2.5
        growth = (1.75 if score >= 80 else 1.35 if score >= 60 else 0.85) if elapsed >= 0.5 else (1.12 if score >= 75 else 1.0)
    else:
        if not prev_dt:
            return 4.5 if score >= 80 else 3.5
        growth = (1.7 if score >= 80 else 1.25) if elapsed >= 0.5 else 1.1
    return max(2.0, min(45.0, round(prev_stab * growth, 2)))


def compute_pace_adjusted_score(attempts: list[dict[str, Any]], timed: bool = True, target_sec: int = 90) -> dict[str, Any]:
    total = len(attempts)
    if total == 0:
        return {"score": 0, "accuracy_score": 0, "pace_delta": 0, "correct": 0, "total": 0, "avg_sec": 0, "total_sec": 0, "per_question": []}
    fast_cut, pace_cut, slow_cut = int(round(target_sec * (2 / 3))), int(round(target_sec * 1.17)), int(round(target_sec * 1.67))
    correct, weighted, total_sec, per_q = 0, 0.0, 0, []
    for a in attempts:
        is_ok, sec = bool(a.get("is_correct")), max(1, int(round(float(a.get("seconds") or target_sec))))
        total_sec += sec; correct += int(is_ok)
        label, base_m = (
            ("untimed", 1.0) if not timed else ("fast", 1.05) if sec <= fast_cut else
            ("on pace", 1.0) if sec <= pace_cut else ("slow", 0.92) if sec <= slow_cut else ("over pace", 0.82)
        )
        mult = base_m if is_ok else 0.0
        weighted += mult
        per_q.append({"q_id": a.get("q_id"), "is_correct": is_ok, "seconds": sec, "pace_label": label, "multiplier": mult})
    acc, adj = int(round((correct / total) * 100)), max(0, min(100, int(round((weighted / total) * 100))))
    return {"score": adj, "accuracy_score": acc, "pace_delta": adj - acc, "correct": correct, "total": total, "avg_sec": int(round(total_sec / total)), "total_sec": total_sec, "per_question": per_q}


def parse_feedback_payload(raw_text: str) -> dict[str, Any]:
    text, parsed = raw_text.strip(), None
    for pat, grp in ((r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", 1), (r"\{[\s\S]*\}", 0)):
        if parsed is None and (m := re.search(pat, text, re.IGNORECASE)):
            try:
                parsed = json.loads(m.group(grp))
            except json.JSONDecodeError:
                parsed = None
    if isinstance(parsed, dict) and "score" in parsed:
        return {
            "score": max(0, min(100, int(round(float(parsed["score"]))))),
            "summary": str(parsed.get("summary") or "").strip(),
            "strengths": clean_str_list(parsed.get("strengths")),
            "gaps": clean_str_list(parsed.get("gaps")),
            "next_steps": clean_str_list(parsed.get("next_steps")),
            "skill_breakdown": parsed.get("skill_breakdown") or [],
        }
    m_score = (
        re.search(r"(?:score|grade|rating)[^\d]{0,12}(\d{1,3})\s*(?:/\s*100|%)", text, re.IGNORECASE)
        or re.search(r"\b(\d{1,3})\s*/\s*100\b", text)
    )
    if not m_score:
        raise ValueError("Could not find a JSON feedback block or a '/100' score in the pasted text.")
    return {"score": max(0, min(100, int(m_score.group(1)))), "summary": text[:1500], "strengths": [], "gaps": [], "next_steps": [], "skill_breakdown": []}


def _record_assessment_in_place(prog: dict[str, Any], item_id: str, assessment: dict[str, Any], source: str) -> dict[str, Any]:
    prev = prog["assessments"].get(item_id) or {}
    ts, score, summary = utc_now(), max(0, min(100, int(round(float(assessment["score"]))))), str(assessment.get("summary") or "").strip()
    history = [{"score": score, "source": source, "ts": ts, "summary": summary[:200]}, *(prev.get("history") or [])][:20]
    entry = {
        "score": score, "summary": summary, "strengths": list(assessment.get("strengths") or []),
        "gaps": list(assessment.get("gaps") or []), "next_steps": list(assessment.get("next_steps") or []),
        "skill_breakdown": list(assessment.get("skill_breakdown") or []), "source": source,
        "updated_at": ts, "last_recalled_at": ts, "stability_days": next_stability_days(prev, score, strict=True),
        "recall_count": int(prev.get("recall_count") or 0) + 1, "history": history,
    }
    prog["assessments"][item_id] = entry
    return entry


def _apply_recall_in_place(prog: dict[str, Any], item_id: str = "", kind: str = "reread", unit_id: str = "") -> None:
    ts, now_dt = utc_now(), datetime.now(timezone.utc)
    if item_id and item_id in prog["assessments"]:
        a = dict(prog["assessments"][item_id])
        prev_stab = float(a.get("stability_days") or 4.0)
        dec = compute_decayed_score(a.get("score"), a.get("last_recalled_at") or a.get("updated_at"), prev_stab, now_dt=now_dt)
        base = dec["base_score"] or int(a.get("score") or 0)
        eff = dec["effective_score"] if dec["effective_score"] is not None else base
        ratio, g_spaced, g_same = _RECALL_RULES.get(kind, _RECALL_RULES["unit_quiz"])
        rec = min(base, int(round(eff + (base - eff) * ratio))) if (ratio < 1.0 and dec["decay"] > 0) else base
        a.update({
            "score": max(eff, rec), "last_recalled_at": ts,
            "stability_days": max(2.5, min(45.0, round(prev_stab * (g_spaced if dec["days_since"] >= 0.5 else g_same), 2))),
            "recall_count": int(a.get("recall_count") or 1) + 1, "last_recall_kind": kind,
        })
        prog["assessments"][item_id] = a
    if unit_id and unit_id in prog["unit_quizzes"]:
        uq = dict(prog["unit_quizzes"][unit_id])
        if isinstance(uq.get("latest_score"), (int, float)):
            uq["last_recalled_at"] = ts
            uq["stability_days"] = max(2.5, min(45.0, round(float(uq.get("stability_days") or 4.0) * (1.2 if kind == "reread" else 1.35), 2)))
            prog["unit_quizzes"][unit_id] = uq


# Subject-scoped HTTP handlers (ctx: SubjectContext)
def handle_put_progress(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    def mutate(p: dict[str, Any]) -> None:
        for k in PROGRESS_DICT_KEYS:
            if k in body and isinstance(body[k], dict):
                p[k] = body[k]
        if "custom_links" in body and isinstance(body["custom_links"], list):
            p["custom_links"] = body["custom_links"]
        if "study_sessions" in body and isinstance(body["study_sessions"], list):
            p["study_sessions"] = body["study_sessions"]
        if "error_log" in body and isinstance(body["error_log"], list):
            p["error_log"] = body["error_log"]
        if "deadlines_seeded" in body:
            p["deadlines_seeded"] = bool(body["deadlines_seeded"])
        if "gcal_last_pushed_at" in body:
            p["gcal_last_pushed_at"] = str(body.get("gcal_last_pushed_at") or "")[:40]
    return update_progress(ctx.progress_path, mutate)[0]


def handle_recall(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    k = _s(body, "kind", "reread").lower()
    kind = k if k in _RECALL_RULES else "reread"
    return update_progress(ctx.progress_path, lambda p: _apply_recall_in_place(p, item_id=_s(body, "item_id"), kind=kind, unit_id=_s(body, "unit_id")))[0]


def handle_unit_read(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    uid, mid, is_read = _s(body, "unit_id"), _s(body, "module_id"), bool(body.get("read"))
    def mutate(p: dict[str, Any]) -> None:
        if is_read:
            p["read_units"][uid] = True
            if mid or uid:
                _apply_recall_in_place(p, item_id=mid, kind="reread", unit_id=uid)
        else:
            p["read_units"].pop(uid, None)
    return update_progress(ctx.progress_path, mutate)[0]


def handle_skill_check(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    k, chk = _s(body, "key"), bool(body.get("checked"))
    return update_progress(ctx.progress_path, lambda p: p["checked_skills"].__setitem__(k, True) if chk else p["checked_skills"].pop(k, None))[0]


def handle_note(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    return update_progress(ctx.progress_path, lambda p: p["notes"].__setitem__(_s(body, "item_id"), str(body.get("note") or "")))[0]


def handle_draft_answer(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    iid, qi, ans = _s(body, "item_id"), str(body.get("q_idx") or "0"), str(body.get("answer") or "")
    return update_progress(ctx.progress_path, lambda p: p["draft_answers"].setdefault(iid, {}).__setitem__(qi, ans))[0]


def handle_assessment(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    iid = _s(body, "item_id")
    if not iid or "score" not in body:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id and score are required")
    prog, entry = update_progress(ctx.progress_path, lambda p: _record_assessment_in_place(p, iid, body, str(body.get("source") or "manual")))
    return {"assessment": entry, "progress": prog}


def handle_pop_key(ctx: Any, bucket: str, field: str, body: dict[str, Any]) -> dict[str, Any]:
    return update_progress(ctx.progress_path, lambda p: p[bucket].pop(_s(body, field), None))[0]


def handle_import_feedback(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    iid, raw = _s(body, "item_id"), _s(body, "raw_text")
    if not iid or not raw:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id and raw_text are required")
    try:
        parsed_fb = parse_feedback_payload(raw)
    except ValueError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc)) from exc
    prog, entry = update_progress(ctx.progress_path, lambda p: _record_assessment_in_place(p, iid, parsed_fb, "gemini_paste"))
    return {"assessment": entry, "progress": prog}


def handle_flashcard_status(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    cid, iid, st = _s(body, "card_id"), _s(body, "item_id"), _s(body, "status")
    def mutate(p: dict[str, Any]) -> None:
        (p["flashcard_status"].__setitem__(cid, st) if st in ("mastered", "review") else p["flashcard_status"].pop(cid, None))
        if st == "mastered" and iid:
            _apply_recall_in_place(p, item_id=iid, kind="flashcard")
    return update_progress(ctx.progress_path, mutate)[0]


def handle_flashcard_add(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    iid, front, back = _s(body, "item_id"), _s(body, "front"), _s(body, "back")
    if not iid or not front or not back:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id, front, and back are required")
    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        cards = list(p["custom_flashcards"].get(iid) or [])
        card = {
            "id": f"ufc-{iid}-{datetime.now(timezone.utc).strftime('%H%M%S')}-{len(cards) + 1}",
            "front": front, "back": back, "tag": _s(body, "tag", "custom"), "unit_index": body.get("unit_index"),
            "match_type": _s(body, "match_type", "snippet"), "match_key": _s(body, "match_key", front).lower()[:140], "custom": True,
        }
        p["custom_flashcards"][iid] = [*cards, card][-120:]
        return card
    prog, card = update_progress(ctx.progress_path, mutate)
    return {"card": card, "progress": prog}


def handle_flashcards_commit(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    item_id = _s(body, "item_id")
    raw_cards = body.get("cards") or []
    replace = bool(body.get("replace"))
    if not item_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id is required")
    if not isinstance(raw_cards, list) or not raw_cards:
        raise ApiError(HTTPStatus.BAD_REQUEST, "select at least one valid flashcard to add")

    ts = utc_now()
    cleaned_inputs: list[dict[str, Any]] = []
    for c in raw_cards:
        if not isinstance(c, dict):
            continue
        front = _s(c, "front")[:600]
        back = _s(c, "back")[:1500]
        if not front or not back:
            continue
        ctype = ct if (ct := _s(c, "card_type", "concept").lower()) in ("concept", "formula", "trap", "compare") else "concept"
        cleaned_inputs.append({
            "front": front,
            "back": back,
            "tag": _s(c, "tag", "curated")[:60] or "curated",
            "card_type": ctype,
            "source_ref": _s(c, "source_ref")[:160],
        })
    if not cleaned_inputs:
        raise ApiError(HTTPStatus.BAD_REQUEST, "select at least one valid flashcard to add")

    def mutate(p: dict[str, Any]) -> list[dict[str, Any]]:
        bucket = dict(p.get("custom_flashcards") or {})
        old_cards = [c for c in (bucket.get(item_id) or []) if isinstance(c, dict)]
        existing = [] if replace else old_cards
        if replace:
            statuses = dict(p.get("flashcard_status") or {})
            for oc in old_cards:
                if oc.get("id"):
                    statuses.pop(oc["id"], None)
            p["flashcard_status"] = statuses

        seen_fronts = {str(c.get("front") or "").strip().lower() for c in existing}
        added: list[dict[str, Any]] = []
        for item in cleaned_inputs:
            key = item["front"].strip().lower()
            if key in seen_fronts:
                continue
            seen_fronts.add(key)
            added.append({
                "id": f"cfc-{item_id}-{uuid.uuid4().hex[:8]}",
                "front": item["front"],
                "back": item["back"],
                "tag": item["tag"],
                "card_type": item["card_type"],
                "source_ref": item["source_ref"],
                "curated": True,
                "created_at": ts,
            })
        bucket[item_id] = (existing + added)[-120:]
        p["custom_flashcards"] = bucket
        return added

    prog, added = update_progress(ctx.progress_path, mutate)
    return {"added": added, "count": len(added), "progress": prog}


def handle_flashcard_update(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    item_id, card_id = _s(body, "item_id"), _s(body, "id")
    front, back = _s(body, "front")[:600], _s(body, "back")[:1500]
    if not item_id or not card_id or not front or not back:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id, id, front, and back are required")

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        bucket = dict(p.get("custom_flashcards") or {})
        cards = [dict(c) for c in (bucket.get(item_id) or []) if isinstance(c, dict)]
        target = next((c for c in cards if c.get("id") == card_id), None)
        if target is None:
            raise ApiError(HTTPStatus.NOT_FOUND, "flashcard not found")
        target["front"] = front
        target["back"] = back
        if "tag" in body:
            target["tag"] = _s(body, "tag", "curated")[:60] or "curated"
        target["updated_at"] = utc_now()
        bucket[item_id] = [target if c.get("id") == card_id else c for c in cards]
        p["custom_flashcards"] = bucket
        return target

    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"card": saved, "progress": prog}


def handle_flashcard_delete(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    item_id, card_id = _s(body, "item_id"), _s(body, "id")
    if not item_id or not card_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id and id are required")

    def mutate(p: dict[str, Any]) -> dict[str, Any] | None:
        bucket = dict(p.get("custom_flashcards") or {})
        cards = [c for c in (bucket.get(item_id) or []) if isinstance(c, dict)]
        gone = next((c for c in cards if c.get("id") == card_id), None)
        remaining = [c for c in cards if c.get("id") != card_id]
        if remaining:
            bucket[item_id] = remaining
        else:
            bucket.pop(item_id, None)
        p["custom_flashcards"] = bucket
        statuses = dict(p.get("flashcard_status") or {})
        statuses.pop(card_id, None)
        p["flashcard_status"] = statuses
        return gone

    prog, removed = update_progress(ctx.progress_path, mutate)
    return {"removed": removed, "progress": prog}


def handle_voice_reflect_delete(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    unit_id, session_id = _s(body, "unit_id"), _s(body, "session_id")
    if not unit_id or not session_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "unit_id and session_id are required")

    def mutate(p: dict[str, Any]) -> bool:
        vr = dict(p.get("voice_reflections") or {})
        sessions = [s for s in (vr.get(unit_id) or []) if isinstance(s, dict)]
        remaining = [s for s in sessions if s.get("id") != session_id]
        removed = len(remaining) != len(sessions)
        if remaining:
            vr[unit_id] = remaining
        else:
            vr.pop(unit_id, None)
        p["voice_reflections"] = vr
        return removed

    prog, removed = update_progress(ctx.progress_path, mutate)
    return {"removed": removed, "progress": prog}


def handle_link_add(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    src, tgt, label = _s(body, "source"), _s(body, "target"), _s(body, "label")[:60]
    if not src or not tgt or src == tgt:
        raise ApiError(HTTPStatus.BAD_REQUEST, "select two different nodes to link")
    def mutate(p: dict[str, Any]) -> None:
        links = list(p.get("custom_links") or [])
        if not any({l.get("source"), l.get("target")} == {src, tgt} for l in links):
            p["custom_links"] = [*links, {"id": f"link-{len(links) + 1}-{datetime.now(timezone.utc).strftime('%H%M%S')}", "source": src, "target": tgt, "label": label, "ts": utc_now()}]
    return update_progress(ctx.progress_path, mutate)[0]


def handle_link_remove(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    lid = _s(body, "id")
    return update_progress(ctx.progress_path, lambda p: p.__setitem__("custom_links", [l for l in (p.get("custom_links") or []) if l.get("id") != lid]))[0]


def handle_notebooklm_link(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    key, url = _s(body, "key"), _s(body, "url")
    if not key:
        raise ApiError(HTTPStatus.BAD_REQUEST, "key is required")
    if url and not re.match(r"^https?://", url, re.I):
        raise ApiError(HTTPStatus.BAD_REQUEST, "url must start with http:// or https://")
    return update_progress(
        ctx.progress_path,
        lambda p: p["notebooklm_links"].__setitem__(key, url) if url else p["notebooklm_links"].pop(key, None),
    )[0]


def _apply_bullet_attempts_in_place(prog: dict[str, Any], attempts: list[dict[str, Any]], ts: str) -> dict[str, int]:
    """Update unit_checklists point states (correct -> decay-tracked stability, incorrect -> flagged) from quiz attempts."""
    checklists = prog.setdefault("unit_checklists", {})
    summary = {"updated": 0, "right": 0, "wrong": 0}
    for a in attempts:
        pid = str(a.get("point_id") or "").strip()
        if not pid:
            continue
        pref_uid = str(a.get("unit_id") or "").strip()
        candidate_uids = [pref_uid] if (pref_uid and pref_uid in checklists) else list(checklists.keys())
        hit = None
        for uid in candidate_uids:
            cl = checklists.get(uid) or {}
            for pt in (cl.get("points") or []):
                if pt.get("id") == pid:
                    hit = pt
                    break
            if hit is not None:
                break
        if hit is None:
            continue
        is_ok = bool(a.get("is_correct"))
        hit["last_tested_at"] = ts
        if is_ok:
            prev_stab = float(hit.get("stability_days") or 4.0)
            prev_rec = hit.get("last_recalled_at")
            hit["status"] = "correct"
            hit["right_count"] = int(hit.get("right_count") or 0) + 1
            hit["last_recalled_at"] = ts
            hit["stability_days"] = (
                next_stability_days({"last_recalled_at": prev_rec, "stability_days": prev_stab}, 100, strict=True)
                if prev_rec
                else 4.5
            )
            summary["right"] += 1
        else:
            prev_stab = float(hit.get("stability_days") or 4.0)
            hit["status"] = "incorrect"
            hit["wrong_count"] = int(hit.get("wrong_count") or 0) + 1
            hit["stability_days"] = round(max(2.0, prev_stab * 0.6), 1)
            summary["wrong"] += 1
        summary["updated"] += 1
    return summary


def handle_unit_quiz_submit(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    uid, attempts = _s(body, "unit_id"), body.get("attempts") or []
    default_target = int(ctx.manifest.get("pace_target_sec") or 90)
    timed, target_sec, mid = bool(body.get("timed", True)), max(20, min(300, int(body.get("target_sec") or default_target))), _s(body, "module_id")
    if not uid or not attempts:
        raise ApiError(HTTPStatus.BAD_REQUEST, "unit_id and attempts are required")
    scoring = compute_pace_adjusted_score(attempts, timed=timed, target_sec=target_sec)
    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        uq = dict(p["unit_quizzes"].get(uid) or {})
        cstats = dict(uq.get("concept_stats") or {})
        for a in attempts:
            if not (tag := str(a.get("concept_tag") or "").strip()):
                continue
            cs = dict(cstats.get(tag) or {"right": 0, "wrong": 0, "avg_sec": 0, "attempts": 0})
            k, prev_n = ("right" if a.get("is_correct") else "wrong"), int(cs.get("attempts", 0))
            sec = max(1, int(round(float(a.get("seconds") or target_sec))))
            cs[k], cs["avg_sec"], cs["attempts"] = int(cs.get(k, 0)) + 1, int(round(((cs.get("avg_sec", 0) * prev_n) + sec) / (prev_n + 1))), prev_n + 1
            cstats[tag] = cs
        ts = utc_now()
        enriched = [{**a, "unit_id": a.get("unit_id") or uid} for a in attempts]
        bullet_updates = _apply_bullet_attempts_in_place(p, enriched, ts)
        hist = [{
            "id": f"ua-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}", "type": "attempt", "ts": ts,
            "timed": timed, "target_sec": target_sec, **{k: scoring[k] for k in ("score", "accuracy_score", "pace_delta", "correct", "total", "avg_sec", "total_sec")},
        }, *(uq.get("history") or [])][:40]
        uq.update({
            "concept_stats": cstats, "history": hist, "latest_score": scoring["score"], "latest_accuracy": scoring["accuracy_score"],
            "latest_avg_sec": scoring["avg_sec"], "latest_pace_delta": scoring["pace_delta"], "updated_at": ts, "last_recalled_at": ts,
            "stability_days": next_stability_days(uq, scoring["score"], strict=False),
        })
        p["unit_quizzes"][uid] = uq
        if mid:
            _apply_recall_in_place(p, item_id=mid, kind="unit_quiz")
        cl_pts = ((p.get("unit_checklists") or {}).get(uid) or {}).get("points") or []
        cl_stats = compute_checklist_stats(cl_pts) if cl_pts else None
        return {"unit_quiz": uq, "bullet_updates": bullet_updates, "checklist_stats": cl_stats}
    prog, res = update_progress(ctx.progress_path, mutate)
    return {"scoring": scoring, "unit_quiz": res["unit_quiz"], "bullet_updates": res["bullet_updates"], "checklist_stats": res["checklist_stats"], "progress": prog}


def handle_checklist_quiz_submit(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    mid, attempts = _s(body, "module_id"), body.get("attempts") or []
    default_target = int(ctx.manifest.get("pace_target_sec") or 90)
    timed, target_sec = bool(body.get("timed", True)), max(20, min(300, int(body.get("target_sec") or default_target)))
    if not mid or not attempts:
        raise ApiError(HTTPStatus.BAD_REQUEST, "module_id and attempts are required")
    scoring = compute_pace_adjusted_score(attempts, timed=timed, target_sec=target_sec)

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        ts = utc_now()
        bullet_updates = _apply_bullet_attempts_in_place(p, attempts, ts)
        cq = dict(p["checklist_quizzes"].get(mid) or {})
        hist = [{
            "id": f"cqa-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
            "type": "attempt", "ts": ts, "timed": timed, "target_sec": target_sec,
            "bullet_updates": bullet_updates,
            **{k: scoring[k] for k in ("score", "accuracy_score", "pace_delta", "correct", "total", "avg_sec", "total_sec")},
        }, *(cq.get("history") or [])][:40]
        cq.update({"history": hist, "updated_at": ts, "latest_score": scoring["score"]})
        p["checklist_quizzes"][mid] = cq
        _apply_recall_in_place(p, item_id=mid, kind="unit_quiz")
        return {"checklist_quiz": cq, "bullet_updates": bullet_updates}

    prog, res = update_progress(ctx.progress_path, mutate)
    return {"scoring": scoring, "checklist_quiz": res["checklist_quiz"], "bullet_updates": res["bullet_updates"], "progress": prog}


def handle_checklist_quiz_clear(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    mid, qid, reset_mem = _s(body, "module_id"), _s(body, "question_id"), bool(body.get("reset_memory"))
    if not mid:
        raise ApiError(HTTPStatus.BAD_REQUEST, "module_id is required")

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        cq = dict(p["checklist_quizzes"].get(mid) or {})
        active, retired = list(cq.get("active_questions") or []), list(cq.get("retired_stems") or [])
        retire = lambda q: retired.append(s) if (s := str(q.get("question") or "").strip()) and s not in retired else None
        if qid:
            cq.update({"active_questions": [q for q in active if q.get("id") != qid or (retire(q) and False)], "retired_stems": retired[-160:]})
        else:
            for q in active:
                retire(q)
            cq["active_questions"] = []
            if reset_mem:
                cq.update({"retired_stems": [], "history": []})
                cq.pop("latest_score", None)
                mod = next((m for m in (ctx.curriculum.get("modules") or []) if m.get("id") == mid), None)
                for u in (mod or {}).get("units") or []:
                    cl = (p.get("unit_checklists") or {}).get(u["id"])
                    if cl and isinstance(cl.get("points"), list):
                        for pt in cl["points"]:
                            pt["status"] = "untested"
                            pt["right_count"] = 0
                            pt["wrong_count"] = 0
                            pt.pop("last_tested_at", None)
                            pt.pop("last_recalled_at", None)
                            pt["stability_days"] = 4.0
            else:
                cq["retired_stems"] = retired[-160:]
        p["checklist_quizzes"][mid] = cq
        return cq

    prog, cq = update_progress(ctx.progress_path, mutate)
    return {"checklist_quiz": cq, "progress": prog}


def handle_unit_quiz_clear(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    uid, qid, reset_mem = _s(body, "unit_id"), _s(body, "question_id"), bool(body.get("reset_memory"))
    if not uid:
        raise ApiError(HTTPStatus.BAD_REQUEST, "unit_id is required")
    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        uq = dict(p["unit_quizzes"].get(uid) or {})
        active, retired = list(uq.get("active_questions") or []), list(uq.get("retired_stems") or [])
        retire = lambda q: retired.append(s) if (s := str(q.get("question") or "").strip()) and s not in retired else None
        if qid:
            uq.update({"active_questions": [q for q in active if q.get("id") != qid or (retire(q) and False)], "retired_stems": retired[-120:]})
        else:
            for q in active:
                retire(q)
            uq["active_questions"] = []
            if reset_mem:
                uq.update({"retired_stems": [], "concept_stats": {}, "history": []})
                for k in ("latest_score", "latest_accuracy", "latest_avg_sec"):
                    uq.pop(k, None)
                cl = (p.get("unit_checklists") or {}).get(uid)
                if cl and isinstance(cl.get("points"), list):
                    for pt in cl["points"]:
                        pt["status"] = "untested"
                        pt["right_count"] = 0
                        pt["wrong_count"] = 0
                        pt.pop("last_tested_at", None)
                        pt.pop("last_recalled_at", None)
                        pt["stability_days"] = 4.0
            else:
                uq["retired_stems"] = retired[-120:]
        p["unit_quizzes"][uid] = uq
        return uq
    prog, uq = update_progress(ctx.progress_path, mutate)
    return {"unit_quiz": uq, "progress": prog}


def handle_highlight_add(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    module_id = _s(body, "module_id", "general")
    text = _s(body, "text")[:2000]
    if not text:
        raise ApiError(HTTPStatus.BAD_REQUEST, "highlight text is required")
    entry = {
        "id": f"hl-{uuid.uuid4().hex[:10]}",
        "module_id": module_id,
        "unit_id": _s(body, "unit_id"),
        "unit_title": _s(body, "unit_title"),
        "unit_index": body.get("unit_index"),
        "text": text,
        "context": _s(body, "context")[:2000],
        "prefix": _s(body, "prefix")[:80],
        "suffix": _s(body, "suffix")[:80],
        "color": _s(body, "color", "amber") or "amber",
        "ts": utc_now(),
    }
    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        items = list(p["text_highlights"].get(module_id) or [])
        items.append(entry)
        p["text_highlights"][module_id] = items
        return entry
    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"highlight": saved, "progress": prog}


def handle_highlight_delete(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    module_id = _s(body, "module_id", "general")
    hl_id = _s(body, "highlight_id")
    if not hl_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "highlight_id is required")
    def mutate(p: dict[str, Any]) -> None:
        items = [h for h in (p["text_highlights"].get(module_id) or []) if h.get("id") != hl_id]
        if items:
            p["text_highlights"][module_id] = items
        else:
            p["text_highlights"].pop(module_id, None)
    prog = update_progress(ctx.progress_path, mutate)[0]
    return {"progress": prog}


def handle_study_plan_save(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    plan = body.get("study_plan")
    if not isinstance(plan, dict):
        raise ApiError(HTTPStatus.BAD_REQUEST, "study_plan object is required")
    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        clean = {
            "effective_pace": plan.get("effective_pace"),
            "required_pace": plan.get("required_pace"),
            "feasible": plan.get("feasible"),
            "finish_date": str(plan.get("finish_date") or ""),
            "exam_date": str(plan.get("exam_date") or "").strip(),
            "daily_target": max(1, min(10, int(plan.get("daily_target") or 2))),
            "days": [
                {
                    "date": str(d.get("date") or "").strip(),
                    "module_ids": [str(m) for m in (d.get("module_ids") or []) if str(m).strip()],
                    "note": str(d.get("note") or "").strip()[:140],
                    "kind": str(d.get("kind") or ("study" if d.get("module_ids") else "review")),
                }
                for d in (plan.get("days") or []) if isinstance(d, dict) and d.get("date")
            ],
            "strategy": str(plan.get("strategy") or "").strip()[:300],
            "updated_at": utc_now(),
        }
        p["study_plan"] = clean
        return clean
    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"study_plan": saved, "progress": prog}


def handle_sync_import(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    incoming = body.get("progress")
    if not isinstance(incoming, dict):
        raise ApiError(HTTPStatus.BAD_REQUEST, "progress object is required")
    def mutate(p: dict[str, Any]) -> None:
        base = default_progress()
        for k in PROGRESS_DICT_KEYS:
            if isinstance(incoming.get(k), dict):
                p[k] = incoming[k]
            elif k not in p:
                p[k] = base[k]
        if isinstance(incoming.get("custom_links"), list):
            p["custom_links"] = incoming["custom_links"]
        if isinstance(incoming.get("deadlines"), list):
            p["deadlines"] = incoming["deadlines"]
        if "deadlines_seeded" in incoming:
            p["deadlines_seeded"] = bool(incoming.get("deadlines_seeded"))
        if "gcal_last_pushed_at" in incoming:
            p["gcal_last_pushed_at"] = str(incoming.get("gcal_last_pushed_at") or "")[:40]
        if isinstance(incoming.get("study_sessions"), list):
            p["study_sessions"] = incoming["study_sessions"]
        if isinstance(incoming.get("error_log"), list):
            p["error_log"] = incoming["error_log"]
    prog = update_progress(ctx.progress_path, mutate)[0]
    return {"progress": prog}


def ensure_default_deadlines(ctx: Any) -> dict[str, Any]:
    """Load progress and seed manifest default_deadlines once if not already seeded."""
    prog = load_progress(ctx.progress_path)
    defaults = ctx.manifest.get("default_deadlines") or []
    if not defaults or prog.get("deadlines_seeded"):
        return prog

    def mutate(p: dict[str, Any]) -> None:
        if p.get("deadlines_seeded"):
            return
        existing = [d for d in (p.get("deadlines") or []) if isinstance(d, dict)]
        seen_ids = {str(d.get("id") or "") for d in existing if d.get("id")}
        seen_keys = {(str(d.get("title") or "").strip().lower(), str(d.get("date") or "").strip()) for d in existing}
        for raw in defaults:
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("title") or "").strip()[:120]
            due = str(raw.get("date") or "").strip()
            if not title or not re.match(r"^\d{4}-\d{2}-\d{2}$", due):
                continue
            dl_id = str(raw.get("id") or "").strip() or f"dl-{uuid.uuid4().hex[:10]}"
            key = (title.lower(), due)
            if dl_id in seen_ids or key in seen_keys:
                continue
            seen_ids.add(dl_id)
            seen_keys.add(key)
            existing.append({
                "id": dl_id,
                "title": title,
                "date": due,
                "time": str(raw.get("time") or "").strip(),
                "note": str(raw.get("note") or "").strip()[:300],
                "done": False,
            })
        p["deadlines"] = sorted(existing, key=lambda d: (d.get("date", ""), d.get("time", "")))
        p["deadlines_seeded"] = True

    return update_progress(ctx.progress_path, mutate)[0]


def handle_session_log(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    try:
        minutes = int(round(float(body.get("minutes") or 0)))
    except (TypeError, ValueError) as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, "minutes must be a number") from exc
    if minutes < 1 or minutes > 600:
        raise ApiError(HTTPStatus.BAD_REQUEST, "minutes must be between 1 and 600")
    try:
        target_minutes = int(round(float(body.get("target_minutes") or 0)))
    except (TypeError, ValueError):
        target_minutes = 0
    target_minutes = max(0, min(600, target_minutes))
    day = _s(body, "date") or datetime.now(timezone.utc).date().isoformat()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", day):
        raise ApiError(HTTPStatus.BAD_REQUEST, "date must be YYYY-MM-DD")
    entry = {
        "id": f"ses-{uuid.uuid4().hex[:10]}",
        "date": day,
        "minutes": minutes,
        "target_minutes": target_minutes,
        "module_id": _s(body, "module_id")[:120],
        "module_title": _s(body, "module_title")[:160],
        "note": _s(body, "note")[:240],
        "completed_at": utc_now(),
    }

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        sessions = [s for s in (p.get("study_sessions") or []) if isinstance(s, dict)]
        sessions.append(entry)
        p["study_sessions"] = sessions[-500:]
        return entry

    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"session": saved, "progress": prog}


def handle_error_log_add(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    trap = _s(body, "trap")[:400]
    fix = _s(body, "fix")[:400]
    if not trap or not fix:
        raise ApiError(HTTPStatus.BAD_REQUEST, "trap and fix are both required")
    err_id = _s(body, "id")
    module_id = _s(body, "module_id")[:120]
    module_title = _s(body, "module_title")[:160]
    domain_id = _s(body, "domain_id")[:80]
    topic = _s(body, "topic")[:140]

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        items = [e for e in (p.get("error_log") or []) if isinstance(e, dict)]
        existing = next((e for e in items if e.get("id") == err_id), None) if err_id else None
        if existing is not None:
            updated = {
                **existing,
                "module_id": module_id or existing.get("module_id", ""),
                "module_title": module_title or existing.get("module_title", ""),
                "domain_id": domain_id or existing.get("domain_id", ""),
                "topic": topic,
                "trap": trap,
                "fix": fix,
            }
            p["error_log"] = [updated if e.get("id") == err_id else e for e in items]
            return updated
        entry = {
            "id": f"err-{uuid.uuid4().hex[:10]}",
            "module_id": module_id,
            "module_title": module_title,
            "domain_id": domain_id,
            "topic": topic,
            "trap": trap,
            "fix": fix,
            "resolved": False,
            "ts": utc_now(),
        }
        p["error_log"] = [entry, *items][:500]
        return entry

    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"entry": saved, "progress": prog}


def handle_error_log_toggle(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    err_id = _s(body, "id")
    if not err_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "id is required")

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        for e in p.get("error_log") or []:
            if isinstance(e, dict) and e.get("id") == err_id:
                e["resolved"] = bool(body.get("resolved", not e.get("resolved")))
                return e
        raise ApiError(HTTPStatus.NOT_FOUND, "error log entry not found")

    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"entry": saved, "progress": prog}


def handle_error_log_delete(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    err_id = _s(body, "id")
    if not err_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "id is required")

    def mutate(p: dict[str, Any]) -> dict[str, Any] | None:
        items = [e for e in (p.get("error_log") or []) if isinstance(e, dict)]
        gone = next((e for e in items if e.get("id") == err_id), None)
        p["error_log"] = [e for e in items if e.get("id") != err_id]
        return gone

    prog, removed = update_progress(ctx.progress_path, mutate)
    return {"removed": removed, "progress": prog}


def handle_voice_reflect_delete(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    unit_id, session_id = _s(body, "unit_id"), _s(body, "session_id")
    if not unit_id or not session_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "unit_id and session_id are required")

    def mutate(p: dict[str, Any]) -> bool:
        vr = dict(p.get("voice_reflections") or {})
        sessions = [s for s in (vr.get(unit_id) or []) if isinstance(s, dict)]
        remaining = [s for s in sessions if s.get("id") != session_id]
        removed = len(remaining) != len(sessions)
        if remaining:
            vr[unit_id] = remaining
        else:
            vr.pop(unit_id, None)
        p["voice_reflections"] = vr
        return removed

    prog, removed = update_progress(ctx.progress_path, mutate)
    return {"removed": removed, "progress": prog}


_TEXT_SOURCE_EXTS = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".html", ".htm", ".xml", ".yaml", ".yml"}
_MAX_SOURCE_BYTES = 12 * 1024 * 1024
_MAX_SOURCE_CHARS = 40000


def _extract_source_from_upload(ctx: Any, item_id: str, filename: str, mime_type: str, data_b64: str) -> str:
    clean_b64 = data_b64.split(",", 1)[-1].strip()
    try:
        raw_bytes = base64.b64decode(clean_b64, validate=True)
    except Exception as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid base64 file payload") from exc
    if not raw_bytes:
        raise ApiError(HTTPStatus.BAD_REQUEST, "uploaded file is empty")
    if len(raw_bytes) > _MAX_SOURCE_BYTES:
        raise ApiError(HTTPStatus.BAD_REQUEST, "uploaded file exceeds 12 MB limit")

    ext = Path(filename).suffix.lower() if filename else ""
    mime = (mime_type or "").lower().strip()
    if mime.startswith("text/") or mime == "application/json" or ext in _TEXT_SOURCE_EXTS:
        decoded = raw_bytes.decode("utf-8", errors="replace").strip()
        if not decoded:
            raise ApiError(HTTPStatus.BAD_REQUEST, "uploaded text file is empty")
        return decoded[:_MAX_SOURCE_CHARS]

    if mime == "application/pdf" or ext == ".pdf":
        resolved_mime = "application/pdf"
    elif mime.startswith("image/") or ext in {".png", ".jpg", ".jpeg", ".webp"}:
        resolved_mime = mime if mime.startswith("image/") else (
            "image/png" if ext == ".png" else "image/webp" if ext == ".webp" else "image/jpeg"
        )
    else:
        raise ApiError(
            HTTPStatus.BAD_REQUEST,
            "unsupported file type — upload pdf, txt, md, csv, html, json, or png/jpg/webp image",
        )

    from core.backend.config import load_config, require_api_key
    from core.backend.gemini import call_gemini_api

    api_key, _ = require_api_key(
        "Add a Gemini API key in Settings to extract text from PDFs or images, or upload .txt/.md files or paste text directly."
    )
    model = load_config()["model"]
    short = str(ctx.manifest.get("short_name") or ctx.slug)
    extract_prompt = (
        f"Extract all study content from this {short} document cleanly in Markdown.\n"
        "Preserve exact definitions, numbers, tables, worked examples, and key distinctions.\n"
        "Format mathematical formulas in LaTeX ($...$ inline or $$...$$ display) and omit page headers/footers."
    )
    try:
        extracted = call_gemini_api(
            api_key=api_key,
            model=model,
            system_instruction="You are a precise technical and quantitative document extractor.",
            contents=[{
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": resolved_mime, "data": base64.b64encode(raw_bytes).decode("ascii")}},
                    {"text": extract_prompt},
                ],
            }],
            json_mode=False,
            temperature=0.1,
            action="extract_source",
            subject=ctx.slug,
            item_id=item_id,
            item_title=filename or "uploaded file",
        )
    except RuntimeError as exc:
        raise ApiError(HTTPStatus.BAD_GATEWAY, f"failed to extract uploaded file: {exc}") from exc
    cleaned = extracted.strip()
    if not cleaned:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "could not extract readable text from this file")
    return cleaned[:_MAX_SOURCE_CHARS]


def handle_source_add(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    item_id = _s(body, "item_id")
    if not item_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id is required")
    filename = _s(body, "filename")[:140]
    mime_type = _s(body, "mime_type")[:80]
    kind = "file" if _s(body, "kind") == "file" or filename else "text"
    content = str(body.get("content") or "").strip()[:_MAX_SOURCE_CHARS]
    data_b64 = str(body.get("data_base64") or "").strip()

    if not content and data_b64:
        content = _extract_source_from_upload(ctx, item_id, filename, mime_type, data_b64)
    if not content:
        raise ApiError(HTTPStatus.BAD_REQUEST, "paste notes or upload a file with readable content")

    title = (_s(body, "title") or filename or "pasted notes")[:120]
    entry = {
        "id": f"src-{uuid.uuid4().hex[:10]}",
        "title": title,
        "kind": kind,
        "filename": filename,
        "mime_type": mime_type or ("text/plain" if kind == "text" else ""),
        "content": content,
        "char_count": len(content),
        "enabled": True,
        "ts": utc_now(),
    }

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        bucket = dict(p.get("source_materials") or {})
        items = [s for s in (bucket.get(item_id) or []) if isinstance(s, dict)]
        items = [entry, *items][:20]
        bucket[item_id] = items
        p["source_materials"] = bucket
        return entry

    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"source": saved, "progress": prog}


def handle_source_update(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    item_id, src_id = _s(body, "item_id"), _s(body, "id")
    if not item_id or not src_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id and id are required")

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        bucket = dict(p.get("source_materials") or {})
        items = [dict(s) for s in (bucket.get(item_id) or []) if isinstance(s, dict)]
        target = next((s for s in items if s.get("id") == src_id), None)
        if target is None:
            raise ApiError(HTTPStatus.NOT_FOUND, "source material not found")
        if "title" in body:
            t = _s(body, "title")[:120]
            if t:
                target["title"] = t
        if "content" in body:
            c = str(body.get("content") or "").strip()[:_MAX_SOURCE_CHARS]
            if not c:
                raise ApiError(HTTPStatus.BAD_REQUEST, "content cannot be empty")
            target["content"] = c
            target["char_count"] = len(c)
        target["ts"] = utc_now()
        bucket[item_id] = [target if s.get("id") == src_id else s for s in items]
        p["source_materials"] = bucket
        return target

    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"source": saved, "progress": prog}


def handle_source_toggle(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    item_id, src_id = _s(body, "item_id"), _s(body, "id")
    if not item_id or not src_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id and id are required")

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        bucket = dict(p.get("source_materials") or {})
        items = [dict(s) for s in (bucket.get(item_id) or []) if isinstance(s, dict)]
        target = next((s for s in items if s.get("id") == src_id), None)
        if target is None:
            raise ApiError(HTTPStatus.NOT_FOUND, "source material not found")
        target["enabled"] = bool(body.get("enabled", not target.get("enabled", True)))
        bucket[item_id] = [target if s.get("id") == src_id else s for s in items]
        p["source_materials"] = bucket
        return target

    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"source": saved, "progress": prog}


def handle_source_delete(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    item_id, src_id = _s(body, "item_id"), _s(body, "id")
    if not item_id or not src_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "item_id and id are required")

    def mutate(p: dict[str, Any]) -> dict[str, Any] | None:
        bucket = dict(p.get("source_materials") or {})
        items = [s for s in (bucket.get(item_id) or []) if isinstance(s, dict)]
        gone = next((s for s in items if s.get("id") == src_id), None)
        remaining = [s for s in items if s.get("id") != src_id]
        if remaining:
            bucket[item_id] = remaining
        else:
            bucket.pop(item_id, None)
        p["source_materials"] = bucket
        return gone

    prog, removed = update_progress(ctx.progress_path, mutate)
    return {"removed": removed, "progress": prog}


def handle_voice_reflect_delete(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    unit_id, session_id = _s(body, "unit_id"), _s(body, "session_id")
    if not unit_id or not session_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "unit_id and session_id are required")

    def mutate(p: dict[str, Any]) -> bool:
        vr = dict(p.get("voice_reflections") or {})
        sessions = [s for s in (vr.get(unit_id) or []) if isinstance(s, dict)]
        remaining = [s for s in sessions if s.get("id") != session_id]
        removed = len(remaining) != len(sessions)
        if remaining:
            vr[unit_id] = remaining
        else:
            vr.pop(unit_id, None)
        p["voice_reflections"] = vr
        return removed

    prog, removed = update_progress(ctx.progress_path, mutate)
    return {"removed": removed, "progress": prog}


UNIT_CHALLENGE_TIERS: dict[str, tuple[int, int | None, int]] = {
    "challenging": (4, 300, 80),
    "moderate": (3, 600, 85),
    "timely": (2, 900, 90),
    "untimed": (1, None, 75),
}


def compute_unit_challenge_stars(score: int | float, elapsed_sec: int | None, timed: bool) -> tuple[int, str]:
    sc = max(0, min(100, int(round(float(score)))))
    if timed and elapsed_sec is not None:
        el = max(0, int(elapsed_sec))
        for tier, (stars, limit_sec, min_score) in (
            ("challenging", UNIT_CHALLENGE_TIERS["challenging"]),
            ("moderate", UNIT_CHALLENGE_TIERS["moderate"]),
            ("timely", UNIT_CHALLENGE_TIERS["timely"]),
        ):
            if limit_sec is not None and el <= limit_sec and sc >= min_score:
                return stars, tier
    if sc >= UNIT_CHALLENGE_TIERS["untimed"][2]:
        return 1, "untimed"
    return 0, "none"


def handle_unit_challenge_save(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    unit_id = _s(body, "unit_id")
    if not unit_id:
        raise ApiError(HTTPStatus.BAD_REQUEST, "unit_id is required")
    tier = _s(body, "tier", "untimed").lower()
    if tier not in UNIT_CHALLENGE_TIERS:
        tier = "untimed"
    raw_score = body.get("score")
    if raw_score is None:
        raise ApiError(HTTPStatus.BAD_REQUEST, "score is required")
    score = max(0, min(100, int(round(float(raw_score)))))
    elapsed_sec = max(0, int(body.get("elapsed_sec") or 0))
    timed = bool(body.get("timed", tier != "untimed"))
    stars, earned_tier = compute_unit_challenge_stars(score, elapsed_sec if timed else None, timed)
    ts = utc_now()

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        uc = dict(p.get("unit_challenges") or {})
        prev = dict(uc.get(unit_id) or {})
        prev_stars = int(prev.get("stars") or 0)
        is_new_best = stars > prev_stars or (
            stars == prev_stars and stars > 0 and (
                score > int(prev.get("best_score") or 0)
                or (score == int(prev.get("best_score") or 0) and elapsed_sec < int(prev.get("best_elapsed_sec") or 10**9))
            )
        )
        entry = {
            "unit_id": unit_id,
            "stars": max(prev_stars, stars),
            "best_tier": earned_tier if is_new_best else prev.get("best_tier", earned_tier),
            "best_score": score if is_new_best else int(prev.get("best_score") or score),
            "best_elapsed_sec": elapsed_sec if is_new_best else int(prev.get("best_elapsed_sec") or elapsed_sec),
            "last_stars": stars,
            "last_tier": tier,
            "last_earned_tier": earned_tier,
            "last_score": score,
            "last_elapsed_sec": elapsed_sec,
            "last_timed": timed,
            "attempts": int(prev.get("attempts") or 0) + 1,
            "updated_at": ts,
        }
        uc[unit_id] = entry
        p["unit_challenges"] = uc
        return {"entry": entry, "earned_stars": stars, "earned_tier": earned_tier, "is_new_best": stars > prev_stars}

    prog, result = update_progress(ctx.progress_path, mutate)
    return {**result, "progress": prog}


def handle_recap_submit(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    raw_results = body.get("results")
    if not isinstance(raw_results, list) or not raw_results:
        raise ApiError(HTTPStatus.BAD_REQUEST, "results list is required")

    by_topic: dict[str, list[dict[str, Any]]] = {}
    for item in raw_results:
        if not isinstance(item, dict):
            continue
        tid = str(item.get("topic_id") or "").strip()
        if not tid:
            continue
        by_topic.setdefault(tid, []).append({
            "bullet": str(item.get("bullet") or "").strip()[:200],
            "angle": str(item.get("angle") or "definition").strip()[:48],
            "correct": bool(item.get("correct")),
            "ts": utc_now(),
        })
    if not by_topic:
        raise ApiError(HTTPStatus.BAD_REQUEST, "no valid topic results provided")

    now_dt = datetime.now(timezone.utc)
    ts = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        scores = dict(p.get("recap_scores") or {})
        updates: dict[str, Any] = {}
        for tid, items in by_topic.items():
            prev = dict(scores.get(tid) or {})
            prev_base = prev.get("score")
            prev_stab = float(prev.get("stability_days") or 4.0)
            prev_dec = compute_decayed_score(prev_base, prev.get("last_recalled_at"), prev_stab, now_dt=now_dt)
            old_eff = prev_dec["effective_score"]

            r_total = len(items)
            r_correct = sum(1 for x in items if x["correct"])
            round_pct = int(round((r_correct * 100.0) / r_total))

            if old_eff is None:
                new_score = round_pct
                new_stab = 5.0 if round_pct >= 80 else 3.5 if round_pct >= 60 else 2.0
            else:
                new_score = max(0, min(100, int(round(0.65 * round_pct + 0.35 * old_eff))))
                if round_pct >= 80:
                    new_stab = round(min(60.0, max(3.0, prev_stab * 1.40)), 1)
                elif round_pct >= 60:
                    new_stab = round(min(60.0, max(2.0, prev_stab * 1.12)), 1)
                else:
                    new_stab = round(max(1.5, prev_stab * 0.72), 1)

            seen_prev = [x for x in (prev.get("bullets_seen") or []) if isinstance(x, dict)]
            seen_merged = [*items, *seen_prev][:50]

            entry = {
                "score": new_score,
                "attempts": int(prev.get("attempts") or 0) + 1,
                "correct_total": int(prev.get("correct_total") or 0) + r_correct,
                "questions_total": int(prev.get("questions_total") or 0) + r_total,
                "last_round_correct": r_correct,
                "last_round_total": r_total,
                "last_round_score": round_pct,
                "last_recalled_at": ts,
                "stability_days": new_stab,
                "bullets_seen": seen_merged,
            }
            scores[tid] = entry
            updates[tid] = {
                "old_effective": old_eff,
                "old_base": prev_dec["base_score"],
                "new_score": new_score,
                "new_effective": new_score,
                "round_correct": r_correct,
                "round_total": r_total,
                "round_pct": round_pct,
                "stability_days": new_stab,
                "attempts": entry["attempts"],
            }
        p["recap_scores"] = scores
        return updates

    prog, updates = update_progress(ctx.progress_path, mutate)
    return {"ok": True, "updates": updates, "progress": prog}


def handle_recap_clear(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    topic_id = _s(body, "topic_id")

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        scores = dict(p.get("recap_scores") or {})
        if topic_id:
            scores.pop(topic_id, None)
        else:
            scores = {}
        p["recap_scores"] = scores
        return {"cleared": topic_id or "all"}

    prog, res = update_progress(ctx.progress_path, mutate)
    return {"ok": True, **res, "progress": prog}
