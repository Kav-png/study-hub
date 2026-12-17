"""Zero-dependency Google Calendar + Google Tasks integration (OAuth 2.0 loopback flow).

The user supplies their own OAuth client (Google Cloud Console, Calendar API + Tasks API enabled). Credentials and the
refresh token live in `gcal.json` next to `config.json` (chmod 0600, never returned to the browser).

Sync model:
  * study-plan days, custom deadlines and the exam are pushed as *timed* Calendar events with popup reminders, so the
    Google Calendar app on a phone notifies the user. Events are tagged with private extended properties, which makes
    pushing idempotent (re-push updates in place and removes stale plan days).
  * the to-do list is the user's default Google Tasks list, the same one shown in the Calendar side panel and phone.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from typing import Any

from core.backend import auth
from core.backend.config import SHARED_DATA_DIR, ApiError, atomic_write_json, utc_now
from core.backend.planner import _s, build_plan, handle_plan_rebuild, remaining_modules
from core.backend.progress import _lock_for, default_progress, ensure_default_deadlines, update_progress

GCAL_PATH = SHARED_DATA_DIR / "gcal.json"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CAL_API = "https://www.googleapis.com/calendar/v3"
TASKS_API = "https://tasks.googleapis.com/tasks/v1"
SCOPES = (
    "https://www.googleapis.com/auth/calendar.events "
    "https://www.googleapis.com/auth/tasks"
)
_TOKEN_CACHE: dict[str, Any] = {"token": "", "exp": 0.0}


# --- credential storage ---------------------------------------------------------------------------------------


def _load() -> dict[str, str]:
    try:
        raw = json.loads(GCAL_PATH.read_text(encoding="utf-8"))
        return {k: str(v or "") for k, v in raw.items()} if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save(updates: dict[str, str]) -> None:
    data = {**_load(), **updates}
    atomic_write_json(GCAL_PATH, data, chmod_600=True)


def redirect_uri(headers: Any) -> str:
    return f"{auth._base_url(headers)}/api/gcal/callback"


def status(headers: Any) -> dict[str, Any]:
    d = _load()
    return {
        "configured": bool(d.get("client_id") and d.get("client_secret")),
        "connected": bool(d.get("refresh_token")),
        "client_id_preview": (d.get("client_id", "")[:12] + "...") if d.get("client_id") else "",
        "redirect_uri": redirect_uri(headers),
    }


def save_credentials(body: dict[str, Any]) -> dict[str, Any]:
    cid, secret = _s(body, "client_id"), _s(body, "client_secret")
    if not cid or not secret:
        raise ApiError(HTTPStatus.BAD_REQUEST, "client id and client secret are both required")
    _save({"client_id": cid, "client_secret": secret, "refresh_token": ""})
    _TOKEN_CACHE.update(token="", exp=0.0)
    return {"ok": True}


def disconnect() -> dict[str, Any]:
    _save({"refresh_token": ""})
    _TOKEN_CACHE.update(token="", exp=0.0)
    return {"ok": True}


# --- OAuth ----------------------------------------------------------------------------------------------------


def begin_auth(headers: Any, next_path: str) -> str:
    d = _load()
    if not (d.get("client_id") and d.get("client_secret")):
        raise ApiError(HTTPStatus.BAD_REQUEST, "save your google oauth client id and secret first")
    state = auth.sign_payload({"exp": int(time.time()) + 600, "next": auth._safe_next_path(next_path)})
    q = urllib.parse.urlencode({
        "client_id": d["client_id"],
        "redirect_uri": redirect_uri(headers),
        "response_type": "code",
        "scope": SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    })
    return f"{AUTH_URL}?{q}"


def _token_request(form: dict[str, str]) -> dict[str, Any]:
    req = urllib.request.Request(
        TOKEN_URL, data=urllib.parse.urlencode(form).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error_description") or ""
        except Exception:
            detail = ""
        raise ApiError(HTTPStatus.BAD_GATEWAY, f"google token error: {detail or exc.code}") from exc
    except urllib.error.URLError as exc:
        raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, f"cannot reach google ({exc.reason})") from exc


def finish_auth(headers: Any, code: str, state: str) -> str:
    payload = auth.verify_payload(state)
    if not payload:
        raise ApiError(HTTPStatus.BAD_REQUEST, "oauth state expired or invalid, try connecting again")
    d = _load()
    tok = _token_request({
        "code": code,
        "client_id": d.get("client_id", ""),
        "client_secret": d.get("client_secret", ""),
        "redirect_uri": redirect_uri(headers),
        "grant_type": "authorization_code",
    })
    refresh = str(tok.get("refresh_token") or "")
    if not refresh:
        raise ApiError(HTTPStatus.BAD_GATEWAY, "google returned no refresh token, remove app access and reconnect")
    _save({"refresh_token": refresh})
    _TOKEN_CACHE.update(token=str(tok.get("access_token") or ""), exp=time.time() + int(tok.get("expires_in") or 3600) - 60)
    return str(payload.get("next") or "/")


def _access_token(force: bool = False) -> str:
    if not force and _TOKEN_CACHE["token"] and _TOKEN_CACHE["exp"] > time.time():
        return str(_TOKEN_CACHE["token"])
    d = _load()
    if not d.get("refresh_token"):
        raise ApiError(HTTPStatus.UNAUTHORIZED, "connect google calendar first.", {"needs_gcal": True})
    try:
        tok = _token_request({
            "client_id": d.get("client_id", ""),
            "client_secret": d.get("client_secret", ""),
            "refresh_token": d["refresh_token"],
            "grant_type": "refresh_token",
        })
    except ApiError as exc:
        if "invalid_grant" in exc.message:
            _save({"refresh_token": ""})
            raise ApiError(HTTPStatus.UNAUTHORIZED, "google access expired, reconnect calendar.", {"needs_gcal": True}) from exc
        raise
    _TOKEN_CACHE.update(token=str(tok.get("access_token") or ""), exp=time.time() + int(tok.get("expires_in") or 3600) - 60)
    return str(_TOKEN_CACHE["token"])


def _gapi(method: str, url: str, body: dict[str, Any] | None = None, params: dict[str, Any] | None = None, _retry: bool = True) -> dict[str, Any]:
    if params:
        url = f"{url}?{urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Authorization": f"Bearer {_access_token()}", "Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        if exc.code == 401 and _retry:
            _access_token(force=True)
            return _gapi(method, url.split("?")[0] if params else url, body, params, _retry=False)
        try:
            msg = json.loads(exc.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        if exc.code == 403 and "has not been used" in msg:
            msg = "enable the Google Calendar API and Google Tasks API in your cloud console project."
        raise ApiError(HTTPStatus.BAD_GATEWAY, f"google api error ({exc.code}): {msg or 'request failed'}") from exc
    except urllib.error.URLError as exc:
        raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, f"cannot reach google ({exc.reason})") from exc


# --- read: overview -------------------------------------------------------------------------------------------


def _norm_event(e: dict[str, Any]) -> dict[str, Any]:
    start, end = e.get("start") or {}, e.get("end") or {}
    all_day = "date" in start
    priv = (e.get("extendedProperties") or {}).get("private") or {}
    return {
        "id": e.get("id", ""),
        "title": e.get("summary") or "(no title)",
        "date": (start.get("date") or str(start.get("dateTime", ""))[:10]),
        "start": start.get("dateTime") or start.get("date") or "",
        "end": end.get("dateTime") or end.get("date") or "",
        "all_day": all_day,
        "link": e.get("htmlLink", ""),
        "study_hub": bool(priv.get("studyhub")),
    }


def _norm_task(t: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": t.get("id", ""),
        "title": t.get("title") or "(untitled)",
        "notes": t.get("notes") or "",
        "due": str(t.get("due") or "")[:10],
        "done": t.get("status") == "completed",
    }


def overview(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    today = date.today()
    t_min = datetime.combine(today - timedelta(days=int(body.get("back_days") or 7)), datetime.min.time())
    t_max = datetime.combine(today + timedelta(days=int(body.get("ahead_days") or 60)), datetime.min.time())
    tz_off = _s(body, "tz_offset", "Z")  # e.g. "-05:00" from the browser, defaults to UTC
    events = _gapi("GET", f"{CAL_API}/calendars/primary/events", params={
        "timeMin": f"{t_min.isoformat()}{tz_off}", "timeMax": f"{t_max.isoformat()}{tz_off}",
        "singleEvents": "true", "orderBy": "startTime", "maxResults": 250,
    }).get("items") or []
    tasks = _gapi("GET", f"{TASKS_API}/lists/@default/tasks", params={
        "showCompleted": "true", "showHidden": "true", "maxResults": 100,
    }).get("items") or []
    return {
        "events": [_norm_event(e) for e in events if e.get("status") != "cancelled"],
        "tasks": [_norm_task(t) for t in tasks],
    }


# --- write: todo list -----------------------------------------------------------------------------------------


def _task_body(body: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "title" in body:
        title = _s(body, "title")[:200]
        if not title:
            raise ApiError(HTTPStatus.BAD_REQUEST, "task title is required")
        out["title"] = title
    if "notes" in body:
        out["notes"] = _s(body, "notes")[:1000]
    if body.get("due"):
        out["due"] = f"{_s(body, 'due')[:10]}T00:00:00.000Z"
    return out


def task_add(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    t = _gapi("POST", f"{TASKS_API}/lists/@default/tasks", _task_body({**body, "title": body.get("title")}))
    return {"task": _norm_task(t)}


def task_toggle(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    tid = _s(body, "id")
    if not tid:
        raise ApiError(HTTPStatus.BAD_REQUEST, "task id is required")
    done = bool(body.get("done"))
    patch: dict[str, Any] = {"status": "completed" if done else "needsAction"}
    if not done:
        patch["completed"] = None
    t = _gapi("PATCH", f"{TASKS_API}/lists/@default/tasks/{urllib.parse.quote(tid)}", patch)
    return {"task": _norm_task(t)}


def task_delete(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    tid = _s(body, "id")
    if not tid:
        raise ApiError(HTTPStatus.BAD_REQUEST, "task id is required")
    _gapi("DELETE", f"{TASKS_API}/lists/@default/tasks/{urllib.parse.quote(tid)}")
    return {"ok": True}


# --- write: push plan + deadlines as events -------------------------------------------------------------------


def _timed(day: str, hhmm: str, minutes: int, tz: str) -> dict[str, Any]:
    start = datetime.fromisoformat(f"{day}T{hhmm}:00")
    end = start + timedelta(minutes=minutes)
    s = {"dateTime": start.isoformat()}
    e = {"dateTime": end.isoformat()}
    if tz:
        s["timeZone"] = tz
        e["timeZone"] = tz
    return {"start": s, "end": e}


def _event(slug: str, key: str, title: str, desc: str, day: str, hhmm: str, minutes: int, tz: str, reminders: list[int]) -> dict[str, Any]:
    return {
        "summary": title,
        "description": desc,
        **_timed(day, hhmm, minutes, tz),
        "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": m} for m in reminders]},
        "extendedProperties": {"private": {"studyhub": slug, "studyhub_key": key}},
    }


def _load_progress_readonly(ctx: Any) -> dict[str, Any]:
    """Load progress without mutating or creating disk files, merging unseeded default_deadlines in memory."""
    path = ctx.progress_path
    with _lock_for(path):
        if not path.exists():
            prog = default_progress()
        else:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                raw = {}
            prog = {**default_progress(), **(raw if isinstance(raw, dict) else {})}
    defaults = ctx.manifest.get("default_deadlines") or []
    if not defaults or prog.get("deadlines_seeded"):
        return prog

    existing = [dict(d) for d in (prog.get("deadlines") or []) if isinstance(d, dict)]
    seen_ids = {str(d.get("id") or "") for d in existing if d.get("id")}
    seen_keys = {(str(d.get("title") or "").strip().lower(), str(d.get("date") or "").strip()) for d in existing}
    for idx, raw in enumerate(defaults):
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()[:120]
        due = str(raw.get("date") or "").strip()
        if not title or not re.match(r"^\d{4}-\d{2}-\d{2}$", due):
            continue
        dl_id = str(raw.get("id") or "").strip() or f"default-{idx + 1}"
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
    existing.sort(key=lambda d: (d.get("date", ""), d.get("time", "")))
    return {**prog, "deadlines": existing}


def _resolve_plan_readonly(ctx: Any, prog: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Return (study_plan, source) without writing to disk ('saved', 'preview', or 'none')."""
    plan = prog.get("study_plan") or {}
    if plan.get("days"):
        return plan, "saved"
    exam_raw = str(ctx.manifest.get("exam_date") or "").strip()
    if not exam_raw:
        return {}, "none"
    try:
        exam = date.fromisoformat(exam_raw)
    except ValueError:
        return {}, "none"
    daily_target = int(ctx.manifest.get("daily_target") or 2)
    review_weekdays = tuple(ctx.manifest.get("review_weekdays") or ())
    rem = remaining_modules(ctx.curriculum, prog.get("read_units") or {})
    built = build_plan(rem, date.today(), exam, daily_target, review_weekdays=review_weekdays)
    return {"exam_date": exam.isoformat(), **built, "source": "preview"}, "preview"


def _ensure_fresh_plan(ctx: Any, prog: dict[str, Any], *, rebuild_first: bool = False) -> dict[str, Any]:
    plan = prog.get("study_plan") or {}
    if (rebuild_first or not (plan.get("days") or [])) and ctx.manifest.get("exam_date"):
        res = handle_plan_rebuild(ctx, {"today": date.today().isoformat()})
        return res["progress"]
    return prog


def _module_display(mod: dict[str, Any] | None, fallback: str) -> str:
    if not mod:
        return fallback
    title = str(mod.get("title") or fallback).strip()
    if "index" in mod:
        return f"{int(mod['index']):02d}. {title}"
    return title


def _module_lo_preview(mod: dict[str, Any] | None, read_units: dict[str, Any]) -> list[str]:
    if not mod:
        return []
    los: list[str] = []
    for u in mod.get("units") or []:
        if read_units.get(u.get("id")) and len(mod.get("units") or []) > 1:
            continue
        for lo in u.get("lo_items") or []:
            txt = str(lo.get("text") or "").strip() if isinstance(lo, dict) else str(lo).strip()
            if txt:
                los.append(txt)
    if not los:
        for u in mod.get("units") or []:
            for lo in u.get("lo_items") or []:
                txt = str(lo.get("text") or "").strip() if isinstance(lo, dict) else str(lo).strip()
                if txt:
                    los.append(txt)
    return los[:8]


def _format_plan_day(
    subject: str,
    d: dict[str, Any],
    mods: dict[str, dict[str, Any]],
    read_units: dict[str, Any],
) -> tuple[str, str, str, list[str]]:
    """Return (kind, summary, description, module_names) for a study-plan day."""
    kind = d.get("kind") or ("study" if d.get("module_ids") else "review")
    note = str(d.get("note") or "").strip()
    if kind == "exam":
        return kind, f"EXAM: {subject}", "good luck. you have been preparing for this.", []
    if d.get("module_ids"):
        m_ids = list(d["module_ids"])
        names = [_module_display(mods.get(m), m) for m in m_ids]
        first_label = names[0]
        day_tag = ""
        if note.startswith("day "):
            day_tag = f" ({note.split('—', 1)[0].strip()})"
        if len(names) == 1:
            summary = f"[{subject}] {first_label}{day_tag}"
        else:
            summary = f"[{subject}] {first_label} +{len(names) - 1} more"
        lo_lines = _module_lo_preview(mods.get(m_ids[0]), read_units)
        desc_parts = [p for p in [note, "\n".join(names)] if p]
        if lo_lines:
            desc_parts.append("Key LOs:\n" + "\n".join(f"- {lo}" for lo in lo_lines))
        return "study", summary[:180], "\n\n".join(desc_parts), names
    if kind == "review":
        short_cue = note.split(",")[0].strip() if note else "spaced review"
        return "review", f"[{subject}] review: {short_cue}"[:180], note or "flashcards, unit quizzes and weak spots.", []
    return kind, "", "", []


def _build_wanted_events(
    ctx: Any,
    prog: dict[str, Any],
    *,
    today: str,
    study_time: str,
    tz: str,
    horizon_days: int = 0,
) -> dict[str, dict[str, Any]]:
    slug = ctx.slug
    subject = str(ctx.manifest.get("short_name") or slug)
    study_min = int(ctx.manifest.get("daily_study_minutes") or 0)
    study_dur = study_min if study_min > 0 else 90
    review_dur = study_min if study_min > 0 else 60
    exam_dur = int(ctx.manifest.get("exam_duration_minutes") or 120)
    plan = prog.get("study_plan") or {}
    read_units = prog.get("read_units") or {}
    mods = {m["id"]: m for m in (ctx.curriculum.get("modules") or [])}
    cutoff = (date.fromisoformat(today) + timedelta(days=horizon_days)).isoformat() if horizon_days > 0 else ""

    wanted: dict[str, dict[str, Any]] = {}
    for d in plan.get("days") or []:
        day = d.get("date", "")
        if day < today:
            continue
        kind, summary, desc, _names = _format_plan_day(subject, d, mods, read_units)
        if cutoff and kind in ("study", "review") and day > cutoff:
            continue
        if kind == "exam":
            wanted[f"exam:{day}"] = _event(
                slug, f"exam:{day}", summary, desc,
                day, study_time, exam_dur, tz, [10080, 4320, 1440, 120],
            )
        elif d.get("module_ids"):
            wanted[f"plan:{day}"] = _event(
                slug, f"plan:{day}", summary, desc, day, study_time, study_dur, tz, [30, 600],
            )
        elif kind == "review":
            wanted[f"plan:{day}"] = _event(
                slug, f"plan:{day}", summary, desc, day, study_time, review_dur, tz, [30],
            )
    deadline_items = [d for d in (prog.get("deadlines") or []) if isinstance(d, dict) and not d.get("done") and d.get("date", "") >= today]
    for dl in deadline_items:
        wanted[f"deadline:{dl['id']}"] = _event(
            slug, f"deadline:{dl['id']}", f"DUE [{subject}]: {dl['title']}"[:180], dl.get("note", ""),
            dl["date"], dl.get("time") or "09:00", 30, tz, [4320, 1440, 180, 15],
        )
    return wanted


def _event_signature(ev: dict[str, Any]) -> tuple[str, str, str, str]:
    s = ev.get("start") or {}
    e = ev.get("end") or {}
    return (
        str(ev.get("summary") or "").strip(),
        str(ev.get("description") or "").strip(),
        str(s.get("dateTime") or s.get("date") or "")[:19],
        str(e.get("dateTime") or e.get("date") or "")[:19],
    )


def push_plan(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    today = date.today().isoformat()
    tz = _s(body, "tz")
    study_time = _s(body, "study_time", "09:00")
    if len(study_time) != 5 or study_time[2] != ":":
        study_time = "09:00"
    try:
        horizon_days = max(0, min(365, int(body.get("horizon_days") or 0)))
    except (TypeError, ValueError):
        horizon_days = 0
    rebuild_first = bool(body.get("rebuild_first"))

    prog = ensure_default_deadlines(ctx)
    prog = _ensure_fresh_plan(ctx, prog, rebuild_first=rebuild_first)
    wanted = _build_wanted_events(ctx, prog, today=today, study_time=study_time, tz=tz, horizon_days=horizon_days)

    existing_items = _gapi("GET", f"{CAL_API}/calendars/primary/events", params={
        "privateExtendedProperty": f"studyhub={ctx.slug}", "maxResults": 250, "showDeleted": "false",
    }).get("items") or []
    existing = {((e.get("extendedProperties") or {}).get("private") or {}).get("studyhub_key", ""): e for e in existing_items}

    created = updated = unchanged = removed = 0
    for key, ev in wanted.items():
        cur = existing.get(key)
        if cur:
            if _event_signature(cur) == _event_signature(ev):
                unchanged += 1
            else:
                _gapi("PUT", f"{CAL_API}/calendars/primary/events/{cur['id']}", ev)
                updated += 1
        else:
            _gapi("POST", f"{CAL_API}/calendars/primary/events", ev)
            created += 1
    for key, cur in existing.items():
        if key and key not in wanted and cur.get("start") and (cur["start"].get("dateTime") or cur["start"].get("date", ""))[:10] >= today:
            _gapi("DELETE", f"{CAL_API}/calendars/primary/events/{cur['id']}")
            removed += 1
    prog_out = update_progress(ctx.progress_path, lambda p: p.__setitem__("gcal_last_pushed_at", utc_now()))[0]
    return {"created": created, "updated": updated, "unchanged": unchanged, "removed": removed, "total": len(wanted), "progress": prog_out}


def _task_note_with_marker(body_text: str, marker: str) -> str:
    clean = (body_text or "").strip()
    if not clean:
        return marker[:1000]
    max_body = max(0, 1000 - len(marker) - 2)
    return f"{clean[:max_body].rstrip()}\n\n{marker}"


def sync_tasks(ctx: Any, body: dict[str, Any]) -> dict[str, Any]:
    """Idempotently sync open deadlines (and optional upcoming study days) to default Google Tasks."""
    today_dt = date.today()
    today = today_dt.isoformat()
    try:
        horizon_days = max(0, min(365, int(body.get("horizon_days") or 0)))
    except (TypeError, ValueError):
        horizon_days = 0
    include_study_days = bool(body.get("include_study_days"))
    try:
        study_days_ahead = max(1, min(14, int(body.get("study_days_ahead") or 7)))
    except (TypeError, ValueError):
        study_days_ahead = 7

    prog = _load_progress_readonly(ctx)
    subject = str(ctx.manifest.get("short_name") or ctx.slug)
    dl_cutoff = (today_dt + timedelta(days=horizon_days)).isoformat() if horizon_days > 0 else ""

    wanted: dict[str, dict[str, str]] = {}
    for dl in prog.get("deadlines") or []:
        if not isinstance(dl, dict) or dl.get("done"):
            continue
        due = str(dl.get("date") or "")[:10]
        if not due or due < today:
            continue
        if dl_cutoff and due > dl_cutoff:
            continue
        dl_id = str(dl.get("id") or "").strip()
        if not dl_id:
            continue
        marker = f"[studyhub:{ctx.slug}:deadline:{dl_id}]"
        title = f"[{subject}] {str(dl.get('title') or '').strip()}"[:200]
        note_parts = []
        if dl.get("time"):
            note_parts.append(f"due time: {dl['time']}")
        if dl.get("note"):
            note_parts.append(str(dl["note"]).strip())
        wanted[marker] = {
            "title": title,
            "due": due,
            "notes": _task_note_with_marker("\n".join(note_parts), marker),
        }

    if include_study_days:
        effective_days = min(horizon_days, study_days_ahead) if horizon_days > 0 else study_days_ahead
        study_cutoff = (today_dt + timedelta(days=effective_days)).isoformat()
        plan, _ = _resolve_plan_readonly(ctx, prog)
        mods = {m["id"]: m for m in (ctx.curriculum.get("modules") or [])}
        read_units = prog.get("read_units") or {}
        for d in plan.get("days") or []:
            day = str(d.get("date") or "")[:10]
            if not day or day < today or day > study_cutoff:
                continue
            kind, summary, _desc, names = _format_plan_day(subject, d, mods, read_units)
            if not summary:
                continue
            marker = f"[studyhub:{ctx.slug}:{'exam' if kind == 'exam' else 'plan'}:{day}]"
            note_lines = [p for p in [str(d.get("note") or "").strip(), ", ".join(names)] if p]
            wanted[marker] = {
                "title": summary[:200],
                "due": day,
                "notes": _task_note_with_marker("\n".join(note_lines), marker),
            }

    existing_items = _gapi("GET", f"{TASKS_API}/lists/@default/tasks", params={
        "showCompleted": "true", "showHidden": "true", "maxResults": 100,
    }).get("items") or []
    marker_re = re.compile(rf"\[studyhub:{re.escape(ctx.slug)}:(?:deadline|plan|exam):[^\]\s]+\]")
    existing: dict[str, dict[str, Any]] = {}
    for t in existing_items:
        notes_txt = str(t.get("notes") or "")
        if m := marker_re.search(notes_txt):
            existing[m.group(0)] = t

    created = updated = unchanged = 0
    for marker, item in wanted.items():
        cur = existing.get(marker)
        if cur:
            cur_sig = (
                str(cur.get("title") or "").strip(),
                str(cur.get("due") or "")[:10],
                str(cur.get("notes") or "").strip(),
            )
            want_sig = (item["title"].strip(), item["due"][:10], item["notes"].strip())
            if cur_sig == want_sig:
                unchanged += 1
            else:
                patch = {
                    "title": item["title"],
                    "notes": item["notes"],
                    "due": f"{item['due']}T00:00:00.000Z",
                }
                _gapi("PATCH", f"{TASKS_API}/lists/@default/tasks/{urllib.parse.quote(str(cur['id']))}", patch)
                updated += 1
        else:
            payload = {
                "title": item["title"],
                "notes": item["notes"],
                "due": f"{item['due']}T00:00:00.000Z",
            }
            _gapi("POST", f"{TASKS_API}/lists/@default/tasks", payload)
            created += 1

    return {
        "slug": ctx.slug,
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "total": len(wanted),
    }


def _ics_escape(val: str) -> str:
    return (
        str(val or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _ics_dt(iso_dt: str) -> str:
    return iso_dt.replace("-", "").replace(":", "")[:15]


def _render_ics(ctx: Any, wanted: dict[str, dict[str, Any]], *, today: str, tz: str = "") -> tuple[str, str]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Study Hub//Schedule//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for key, ev in wanted.items():
        s_raw = _ics_dt(str((ev.get("start") or {}).get("dateTime") or f"{today}T09:00:00"))
        e_raw = _ics_dt(str((ev.get("end") or {}).get("dateTime") or f"{today}T10:00:00"))
        tz_prop = f";TZID={tz}" if tz else ""
        uid = f"{ctx.slug}-{key.replace(':', '-')}@studyhub.local"
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{stamp}",
            f"DTSTART{tz_prop}:{s_raw}",
            f"DTEND{tz_prop}:{e_raw}",
            f"SUMMARY:{_ics_escape(ev.get('summary') or '')}",
            f"DESCRIPTION:{_ics_escape(ev.get('description') or '')}",
        ])
        for ov in ((ev.get("reminders") or {}).get("overrides") or [])[:2]:
            mins = int(ov.get("minutes") or 30)
            lines.extend([
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{_ics_escape(ev.get('summary') or 'study reminder')}",
                f"TRIGGER:-PT{mins}M",
                "END:VALARM",
            ])
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return f"{ctx.slug}-study-calendar.ics", "\r\n".join(lines) + "\r\n"


def build_read_only_ics(ctx: Any, *, study_time: str = "09:00", tz: str = "", horizon_days: int = 0) -> tuple[str, str]:
    if len(study_time) != 5 or study_time[2] != ":":
        study_time = "09:00"
    today = date.today().isoformat()
    prog = _load_progress_readonly(ctx)
    plan, _ = _resolve_plan_readonly(ctx, prog)
    prog_view = {**prog, "study_plan": plan} if plan else prog
    wanted = _build_wanted_events(ctx, prog_view, today=today, study_time=study_time, tz=tz, horizon_days=horizon_days)
    return _render_ics(ctx, wanted, today=today, tz=tz)


def build_ics(ctx: Any, *, study_time: str = "09:00", tz: str = "", horizon_days: int = 0) -> tuple[str, str]:
    if len(study_time) != 5 or study_time[2] != ":":
        study_time = "09:00"
    today = date.today().isoformat()
    prog = ensure_default_deadlines(ctx)
    prog = _ensure_fresh_plan(ctx, prog, rebuild_first=False)
    wanted = _build_wanted_events(ctx, prog, today=today, study_time=study_time, tz=tz, horizon_days=horizon_days)
    return _render_ics(ctx, wanted, today=today, tz=tz)


# --- HTTP glue for oauth browser redirects --------------------------------------------------------------------


def handle_gcal_get(handler: Any, path: str, qs: dict[str, list[str]]) -> bool:
    """Handle /api/gcal/{status,connect,callback}. Returns True when the request was answered."""
    if path == "/api/gcal/status":
        handler._run_api(lambda: status(handler.headers))
        return True
    if path == "/api/gcal/connect":
        try:
            url = begin_auth(handler.headers, (qs.get("next") or ["/"])[0])
        except ApiError as exc:
            handler._send_json(exc.to_payload(), status=exc.status)
            return True
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Location", url)
        handler.end_headers()
        return True
    if path == "/api/gcal/callback":
        code = (qs.get("code") or [""])[0]
        state = (qs.get("state") or [""])[0]
        err = (qs.get("error") or [""])[0]
        try:
            if err or not code:
                raise ApiError(HTTPStatus.BAD_REQUEST, f"google sign-in was cancelled ({err or 'no code'})")
            nxt = finish_auth(handler.headers, code, state)
        except ApiError as exc:
            handler._send_json(exc.to_payload(), status=exc.status)
            return True
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Location", nxt)
        handler.end_headers()
        return True
    return False
