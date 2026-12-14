"""Deterministic study-plan builder + custom deadline handlers (no Gemini required).

The plan is always rebuilt from today (or tomorrow when delaying) over the modules that are still unread, so
changing the daily target or exam date immediately changes the schedule instead of only saving a number.
"""

from __future__ import annotations

import math
import re
import uuid
from datetime import date, timedelta
from http import HTTPStatus
from typing import Any

from core.backend.config import ApiError, utc_now
from core.backend.progress import load_progress, update_progress

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _s(body: dict[str, Any], key: str, default: str = "") -> str:
    return str(body.get(key) or default).strip()


def _parse_date(raw: str, label: str) -> date:
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"invalid {label} (expected YYYY-MM-DD)") from exc


def remaining_modules(curriculum: dict[str, Any], read_units: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for mod in curriculum.get("modules") or []:
        units = mod.get("units") or []
        unread = sum(1 for u in units if not read_units.get(u.get("id")))
        if unread > 0:
            out.append({"id": mod["id"], "title": mod.get("title", mod["id"]), "unread": unread, "total": len(units)})
    return out


def build_plan(
    remaining: list[dict[str, Any]], start: date, exam: date, daily_target: int, keep_review_day: bool = True
) -> dict[str, Any]:
    """Schedule `remaining` modules from `start` up to the day before `exam` at >= daily_target modules/day.

    If the target is too slow to finish before the exam, the pace is raised automatically (required pace).
    If the target is faster than needed, the leftover days become explicit review days before the exam.
    """
    daily_target = max(1, min(10, int(daily_target)))
    last_study = exam - timedelta(days=1) if exam > start else exam
    avail = max(1, (last_study - start).days + 1)
    # hold the final study day for review when there is slack and more than 2 days exist
    study_days_cap = avail - 1 if (keep_review_day and avail > 2 and len(remaining) <= daily_target * (avail - 1)) else avail
    n = len(remaining)
    required = math.ceil(n / study_days_cap) if n else 0
    effective = max(daily_target, required)
    feasible = required <= daily_target

    days: list[dict[str, Any]] = []
    cursor = start
    idx = 0
    # balance by unread-unit load: fill each day up to `effective` modules, never exceeding the study cap
    while idx < n and cursor <= last_study:
        chunk = remaining[idx : idx + effective]
        idx += len(chunk)
        units = sum(m["unread"] for m in chunk)
        note = "today's focus" if cursor == date.today() else f"{units} units to read"
        days.append({"date": cursor.isoformat(), "module_ids": [m["id"] for m in chunk], "note": note, "kind": "study"})
        cursor += timedelta(days=1)
    finish = days[-1]["date"] if days else ""

    # leftover days -> review, final day -> exam eve/exam
    review_count = 0
    while cursor <= last_study:
        days.append({"date": cursor.isoformat(), "module_ids": [], "note": "review, flashcards and practice", "kind": "review"})
        review_count += 1
        cursor += timedelta(days=1)
    days.append({"date": exam.isoformat(), "module_ids": [], "note": "exam day", "kind": "exam"})

    if not n:
        strategy = "every module is read. use the remaining days for review and practice."
    elif feasible:
        strategy = (
            f"{n} modules at {effective}/day finishes {finish}; "
            f"{review_count} review {'day' if review_count == 1 else 'days'} before the exam."
        )
    else:
        strategy = (
            f"{n} modules in {study_days_cap} study days needs {required}/day, which is above your {daily_target}/day target. "
            f"pace was raised to {effective}/day. consider moving the exam date or cutting scope."
        )
    return {
        "days": days,
        "daily_target": daily_target,
        "effective_pace": effective,
        "required_pace": required,
        "feasible": feasible,
        "finish_date": finish,
        "review_days": review_count,
        "strategy": strategy[:300],
    }


def handle_plan_rebuild(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    today = _parse_date(_s(body, "today") or date.today().isoformat(), "today")
    exam_raw = _s(body, "exam_date") or str(ctx.manifest.get("exam_date") or "").strip()
    if not exam_raw:
        raise ApiError(HTTPStatus.BAD_REQUEST, "exam_date is required")
    exam = _parse_date(exam_raw, "exam_date")
    try:
        daily_target = int(body.get("daily_target") or ctx.manifest.get("daily_target") or 2)
    except (TypeError, ValueError) as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, "daily_target must be a number") from exc
    delay_today = bool(body.get("delay_today"))
    start = today + timedelta(days=1) if delay_today and today < exam else today
    if start > exam:
        start = exam

    prog_now = load_progress(ctx.progress_path)
    remaining = remaining_modules(ctx.curriculum, prog_now.get("read_units") or {})
    built = build_plan(remaining, start, exam, daily_target)
    plan = {"exam_date": exam.isoformat(), **built, "source": "auto", "updated_at": utc_now()}
    prog = update_progress(ctx.progress_path, lambda p: p.__setitem__("study_plan", plan))[0]
    return {"study_plan": plan, "progress": prog}


# --- custom deadlines (assignments, quizzes, anything with a due date) ---------------------------------------


def _clean_deadline(body: dict[str, Any], base: dict[str, Any] | None = None) -> dict[str, Any]:
    item = dict(base or {})
    title = _s(body, "title", item.get("title", ""))[:120]
    due = _s(body, "date", item.get("date", ""))
    if not title:
        raise ApiError(HTTPStatus.BAD_REQUEST, "title is required")
    if not _DATE_RE.match(due):
        raise ApiError(HTTPStatus.BAD_REQUEST, "date must be YYYY-MM-DD")
    _parse_date(due, "date")
    time_raw = _s(body, "time", item.get("time", ""))
    if time_raw and not _TIME_RE.match(time_raw):
        raise ApiError(HTTPStatus.BAD_REQUEST, "time must be HH:MM")
    item.update({
        "id": item.get("id") or f"dl-{uuid.uuid4().hex[:10]}",
        "title": title,
        "date": due,
        "time": time_raw,
        "note": _s(body, "note", item.get("note", ""))[:300],
        "done": bool(item.get("done")),
    })
    return item


def handle_deadline_save(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    dl_id = _s(body, "id")

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        items = [d for d in (p.get("deadlines") or []) if isinstance(d, dict)]
        existing = next((d for d in items if d.get("id") == dl_id), None) if dl_id else None
        cleaned = _clean_deadline(body, existing)
        if existing is not None:
            items = [cleaned if d.get("id") == dl_id else d for d in items]
        else:
            items.append(cleaned)
        p["deadlines"] = sorted(items, key=lambda d: (d.get("date", ""), d.get("time", "")))
        return cleaned

    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"deadline": saved, "progress": prog}


def handle_deadline_toggle(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    dl_id = _s(body, "id")

    def mutate(p: dict[str, Any]) -> dict[str, Any]:
        for d in p.get("deadlines") or []:
            if isinstance(d, dict) and d.get("id") == dl_id:
                d["done"] = bool(body.get("done", not d.get("done")))
                return d
        raise ApiError(HTTPStatus.NOT_FOUND, "deadline not found")

    prog, saved = update_progress(ctx.progress_path, mutate)
    return {"deadline": saved, "progress": prog}


def handle_deadline_delete(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    dl_id = _s(body, "id")

    def mutate(p: dict[str, Any]) -> dict[str, Any] | None:
        items = [d for d in (p.get("deadlines") or []) if isinstance(d, dict)]
        gone = next((d for d in items if d.get("id") == dl_id), None)
        p["deadlines"] = [d for d in items if d.get("id") != dl_id]
        return gone

    prog, removed = update_progress(ctx.progress_path, mutate)
    return {"removed": removed, "progress": prog}
