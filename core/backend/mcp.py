"""Zero-dependency Streamable HTTP MCP server for Study Hub.

Exposes read-only Study Hub dates, progress, error logs, notes, and resources, plus
read/write Google Calendar and Google Tasks sync tools over POST /mcp.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from http import HTTPStatus
from typing import Any, Callable

from core.backend import ai_flows, gcal, mcp_oauth, notebooklm, progress
from core.backend.config import ApiError, get_app_version
from core.backend.registry import SubjectContext, summarize_subject

SUPPORTED_PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2025-06-18"
MAX_MCP_BODY_BYTES = 1_048_576  # 1 MB


def _clamp_int(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def _str(val: Any, default: str = "") -> str:
    return str(val if val is not None else default).strip()


def _require_subject(registry: Any, args: dict[str, Any]) -> SubjectContext:
    slug = _str(args.get("slug")).lower()
    if not slug:
        available = ", ".join(c.slug for c in registry.list_contexts())
        raise ApiError(HTTPStatus.BAD_REQUEST, f"slug is required (available: {available or 'none'})")
    return registry.require(slug)


def _subject_summary_readonly(ctx: SubjectContext) -> dict[str, Any]:
    if ctx.progress_path.exists():
        return summarize_subject(ctx)
    cur = ctx.curriculum
    modules = cur.get("modules") or []
    objectives = cur.get("objectives") or []
    total_units = sum(len(m.get("units") or []) for m in modules)
    return {
        **ctx.manifest,
        "url": f"/{ctx.slug}",
        "stats": {
            "modules": len(modules),
            "objectives": len(objectives),
            "units_total": total_units,
            "units_read": 0,
            "readiness": 0,
            "scored_items": 0,
            "due_recall": 0,
            "updated_at": "",
        },
    }


def _tool_list_subjects(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    include_hidden = bool(args.get("include_hidden"))
    subjects = []
    for ctx in registry.list_contexts():
        if not include_hidden and ctx.manifest.get("hidden"):
            continue
        s = _subject_summary_readonly(ctx)
        subjects.append({
            "slug": s["slug"],
            "title": s["title"],
            "short_name": s["short_name"],
            "subtitle": s["subtitle"],
            "category": s["category"],
            "exam_date": s["exam_date"],
            "daily_target": s["daily_target"],
            "daily_study_minutes": s["daily_study_minutes"],
            "exam_duration_minutes": s["exam_duration_minutes"],
            "review_weekdays": s["review_weekdays"],
            "stats": s["stats"],
        })
    return {"today": date.today().isoformat(), "subjects": subjects}


def _tool_get_schedule_and_deadlines(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    prog = gcal._load_progress_readonly(ctx)
    plan, plan_source = gcal._resolve_plan_readonly(ctx, prog)

    today_dt = date.today()
    today = today_dt.isoformat()
    include_past = bool(args.get("include_past"))
    include_done = bool(args.get("include_done_deadlines"))
    from_date = _str(args.get("from_date"))
    to_date = _str(args.get("to_date"))
    if from_date and not re.match(r"^\d{4}-\d{2}-\d{2}$", from_date):
        raise ApiError(HTTPStatus.BAD_REQUEST, "from_date must be YYYY-MM-DD")
    if to_date and not re.match(r"^\d{4}-\d{2}-\d{2}$", to_date):
        raise ApiError(HTTPStatus.BAD_REQUEST, "to_date must be YYYY-MM-DD")

    effective_from = from_date or ("" if include_past else today)
    mods = {m["id"]: m for m in (ctx.curriculum.get("modules") or [])}

    plan_days = []
    for d in plan.get("days") or []:
        day = str(d.get("date") or "")[:10]
        if not day:
            continue
        if effective_from and day < effective_from:
            continue
        if to_date and day > to_date:
            continue
        m_ids = list(d.get("module_ids") or [])
        plan_days.append({
            "date": day,
            "kind": d.get("kind") or ("study" if m_ids else "review"),
            "module_ids": m_ids,
            "module_titles": [str((mods.get(mid) or {}).get("title") or mid) for mid in m_ids],
            "note": str(d.get("note") or ""),
        })

    deadlines = []
    for dl in prog.get("deadlines") or []:
        if not isinstance(dl, dict):
            continue
        if not include_done and dl.get("done"):
            continue
        due = str(dl.get("date") or "")[:10]
        if effective_from and due and due < effective_from:
            continue
        if to_date and due and due > to_date:
            continue
        deadlines.append({
            "id": str(dl.get("id") or ""),
            "title": str(dl.get("title") or ""),
            "date": due,
            "time": str(dl.get("time") or ""),
            "note": str(dl.get("note") or ""),
            "done": bool(dl.get("done")),
        })

    exam_date = str(plan.get("exam_date") or ctx.manifest.get("exam_date") or "").strip()
    days_until_exam: int | None = None
    if exam_date:
        try:
            days_until_exam = (date.fromisoformat(exam_date) - today_dt).days
        except ValueError:
            days_until_exam = None

    recent_sessions = [
        {
            "id": str(s.get("id") or ""),
            "date": str(s.get("date") or ""),
            "minutes": int(s.get("minutes") or 0),
            "module_id": str(s.get("module_id") or ""),
            "module_title": str(s.get("module_title") or ""),
            "note": str(s.get("note") or ""),
        }
        for s in (prog.get("study_sessions") or [])[-10:]
        if isinstance(s, dict)
    ]

    return {
        "slug": ctx.slug,
        "title": ctx.manifest.get("title"),
        "today": today,
        "exam_date": exam_date,
        "days_until_exam": days_until_exam,
        "daily_target": ctx.manifest.get("daily_target"),
        "daily_study_minutes": ctx.manifest.get("daily_study_minutes"),
        "review_weekdays": ctx.manifest.get("review_weekdays"),
        "gcal_last_pushed_at": str(prog.get("gcal_last_pushed_at") or ""),
        "plan_source": plan_source,
        "plan_strategy": str(plan.get("strategy") or ""),
        "plan_finish_date": str(plan.get("finish_date") or ""),
        "plan_days": plan_days,
        "deadlines": deadlines,
        "recent_study_sessions": list(reversed(recent_sessions)),
    }


def _tool_get_progress_summary(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    prog = gcal._load_progress_readonly(ctx)
    summary = _subject_summary_readonly(ctx)
    now_dt = datetime.now(timezone.utc)
    read_units = prog.get("read_units") or {}
    assessments = prog.get("assessments") or {}

    include_modules = True if args.get("include_modules") is None else bool(args.get("include_modules"))
    include_objectives = bool(args.get("include_objectives"))

    mod_rows = []
    if include_modules:
        for m in ctx.curriculum.get("modules") or []:
            units = m.get("units") or []
            u_read = sum(1 for u in units if read_units.get(u.get("id")))
            dec = progress.compute_module_decayed_score(m, prog, now_dt=now_dt)
            mod_rows.append({
                "id": m["id"],
                "index": m.get("index"),
                "title": m.get("title"),
                "units_read": u_read,
                "units_total": len(units),
                "effective_score": dec["effective_score"],
                "base_score": dec["base_score"],
                "decay": dec["decay"],
                "state": dec["state"],
                "days_since": dec["days_since"],
            })

    obj_rows = []
    if include_objectives:
        for o in ctx.curriculum.get("objectives") or []:
            a = assessments.get(o["id"])
            dec = (
                progress.compute_decayed_score(
                    a.get("score"),
                    a.get("last_recalled_at") or a.get("updated_at"),
                    float(a.get("stability_days") or 4.0),
                    now_dt=now_dt,
                )
                if (a and isinstance(a.get("score"), (int, float)))
                else progress.compute_decayed_score(None, None, 4.0, now_dt=now_dt)
            )
            obj_rows.append({
                "id": o["id"],
                "index": o.get("index"),
                "title": o.get("title"),
                "domain_id": o.get("domain_id"),
                "effective_score": dec["effective_score"],
                "base_score": dec["base_score"],
                "decay": dec["decay"],
                "state": dec["state"],
            })

    fc_statuses = prog.get("flashcard_status") or {}
    mastered = sum(1 for v in fc_statuses.values() if v == "mastered")
    reviewing = sum(1 for v in fc_statuses.values() if v == "review")
    custom_fc_count = sum(len(v) for v in (prog.get("custom_flashcards") or {}).values() if isinstance(v, list))
    err_items = [e for e in (prog.get("error_log") or []) if isinstance(e, dict)]
    open_errors = sum(1 for e in err_items if not e.get("resolved"))
    sessions = [s for s in (prog.get("study_sessions") or []) if isinstance(s, dict)]
    total_minutes = sum(int(s.get("minutes") or 0) for s in sessions)

    out: dict[str, Any] = {
        "slug": ctx.slug,
        "title": ctx.manifest.get("title"),
        "stats": summary["stats"],
        "study_sessions_count": len(sessions),
        "total_study_minutes": total_minutes,
        "open_error_log_count": open_errors,
        "total_error_log_count": len(err_items),
        "flashcards": {
            "mastered": mastered,
            "review": reviewing,
            "custom_count": custom_fc_count,
        },
    }
    if include_modules:
        out["modules"] = mod_rows
    if include_objectives:
        out["objectives"] = obj_rows
    return out


def _tool_get_priority_topics(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    prog = gcal._load_progress_readonly(ctx)
    now_dt = datetime.now(timezone.utc)
    module_filter = _str(args.get("module_id"))
    focus = _str(args.get("focus"), "auto").lower()
    if focus not in ("auto", "untested", "incorrect", "decayed"):
        raise ApiError(HTTPStatus.BAD_REQUEST, "focus must be one of: auto, untested, incorrect, decayed")
    limit = _clamp_int(args.get("limit"), 15, 1, 40)

    unit_checklists = prog.get("unit_checklists") or {}
    pool: list[dict[str, Any]] = []
    fading_modules: list[dict[str, Any]] = []

    for mod in ctx.curriculum.get("modules") or []:
        if module_filter and mod.get("id") != module_filter:
            continue
        dec = progress.compute_module_decayed_score(mod, prog, now_dt=now_dt)
        if dec["state"] in ("fading", "due") or (dec["effective_score"] is not None and dec["effective_score"] < 75):
            fading_modules.append({
                "module_id": mod["id"],
                "module_title": mod.get("title"),
                "effective_score": dec["effective_score"],
                "decay": dec["decay"],
                "state": dec["state"],
                "days_since": dec["days_since"],
            })
        for u in mod.get("units") or []:
            cl = unit_checklists.get(u.get("id") or "") or {}
            for pt in cl.get("points") or []:
                if isinstance(pt, dict) and str(pt.get("text") or "").strip():
                    pool.append({
                        **pt,
                        "module_id": mod["id"],
                        "module_title": mod.get("title", ""),
                        "unit_id": u.get("id", ""),
                        "unit_title": u.get("title", ""),
                    })

    fading_modules.sort(key=lambda m: (m["effective_score"] if m["effective_score"] is not None else 101, -m["decay"]))

    checklist_note = ""
    selected_points: list[dict[str, Any]] = []
    if pool:
        try:
            picked = ai_flows.select_priority_points(pool, limit, focus=focus, now_dt=now_dt)
            for p in picked:
                ret = p.get("retention") or {}
                selected_points.append({
                    "id": str(p.get("id") or ""),
                    "text": str(p.get("text") or ""),
                    "objective": str(p.get("objective") or ""),
                    "module_id": str(p.get("module_id") or ""),
                    "module_title": str(p.get("module_title") or ""),
                    "unit_id": str(p.get("unit_id") or ""),
                    "unit_title": str(p.get("unit_title") or ""),
                    "status": str(p.get("status") or "untested"),
                    "priority_reason": str(p.get("priority_reason") or ""),
                    "effective_score": ret.get("effective_score"),
                    "decay": ret.get("decay"),
                    "state": ret.get("state"),
                })
        except ApiError as exc:
            checklist_note = exc.message

    unresolved_errors = [
        {
            "id": str(e.get("id") or ""),
            "module_id": str(e.get("module_id") or ""),
            "module_title": str(e.get("module_title") or ""),
            "topic": str(e.get("topic") or ""),
            "trap": str(e.get("trap") or ""),
            "fix": str(e.get("fix") or ""),
        }
        for e in (prog.get("error_log") or [])
        if isinstance(e, dict)
        and not e.get("resolved")
        and (not module_filter or e.get("module_id") == module_filter)
    ][:limit]

    out: dict[str, Any] = {
        "slug": ctx.slug,
        "focus": focus,
        "priority_checklist_points": selected_points,
        "fading_or_weak_modules": fading_modules[:limit],
        "unresolved_errors": unresolved_errors,
    }
    if checklist_note:
        out["checklist_note"] = checklist_note
    return out


def _tool_get_curriculum(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    prog = gcal._load_progress_readonly(ctx)
    read_units = prog.get("read_units") or {}
    domain_filter = _str(args.get("domain_id"))
    module_filter = _str(args.get("module_id"))
    include_los = bool(args.get("include_learning_objectives"))

    domains = [
        {
            "id": d.get("id"),
            "code": d.get("code"),
            "title": d.get("title"),
            "weight_label": d.get("weight_label"),
            "module_ids": d.get("module_ids") or [],
            "objective_ids": d.get("objective_ids") or [],
        }
        for d in (ctx.curriculum.get("domains") or [])
        if not domain_filter or d.get("id") == domain_filter
    ]

    learning_paths = [
        {
            "id": lp.get("id"),
            "index": lp.get("index"),
            "code": lp.get("code"),
            "domain_id": lp.get("domain_id"),
            "title": lp.get("title"),
            "url": lp.get("url") or "",
            "module_ids": lp.get("module_ids") or [],
        }
        for lp in (ctx.curriculum.get("learning_paths") or [])
        if not domain_filter or lp.get("domain_id") == domain_filter
    ]

    modules = []
    for m in ctx.curriculum.get("modules") or []:
        if domain_filter and m.get("domain_id") != domain_filter:
            continue
        if module_filter and m.get("id") != module_filter:
            continue
        units = []
        for u in m.get("units") or []:
            u_out: dict[str, Any] = {
                "id": u.get("id"),
                "index": u.get("index"),
                "title": u.get("title"),
                "read": bool(read_units.get(u.get("id"))),
            }
            if include_los:
                los = []
                for lo in u.get("lo_items") or []:
                    txt = str(lo.get("text") or "").strip() if isinstance(lo, dict) else str(lo or "").strip()
                    if txt:
                        los.append(txt)
                u_out["learning_objectives"] = los
            units.append(u_out)
        modules.append({
            "id": m.get("id"),
            "index": m.get("index"),
            "title": m.get("title"),
            "domain_id": m.get("domain_id"),
            "study_days": int(m.get("study_days") or 1),
            "units": units,
        })

    out: dict[str, Any] = {
        "slug": ctx.slug,
        "title": ctx.manifest.get("title"),
        "domains": domains,
        "learning_paths": learning_paths,
        "modules": modules,
    }
    if include_los:
        out["objectives"] = [
            {
                "id": o.get("id"),
                "index": o.get("index"),
                "domain_id": o.get("domain_id"),
                "title": o.get("title"),
                "skills": o.get("skills") or [],
            }
            for o in (ctx.curriculum.get("objectives") or [])
            if not domain_filter or o.get("domain_id") == domain_filter
        ]
    return out


def _tool_get_study_notes(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    prog = gcal._load_progress_readonly(ctx)
    query = _str(args.get("query")).lower()
    module_filter = _str(args.get("module_id"))
    limit = _clamp_int(args.get("limit"), 20, 1, 50)

    curated_matches: list[dict[str, Any]] = []
    for lp in (ctx.study_notes or {}).get("paths") or []:
        if not isinstance(lp, dict):
            continue
        lp_title = str(lp.get("title") or "")
        for nm in lp.get("modules") or []:
            if not isinstance(nm, dict):
                continue
            mid = str(nm.get("module_id") or "")
            if module_filter and mid != module_filter:
                continue
            blob = json.dumps(
                {
                    "title": nm.get("title"),
                    "tldr": nm.get("tldr"),
                    "essential_concepts": nm.get("essential_concepts"),
                    "nice_to_know": nm.get("nice_to_know"),
                },
                ensure_ascii=False,
            ).lower()
            if query and query not in blob and query not in lp_title.lower():
                continue
            curated_matches.append({
                "path_title": lp_title,
                "module_id": mid,
                "title": str(nm.get("title") or ""),
                "tldr": str(nm.get("tldr") or ""),
                "essential_concepts": nm.get("essential_concepts") or [],
                "nice_to_know": nm.get("nice_to_know") or [],
            })
            if len(curated_matches) >= limit:
                break
        if len(curated_matches) >= limit:
            break

    user_notes: list[dict[str, Any]] = []
    for item_id, text in (prog.get("notes") or {}).items():
        if module_filter and item_id != module_filter:
            continue
        txt = str(text or "").strip()
        if not txt:
            continue
        if query and query not in txt.lower() and query not in str(item_id).lower():
            continue
        user_notes.append({"item_id": item_id, "kind": "scratch_note", "content": txt})

    for item_id, note_val in (prog.get("study_notes") or {}).items():
        if module_filter and item_id != module_filter:
            continue
        if isinstance(note_val, dict):
            txt = json.dumps(note_val, ensure_ascii=False)
        else:
            txt = str(note_val or "").strip()
        if not txt:
            continue
        if query and query not in txt.lower() and query not in str(item_id).lower():
            continue
        user_notes.append({"item_id": item_id, "kind": "generated_note", "content": note_val})

    return {
        "slug": ctx.slug,
        "query": query,
        "curated_notes": curated_matches[:limit],
        "user_notes": user_notes[:limit],
    }


def _tool_get_resources(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    prog = gcal._load_progress_readonly(ctx)
    item_filter = _str(args.get("item_id"))
    include_content = bool(args.get("include_source_content"))
    max_chars = _clamp_int(args.get("max_chars_per_source"), 4000, 200, 20000)

    source_materials: list[dict[str, Any]] = []
    for iid, entries in (prog.get("source_materials") or {}).items():
        if item_filter and iid != item_filter:
            continue
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            row: dict[str, Any] = {
                "item_id": iid,
                "id": str(entry.get("id") or ""),
                "title": str(entry.get("title") or ""),
                "kind": str(entry.get("kind") or ""),
                "filename": str(entry.get("filename") or ""),
                "mime_type": str(entry.get("mime_type") or ""),
                "char_count": int(entry.get("char_count") or len(str(entry.get("content") or ""))),
                "enabled": bool(entry.get("enabled", True)),
                "ts": str(entry.get("ts") or ""),
            }
            if include_content:
                raw = str(entry.get("content") or "")
                row["content"] = raw[:max_chars]
                row["truncated"] = len(raw) > max_chars
            source_materials.append(row)

    lp_links = [
        {"id": lp.get("id"), "title": lp.get("title"), "url": lp.get("url")}
        for lp in (ctx.curriculum.get("learning_paths") or [])
        if lp.get("url")
    ]

    return {
        "slug": ctx.slug,
        "title": ctx.manifest.get("title"),
        "manifest_links": ctx.manifest.get("links") or [],
        "concept_hubs": ctx.manifest.get("concept_hubs") or [],
        "learning_path_urls": lp_links,
        "notebooklm_links": prog.get("notebooklm_links") or {},
        "custom_links": prog.get("custom_links") or [],
        "source_materials": source_materials,
    }


def _tool_get_error_log(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    prog = gcal._load_progress_readonly(ctx)
    include_resolved = bool(args.get("include_resolved"))
    module_filter = _str(args.get("module_id"))
    query = _str(args.get("query")).lower()
    limit = _clamp_int(args.get("limit"), 30, 1, 100)

    items = []
    for e in prog.get("error_log") or []:
        if not isinstance(e, dict):
            continue
        if not include_resolved and e.get("resolved"):
            continue
        if module_filter and e.get("module_id") != module_filter:
            continue
        if query:
            blob = " ".join([
                str(e.get("topic") or ""),
                str(e.get("trap") or ""),
                str(e.get("fix") or ""),
                str(e.get("module_title") or ""),
            ]).lower()
            if query not in blob:
                continue
        items.append({
            "id": str(e.get("id") or ""),
            "module_id": str(e.get("module_id") or ""),
            "module_title": str(e.get("module_title") or ""),
            "domain_id": str(e.get("domain_id") or ""),
            "topic": str(e.get("topic") or ""),
            "trap": str(e.get("trap") or ""),
            "fix": str(e.get("fix") or ""),
            "resolved": bool(e.get("resolved")),
            "ts": str(e.get("ts") or ""),
        })
        if len(items) >= limit:
            break

    return {"slug": ctx.slug, "count": len(items), "entries": items}


def _tool_get_content_pack(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    scope = _str(args.get("scope"), "module").lower()
    module_id = _str(args.get("module_id"))
    unit_id = _str(args.get("unit_id"))
    video_title = _str(args.get("video_title"))
    video_idx = _clamp_int(args.get("video_idx"), 0, 0, 100)
    max_chars = _clamp_int(args.get("max_chars"), 24000, 1000, 60000)

    if scope == "unit":
        if not unit_id:
            raise ApiError(HTTPStatus.BAD_REQUEST, "unit_id is required when scope='unit'")
        fname, md, stats = notebooklm.build_unit_markdown(ctx, module_id, unit_id)
    elif scope == "video":
        if not unit_id:
            raise ApiError(HTTPStatus.BAD_REQUEST, "unit_id is required when scope='video'")
        fname, md, stats = notebooklm.build_video_markdown(ctx, module_id, unit_id, video_title=video_title, video_idx=video_idx)
    elif scope == "module":
        if not module_id:
            raise ApiError(HTTPStatus.BAD_REQUEST, "module_id is required when scope='module'")
        fname, md, stats = notebooklm.build_module_markdown(ctx, module_id)
    else:
        raise ApiError(HTTPStatus.BAD_REQUEST, "scope must be one of: module, unit, video")

    truncated = len(md) > max_chars
    return {
        "slug": ctx.slug,
        "scope": scope,
        "filename": fname,
        "stats": stats,
        "truncated": truncated,
        "markdown": md[:max_chars],
    }


def _tool_export_schedule_ics(registry: Any, args: dict[str, Any], _headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    study_time = _str(args.get("study_time"), "09:00")
    tz = _str(args.get("tz"))
    horizon_days = _clamp_int(args.get("horizon_days"), 0, 0, 365)
    fname, ics_text = gcal.build_read_only_ics(ctx, study_time=study_time, tz=tz, horizon_days=horizon_days)
    return {"slug": ctx.slug, "filename": fname, "ics": ics_text}


def _tool_get_google_calendar_and_tasks(_registry: Any, args: dict[str, Any], headers: Any) -> dict[str, Any]:
    st = gcal.status(headers)
    if not st.get("connected"):
        return {
            "connected": False,
            "configured": bool(st.get("configured")),
            "message": "Google Calendar and Tasks are not connected yet in Study Hub. Open any workspace calendar view to connect OAuth first.",
            "events": [],
            "tasks": [],
        }
    back_days = _clamp_int(args.get("back_days"), 7, 0, 90)
    ahead_days = _clamp_int(args.get("ahead_days"), 60, 1, 365)
    tz_offset = _str(args.get("tz_offset"), "Z")
    res = gcal.overview(None, {"back_days": back_days, "ahead_days": ahead_days, "tz_offset": tz_offset})
    return {"connected": True, **res}


def _tool_sync_study_plan_to_google_calendar(registry: Any, args: dict[str, Any], headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    if not gcal.status(headers).get("connected"):
        raise ApiError(HTTPStatus.UNAUTHORIZED, "Google Calendar is not connected yet in Study Hub.")
    res = gcal.push_plan(ctx, {
        "study_time": _str(args.get("study_time"), "09:00"),
        "tz": _str(args.get("tz")),
        "horizon_days": _clamp_int(args.get("horizon_days"), 0, 0, 365),
        "rebuild_first": bool(args.get("rebuild_first")),
    })
    prog = res.get("progress") or {}
    return {
        "slug": ctx.slug,
        "created": res["created"],
        "updated": res["updated"],
        "unchanged": res["unchanged"],
        "removed": res["removed"],
        "total": res["total"],
        "gcal_last_pushed_at": prog.get("gcal_last_pushed_at", ""),
    }


def _tool_sync_study_items_to_google_tasks(registry: Any, args: dict[str, Any], headers: Any) -> dict[str, Any]:
    ctx = _require_subject(registry, args)
    if not gcal.status(headers).get("connected"):
        raise ApiError(HTTPStatus.UNAUTHORIZED, "Google Tasks is not connected yet in Study Hub.")
    return gcal.sync_tasks(ctx, {
        "horizon_days": _clamp_int(args.get("horizon_days"), 0, 0, 365),
        "include_study_days": bool(args.get("include_study_days")),
        "study_days_ahead": _clamp_int(args.get("study_days_ahead"), 7, 1, 14),
    })


def _tool_create_google_task(_registry: Any, args: dict[str, Any], headers: Any) -> dict[str, Any]:
    if not gcal.status(headers).get("connected"):
        raise ApiError(HTTPStatus.UNAUTHORIZED, "Google Tasks is not connected yet in Study Hub.")
    return gcal.task_add(None, {
        "title": _str(args.get("title")),
        "notes": _str(args.get("notes")),
        "due": _str(args.get("due")),
    })


def _tool_update_google_task_status(_registry: Any, args: dict[str, Any], headers: Any) -> dict[str, Any]:
    if not gcal.status(headers).get("connected"):
        raise ApiError(HTTPStatus.UNAUTHORIZED, "Google Tasks is not connected yet in Study Hub.")
    if "done" not in args:
        raise ApiError(HTTPStatus.BAD_REQUEST, "done boolean is required")
    return gcal.task_toggle(None, {
        "id": _str(args.get("id")),
        "done": bool(args.get("done")),
    })


def _tool_delete_google_task(_registry: Any, args: dict[str, Any], headers: Any) -> dict[str, Any]:
    if not gcal.status(headers).get("connected"):
        raise ApiError(HTTPStatus.UNAUTHORIZED, "Google Tasks is not connected yet in Study Hub.")
    return gcal.task_delete(None, {"id": _str(args.get("id"))})


_TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "list_subjects",
        "description": "List active Study Hub subjects/workspaces with exam dates, daily pace targets, readiness scores, and unit completion counts (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_hidden": {"type": "boolean", "description": "Include hidden/archived workspaces."},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_list_subjects,
    },
    {
        "name": "get_schedule_and_deadlines",
        "description": "Get a subject's exam date, countdown, study plan days, custom/default deadlines, and recent study sessions (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug (e.g. dp-750, frm-part1)."},
                "from_date": {"type": "string", "description": "Optional YYYY-MM-DD lower bound."},
                "to_date": {"type": "string", "description": "Optional YYYY-MM-DD upper bound."},
                "include_past": {"type": "boolean", "description": "Include dates before today when from_date is omitted."},
                "include_done_deadlines": {"type": "boolean", "description": "Include completed deadlines."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_get_schedule_and_deadlines,
    },
    {
        "name": "get_progress_summary",
        "description": "Get readiness, Ebbinghaus decay scores by module/objective, unit read counts, flashcard counts, error-log totals, and study time (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "include_modules": {"type": "boolean", "description": "Include per-module decay scores (default true)."},
                "include_objectives": {"type": "boolean", "description": "Include per-objective decay scores (default false)."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_get_progress_summary,
    },
    {
        "name": "get_priority_topics",
        "description": "Find highest-priority review topics (untested, incorrect, or decayed checklist bullets, fading modules, and unresolved error-log traps) (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "module_id": {"type": "string", "description": "Optional module ID filter."},
                "focus": {"type": "string", "enum": ["auto", "untested", "incorrect", "decayed"], "description": "Priority queue focus."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 40, "description": "Max items per section (default 15)."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_get_priority_topics,
    },
    {
        "name": "get_curriculum",
        "description": "Inspect a subject's domains, learning paths, modules, and units with completion status (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "domain_id": {"type": "string", "description": "Optional domain ID filter."},
                "module_id": {"type": "string", "description": "Optional module ID filter."},
                "include_learning_objectives": {"type": "boolean", "description": "Include unit learning objectives and exam objectives."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_get_curriculum,
    },
    {
        "name": "get_study_notes",
        "description": "Search curated study notes, essential concepts, and personal/generated notes for a subject (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "query": {"type": "string", "description": "Optional keyword filter."},
                "module_id": {"type": "string", "description": "Optional module/item ID filter."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "description": "Max results (default 20)."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_get_study_notes,
    },
    {
        "name": "get_resources",
        "description": "List reference links, concept hubs, learning path URLs, NotebookLM links, custom graph links, and uploaded/pasted source materials (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "item_id": {"type": "string", "description": "Optional item ID filter for source_materials."},
                "include_source_content": {"type": "boolean", "description": "Include extracted text content of source_materials."},
                "max_chars_per_source": {"type": "integer", "minimum": 200, "maximum": 20000, "description": "Max chars per source item (default 4000)."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_get_resources,
    },
    {
        "name": "get_error_log",
        "description": "Retrieve mistake traps and fixes from a subject's error log (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "include_resolved": {"type": "boolean", "description": "Include resolved entries (default false)."},
                "module_id": {"type": "string", "description": "Optional module ID filter."},
                "query": {"type": "string", "description": "Optional keyword search across topic, trap, and fix."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Max entries (default 30)."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_get_error_log,
    },
    {
        "name": "get_content_pack",
        "description": "Export clean Markdown study material (transcripts, slides, text, problems) for a module, unit, or video (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "scope": {"type": "string", "enum": ["module", "unit", "video"], "description": "Content granularity (default module)."},
                "module_id": {"type": "string", "description": "Module ID (required for scope='module')."},
                "unit_id": {"type": "string", "description": "Unit ID (required for scope='unit' or 'video')."},
                "video_title": {"type": "string", "description": "Optional video title when scope='video'."},
                "video_idx": {"type": "integer", "minimum": 0, "maximum": 100, "description": "0-based video index when scope='video'."},
                "max_chars": {"type": "integer", "minimum": 1000, "maximum": 60000, "description": "Max markdown characters (default 24000)."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_get_content_pack,
    },
    {
        "name": "export_schedule_ics",
        "description": "Render an RFC 5545 iCalendar (.ics) feed for a subject's study plan and open deadlines (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "study_time": {"type": "string", "description": "Daily study start HH:MM (default 09:00)."},
                "tz": {"type": "string", "description": "Optional IANA timezone (e.g. America/New_York)."},
                "horizon_days": {"type": "integer", "minimum": 0, "maximum": 365, "description": "Limit plan days to N days ahead (0 = full plan)."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "handler": _tool_export_schedule_ics,
    },
    {
        "name": "get_google_calendar_and_tasks",
        "description": "Read upcoming Google Calendar events and Google Tasks connected to Study Hub (read-only).",
        "scope": "mcp:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "back_days": {"type": "integer", "minimum": 0, "maximum": 90, "description": "Days in the past to include (default 7)."},
                "ahead_days": {"type": "integer", "minimum": 1, "maximum": 365, "description": "Days ahead to include (default 60)."},
                "tz_offset": {"type": "string", "description": "UTC offset suffix like -05:00 or Z (default Z)."},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
        "handler": _tool_get_google_calendar_and_tasks,
    },
    {
        "name": "sync_study_plan_to_google_calendar",
        "description": "Idempotently sync a subject's study plan, exam, and open deadlines into the user's primary Google Calendar.",
        "scope": "mcp:gcal",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "study_time": {"type": "string", "description": "Daily study start HH:MM (default 09:00)."},
                "tz": {"type": "string", "description": "Optional IANA timezone (e.g. America/New_York)."},
                "horizon_days": {"type": "integer", "minimum": 0, "maximum": 365, "description": "Limit plan days to N days ahead (0 = full plan)."},
                "rebuild_first": {"type": "boolean", "description": "Rebuild the Study Hub plan from today before syncing."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
        "handler": _tool_sync_study_plan_to_google_calendar,
    },
    {
        "name": "sync_study_items_to_google_tasks",
        "description": "Idempotently sync a subject's open deadlines (and optionally upcoming study days) to the user's default Google Tasks list.",
        "scope": "mcp:gcal",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Subject slug."},
                "horizon_days": {"type": "integer", "minimum": 0, "maximum": 365, "description": "Limit deadlines to N days ahead (0 = all upcoming)."},
                "include_study_days": {"type": "boolean", "description": "Also sync upcoming daily study plan slots (default false)."},
                "study_days_ahead": {"type": "integer", "minimum": 1, "maximum": 14, "description": "Window in days when include_study_days is true (default 7)."},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
        "handler": _tool_sync_study_items_to_google_tasks,
    },
    {
        "name": "create_google_task",
        "description": "Create a new task in the user's default Google Tasks list.",
        "scope": "mcp:gcal",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Task title (required)."},
                "notes": {"type": "string", "description": "Optional task notes."},
                "due": {"type": "string", "description": "Optional due date in YYYY-MM-DD format."},
            },
            "required": ["title"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
        "handler": _tool_create_google_task,
    },
    {
        "name": "update_google_task_status",
        "description": "Mark a Google Task completed or incomplete.",
        "scope": "mcp:gcal",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Google Task ID."},
                "done": {"type": "boolean", "description": "True to mark completed, false to reopen."},
            },
            "required": ["id", "done"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
        "handler": _tool_update_google_task_status,
    },
    {
        "name": "delete_google_task",
        "description": "Delete a Google Task by ID from the user's default Google Tasks list.",
        "scope": "mcp:gcal",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Google Task ID."},
            },
            "required": ["id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": True},
        "handler": _tool_delete_google_task,
    },
]

_TOOLS_BY_NAME: dict[str, dict[str, Any]] = {t["name"]: t for t in _TOOL_SPECS}


def _list_resources(registry: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = [
        {
            "uri": "studyhub://subjects",
            "name": "Study Hub Subjects",
            "description": "Overview of all configured Study Hub workspaces, exam dates, and readiness scores.",
            "mimeType": "application/json",
        }
    ]
    for ctx in registry.list_contexts():
        if ctx.manifest.get("hidden"):
            continue
        label = str(ctx.manifest.get("short_name") or ctx.slug)
        items.extend([
            {
                "uri": f"studyhub://subjects/{ctx.slug}/schedule",
                "name": f"{label} Schedule and Deadlines",
                "description": f"Study plan days, exam date, and deadlines for {ctx.slug}.",
                "mimeType": "application/json",
            },
            {
                "uri": f"studyhub://subjects/{ctx.slug}/progress",
                "name": f"{label} Progress Summary",
                "description": f"Readiness, module decay scores, and study activity for {ctx.slug}.",
                "mimeType": "application/json",
            },
            {
                "uri": f"studyhub://subjects/{ctx.slug}/resources",
                "name": f"{label} Study Resources",
                "description": f"Links, concept hubs, NotebookLM links, and source materials for {ctx.slug}.",
                "mimeType": "application/json",
            },
        ])
    return items


def _resource_templates() -> list[dict[str, Any]]:
    return [
        {
            "uriTemplate": "studyhub://subjects/{slug}/schedule",
            "name": "Subject Schedule",
            "description": "Schedule, exam date, and deadlines for a Study Hub subject.",
            "mimeType": "application/json",
        },
        {
            "uriTemplate": "studyhub://subjects/{slug}/progress",
            "name": "Subject Progress",
            "description": "Readiness and module decay scores for a Study Hub subject.",
            "mimeType": "application/json",
        },
        {
            "uriTemplate": "studyhub://subjects/{slug}/resources",
            "name": "Subject Resources",
            "description": "Reference links and source materials for a Study Hub subject.",
            "mimeType": "application/json",
        },
        {
            "uriTemplate": "studyhub://subjects/{slug}/module/{module_id}",
            "name": "Module Markdown Pack",
            "description": "Clean Markdown content pack for a single module.",
            "mimeType": "text/markdown",
        },
        {
            "uriTemplate": "studyhub://subjects/{slug}/unit/{unit_id}",
            "name": "Unit Markdown Pack",
            "description": "Clean Markdown content pack for a single unit.",
            "mimeType": "text/markdown",
        },
    ]


def _read_resource(registry: Any, uri: str, headers: Any) -> dict[str, Any]:
    clean = (uri or "").strip()
    if clean == "studyhub://subjects":
        payload = _tool_list_subjects(registry, {}, headers)
        return {"contents": [{"uri": clean, "mimeType": "application/json", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]}

    if not clean.startswith("studyhub://subjects/"):
        raise ApiError(HTTPStatus.NOT_FOUND, f"unknown resource URI: {clean}")

    rest = clean.removeprefix("studyhub://subjects/").strip("/")
    parts = rest.split("/")
    slug = parts[0] if parts else ""
    if len(parts) == 2 and parts[1] == "schedule":
        payload = _tool_get_schedule_and_deadlines(registry, {"slug": slug}, headers)
        return {"contents": [{"uri": clean, "mimeType": "application/json", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]}
    if len(parts) == 2 and parts[1] == "progress":
        payload = _tool_get_progress_summary(registry, {"slug": slug}, headers)
        return {"contents": [{"uri": clean, "mimeType": "application/json", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]}
    if len(parts) == 2 and parts[1] == "resources":
        payload = _tool_get_resources(registry, {"slug": slug, "include_source_content": True}, headers)
        return {"contents": [{"uri": clean, "mimeType": "application/json", "text": json.dumps(payload, ensure_ascii=False, indent=2)}]}
    if len(parts) == 3 and parts[1] == "module":
        ctx = registry.require(slug)
        _fname, md, _stats = notebooklm.build_module_markdown(ctx, parts[2])
        return {"contents": [{"uri": clean, "mimeType": "text/markdown", "text": md}]}
    if len(parts) == 3 and parts[1] == "unit":
        ctx = registry.require(slug)
        _fname, md, _stats = notebooklm.build_unit_markdown(ctx, "", parts[2])
        return {"contents": [{"uri": clean, "mimeType": "text/markdown", "text": md}]}

    raise ApiError(HTTPStatus.NOT_FOUND, f"unknown resource URI: {clean}")


def _rpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _dispatch_rpc(
    msg: Any,
    *,
    registry: Any,
    auth_info: dict[str, Any],
    headers: Any,
) -> dict[str, Any] | None:
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        req_id = msg.get("id") if isinstance(msg, dict) else None
        return _rpc_error(req_id, -32600, "Invalid Request")

    method = msg["method"]
    is_notification = "id" not in msg
    req_id = msg.get("id")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if is_notification:
        # Handle standard MCP notifications without returning a JSON-RPC payload
        return None

    if method == "initialize":
        requested_ver = str(params.get("protocolVersion") or "").strip()
        proto = requested_ver if requested_ver in SUPPORTED_PROTOCOL_VERSIONS else DEFAULT_PROTOCOL_VERSION
        return _rpc_result(req_id, {
            "protocolVersion": proto,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
            },
            "serverInfo": {
                "name": "study-hub",
                "title": "Study Hub",
                "version": get_app_version(),
            },
            "instructions": (
                "Study Hub MCP server. Study Hub tools are read-only for schedules, deadlines, progress, "
                "error logs, notes, and resources. Google Calendar and Google Tasks tools support read and write sync."
            ),
        })

    if method == "ping":
        return _rpc_result(req_id, {})

    if method == "tools/list":
        tools_out = [
            {
                "name": t["name"],
                "description": t["description"],
                "inputSchema": t["inputSchema"],
                "annotations": t["annotations"],
            }
            for t in _TOOL_SPECS
        ]
        return _rpc_result(req_id, {"tools": tools_out})

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments")
        if not isinstance(name, str) or name not in _TOOLS_BY_NAME:
            return _rpc_error(req_id, -32602, f"Unknown tool: {name}")
        if args is None:
            args = {}
        if not isinstance(args, dict):
            return _rpc_error(req_id, -32602, "Tool arguments must be an object")

        spec = _TOOLS_BY_NAME[name]
        req_scope = spec["scope"]
        scopes = auth_info.get("scopes") or set()
        if req_scope not in scopes:
            return _rpc_result(req_id, {
                "content": [{"type": "text", "text": json.dumps({"error": f"insufficient scope: requires {req_scope}"})}],
                "isError": True,
            })
        try:
            handler_fn: Callable[[Any, dict[str, Any], Any], dict[str, Any]] = spec["handler"]
            result = handler_fn(registry, args, headers)
            return _rpc_result(req_id, {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}],
                "isError": False,
            })
        except ApiError as exc:
            return _rpc_result(req_id, {
                "content": [{"type": "text", "text": json.dumps(exc.to_payload(), ensure_ascii=False)}],
                "isError": True,
            })
        except Exception as exc:
            return _rpc_result(req_id, {
                "content": [{"type": "text", "text": json.dumps({"error": str(exc)}, ensure_ascii=False)}],
                "isError": True,
            })

    if method == "resources/list":
        if "mcp:read" not in (auth_info.get("scopes") or set()):
            return _rpc_error(req_id, -32001, "Insufficient scope: requires mcp:read")
        return _rpc_result(req_id, {"resources": _list_resources(registry)})

    if method == "resources/templates/list":
        if "mcp:read" not in (auth_info.get("scopes") or set()):
            return _rpc_error(req_id, -32001, "Insufficient scope: requires mcp:read")
        return _rpc_result(req_id, {"resourceTemplates": _resource_templates()})

    if method == "resources/read":
        if "mcp:read" not in (auth_info.get("scopes") or set()):
            return _rpc_error(req_id, -32001, "Insufficient scope: requires mcp:read")
        uri = params.get("uri")
        if not isinstance(uri, str) or not uri.strip():
            return _rpc_error(req_id, -32602, "Resource uri is required")
        try:
            return _rpc_result(req_id, _read_resource(registry, uri, headers))
        except ApiError as exc:
            return _rpc_error(req_id, -32002, exc.message)

    return _rpc_error(req_id, -32601, f"Method not found: {method}")


def _send_mcp_json(handler: Any, payload: Any, status: int = HTTPStatus.OK, *, extra_headers: list[tuple[str, str]] | None = None) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    for k, v in mcp_oauth.cors_headers():
        handler.send_header(k, v)
    for k, v in (extra_headers or []):
        handler.send_header(k, v)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(raw)


def _send_mcp_empty(handler: Any, status: int, *, extra_headers: list[tuple[str, str]] | None = None) -> None:
    handler.send_response(status)
    for k, v in mcp_oauth.cors_headers():
        handler.send_header(k, v)
    for k, v in (extra_headers or []):
        handler.send_header(k, v)
    handler.send_header("Content-Length", "0")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()


def _send_unauthorized(handler: Any, reason: str) -> None:
    _send_mcp_json(
        handler,
        {"error": "unauthorized", "error_description": reason},
        status=HTTPStatus.UNAUTHORIZED,
        extra_headers=[("WWW-Authenticate", mcp_oauth.www_authenticate_header(handler.headers))],
    )


def handle_mcp_get(handler: Any, path: str) -> bool:
    """Handle GET /mcp (Streamable HTTP without SSE stream returns 405 after auth)."""
    if path != "/mcp":
        return False
    auth_info, err = mcp_oauth.authenticate_mcp_request(handler.headers)
    if auth_info is None:
        _send_unauthorized(handler, err or "authentication required")
        return True
    _send_mcp_json(
        handler,
        {"error": "method not allowed", "message": "use POST /mcp for Streamable HTTP requests"},
        status=HTTPStatus.METHOD_NOT_ALLOWED,
        extra_headers=[("Allow", "POST, DELETE, OPTIONS")],
    )
    return True


def handle_mcp_delete(handler: Any, path: str) -> bool:
    """Handle DELETE /mcp session termination."""
    if path != "/mcp":
        return False
    auth_info, err = mcp_oauth.authenticate_mcp_request(handler.headers)
    if auth_info is None:
        _send_unauthorized(handler, err or "authentication required")
        return True
    _send_mcp_empty(handler, HTTPStatus.NO_CONTENT)
    return True


def handle_mcp_post(handler: Any, path: str) -> bool:
    """Handle POST /mcp Streamable HTTP JSON-RPC 2.0 requests."""
    if path != "/mcp":
        return False
    auth_info, err = mcp_oauth.authenticate_mcp_request(handler.headers)
    if auth_info is None:
        _send_unauthorized(handler, err or "authentication required")
        return True

    length = max(0, int(handler.headers.get("Content-Length") or 0))
    if length > MAX_MCP_BODY_BYTES:
        _send_mcp_json(
            handler,
            _rpc_error(None, -32600, "Request body exceeds 1 MB limit"),
            status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )
        return True

    raw = handler.rfile.read(length) if length else b""
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        _send_mcp_json(handler, _rpc_error(None, -32700, "Parse error"), status=HTTPStatus.BAD_REQUEST)
        return True

    if isinstance(payload, list):
        if not payload:
            _send_mcp_json(handler, _rpc_error(None, -32600, "Empty batch request"), status=HTTPStatus.BAD_REQUEST)
            return True
        responses = []
        for item in payload:
            resp = _dispatch_rpc(item, registry=handler.registry, auth_info=auth_info, headers=handler.headers)
            if resp is not None:
                responses.append(resp)
        if not responses:
            _send_mcp_empty(handler, HTTPStatus.ACCEPTED)
            return True
        _send_mcp_json(handler, responses, status=HTTPStatus.OK)
        return True

    resp = _dispatch_rpc(payload, registry=handler.registry, auth_info=auth_info, headers=handler.headers)
    if resp is None:
        _send_mcp_empty(handler, HTTPStatus.ACCEPTED)
        return True
    _send_mcp_json(handler, resp, status=HTTPStatus.OK)
    return True
