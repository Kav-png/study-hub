"""In-process HTTP handler security, path-traversal, and ACCESS_CODE auth tests."""

from __future__ import annotations

import email.parser
import gzip
import importlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from core.backend import auth, config, http_app, registry  # noqa: E402


class _FakeSocket:
    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self.wfile = io.BytesIO()

    def makefile(self, mode: str, *_args, **_kwargs):
        return self._rfile if "r" in mode else self.wfile

    def sendall(self, data: bytes) -> None:
        self.wfile.write(data)


class HttpSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._orig_env = dict(os.environ)
        cls._tmp_dir = tempfile.TemporaryDirectory()
        os.environ["STUDY_HUB_DATA_DIR"] = cls._tmp_dir.name
        os.environ["STUDY_HUB_ENV"] = "local"
        os.environ.pop("ACCESS_CODE", None)
        os.environ.pop("GOOGLE_CLIENT_ID", None)
        os.environ.pop("GOOGLE_CLIENT_SECRET", None)
        os.environ.pop("ALLOWED_EMAILS", None)

        importlib.reload(config)
        importlib.reload(registry)
        importlib.reload(http_app)

        class _SilentHandler(http_app.StudyHubHandler):
            def log_message(self, format: str, *args) -> None:
                pass

        reg = registry.SubjectRegistry()
        reg.load_all(rebuild=False)
        _SilentHandler.registry = reg
        cls._handler_cls = _SilentHandler

    @classmethod
    def tearDownClass(cls) -> None:
        os.environ.clear()
        os.environ.update(cls._orig_env)
        importlib.reload(config)
        importlib.reload(registry)
        importlib.reload(http_app)
        cls._tmp_dir.cleanup()

    def tearDown(self) -> None:
        os.environ.pop("ACCESS_CODE", None)
        with auth._CODE_LOCK:
            auth._CODE_FAILS.clear()

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, email.message.Message, bytes]:
        req_headers = {"Host": "127.0.0.1:8750", **(headers or {})}
        raw_body = b""
        if body is not None:
            raw_body = json.dumps(body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
            req_headers["Content-Length"] = str(len(raw_body))

        head = [f"{method} {path} HTTP/1.1"]
        for k, v in req_headers.items():
            head.append(f"{k}: {v}")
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

    def test_health_subjects_and_routes(self) -> None:
        status, _, data = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        payload = json.loads(data)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["env"], "local")
        self.assertIn("dp-750", payload["subjects"])

        for route in ("/", "/dp-750", "/api/subjects", "/api/dp-750/study-notes"):
            st, _, _ = self._request("GET", route)
            self.assertEqual(st, 200, f"Expected 200 for {route}, got {st}")

        _, _, raw_subs = self._request("GET", "/api/subjects")
        sub_slugs = [s["slug"] for s in json.loads(raw_subs)["subjects"]]
        self.assertNotIn("dp-750", sub_slugs)
        self.assertIn("frm-part1", sub_slugs)

        _, _, raw_all_subs = self._request("GET", "/api/subjects?include_hidden=1")
        all_sub_slugs = [s["slug"] for s in json.loads(raw_all_subs)["subjects"]]
        self.assertIn("dp-750", all_sub_slugs)

    def test_path_traversal_blocked(self) -> None:
        for evil in ("/core/../../server.py", "/launcher/../README.md", "/dp-750/images/../../../etc/passwd"):
            st, _, _ = self._request("GET", evil)
            self.assertIn(st, (403, 404), f"Traversal path {evil} returned unexpected status {st}")

    def test_access_code_auth_gate(self) -> None:
        os.environ["ACCESS_CODE"] = "test-secret-passcode"

        # Unauthenticated /api/health returns minimal payload without leaking version/subjects
        st_h, _, raw_h = self._request("GET", "/api/health")
        self.assertEqual(st_h, 200)
        self.assertEqual(json.loads(raw_h), {"ok": True})

        # Protected API route rejects unauthenticated calls
        st_sub, _, _ = self._request("GET", "/api/subjects")
        self.assertEqual(st_sub, 401)

        # Wrong passcode rejected
        st_bad, _, _ = self._request(
            "POST",
            "/auth/code",
            body={"code": "wrong-code"},
            headers={"Accept": "application/json"},
        )
        self.assertEqual(st_bad, 401)

        # Correct passcode sets session cookie and unlocks protected APIs
        st_ok, resp_ok, raw_ok = self._request(
            "POST",
            "/auth/code",
            body={"code": "test-secret-passcode", "next": "/dp-750"},
            headers={"Accept": "application/json"},
        )
        self.assertEqual(st_ok, 200)
        self.assertTrue(json.loads(raw_ok).get("ok"))
        cookie_hdr = resp_ok.get("Set-Cookie") or ""
        self.assertIn(f"{auth.SESSION_COOKIE}=", cookie_hdr)
        session_cookie = cookie_hdr.split(";", 1)[0]

        st_unlocked, _, raw_unlocked = self._request("GET", "/api/subjects", headers={"Cookie": session_cookie})
        self.assertEqual(st_unlocked, 200)
        self.assertIn("subjects", json.loads(raw_unlocked))

    def test_chrome_extension_cors(self) -> None:
        ext_origin = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
        st_opt, hdr_opt, _ = self._request(
            "OPTIONS",
            "/api/dp-750/gemini/flashcard",
            headers={"Origin": ext_origin},
        )
        self.assertEqual(st_opt, 204)
        self.assertEqual(hdr_opt.get("Access-Control-Allow-Origin"), ext_origin)
        self.assertEqual(hdr_opt.get("Access-Control-Allow-Credentials"), "true")

        st_get, hdr_get, _ = self._request(
            "GET",
            "/api/subjects",
            headers={"Origin": ext_origin},
        )
        self.assertEqual(st_get, 200)
        self.assertEqual(hdr_get.get("Access-Control-Allow-Origin"), ext_origin)
        self.assertEqual(hdr_get.get("Access-Control-Allow-Credentials"), "true")

        st_evil, hdr_evil, _ = self._request(
            "GET",
            "/api/subjects",
            headers={"Origin": "https://evil.example"},
        )
        self.assertEqual(st_evil, 200)
        self.assertIsNone(hdr_evil.get("Access-Control-Allow-Origin"))


if __name__ == "__main__":
    unittest.main()
