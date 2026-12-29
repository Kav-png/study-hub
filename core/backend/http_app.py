"""Universal HTTP router: serves PS5 Launcher (/), Shared Core (/core/*), and Subject Workspaces (/<slug>)."""

from __future__ import annotations

import gzip, json, mimetypes, urllib.error, urllib.parse, urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from core.backend import ai_flows, auth, gcal, mcp, mcp_oauth, notebooklm, planner, progress
from core.backend.config import (
    LAUNCHER_DIR, WEB_DIR, ApiError, get_app_version, get_env_name, is_local_env, load_config, public_config_info, save_config,
)
from core.backend.gemini import clear_usage_log, delete_conversation, load_conversations, summarize_usage
from core.backend.registry import SubjectContext, SubjectRegistry

SubjectBodyHandler = Callable[[SubjectContext, dict[str, Any]], Any]

SUBJECT_POST_ROUTES: dict[str, SubjectBodyHandler] = {
    "/progress/recall": progress.handle_recall,
    "/progress/unit-read": progress.handle_unit_read,
    "/progress/skill-check": progress.handle_skill_check,
    "/progress/note": progress.handle_note,
    "/progress/draft-answer": progress.handle_draft_answer,
    "/progress/assessment": progress.handle_assessment,
    "/progress/chat-clear": lambda ctx, b: progress.handle_pop_key(ctx, "chats", "item_id", b),
    "/import-feedback": progress.handle_import_feedback,
    "/progress/flashcard-status": progress.handle_flashcard_status,
    "/progress/flashcard-add": progress.handle_flashcard_add,
    "/progress/flashcards-commit": progress.handle_flashcards_commit,
    "/progress/flashcard-update": progress.handle_flashcard_update,
    "/progress/flashcard-delete": progress.handle_flashcard_delete,
    "/progress/highlight-add": progress.handle_highlight_add,
    "/progress/highlight-delete": progress.handle_highlight_delete,
    "/progress/study-plan": progress.handle_study_plan_save,
    "/progress/session-log": progress.handle_session_log,
    "/progress/error-log-add": progress.handle_error_log_add,
    "/progress/error-log-toggle": progress.handle_error_log_toggle,
    "/progress/error-log-delete": progress.handle_error_log_delete,
    "/progress/source-add": progress.handle_source_add,
    "/progress/source-update": progress.handle_source_update,
    "/progress/source-toggle": progress.handle_source_toggle,
    "/progress/source-delete": progress.handle_source_delete,
    "/progress/sync-import": progress.handle_sync_import,
    "/plan/rebuild": planner.handle_plan_rebuild,
    "/plan/deadline-save": planner.handle_deadline_save,
    "/plan/deadline-toggle": planner.handle_deadline_toggle,
    "/plan/deadline-delete": planner.handle_deadline_delete,
    "/cal/overview": gcal.overview,
    "/cal/task-add": gcal.task_add,
    "/cal/task-toggle": gcal.task_toggle,
    "/cal/task-delete": gcal.task_delete,
    "/cal/push-plan": gcal.push_plan,
    "/cloud/sync": lambda ctx, b: _handle_cloud_sync(ctx, b),
    "/progress/link-add": progress.handle_link_add,
    "/progress/link-remove": progress.handle_link_remove,
    "/progress/notebooklm-link": progress.handle_notebooklm_link,
    "/progress/unit-quiz/submit": progress.handle_unit_quiz_submit,
    "/progress/unit-quiz/clear": progress.handle_unit_quiz_clear,
    "/progress/unit-challenge/save": progress.handle_unit_challenge_save,
    "/progress/checklist-quiz/submit": progress.handle_checklist_quiz_submit,
    "/progress/checklist-quiz/clear": progress.handle_checklist_quiz_clear,
    "/progress/recap/submit": progress.handle_recap_submit,
    "/progress/recap/clear": progress.handle_recap_clear,
    "/progress/quick-learn/clear": lambda ctx, b: progress.handle_pop_key(ctx, "quick_learns", "target_id", b),
    "/progress/textbook/clear": lambda ctx, b: progress.handle_pop_key(ctx, "textbooks", "target_id", b),
    "/progress/voice-reflect-delete": progress.handle_voice_reflect_delete,
    "/gemini/chat": ai_flows.handle_chat,
    "/gemini/grade": ai_flows.handle_grade,
    "/gemini/generate-practice": ai_flows.handle_generate_practice,
    "/gemini/draft-flashcards": ai_flows.handle_draft_flashcards,
    "/gemini/grade-mcqs": ai_flows.handle_grade_mcqs,
    "/gemini/generate-unit-mcqs": ai_flows.handle_generate_unit_mcqs,
    "/gemini/unit-checklist": ai_flows.handle_unit_checklist,
    "/gemini/module-checklist": ai_flows.handle_module_checklist,
    "/gemini/generate-checklist-mcqs": ai_flows.handle_generate_checklist_mcqs,
    "/gemini/recap-generate": ai_flows.handle_recap_generate,
    "/gemini/recap-reteach": ai_flows.handle_recap_reteach,
    "/gemini/quick-learn": ai_flows.handle_quick_learn,
    "/gemini/textbook": ai_flows.handle_textbook,
    "/gemini/video-note": ai_flows.handle_video_note,
    "/gemini/study-note": ai_flows.handle_study_note,
    "/gemini/mindmap": ai_flows.handle_mindmap,
    "/gemini/reschedule-plan": ai_flows.handle_reschedule_plan,
    "/gemini/ask": ai_flows.handle_ask_selection,
    "/gemini/voice-reflect": ai_flows.handle_voice_reflect,
    "/gemini/voice-ask": ai_flows.handle_voice_ask,
    "/gemini/tts": ai_flows.handle_tts,
    "/gemini/flashcard": ai_flows.handle_ai_flashcard,
    "/gemini/grade-proof": ai_flows.handle_grade_proof,
    "/gemini/explain": ai_flows.handle_explain,
}


def _cloud_request_json(url: str, token: str, *, method: str = "GET", body: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Authorization": f"Bearer {token}"}
    if data is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == HTTPStatus.UNAUTHORIZED:
            save_config({"cloud_token": "", "cloud_email": ""})
            raise ApiError(HTTPStatus.UNAUTHORIZED, "cloud session expired — please sign in again.", {"needs_login": True}) from exc
        raise ApiError(HTTPStatus.BAD_GATEWAY, f"cloud sync failed (HTTP {exc.code})") from exc
    except urllib.error.URLError as exc:
        raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, f"cannot reach google cloud ({exc.reason})") from exc


def _handle_cloud_sync(ctx: SubjectContext, _body: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config()
    cloud_url = str(cfg.get("cloud_url") or "").rstrip("/")
    token = str(cfg.get("cloud_token") or "").strip()
    if not cloud_url or not token:
        raise ApiError(HTTPStatus.UNAUTHORIZED, "sign in to google cloud first.", {"needs_login": True})

    cloud_prog = _cloud_request_json(f"{cloud_url}/api/{ctx.slug}/progress", token, method="GET")
    local_prog = progress.load_progress(ctx.progress_path)

    local_units = sum(1 for v in (local_prog.get("read_units") or {}).values() if v)
    cloud_units = sum(1 for v in (cloud_prog.get("read_units") or {}).values() if v)

    cloud_wins = cloud_units > local_units or (
        cloud_units == local_units and str(cloud_prog.get("updated_at") or "") > str(local_prog.get("updated_at") or "")
    )
    if cloud_wins:
        winner = "cloud"
        final_prog = progress.handle_sync_import(ctx, {"progress": cloud_prog})["progress"]
    else:
        winner = "local"
        _cloud_request_json(f"{cloud_url}/api/{ctx.slug}/progress/sync-import", token, method="POST", body={"progress": local_prog})
        final_prog = local_prog

    return {
        "ok": True,
        "winner": winner,
        "local_units": local_units,
        "cloud_units": cloud_units,
        "progress": final_prog,
    }


class StudyHubHandler(BaseHTTPRequestHandler):
    registry: SubjectRegistry = SubjectRegistry()

    def log_message(self, format: str, *args: Any) -> None:
        print(f"[{self.log_date_time_string()}] {format % args}")

    def _extension_origin(self) -> str | None:
        origin = (self.headers.get("Origin") or "").strip()
        if origin.startswith("chrome-extension://"):
            return origin
        return None

    def _send_extension_cors_headers(self) -> None:
        if origin := self._extension_origin():
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        use_gzip = len(raw) > 4096 and "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
        data = gzip.compress(raw, compresslevel=6) if use_gzip else raw
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self._send_extension_cors_headers()
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path: Path, cache_control: str = "no-cache") -> None:
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        mime, _ = mimetypes.guess_type(str(path))
        if path.suffix == ".js":
            mime = "application/javascript; charset=utf-8"
        elif path.suffix == ".css":
            mime = "text/css; charset=utf-8"
        elif path.suffix == ".html":
            mime = "text/html; charset=utf-8"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(data)

    def _send_range_file(self, path: Path, cache_control: str = "public, max-age=86400") -> None:
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        size = path.stat().st_size
        mime, _ = mimetypes.guess_type(str(path))
        rng = self.headers.get("Range") or ""
        if rng.startswith("bytes="):
            spec = rng.removeprefix("bytes=").split(",")[0].strip()
            s_part, _, e_part = spec.partition("-")
            start = int(s_part) if s_part.isdigit() else 0
            end = int(e_part) if e_part.isdigit() else min(size - 1, start + 1_048_575)
            end = min(size - 1, max(start, end))
            length = max(0, end - start + 1)
            with path.open("rb") as fh:
                fh.seek(start)
                chunk = fh.read(length)
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(len(chunk)))
            self.send_header("Cache-Control", cache_control)
            self.end_headers()
            self.wfile.write(chunk)
            return
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(data)

    def _send_safe_file(self, base_dir: Path, rel: str, cache_control: str = "no-cache", allow_range: bool = False) -> None:
        rel_clean = urllib.parse.unquote(rel).lstrip("/")
        candidate = (base_dir / rel_clean).resolve()
        if not candidate.is_relative_to(base_dir.resolve()):
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return
        if allow_range:
            self._send_range_file(candidate, cache_control=cache_control)
        else:
            self._send_file(candidate, cache_control=cache_control)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid json body") from exc
        if not isinstance(data, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "expected json object")
        return data

    def _run_api(self, fn: Callable[[], Any]) -> None:
        try:
            self._send_json(fn())
        except ApiError as exc:
            self._send_json(exc.to_payload(), status=exc.status)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    def _infer_slug_from_referer(self) -> str | None:
        ref = self.headers.get("Referer") or ""
        if not ref:
            return None
        parts = urllib.parse.urlparse(ref).path.strip("/").split("/")
        if parts and self.registry.get(parts[0]):
            return parts[0]
        return None

    def _parse_subject_api(self, path: str) -> tuple[SubjectContext, str] | None:
        # Matches /api/<slug>/<rest>
        parts = path.strip("/").split("/", 2)
        if len(parts) < 3 or parts[0] != "api":
            return None
        ctx = self.registry.get(parts[1])
        if not ctx:
            return None
        return ctx, "/" + parts[2]

    def _send_attachment(self, filename: str, data: bytes, mime: str) -> None:
        safe_name = filename.replace('"', "").replace("\n", "").replace("\r", "")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _handle_notebooklm_pack(self, ctx: SubjectContext, qs: dict[str, list[str]]) -> None:
        scope = (qs.get("scope", ["module"])[0] or "module").lower()
        fmt = (qs.get("format", ["download"])[0] or "download").lower()
        target_id = qs.get("target_id", [""])[0]
        module_id = qs.get("module_id", [""])[0]
        unit_id = qs.get("unit_id", [""])[0]
        video_title = qs.get("video_title", [""])[0]
        video_idx = int(qs.get("video_idx", ["0"])[0] or 0)

        try:
            if scope == "course":
                fname, zbytes, stats = notebooklm.build_course_zip(ctx)
                if fmt == "json":
                    return self._send_json({"scope": "course", "filename": fname, "stats": stats, "is_zip": True})
                return self._send_attachment(fname, zbytes, "application/zip")
            if scope == "unit":
                fname, md, stats = notebooklm.build_unit_markdown(ctx, module_id, target_id or unit_id)
            elif scope == "video":
                fname, md, stats = notebooklm.build_video_markdown(ctx, module_id, unit_id or target_id, video_title=video_title, video_idx=video_idx)
            else:
                fname, md, stats = notebooklm.build_module_markdown(ctx, target_id or module_id)

            if fmt == "json":
                return self._send_json({"scope": scope, "filename": fname, "markdown": md, "stats": stats, "is_zip": False})
            return self._send_attachment(fname, md.encode("utf-8"), "text/markdown; charset=utf-8")
        except ApiError as exc:
            self._send_json(exc.to_payload(), status=exc.status)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    def _require_auth(self, path: str, *, is_get: bool = True) -> bool:
        """Enforce Google Sign-In session when auth is enabled. Returns True if request is allowed."""
        if not auth.is_auth_enabled():
            return True
        if auth.get_authenticated_user(self.headers) is not None:
            return True
        if not is_get or path.startswith("/api/"):
            self._send_json({"error": "authentication required", "login_url": "/auth/login"}, status=HTTPStatus.UNAUTHORIZED)
            return False
        next_q = urllib.parse.quote(self.path or "/", safe="/#?=&")
        msg = (
            "enter your secret access code or sign in with your owner google account."
            if auth.access_code_enabled() and auth.google_oauth_enabled()
            else "enter your secret access code to unlock this private workspace."
            if auth.access_code_enabled()
            else "this private workspace is locked to its owner's google account."
        )
        body = auth.render_auth_page(
            title="sign in to study hub",
            message=msg,
            cta_href=f"/auth/login?next={next_q}",
            cta_label="sign in with google",
            next_path=self.path or "/",
        )
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
        return False

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path, qs = parsed.path, urllib.parse.parse_qs(parsed.query)

        # Public health check (minimal payload when auth is active) & OAuth routes
        if path == "/api/health":
            if auth.is_auth_enabled() and auth.get_authenticated_user(self.headers) is None:
                return self._send_json({"ok": True})
            return self._run_api(lambda: {
                "ok": True,
                "version": get_app_version(),
                "env": get_env_name(),
                "subjects": [c.slug for c in self.registry.list_contexts()],
            })
        if path == "/api/cloud/callback":
            tok = (qs.get("token") or [""])[0].strip()
            email = (qs.get("email") or [""])[0].strip()
            next_path = (qs.get("next") or ["/"])[0].strip() or "/"
            if not next_path.startswith("/"):
                next_path = "/"
            if tok:
                save_config({"cloud_token": tok, "cloud_email": email})
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", next_path)
            self.end_headers()
            return
        if mcp_oauth.handle_oauth_get(self, path, qs):
            return
        if mcp.handle_mcp_get(self, path):
            return
        if auth.handle_auth_get(self, path, qs):
            return
        if not self._require_auth(path, is_get=True):
            return
        if path.startswith("/api/gcal/") and gcal.handle_gcal_get(self, path, qs):
            return

        # Global APIs
        if path == "/api/subjects":
            include_hidden = qs.get("include_hidden", ["0"])[0].lower() in ("1", "true")
            return self._run_api(lambda: {"subjects": self.registry.list_summaries(include_hidden=include_hidden)})
        if path == "/api/config":
            def _cfg_payload() -> dict[str, Any]:
                info = public_config_info(
                    fetch_models=qs.get("fetch_models", ["0"])[0] == "1",
                    refresh_models=qs.get("refresh_models", ["0"])[0] == "1",
                )
                info["auth_enabled"] = auth.is_auth_enabled()
                if user := auth.get_authenticated_user(self.headers):
                    info["auth_user"] = user
                return info
            return self._run_api(_cfg_payload)
        if path == "/api/usage":
            return self._run_api(summarize_usage)
        if path == "/api/conversations":
            return self._run_api(lambda: {"conversations": load_conversations()})

        # Subject-scoped GET APIs: /api/<slug>/{subject, curriculum, progress}
        if sub_api := self._parse_subject_api(path):
            ctx, rest = sub_api
            if rest == "/subject":
                return self._run_api(lambda: ctx.manifest)
            if rest == "/curriculum":
                return self._run_api(lambda: ctx.curriculum)
            if rest == "/study-notes":
                return self._run_api(lambda: ctx.study_notes)
            if rest == "/progress":
                return self._run_api(lambda: progress.ensure_default_deadlines(ctx))
            if rest == "/notebooklm-pack":
                return self._handle_notebooklm_pack(ctx, qs)
            if rest == "/cal/export.ics":
                def _ics() -> None:
                    try:
                        horizon = max(0, min(365, int((qs.get("horizon_days") or ["0"])[0] or 0)))
                    except ValueError:
                        horizon = 0
                    fname, txt = gcal.build_ics(
                        ctx,
                        study_time=(qs.get("study_time") or ["09:00"])[0],
                        tz=(qs.get("tz") or [""])[0],
                        horizon_days=horizon,
                    )
                    self._send_attachment(fname, txt.encode("utf-8"), "text/calendar; charset=utf-8")
                try:
                    return _ics()
                except ApiError as exc:
                    return self._send_json(exc.to_payload(), status=exc.status)
            return self._send_json({"error": f"unknown api endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)

        if path.startswith("/api/"):
            return self._send_json({"error": f"unknown api endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)

        # PS5 Launcher at / and /launcher/*
        if path in ("/", "/index.html"):
            return self._send_file(LAUNCHER_DIR / "index.html")
        if path.startswith("/launcher/"):
            return self._send_safe_file(LAUNCHER_DIR, path.removeprefix("/launcher/"))

        # Shared core web assets at /core/*
        if path.startswith("/core/"):
            return self._send_safe_file(WEB_DIR, path.removeprefix("/core/"))

        # Compatibility fallback for legacy /images/<file> references in scraped HTML
        if path.startswith("/images/"):
            slug = self._infer_slug_from_referer()
            ctx = self.registry.get(slug) if slug else self.registry.get("dp-750")
            if ctx:
                return self._send_safe_file(ctx.images_dir, path.removeprefix("/images/"), cache_control="public, max-age=86400")
            return self.send_error(HTTPStatus.NOT_FOUND, "Image not found")

        # Subject routes: /<slug>, /<slug>/, /<slug>/images/*, /<slug>/media/*
        parts = path.strip("/").split("/")
        if parts and (ctx := self.registry.get(parts[0])):
            if len(parts) >= 3 and parts[1] == "images":
                return self._send_safe_file(ctx.images_dir, "/".join(parts[2:]), cache_control="public, max-age=86400")
            if len(parts) >= 3 and parts[1] == "media":
                return self._send_safe_file(ctx.media_dir, "/".join(parts[2:]), cache_control="public, max-age=86400", allow_range=True)
            # Serve the shared universal workspace shell for /<slug>
            return self._send_file(WEB_DIR / "index.html")

        self.send_error(HTTPStatus.NOT_FOUND, "Workspace or resource not found")

    def do_PUT(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if not self._require_auth(path, is_get=False):
            return
        if path == "/api/config":
            return self._run_api(lambda: (save_config(self._read_json_body()), public_config_info())[1])
        if sub_api := self._parse_subject_api(path):
            ctx, rest = sub_api
            if rest == "/progress":
                return self._run_api(lambda: progress.handle_put_progress(ctx, self._read_json_body()))
        self._send_json({"error": f"unknown endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if auth.handle_auth_post(self, path):
            return
        if mcp_oauth.handle_oauth_post(self, path):
            return
        if mcp.handle_mcp_post(self, path):
            return
        if not self._require_auth(path, is_get=False):
            return
        if path == "/api/subjects/create":
            return self._run_api(lambda: {"subject": self.registry.create(self._read_json_body()), "subjects": self.registry.list_summaries()})
        if path == "/api/usage/clear":
            return self._run_api(lambda: (clear_usage_log(), summarize_usage())[1])
        if path == "/api/conversations/delete":
            return self._run_api(lambda: {"conversations": delete_conversation(str(self._read_json_body().get("id") or ""))})
        if path == "/api/gemini/test":
            return self._run_api(lambda: ai_flows.handle_test(self._read_json_body()))
        if path == "/api/gcal/credentials":
            return self._run_api(lambda: gcal.save_credentials(self._read_json_body()))
        if path == "/api/gcal/disconnect":
            return self._run_api(gcal.disconnect)
        if sub_api := self._parse_subject_api(path):
            ctx, rest = sub_api
            if handler := SUBJECT_POST_ROUTES.get(rest):
                return self._run_api(lambda: handler(ctx, self._read_json_body()))
        self._send_json({"error": f"unknown endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)

    def do_DELETE(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if mcp.handle_mcp_delete(self, path):
            return
        self._send_json({"error": f"method not allowed: {path}"}, status=HTTPStatus.METHOD_NOT_ALLOWED)

    def do_OPTIONS(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/mcp" or path.startswith("/.well-known/") or path.startswith("/oauth/"):
            mcp_oauth.send_cors_preflight(self)
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        if path.startswith("/api/"):
            self._send_extension_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()


def run_server(host: str = "127.0.0.1", port: int = 8750, rebuild: bool = False) -> None:
    registry = SubjectRegistry()
    registry.load_all(rebuild=rebuild)
    StudyHubHandler.registry = registry
    server = ThreadingHTTPServer((host, port), StudyHubHandler)
    slugs = ", ".join(f"/{c.slug}" for c in registry.list_contexts()) or "(none)"
    if auth.google_oauth_enabled() and auth.access_code_enabled():
        auth_mode = f"Google OAuth ({len(auth.allowed_emails())}) + Access Code"
    elif auth.google_oauth_enabled():
        auth_mode = f"Google OAuth ({len(auth.allowed_emails())})"
    elif auth.access_code_enabled():
        auth_mode = "Access Code"
    else:
        auth_mode = "OFF (local mode)"
    print(f"Universal Study Hub running at http://{host}:{port}")
    print(f"PS5 Launcher: http://{host}:{port}/  |  Workspaces: {slugs}  |  Auth: {auth_mode}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()
