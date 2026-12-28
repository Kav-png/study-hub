"""Tests for Streamable HTTP MCP endpoint (/mcp) and OAuth 2.1 + PKCE + DCR flow."""

from __future__ import annotations

import base64
import email.parser
import gzip
import hashlib
import importlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
import urllib.parse
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from core.backend import ai_flows, auth, config, gcal, http_app, mcp, mcp_oauth, planner, progress, registry  # noqa: E402


class _FakeSocket:
    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self.wfile = io.BytesIO()

    def makefile(self, mode: str, *_args, **_kwargs):
        return self._rfile if "r" in mode else self.wfile

    def sendall(self, data: bytes) -> None:
        self.wfile.write(data)


class McpAndOAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._orig_env = dict(os.environ)
        cls._tmp_dir = tempfile.TemporaryDirectory()
        os.environ["STUDY_HUB_DATA_DIR"] = cls._tmp_dir.name
        os.environ["STUDY_HUB_ENV"] = "local"
        os.environ["SESSION_SECRET"] = "test-session-secret-0123456789abcdef"
        for k in (
            "ACCESS_CODE",
            "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET",
            "ALLOWED_EMAILS",
            "MCP_OAUTH_CLIENT_ID",
            "MCP_OAUTH_CLIENT_SECRET",
            "MCP_OAUTH_REDIRECT_URIS",
        ):
            os.environ.pop(k, None)

        for mod in (config, auth, progress, planner, gcal, ai_flows, mcp_oauth, mcp, registry, http_app):
            importlib.reload(mod)

        class _SilentHandler(http_app.StudyHubHandler):
            def log_message(self, format: str, *args) -> None:
                pass

        reg = registry.SubjectRegistry()
        reg.load_all(rebuild=False)
        _SilentHandler.registry = reg
        cls._registry = reg
        cls._handler_cls = _SilentHandler

    @classmethod
    def tearDownClass(cls) -> None:
        os.environ.clear()
        os.environ.update(cls._orig_env)
        for mod in (config, auth, progress, planner, gcal, ai_flows, mcp_oauth, mcp, registry, http_app):
            importlib.reload(mod)
        cls._tmp_dir.cleanup()

    def tearDown(self) -> None:
        for k in (
            "ACCESS_CODE",
            "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET",
            "ALLOWED_EMAILS",
            "MCP_OAUTH_CLIENT_ID",
            "MCP_OAUTH_CLIENT_SECRET",
            "MCP_OAUTH_REDIRECT_URIS",
        ):
            os.environ.pop(k, None)
        with auth._CODE_LOCK:
            auth._CODE_FAILS.clear()
        with mcp_oauth._USED_CODES_LOCK:
            mcp_oauth._USED_CODES.clear()

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict | list | bytes | None = None,
        headers: dict[str, str] | None = None,
        content_type: str = "application/json",
    ) -> tuple[int, email.message.Message, bytes]:
        req_headers = {"Host": "127.0.0.1:8750", **(headers or {})}
        raw_body = b""
        if isinstance(body, (bytes, bytearray)):
            raw_body = bytes(body)
        elif body is not None:
            raw_body = json.dumps(body).encode("utf-8")
            req_headers.setdefault("Content-Type", content_type)
        if raw_body:
            req_headers.setdefault("Content-Length", str(len(raw_body)))

        head = [f"{method} {path} HTTP/1.1"] + [f"{k}: {v}" for k, v in req_headers.items()]
        raw_req = ("\r\n".join(head) + "\r\n\r\n").encode("utf-8") + raw_body

        sock = _FakeSocket(raw_req)
        self._handler_cls(sock, ("127.0.0.1", 50000), server=None)
        raw_resp = sock.wfile.getvalue()
        header_bytes, _, body_bytes = raw_resp.partition(b"\r\n\r\n")
        status_line, _, header_block = header_bytes.decode("iso-8859-1").partition("\r\n")
        status = int(status_line.split(" ", 2)[1])
        parsed_headers = email.parser.Parser().parsestr(header_block)
        if parsed_headers.get("Content-Encoding", "").lower() == "gzip":
            body_bytes = gzip.decompress(body_bytes)
        return status, parsed_headers, body_bytes

    def _rpc(self, method: str, params: dict | None = None, *, req_id: int = 1, headers: dict[str, str] | None = None) -> tuple[int, dict]:
        payload: dict = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params
        st, _hdrs, raw = self._request("POST", "/mcp", body=payload, headers=headers)
        return st, (json.loads(raw) if raw else {})

    def _call_tool(self, name: str, arguments: dict | None = None, *, headers: dict[str, str] | None = None) -> tuple[bool, dict]:
        st, resp = self._rpc("tools/call", {"name": name, "arguments": arguments or {}}, headers=headers)
        self.assertEqual(st, 200, resp)
        res = resp["result"]
        txt = res["content"][0]["text"]
        return bool(res.get("isError")), json.loads(txt)

    def test_protocol_lifecycle_and_cors(self) -> None:
        st_opt, hdr_opt, _ = self._request("OPTIONS", "/mcp")
        self.assertEqual(st_opt, 204)
        self.assertEqual(hdr_opt.get("Access-Control-Allow-Origin"), "*")
        self.assertIn("POST", hdr_opt.get("Access-Control-Allow-Methods") or "")

        st_get, _, _ = self._request("GET", "/mcp")
        self.assertEqual(st_get, 405)

        st_del, _, _ = self._request("DELETE", "/mcp")
        self.assertEqual(st_del, 204)

        st_init, init_resp = self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        self.assertEqual(st_init, 200)
        self.assertEqual(init_resp["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "study-hub")

        st_notif, _, raw_notif = self._request(
            "POST",
            "/mcp",
            body={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        self.assertEqual(st_notif, 202)
        self.assertEqual(raw_notif, b"")

        st_ping, ping_resp = self._rpc("ping")
        self.assertEqual(st_ping, 200)
        self.assertEqual(ping_resp["result"], {})

        st_tools, tools_resp = self._rpc("tools/list")
        self.assertEqual(st_tools, 200)
        tools = tools_resp["result"]["tools"]
        self.assertEqual(len(tools), 16)
        by_name = {t["name"]: t for t in tools}
        self.assertTrue(by_name["list_subjects"]["annotations"]["readOnlyHint"])
        self.assertTrue(by_name["get_google_calendar_and_tasks"]["annotations"]["readOnlyHint"])
        self.assertFalse(by_name["sync_study_plan_to_google_calendar"]["annotations"]["readOnlyHint"])
        self.assertTrue(by_name["delete_google_task"]["annotations"]["destructiveHint"])

        st_res, res_resp = self._rpc("resources/list")
        self.assertEqual(st_res, 200)
        uris = [r["uri"] for r in res_resp["result"]["resources"]]
        self.assertIn("studyhub://subjects", uris)
        self.assertIn("studyhub://subjects/frm-part1/schedule", uris)

        st_tpl, tpl_resp = self._rpc("resources/templates/list")
        self.assertEqual(st_tpl, 200)
        self.assertTrue(any("module_id" in t["uriTemplate"] for t in tpl_resp["result"]["resourceTemplates"]))

        st_read, read_resp = self._rpc("resources/read", {"uri": "studyhub://subjects/dp-750/progress"})
        self.assertEqual(st_read, 200)
        self.assertEqual(read_resp["result"]["contents"][0]["mimeType"], "application/json")

    def test_read_only_tools_and_no_progress_mutation(self) -> None:
        frm_ctx = self._registry.require("frm-part1")
        dp_ctx = self._registry.require("dp-750")
        if frm_ctx.progress_path.exists():
            frm_ctx.progress_path.unlink()

        err, subs = self._call_tool("list_subjects")
        self.assertFalse(err)
        slugs = [s["slug"] for s in subs["subjects"]]
        self.assertIn("frm-part1", slugs)
        self.assertNotIn("dp-750", slugs)
        err_all, all_subs = self._call_tool("list_subjects", {"include_hidden": True})
        self.assertFalse(err_all)
        self.assertIn("dp-750", [s["slug"] for s in all_subs["subjects"]])
        self.assertFalse(frm_ctx.progress_path.exists(), "list_subjects must not create progress.json")

        err, sched = self._call_tool("get_schedule_and_deadlines", {"slug": "frm-part1"})
        self.assertFalse(err)
        self.assertEqual(sched["plan_source"], "preview")
        self.assertGreater(len(sched["deadlines"]), 0)
        self.assertFalse(frm_ctx.progress_path.exists(), "get_schedule_and_deadlines must not write progress.json")

        err, ics = self._call_tool("export_schedule_ics", {"slug": "frm-part1", "horizon_days": 14})
        self.assertFalse(err)
        self.assertIn("BEGIN:VCALENDAR", ics["ics"])
        self.assertFalse(frm_ctx.progress_path.exists(), "export_schedule_ics must not write progress.json")

        err, cur = self._call_tool("get_curriculum", {"slug": "dp-750", "include_learning_objectives": False})
        self.assertFalse(err)
        self.assertGreater(len(cur["modules"]), 0)
        first_mod = cur["modules"][0]
        first_unit = first_mod["units"][0]

        err, pack = self._call_tool("get_content_pack", {"slug": "dp-750", "scope": "unit", "module_id": first_mod["id"], "unit_id": first_unit["id"]})
        self.assertFalse(err)
        self.assertIn(first_unit["title"], pack["markdown"])

        err, notes = self._call_tool("get_study_notes", {"slug": "dp-750"})
        self.assertFalse(err)
        self.assertGreater(len(notes["curated_notes"]), 0)

        # Seed isolated dp-750 error log + source + checklist data to verify read tools
        progress.handle_error_log_add(dp_ctx, {
            "module_id": first_mod["id"],
            "module_title": first_mod["title"],
            "topic": "windowing",
            "trap": "forgot partition by",
            "fix": "always check PARTITION BY vs ORDER BY",
        })
        progress.handle_source_add(dp_ctx, {
            "item_id": first_mod["id"],
            "title": "cheat sheet",
            "content": "SELECT ROW_NUMBER() OVER (PARTITION BY dept ORDER BY salary DESC)",
        })
        progress.save_progress(dp_ctx.progress_path, {
            **progress.load_progress(dp_ctx.progress_path),
            "unit_checklists": {
                first_unit["id"]: {
                    "points": [
                        {"id": "pt-1", "text": "partitioning key rule", "status": "incorrect", "wrong_count": 2},
                        {"id": "pt-2", "text": "untested concept", "status": "untested"},
                    ]
                }
            },
        })

        err, prog_sum = self._call_tool("get_progress_summary", {"slug": "dp-750", "include_objectives": True})
        self.assertFalse(err)
        self.assertEqual(prog_sum["open_error_log_count"], 1)
        self.assertGreater(len(prog_sum["modules"]), 0)

        err, prio = self._call_tool("get_priority_topics", {"slug": "dp-750", "focus": "auto", "limit": 5})
        self.assertFalse(err)
        self.assertEqual(len(prio["priority_checklist_points"]), 2)
        self.assertEqual(len(prio["unresolved_errors"]), 1)

        err, errs = self._call_tool("get_error_log", {"slug": "dp-750", "query": "partition"})
        self.assertFalse(err)
        self.assertEqual(errs["count"], 1)

        err, res = self._call_tool("get_resources", {"slug": "dp-750", "include_source_content": True})
        self.assertFalse(err)
        self.assertEqual(len(res["source_materials"]), 1)
        self.assertIn("ROW_NUMBER", res["source_materials"][0]["content"])

    def test_google_calendar_and_tasks_tools(self) -> None:
        # Disconnected state degrades gracefully on read
        with patch.object(gcal, "_load", return_value={}):
            err, cal_off = self._call_tool("get_google_calendar_and_tasks")
            self.assertFalse(err)
            self.assertFalse(cal_off["connected"])

        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        fake_creds = {"client_id": "cid", "client_secret": "sec", "refresh_token": "rt"}
        stored_tasks: list[dict] = []
        created_events: list[dict] = []

        def fake_gapi(method: str, url: str, body: dict | None = None, params: dict | None = None):
            if url.endswith("/calendars/primary/events"):
                if method == "GET":
                    return {"items": list(created_events)}
                if method == "POST":
                    ev = {"id": f"ev-{len(created_events) + 1}", **(body or {})}
                    created_events.append(ev)
                    return ev
            if "/calendars/primary/events/" in url:
                if method == "PUT":
                    return {"id": url.rsplit("/", 1)[-1], **(body or {})}
                if method == "DELETE":
                    return {}
            if url.endswith("/lists/@default/tasks"):
                if method == "GET":
                    return {"items": list(stored_tasks)}
                if method == "POST":
                    task = {"id": f"task-{len(stored_tasks) + 1}", "status": "needsAction", **(body or {})}
                    stored_tasks.append(task)
                    return task
            if "/lists/@default/tasks/" in url:
                tid = urllib.parse.unquote(url.rsplit("/", 1)[-1])
                if method == "PATCH":
                    for t in stored_tasks:
                        if t["id"] == tid:
                            t.update(body or {})
                            return t
                if method == "DELETE":
                    stored_tasks[:] = [t for t in stored_tasks if t["id"] != tid]
                    return {}
            return {}

        # Ensure dp-750 has an upcoming deadline to sync to Google Tasks
        dp_ctx = self._registry.require("dp-750")
        saved_dl = planner.handle_deadline_save(dp_ctx, {"title": "Practice Exam", "date": tomorrow, "note": "timed"})
        dl_id = saved_dl["deadline"]["id"]

        with patch.object(gcal, "_load", return_value=fake_creds), patch.object(gcal, "_gapi", side_effect=fake_gapi):
            err, ov = self._call_tool("get_google_calendar_and_tasks")
            self.assertFalse(err)
            self.assertTrue(ov["connected"])

            err, cal_sync = self._call_tool("sync_study_plan_to_google_calendar", {"slug": "dp-750", "horizon_days": 5})
            self.assertFalse(err)
            self.assertGreaterEqual(cal_sync["created"], 1)
            self.assertNotIn("progress", cal_sync)

            # First sync creates tasks; second sync is idempotent (unchanged)
            err, tsync1 = self._call_tool("sync_study_items_to_google_tasks", {"slug": "dp-750", "include_study_days": True, "study_days_ahead": 3})
            self.assertFalse(err)
            self.assertGreaterEqual(tsync1["created"], 1)

            err, tsync2 = self._call_tool("sync_study_items_to_google_tasks", {"slug": "dp-750", "include_study_days": True, "study_days_ahead": 3})
            self.assertFalse(err)
            self.assertEqual(tsync2["created"], 0)
            self.assertEqual(tsync2["updated"], 0)
            self.assertEqual(tsync2["unchanged"], tsync1["total"])

            # Mutate deadline note -> third sync updates existing task in place
            planner.handle_deadline_save(dp_ctx, {"id": dl_id, "title": "Practice Exam", "date": tomorrow, "note": "timed 2h"})
            err, tsync3 = self._call_tool("sync_study_items_to_google_tasks", {"slug": "dp-750"})
            self.assertFalse(err)
            self.assertEqual(tsync3["updated"], 1)

            err, added = self._call_tool("create_google_task", {"title": "Review Bayes rule", "due": tomorrow})
            self.assertFalse(err)
            tid = added["task"]["id"]

            err, toggled = self._call_tool("update_google_task_status", {"id": tid, "done": True})
            self.assertFalse(err)
            self.assertTrue(toggled["task"]["done"])

            err, deleted = self._call_tool("delete_google_task", {"id": tid})
            self.assertFalse(err)
            self.assertTrue(deleted["ok"])

    def test_hosted_oauth_dcr_pkce_and_scopes(self) -> None:
        os.environ["ACCESS_CODE"] = "mcp-owner-passcode"

        # Unauthenticated /mcp returns 401 + RFC 9728 WWW-Authenticate
        st_unauth, hdr_unauth, _ = self._request("POST", "/mcp", body={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(st_unauth, 401)
        www_auth = hdr_unauth.get("WWW-Authenticate") or ""
        self.assertIn("resource_metadata=", www_auth)
        self.assertIn("/.well-known/oauth-protected-resource", www_auth)

        st_get_unauth, _, _ = self._request("GET", "/mcp")
        self.assertEqual(st_get_unauth, 401)

        # Discovery endpoints are public
        for well_known in (
            "/.well-known/oauth-protected-resource",
            "/.well-known/oauth-protected-resource/mcp",
            "/.well-known/oauth-authorization-server",
        ):
            st_wk, _, raw_wk = self._request("GET", well_known)
            self.assertEqual(st_wk, 200)
            self.assertIsInstance(json.loads(raw_wk), dict)

        # Invalid DCR redirect URI rejected
        st_bad_dcr, _, _ = self._request("POST", "/oauth/register", body={"redirect_uris": ["http://evil.example/cb"]})
        self.assertEqual(st_bad_dcr, 400)

        # Valid DCR registration
        redirect_uri = "https://gemini.google.com/oauth/callback"
        st_dcr, _, raw_dcr = self._request(
            "POST",
            "/oauth/register",
            body={
                "client_name": "Gemini Web",
                "redirect_uris": [redirect_uri],
                "token_endpoint_auth_method": "none",
            },
        )
        self.assertEqual(st_dcr, 201)
        dcr_data = json.loads(raw_dcr)
        client_id = dcr_data["client_id"]

        # Log in as owner via ACCESS_CODE
        st_login, resp_login, _ = self._request(
            "POST",
            "/auth/code",
            body={"code": "mcp-owner-passcode", "next": "/"},
            headers={"Accept": "application/json"},
        )
        self.assertEqual(st_login, 200)
        session_cookie = (resp_login.get("Set-Cookie") or "").split(";", 1)[0]

        # Cookie alone MUST NOT unlock /mcp (CSRF protection)
        st_cookie_mcp, _, _ = self._request(
            "POST",
            "/mcp",
            body={"jsonrpc": "2.0", "id": 1, "method": "ping"},
            headers={"Cookie": session_cookie},
        )
        self.assertEqual(st_cookie_mcp, 401)

        # PKCE setup
        verifier = "verifier-secret-string-with-sufficient-entropy-0123456789"
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")

        auth_qs = urllib.parse.urlencode({
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": "xyz-state",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "scope": "mcp:read",
            "resource": "http://127.0.0.1:8750/mcp",
        })

        # Unauthenticated /oauth/authorize prompts sign-in
        st_auth_anon, _, raw_auth_anon = self._request("GET", f"/oauth/authorize?{auth_qs}")
        self.assertEqual(st_auth_anon, 200)
        self.assertIn(b"/auth/code", raw_auth_anon)

        # Authenticated /oauth/authorize renders consent page
        st_consent, _, raw_consent = self._request("GET", f"/oauth/authorize?{auth_qs}", headers={"Cookie": session_cookie})
        self.assertEqual(st_consent, 200)
        m = re.search(r'name="consent_token"\s+value="([^"]+)"', raw_consent.decode("utf-8"))
        self.assertIsNotNone(m)
        consent_token = m.group(1)

        # Deny flow redirects with access_denied
        deny_body = urllib.parse.urlencode({"consent_token": consent_token, "decision": "deny"}).encode("utf-8")
        st_deny, hdr_deny, _ = self._request(
            "POST",
            "/oauth/authorize",
            body=deny_body,
            headers={"Cookie": session_cookie, "Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(st_deny, 302)
        self.assertIn("error=access_denied", hdr_deny.get("Location") or "")

        # Approve flow redirects with authorization code
        approve_body = urllib.parse.urlencode({"consent_token": consent_token, "decision": "approve"}).encode("utf-8")
        st_app, hdr_app, _ = self._request(
            "POST",
            "/oauth/authorize",
            body=approve_body,
            headers={"Cookie": session_cookie, "Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(st_app, 302)
        loc = hdr_app.get("Location") or ""
        loc_qs = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
        self.assertEqual(loc_qs["state"][0], "xyz-state")
        auth_code = loc_qs["code"][0]

        # Wrong PKCE verifier rejected
        bad_tok_body = urllib.parse.urlencode({
            "grant_type": "authorization_code",
            "code": auth_code,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_verifier": "wrong-verifier-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        }).encode("utf-8")
        st_bad_tok, _, _ = self._request(
            "POST",
            "/oauth/token",
            body=bad_tok_body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(st_bad_tok, 400)

        # Valid PKCE exchange succeeds
        tok_body = urllib.parse.urlencode({
            "grant_type": "authorization_code",
            "code": auth_code,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
            "resource": "http://127.0.0.1:8750/mcp",
        }).encode("utf-8")
        st_tok, _, raw_tok = self._request(
            "POST",
            "/oauth/token",
            body=tok_body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(st_tok, 200)
        tok_data = json.loads(raw_tok)
        access_token = tok_data["access_token"]
        refresh_token = tok_data["refresh_token"]
        self.assertEqual(tok_data["scope"], "mcp:read")

        # Authorization code replay rejected
        st_replay, _, _ = self._request(
            "POST",
            "/oauth/token",
            body=tok_body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(st_replay, 400)

        # Bearer token unlocks read tools, enforces scope on write tools
        bearer = {"Authorization": f"Bearer {access_token}"}
        err, subs = self._call_tool("list_subjects", headers=bearer)
        self.assertFalse(err)
        self.assertIn("frm-part1", [s["slug"] for s in subs["subjects"]])
        self.assertNotIn("dp-750", [s["slug"] for s in subs["subjects"]])

        err_write, write_payload = self._call_tool("create_google_task", {"title": "Blocked"}, headers=bearer)
        self.assertTrue(err_write)
        self.assertIn("mcp:gcal", write_payload["error"])

        # Refresh token rotates tokens cleanly
        ref_body = urllib.parse.urlencode({
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
        }).encode("utf-8")
        st_ref, _, raw_ref = self._request(
            "POST",
            "/oauth/token",
            body=ref_body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(st_ref, 200)
        new_access = json.loads(raw_ref)["access_token"]
        st_ping, _ = self._rpc("ping", headers={"Authorization": f"Bearer {new_access}"})
        self.assertEqual(st_ping, 200)

    def test_static_confidential_client_basic_auth(self) -> None:
        os.environ["ACCESS_CODE"] = "mcp-owner-passcode"
        os.environ["MCP_OAUTH_CLIENT_ID"] = "static-gemini-client"
        os.environ["MCP_OAUTH_CLIENT_SECRET"] = "static-gemini-secret"

        st_login, resp_login, _ = self._request(
            "POST",
            "/auth/code",
            body={"code": "mcp-owner-passcode", "next": "/"},
            headers={"Accept": "application/json"},
        )
        self.assertEqual(st_login, 200)
        session_cookie = (resp_login.get("Set-Cookie") or "").split(";", 1)[0]

        redirect_uri = "https://vertexaisearch.cloud.google.com/oauth-redirect"
        auth_qs = urllib.parse.urlencode({
            "response_type": "code",
            "client_id": "static-gemini-client",
            "redirect_uri": redirect_uri,
            "state": "ent-1",
            "scope": "mcp:read mcp:gcal",
        })
        st_c, _, raw_c = self._request("GET", f"/oauth/authorize?{auth_qs}", headers={"Cookie": session_cookie})
        self.assertEqual(st_c, 200)
        consent_token = re.search(r'name="consent_token"\s+value="([^"]+)"', raw_c.decode("utf-8")).group(1)

        approve_body = urllib.parse.urlencode({"consent_token": consent_token, "decision": "approve"}).encode("utf-8")
        st_app, hdr_app, _ = self._request(
            "POST",
            "/oauth/authorize",
            body=approve_body,
            headers={"Cookie": session_cookie, "Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(st_app, 302)
        auth_code = urllib.parse.parse_qs(urllib.parse.urlparse(hdr_app.get("Location") or "").query)["code"][0]

        basic = base64.b64encode(b"static-gemini-client:static-gemini-secret").decode("ascii")
        tok_body = urllib.parse.urlencode({
            "grant_type": "authorization_code",
            "code": auth_code,
            "redirect_uri": redirect_uri,
        }).encode("utf-8")
        st_tok, _, raw_tok = self._request(
            "POST",
            "/oauth/token",
            body=tok_body,
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        self.assertEqual(st_tok, 200)
        tok_data = json.loads(raw_tok)
        self.assertEqual(tok_data["scope"], "mcp:read mcp:gcal")


if __name__ == "__main__":
    unittest.main()
