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
            study_days = max(1, int(mod.get("study_days") or 1))
            slots = min(study_days, unread) if study_days > 1 else 1
            out.append({
                "id": mod["id"],
                "title": mod.get("title", mod["id"]),
                "unread": unread,
                "total": len(units),
                "study_days": study_days,
                "slots": slots,
            })
    return out


def _review_note_for_weekday(wd: int) -> str:
    if wd == 5:
        return "error-log repair, missed questions & formula sheets"
    if wd == 6:
        return "cumulative spaced review across prior weeks"
    return "review, flashcards and practice"


def build_plan(
    remaining: list[dict[str, Any]],
    start: date,
    exam: date,
    daily_target: int,
    keep_review_day: bool = True,
    review_weekdays: tuple[int, ...] | list[int] = (),
) -> dict[str, Any]:
    """Schedule `remaining` modules from `start` up to the day before `exam` at >= daily_target modules/day.

    Supports multi-day modules (`slots` / `study_days`) and dedicated `review_weekdays` (0=Mon..6=Sun) when slack exists.
    If the target is too slow to finish before the exam, the pace is raised automatically (required pace).
    If the target is faster than needed, the leftover days become explicit review days before the exam.
    """
    daily_target = max(1, min(10, int(daily_target)))
    last_study = exam - timedelta(days=1) if exam > start else exam
    avail = max(1, (last_study - start).days + 1)

    expanded: list[dict[str, Any]] = []
    for m in remaining:
        slots = max(1, int(m.get("slots") or m.get("study_days") or 1))
        for s in range(1, slots + 1):
            expanded.append({
                "id": m["id"],
                "title": m.get("title", m["id"]),
                "unread": int(m.get("unread") or 1),
                "slot": s,
                "slots": slots,
            })

    total_slots = len(expanded)
    review_set = {int(d) for d in (review_weekdays or ()) if isinstance(d, int) and 0 <= d <= 6}
    all_dates = [start + timedelta(days=i) for i in range(avail)]
    non_review_dates = [d for d in all_dates if d.weekday() not in review_set]

    use_review_weekdays = bool(review_set) and len(non_review_dates) > 0 and total_slots <= daily_target * max(
        1, len(non_review_dates) - (1 if keep_review_day and len(non_review_dates) > 2 else 0)
    )
    active_cap_dates = len(non_review_dates) if use_review_weekdays else avail

    # hold the final study day for review when there is slack and more than 2 days exist
    study_days_cap = (
        active_cap_dates - 1
        if (keep_review_day and active_cap_dates > 2 and total_slots <= daily_target * (active_cap_dates - 1))
        else active_cap_dates
    )
    study_days_cap = max(1, study_days_cap)
    required = math.ceil(total_slots / study_days_cap) if total_slots else 0
    effective = max(daily_target, required)
    feasible = required <= daily_target

    days: list[dict[str, Any]] = []
    idx = 0
    review_count = 0
    finish = ""
    for cursor in all_dates:
        if idx >= total_slots:
            days.append({"date": cursor.isoformat(), "module_ids": [], "note": _review_note_for_weekday(cursor.weekday()) if use_review_weekdays else "review, flashcards and practice", "kind": "review"})
            review_count += 1
            continue
        if use_review_weekdays and cursor.weekday() in review_set:
            days.append({
                "date": cursor.isoformat(),
                "module_ids": [],
                "note": _review_note_for_weekday(cursor.weekday()),
                "kind": "review",
            })
            review_count += 1
            continue

        chunk: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        # Keep multi-day slots on distinct days when possible
        while idx < total_slots and len(chunk) < effective:
            nxt = expanded[idx]
            if nxt["id"] in seen_ids and len(chunk) > 0:
                break
            chunk.append(nxt)
            seen_ids.add(nxt["id"])
            idx += 1

        if len(chunk) == 1 and chunk[0]["slots"] > 1:
            s_num, s_tot = chunk[0]["slot"], chunk[0]["slots"]
            note = "day 1 of 2 — first half + examples" if s_num == 1 else f"day {s_num} of {s_tot} — second half + mcqs"
        else:
            units = sum(m["unread"] for m in chunk)
            note = "today's focus" if cursor == date.today() else f"{units} units to read"
        days.append({"date": cursor.isoformat(), "module_ids": [m["id"] for m in chunk], "note": note, "kind": "study"})
        finish = cursor.isoformat()

    days.append({"date": exam.isoformat(), "module_ids": [], "note": "exam day", "kind": "exam"})

    n = len(remaining)
    if not n:
        strategy = "every module is read. use the remaining days for review and practice."
    elif feasible:
        strategy = (
            f"{n} modules ({total_slots} study days) at {effective}/day finishes {finish}; "
            f"{review_count} review {'day' if review_count == 1 else 'days'} before the exam."
        )
    else:
        strategy = (
            f"{total_slots} study blocks in {study_days_cap} study days needs {required}/day, which is above your {daily_target}/day target. "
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
    review_weekdays = tuple(ctx.manifest.get("review_weekdays") or ())
    built = build_plan(remaining, start, exam, daily_target, review_weekdays=review_weekdays)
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
