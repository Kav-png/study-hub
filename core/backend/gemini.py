"""Shared Gemini REST client (stdlib only) and cross-workspace token/cost usage ledger."""

from __future__ import annotations

import base64, calendar, json, re, struct, threading, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from http import HTTPStatus
from typing import Any

from core.backend.config import CONVERSATIONS_PATH, COST_TIERS, USAGE_PATH, ApiError, atomic_write_json, get_model_cost_info, utc_now

USAGE_LOCK = threading.Lock()
CONV_LOCK = threading.Lock()


def _read_conversations_unlocked() -> list[dict[str, Any]]:
    if not CONVERSATIONS_PATH.exists():
        return []
    try:
        raw = json.loads(CONVERSATIONS_PATH.read_text(encoding="utf-8"))
        return list(raw.get("conversations") or []) if isinstance(raw, dict) else []
    except (json.JSONDecodeError, OSError):
        return []


def load_conversations() -> list[dict[str, Any]]:
    with CONV_LOCK:
        return _read_conversations_unlocked()


def upsert_conversation(conv: dict[str, Any]) -> dict[str, Any]:
    with CONV_LOCK:
        items = [c for c in _read_conversations_unlocked() if c.get("id") != conv.get("id")]
        items.insert(0, conv)
        atomic_write_json(CONVERSATIONS_PATH, {"updated_at": utc_now(), "conversations": items[:250]})
        return conv


def delete_conversation(conv_id: str) -> list[dict[str, Any]]:
    with CONV_LOCK:
        items = [c for c in _read_conversations_unlocked() if c.get("id") != conv_id]
        atomic_write_json(CONVERSATIONS_PATH, {"updated_at": utc_now(), "conversations": items})
        return items


def get_model_pricing(model: str) -> dict[str, float]:
    info = get_model_cost_info(model)
    return {"input": float(info["input"]), "output": float(info["output"]), "cached": float(info["cached"])}


def estimate_cost_usd(
    model: str, input_tokens: int, output_tokens: int, thinking_tokens: int = 0, cached_tokens: int = 0
) -> float:
    r = get_model_pricing(model)
    bill_in, bill_out = max(0, input_tokens - cached_tokens), max(0, output_tokens + thinking_tokens)
    return round((bill_in * r["input"] + cached_tokens * r["cached"] + bill_out * r["output"]) / 1_000_000, 8)


def _read_usage_unlocked() -> list[dict[str, Any]]:
    if not USAGE_PATH.exists():
        return []
    try:
        raw = json.loads(USAGE_PATH.read_text(encoding="utf-8"))
        return list(raw.get("requests") or []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    except (json.JSONDecodeError, OSError):
        return []


def load_usage_log() -> list[dict[str, Any]]:
    with USAGE_LOCK:
        return _read_usage_unlocked()


def append_usage_record(record: dict[str, Any]) -> None:
    with USAGE_LOCK:
        atomic_write_json(USAGE_PATH, {"updated_at": utc_now(), "requests": [record, *_read_usage_unlocked()][:500]})


def clear_usage_log() -> None:
    with USAGE_LOCK:
        atomic_write_json(USAGE_PATH, {"updated_at": utc_now(), "requests": []})


def summarize_usage() -> dict[str, Any]:
    entries = load_usage_log()
    totals: dict[str, Any] = {
        "requests": len(entries), "ok_requests": 0, "error_requests": 0, "input_tokens": 0,
        "output_tokens": 0, "thinking_tokens": 0, "cached_tokens": 0, "total_tokens": 0,
        "cost_usd": 0.0, "avg_latency_ms": 0,
    }
    by_model: dict[str, dict[str, Any]] = {}
    by_action: dict[str, dict[str, Any]] = {}
    lat_sum = 0

    for r in entries:
        totals["ok_requests" if r.get("status") == "ok" else "error_requests"] += 1
        in_t, out_t = int(r.get("input_tokens") or 0), int(r.get("output_tokens") or 0)
        thk_t, cch_t = int(r.get("thinking_tokens") or 0), int(r.get("cached_tokens") or 0)
        tot_t, cost = int(r.get("total_tokens") or (in_t + out_t + thk_t)), float(r.get("cost_usd") or 0.0)
        lat_sum += int(r.get("latency_ms") or 0)
        for k, v in (("input_tokens", in_t), ("output_tokens", out_t), ("thinking_tokens", thk_t),
                     ("cached_tokens", cch_t), ("total_tokens", tot_t), ("cost_usd", cost)):
            totals[k] += v

        m = str(r.get("model") or "unknown")
        bm = by_model.setdefault(
            m,
            {
                "model": m,
                "cost_tier": get_model_cost_info(m)["cost_tier"],
                "requests": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "thinking_tokens": 0,
                "cost_usd": 0.0,
            },
        )
        bm["requests"] += 1; bm["input_tokens"] += in_t; bm["output_tokens"] += out_t; bm["thinking_tokens"] += thk_t
        bm["cost_usd"] = round(bm["cost_usd"] + cost, 8)

        act = str(r.get("action") or "other")
        ba = by_action.setdefault(act, {"action": act, "requests": 0, "total_tokens": 0, "cost_usd": 0.0})
        ba["requests"] += 1; ba["total_tokens"] += tot_t; ba["cost_usd"] = round(ba["cost_usd"] + cost, 8)

    totals["cost_usd"] = round(totals["cost_usd"], 8)
    totals["avg_latency_ms"] = int(round(lat_sum / len(entries))) if entries else 0
    return {
        "totals": totals,
        "by_model": sorted(by_model.values(), key=lambda x: x["cost_usd"], reverse=True),
        "by_action": sorted(by_action.values(), key=lambda x: x["requests"], reverse=True),
        "pricing_rates": [
            {"tier": t["cost_tier"], "examples": t["examples"], "input": t["input"], "output": t["output"], "cached": t["cached"]}
            for t in COST_TIERS
        ],
        "forecast": _compute_monthly_forecast(entries),
        "history": entries,
    }


def _compute_monthly_forecast(entries: list[dict[str, Any]]) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    today = now.day
    daily_cost: dict[int, float] = {}
    daily_reqs: dict[int, int] = {}
    recent_7d_cost = 0.0
    recent_7d_days: set[str] = set()
    all_active_days: set[str] = set()
    total_all_cost = 0.0

    for r in entries:
        ts_str = str(r.get("ts") or "")
        cost = float(r.get("cost_usd") or 0.0)
        total_all_cost += cost
        try:
            dt = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        day_key = dt.strftime("%Y-%m-%d")
        all_active_days.add(day_key)
        age_days = (now - dt).total_seconds() / 86400.0
        if age_days <= 7.0:
            recent_7d_cost += cost
            recent_7d_days.add(day_key)
        if dt.year == now.year and dt.month == now.month:
            daily_cost[dt.day] = daily_cost.get(dt.day, 0.0) + cost
            daily_reqs[dt.day] = daily_reqs.get(dt.day, 0) + 1

    mtd_cost = round(sum(daily_cost.values()), 8)
    mtd_reqs = sum(daily_reqs.values())
    active_days_month = len(daily_cost)

    if mtd_cost > 0:
        daily_burn = mtd_cost / max(1, today)
        if recent_7d_cost > mtd_cost and today <= 3:
            daily_burn = recent_7d_cost / max(1, len(recent_7d_days))
    elif recent_7d_cost > 0:
        daily_burn = recent_7d_cost / max(1, min(7, len(recent_7d_days)))
    elif all_active_days:
        daily_burn = total_all_cost / max(1, len(all_active_days))
    else:
        daily_burn = 0.0

    remaining_days = max(0, days_in_month - today)
    projected_month_usd = round(mtd_cost + daily_burn * remaining_days, 6)
    run_rate_30d_usd = round(daily_burn * 30.0, 6)

    series: list[dict[str, Any]] = []
    cum = 0.0
    for d in range(1, days_in_month + 1):
        if d <= today:
            cum += daily_cost.get(d, 0.0)
            series.append({"day": d, "actual_usd": round(cum, 6), "forecast_usd": round(cum, 6) if d == today else None, "requests": daily_reqs.get(d, 0)})
        else:
            series.append({"day": d, "actual_usd": None, "forecast_usd": round(mtd_cost + daily_burn * (d - today), 6), "requests": 0})

    return {
        "month_label": now.strftime("%b %Y").lower(),
        "today_day": today,
        "days_in_month": days_in_month,
        "remaining_days": remaining_days,
        "mtd_cost_usd": mtd_cost,
        "mtd_requests": mtd_reqs,
        "active_days_month": active_days_month,
        "daily_burn_usd": round(daily_burn, 6),
        "projected_month_usd": projected_month_usd,
        "run_rate_30d_usd": run_rate_30d_usd,
        "series": series,
    }


def _usage_entry(req_id: str, meta: dict[str, Any], status: str, latency_ms: int, **extra: Any) -> dict[str, Any]:
    return {
        "id": req_id, "ts": utc_now(), **meta, "status": status, "latency_ms": latency_ms,
        "input_tokens": 0, "output_tokens": 0, "thinking_tokens": 0, "cached_tokens": 0,
        "total_tokens": 0, "cost_usd": 0.0, "error": "", **extra,
    }


def call_gemini_api(
    *, api_key: str, model: str, system_instruction: str, contents: list[dict[str, Any]],
    json_mode: bool = False, temperature: float = 0.4, action: str = "chat",
    item_id: str = "", item_title: str = "", subject: str = "",
) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}"
    gen_cfg: dict[str, Any] = {"temperature": temperature, **({"responseMimeType": "application/json"} if json_mode else {})}
    body = {"system_instruction": {"parts": [{"text": system_instruction}]}, "contents": contents, "generationConfig": gen_cfg}
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")

    t0 = time.perf_counter()
    req_id = f"req-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{int((t0 * 1000) % 10000):04d}"
    meta = {"action": action, "subject": subject, "item_id": item_id, "item_title": item_title, "model": model}
    elapsed_ms = lambda: int((time.perf_counter() - t0) * 1000)

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        try:
            err_msg = json.loads(err_body).get("error", {}).get("message") or err_body
        except json.JSONDecodeError:
            err_msg = err_body
        append_usage_record(_usage_entry(req_id, meta, "error", elapsed_ms(), error=f"HTTP {exc.code}: {err_msg[:260]}"))
        raise RuntimeError(f"Gemini API HTTP {exc.code}: {err_msg}") from exc
    except urllib.error.URLError as exc:
        append_usage_record(_usage_entry(req_id, meta, "error", elapsed_ms(), error=f"Network error: {exc.reason}"))
        raise RuntimeError(f"Network error contacting Gemini API: {exc.reason}") from exc

    u = payload.get("usageMetadata") or {}
    in_t, out_t = int(u.get("promptTokenCount") or 0), int(u.get("candidatesTokenCount") or 0)
    thk_t, cch_t = int(u.get("thoughtsTokenCount") or 0), int(u.get("cachedContentTokenCount") or 0)
    tot_t = int(u.get("totalTokenCount") or (in_t + out_t + thk_t))
    candidates = payload.get("candidates") or []
    parts = (candidates[0].get("content", {}).get("parts") or []) if candidates else []
    text = "".join(str(p.get("text") or "") for p in parts).strip()

    append_usage_record(_usage_entry(
        req_id, meta, "ok" if text else "error", elapsed_ms(),
        input_tokens=in_t, output_tokens=out_t, thinking_tokens=thk_t, cached_tokens=cch_t,
        total_tokens=tot_t, cost_usd=estimate_cost_usd(model, in_t, out_t, thk_t, cch_t),
        error="" if text else "Empty response from Gemini API",
    ))
    if not candidates:
        raise RuntimeError("Gemini API returned no candidates.")
    if not text:
        raise RuntimeError("Gemini API returned an empty response.")
    return text


def _pcm_to_wav_b64(pcm_b64: str, sample_rate: int = 24000) -> str:
    raw = base64.b64decode(pcm_b64)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + len(raw), b"WAVE", b"fmt ", 16, 1, 1, sample_rate, sample_rate * 2, 2, 16, b"data", len(raw),
    )
    return base64.b64encode(header + raw).decode("ascii")


def call_gemini_tts(
    *,
    api_key: str,
    model: str,
    text: str,
    voice_name: str = "Kore",
    action: str = "tts",
    subject: str = "",
    item_id: str = "",
    item_title: str = "",
) -> dict[str, str]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}"
    body = {
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
        },
    }
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")

    t0 = time.perf_counter()
    req_id = f"req-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{int((t0 * 1000) % 10000):04d}"
    meta = {"action": action, "subject": subject, "item_id": item_id, "item_title": item_title, "model": model}
    elapsed_ms = lambda: int((time.perf_counter() - t0) * 1000)

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        try:
            err_msg = json.loads(err_body).get("error", {}).get("message") or err_body
        except json.JSONDecodeError:
            err_msg = err_body
        append_usage_record(_usage_entry(req_id, meta, "error", elapsed_ms(), error=f"HTTP {exc.code}: {err_msg[:260]}"))
        raise RuntimeError(f"Gemini TTS HTTP {exc.code}: {err_msg}") from exc
    except urllib.error.URLError as exc:
        append_usage_record(_usage_entry(req_id, meta, "error", elapsed_ms(), error=f"Network error: {exc.reason}"))
        raise RuntimeError(f"Network error contacting Gemini TTS: {exc.reason}") from exc

    u = payload.get("usageMetadata") or {}
    in_t, out_t = int(u.get("promptTokenCount") or 0), int(u.get("candidatesTokenCount") or 0)
    tot_t = int(u.get("totalTokenCount") or (in_t + out_t))
    candidates = payload.get("candidates") or []
    parts = (candidates[0].get("content", {}).get("parts") or []) if candidates else []
    inline = next((p.get("inlineData") for p in parts if isinstance(p, dict) and p.get("inlineData")), None)
    data_b64 = str((inline or {}).get("data") or "").strip()
    mime = str((inline or {}).get("mimeType") or "audio/L16;rate=24000").lower()

    append_usage_record(_usage_entry(
        req_id, meta, "ok" if data_b64 else "error", elapsed_ms(),
        input_tokens=in_t, output_tokens=out_t, total_tokens=tot_t,
        cost_usd=estimate_cost_usd(model, in_t, out_t),
        error="" if data_b64 else "Empty audio from Gemini TTS",
    ))
    if not data_b64:
        raise RuntimeError("Gemini TTS returned no audio.")
    if "l16" in mime or "pcm" in mime:
        m_rate = re.search(r"rate=(\d+)", mime)
        rate = int(m_rate.group(1)) if m_rate else 24000
        return {"audio_base64": _pcm_to_wav_b64(data_b64, rate), "mime_type": "audio/wav"}
    return {"audio_base64": data_b64, "mime_type": mime.split(";")[0]}


_LATEX_CTRL_FIX_RE = re.compile(
    r"(\x0c)(rac|orall)"
    r"|(\x08)(ar|eta|egin|inom|ig|oldsymbol|f\b)"
    r"|(\x09)(ext|heta|au|imes|o\b|ilde|riangle)"
    r"|(\x0d)(ight|ho|angle)"
)
_CTRL_TO_LATEX = {"\x0c": "\\f", "\x08": "\\b", "\x09": "\\t", "\x0d": "\\r"}


def _repair_json_latex_escapes(raw: str) -> str:
    """Escape invalid/LaTeX single backslashes and raw control chars inside JSON string literals."""
    out: list[str] = []
    in_str = False
    i = 0
    n = len(raw)
    hex_chars = set("0123456789abcdefABCDEF")
    while i < n:
        ch = raw[i]
        if not in_str:
            out.append(ch)
            if ch == '"':
                in_str = True
            i += 1
            continue
        if ch == '"':
            out.append(ch)
            in_str = False
            i += 1
            continue
        if ch == "\n":
            out.append("\\n")
            i += 1
            continue
        if ch == "\r":
            out.append("\\r")
            i += 1
            continue
        if ch == "\t":
            out.append("\\t")
            i += 1
            continue
        if ord(ch) < 0x20:
            out.append(f"\\u{ord(ch):04x}")
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            nxt = raw[i + 1]
            # Keep already-doubled backslashes or escaped quotes/slashes intact
            if nxt in ('"', "\\", "/"):
                out.append(ch)
                out.append(nxt)
                i += 2
                continue
            # Keep valid \uXXXX escapes
            if nxt == "u" and i + 5 < n and all(c in hex_chars for c in raw[i + 2 : i + 6]):
                out.append(raw[i : i + 6])
                i += 6
                continue
            # Check if \t, \f, \b, \r, \n is actually a LaTeX macro like \text, \frac, \bar, \right, \nabla
            rest = raw[i + 1 : i + 10]
            is_latex_macro = bool(
                re.match(
                    r"(?:frac|forall|bar|beta|begin|binom|big|boldsymbol|text|theta|tau|times|tilde|to\b|right|rho|rangle|neq|nabla|nu\b|not\b|natural)",
                    rest,
                )
            )
            if nxt in ("n", "r", "t", "b", "f") and not is_latex_macro:
                out.append(ch)
                out.append(nxt)
                i += 2
                continue
            # Otherwise escape the single backslash so json.loads succeeds and LaTeX survives intact
            out.append("\\\\")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _restore_latex_ctrl_chars(obj: Any) -> Any:
    if isinstance(obj, str):
        return _LATEX_CTRL_FIX_RE.sub(
            lambda m: _CTRL_TO_LATEX[next(g for g in m.groups()[::2] if g)] + next(g for g in m.groups()[1::2] if g),
            obj,
        )
    if isinstance(obj, list):
        return [_restore_latex_ctrl_chars(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _restore_latex_ctrl_chars(v) for k, v in obj.items()}
    return obj


def _parse_gemini_json_tolerant(raw_text: str) -> dict[str, Any]:
    s = raw_text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.IGNORECASE).strip()
    candidates = [s]
    if (start := s.find("{")) >= 0 and (end := s.rfind("}")) > start:
        sub = s[start : end + 1]
        if sub != s:
            candidates.append(sub)
    last_err: Exception | None = None
    for cand in candidates:
        for attempt in (cand, _repair_json_latex_escapes(cand)):
            try:
                parsed = json.loads(attempt)
                if isinstance(parsed, dict):
                    return _restore_latex_ctrl_chars(parsed)
                last_err = ValueError("Expected JSON object from Gemini")
            except json.JSONDecodeError as exc:
                last_err = exc
    raise last_err or ValueError("Could not parse JSON from Gemini")


def call_gemini_json(*, error_prefix: str = "gemini request failed", **kwargs: Any) -> dict[str, Any]:
    try:
        return _parse_gemini_json_tolerant(call_gemini_api(json_mode=True, **kwargs))
    except Exception as exc:
        raise ApiError(HTTPStatus.BAD_GATEWAY, f"{error_prefix}: {exc}") from exc
