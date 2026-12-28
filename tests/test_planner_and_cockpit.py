"""Tests for manifest-driven FRM Part I cockpit, multi-day/weekend planner, and session/error-log routes."""

from __future__ import annotations

import base64
import email.parser
import gzip
import importlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from core.backend import ai_flows, config, gcal, http_app, planner, progress, prompts, registry  # noqa: E402


class _FakeSocket:
    def __init__(self, raw_request: bytes) -> None:
        self._rfile = io.BytesIO(raw_request)
        self.wfile = io.BytesIO()

    def makefile(self, mode: str, *_args, **_kwargs):
        return self._rfile if "r" in mode else self.wfile

    def sendall(self, data: bytes) -> None:
        self.wfile.write(data)


class PlannerAndCockpitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._orig_env = dict(os.environ)
        cls._tmp_dir = tempfile.TemporaryDirectory()
        os.environ["STUDY_HUB_DATA_DIR"] = cls._tmp_dir.name
        os.environ["STUDY_HUB_ENV"] = "local"
        os.environ.pop("ACCESS_CODE", None)
        os.environ.pop("GOOGLE_CLIENT_ID", None)
        os.environ.pop("GOOGLE_CLIENT_SECRET", None)

        importlib.reload(config)
        importlib.reload(progress)
        importlib.reload(planner)
        importlib.reload(gcal)
        importlib.reload(ai_flows)
        importlib.reload(registry)
        importlib.reload(http_app)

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
        importlib.reload(config)
        importlib.reload(progress)
        importlib.reload(planner)
        importlib.reload(gcal)
        importlib.reload(ai_flows)
        importlib.reload(registry)
        importlib.reload(http_app)
        cls._tmp_dir.cleanup()

    def _request_raw(self, method: str, path: str, body: dict | None = None) -> tuple[int, email.message.Message, bytes]:
        headers = {"Host": "127.0.0.1:8750"}
        raw_body = b""
        if body is not None:
            raw_body = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(raw_body))

        head = [f"{method} {path} HTTP/1.1"] + [f"{k}: {v}" for k, v in headers.items()]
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

    def _request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        status, _, body_bytes = self._request_raw(method, path, body)
        payload = json.loads(body_bytes.decode("utf-8")) if body_bytes.startswith((b"{", b"[")) else {}
        return status, payload

    def test_frm_part1_manifest_and_curriculum(self) -> None:
        ctx = self._registry.get("frm-part1")
        self.assertIsNotNone(ctx)
        self.assertEqual(ctx.manifest["exam_date"], "2027-05-08")
        self.assertEqual(ctx.manifest["daily_target"], 1)
        self.assertEqual(ctx.manifest["daily_study_minutes"], 120)
        self.assertEqual(ctx.manifest["exam_duration_minutes"], 240)
        self.assertEqual(ctx.manifest["review_weekdays"], [5, 6])
        self.assertEqual(len(ctx.manifest["session_phases"]), 7)
        self.assertGreaterEqual(len(ctx.manifest["default_deadlines"]), 10)
        self.assertEqual(len(ctx.curriculum["modules"]), 62)
        self.assertEqual(sum(d["weight"] for d in ctx.curriculum["domains"]), 100)

    def test_multiday_and_weekend_review_planner(self) -> None:
        ctx = self._registry.get("frm-part1")
        # Two-day module scales down to 1 slot once only 1 unit remains unread
        two_day_mod = next(m for m in ctx.curriculum["modules"] if m.get("study_days") == 2)
        rem_full = planner.remaining_modules({"modules": [two_day_mod]}, {})
        self.assertEqual(rem_full[0]["slots"], 2)
        almost_done = {u["id"]: True for u in two_day_mod["units"][:-1]}
        rem_half = planner.remaining_modules({"modules": [two_day_mod]}, almost_done)
        self.assertEqual(rem_half[0]["slots"], 1)

        # Build plan over 2 weeks starting Tuesday Dec 15, 2026 with Sat/Sun review weekdays
        sample_rem = [
            {"id": "m1", "title": "M1", "unread": 1, "total": 1, "study_days": 1, "slots": 1},
            {"id": "m2", "title": "M2", "unread": 2, "total": 2, "study_days": 2, "slots": 2},
            {"id": "m3", "title": "M3", "unread": 1, "total": 1, "study_days": 1, "slots": 1},
        ]
        built = planner.build_plan(
            sample_rem,
            start=date(2026, 12, 15),
            exam=date(2026, 12, 24),
            daily_target=1,
            review_weekdays=(5, 6),
        )
        self.assertTrue(built["feasible"])
        by_date = {d["date"]: d for d in built["days"]}
        # Dec 19 (Sat) & Dec 20 (Sun) must be scheduled as review days
        self.assertEqual(by_date["2026-12-19"]["kind"], "review")
        self.assertEqual(by_date["2026-12-20"]["kind"], "review")
        # Multi-day module m2 splits across Dec 16 & Dec 17
        self.assertEqual(by_date["2026-12-16"]["module_ids"], ["m2"])
        self.assertEqual(by_date["2026-12-17"]["module_ids"], ["m2"])
        self.assertIn("day 1 of 2", by_date["2026-12-16"]["note"])
        self.assertIn("day 2 of 2", by_date["2026-12-17"]["note"])

    def test_cockpit_routes_seed_deadlines_sessions_and_error_log(self) -> None:
        st_page, _ = self._request("GET", "/frm-part1")
        self.assertEqual(st_page, 200)

        st_prog, prog = self._request("GET", "/api/frm-part1/progress")
        self.assertEqual(st_prog, 200)
        self.assertTrue(prog["deadlines_seeded"])
        self.assertGreaterEqual(len(prog["deadlines"]), 10)
        # Registration is already done, so no registration deadline should be seeded
        self.assertFalse(any("register" in d["title"].lower() for d in prog["deadlines"]))

        # Deleting a seeded deadline stays deleted on subsequent GET /progress
        first_dl = prog["deadlines"][0]["id"]
        st_del_dl, _ = self._request("POST", "/api/frm-part1/plan/deadline-delete", {"id": first_dl})
        self.assertEqual(st_del_dl, 200)
        _, prog2 = self._request("GET", "/api/frm-part1/progress")
        self.assertFalse(any(d["id"] == first_dl for d in prog2["deadlines"]))

        # Session logging
        st_ses, ses_res = self._request(
            "POST",
            "/api/frm-part1/progress/session-log",
            {"minutes": 120, "target_minutes": 120, "date": "2026-12-15", "module_id": "frm-01-qa-01", "module_title": "QA-1"},
        )
        self.assertEqual(st_ses, 200)
        self.assertEqual(ses_res["session"]["minutes"], 120)
        self.assertEqual(len(ses_res["progress"]["study_sessions"]), 1)

        # Error log CRUD
        st_add, add_res = self._request(
            "POST",
            "/api/frm-part1/progress/error-log-add",
            {"module_id": "frm-01-qa-01", "topic": "Bayes", "trap": "Forgot base rate", "fix": "Write joint table first"},
        )
        self.assertEqual(st_add, 200)
        err_id = add_res["entry"]["id"]
        self.assertFalse(add_res["entry"]["resolved"])

        st_tog, tog_res = self._request("POST", "/api/frm-part1/progress/error-log-toggle", {"id": err_id})
        self.assertEqual(st_tog, 200)
        self.assertTrue(tog_res["entry"]["resolved"])

        st_del, del_res = self._request("POST", "/api/frm-part1/progress/error-log-delete", {"id": err_id})
        self.assertEqual(st_del, 200)
        self.assertEqual(len(del_res["progress"]["error_log"]), 0)

    def test_source_material_crud_and_validation(self) -> None:
        item_id = "frm-01-qa-01"
        st_add, add_res = self._request(
            "POST",
            "/api/frm-part1/progress/source-add",
            {"item_id": item_id, "title": "bayes quick note", "content": "P(A|B) = P(B|A)P(A)/P(B)."},
        )
        self.assertEqual(st_add, 200)
        src_id = add_res["source"]["id"]
        self.assertTrue(add_res["source"]["enabled"])

        md_b64 = base64.b64encode(b"# Covariance Note\nCov(X,Y) = E[XY] - E[X]E[Y].\n").decode("ascii")
        st_up, up_res = self._request(
            "POST",
            "/api/frm-part1/progress/source-add",
            {"item_id": item_id, "filename": "cov.md", "mime_type": "text/markdown", "data_base64": md_b64},
        )
        self.assertEqual(st_up, 200)
        self.assertEqual(up_res["source"]["kind"], "file")
        self.assertIn("Cov(X,Y)", up_res["source"]["content"])

        st_upd, upd_res = self._request(
            "POST",
            "/api/frm-part1/progress/source-update",
            {"item_id": item_id, "id": src_id, "title": "bayes updated", "content": "Updated Bayes note."},
        )
        self.assertEqual(st_upd, 200)
        self.assertEqual(upd_res["source"]["title"], "bayes updated")

        st_tog, tog_res = self._request(
            "POST",
            "/api/frm-part1/progress/source-toggle",
            {"item_id": item_id, "id": src_id, "enabled": False},
        )
        self.assertEqual(st_tog, 200)
        self.assertFalse(tog_res["source"]["enabled"])

        st_bad, _ = self._request(
            "POST",
            "/api/frm-part1/progress/source-add",
            {
                "item_id": item_id,
                "filename": "payload.exe",
                "mime_type": "application/octet-stream",
                "data_base64": base64.b64encode(b"\x00\x01\xff\xfe").decode("ascii"),
            },
        )
        self.assertEqual(st_bad, 400)

        st_pdf, pdf_res = self._request(
            "POST",
            "/api/frm-part1/progress/source-add",
            {
                "item_id": item_id,
                "filename": "handout.pdf",
                "mime_type": "application/pdf",
                "data_base64": base64.b64encode(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n").decode("ascii"),
            },
        )
        self.assertIn(st_pdf, (400, 412, 503))
        self.assertIn("Gemini", pdf_res.get("error", ""))

        for sid in (src_id, up_res["source"]["id"]):
            st_del, _ = self._request("POST", "/api/frm-part1/progress/source-delete", {"item_id": item_id, "id": sid})
            self.assertEqual(st_del, 200)

    def test_practice_prompts_with_sources_and_filters(self) -> None:
        ctx = self._registry.get("frm-part1")
        mod = ctx.curriculum["modules"][0]
        sys_p, usr_p = prompts.build_practice_prompts(
            "module",
            mod,
            prompts.module_linked_skills(ctx.curriculum, mod),
            "Module overview text.",
            4,
            ctx.manifest,
            style="calculation",
            difficulty="exam-hard",
            focus_prompt="bayes tree updating",
            existing_stems=["What is the unconditional probability of default?"],
            user_sources_text="--- user note: bayes ---\nP(A|B) tree example",
            source_scope="sources_only",
            error_log_text="- mixed up prior vs posterior",
        )
        self.assertIn("difficulty", sys_p)
        self.assertIn("numerical problem-solving", sys_p)
        self.assertIn("Set EVERY question to 'exam-hard' difficulty.", sys_p)
        self.assertIn("bayes tree updating", usr_p)
        self.assertIn("PRIMARY SOURCE", usr_p)
        self.assertIn("P(A|B) tree example", usr_p)
        self.assertNotIn("Target Learning Objectives / Skills:", usr_p)
        self.assertIn("mixed up prior vs posterior", usr_p)
        self.assertIn("What is the unconditional probability of default?", usr_p)

    def test_gcal_wanted_events_chapter_titles_and_horizon(self) -> None:
        ctx = self._registry.get("frm-part1")
        today = date.today().isoformat()
        _, plan_res = self._request("POST", "/api/frm-part1/plan/rebuild", {"today": today})
        wanted = gcal._build_wanted_events(
            ctx, plan_res["progress"], today=today, study_time="09:00", tz="UTC", horizon_days=14
        )
        study_keys = [k for k in wanted if k.startswith("plan:")]
        self.assertTrue(len(study_keys) >= 1)
        self.assertTrue(len(study_keys) <= 15)
        self.assertTrue(any(k.startswith("exam:") for k in wanted))
        self.assertTrue(any(k.startswith("deadline:") for k in wanted))
        first_plan_ev = wanted[sorted(study_keys)[0]]
        self.assertIn("[frm part 1]", first_plan_ev["summary"])
        self.assertTrue(
            "Key LOs:" in first_plan_ev["description"] or "review" in first_plan_ev["summary"].lower()
        )

    def test_ics_calendar_export_endpoint(self) -> None:
        status, headers, body = self._request_raw("GET", "/api/frm-part1/cal/export.ics?study_time=09:00&horizon_days=30")
        self.assertEqual(status, 200)
        self.assertIn("text/calendar", headers.get("Content-Type", ""))
        ics_text = body.decode("utf-8")
        self.assertIn("BEGIN:VCALENDAR", ics_text)
        self.assertIn("[frm part 1] 01.", ics_text)
        self.assertIn("DUE [frm part 1]:", ics_text)
        self.assertIn("EXAM: frm part 1", ics_text)

    def test_flashcard_commit_update_delete_and_status_cleanup(self) -> None:
        item_id = "frm-01-qa-1"
        st_bad, _ = self._request("POST", "/api/frm-part1/progress/flashcards-commit", {"item_id": item_id, "cards": []})
        self.assertEqual(st_bad, 400)

        st_com, com_res = self._request(
            "POST",
            "/api/frm-part1/progress/flashcards-commit",
            {
                "item_id": item_id,
                "cards": [
                    {
                        "front": "What is Bayes theorem?",
                        "back": "$P(A|B) = \\frac{P(B|A)P(A)}{P(B)}$",
                        "tag": "probability",
                        "card_type": "formula",
                        "source_ref": "LO 1: Bayes",
                    },
                    {
                        "front": "What is Bayes theorem?",
                        "back": "Duplicate exact front should be skipped.",
                        "tag": "probability",
                    },
                    {
                        "front": "When do two mutually exclusive events qualify as independent?",
                        "back": "Only when at least one has zero probability; otherwise mutually exclusive implies dependence.",
                        "tag": "traps",
                        "card_type": "trap",
                        "source_ref": "Error Log trap",
                    },
                ],
            },
        )
        self.assertEqual(st_com, 200)
        self.assertEqual(com_res["count"], 2)
        card1_id = com_res["added"][0]["id"]
        card2_id = com_res["added"][1]["id"]
        self.assertTrue(com_res["added"][0]["curated"])

        st_stat, _ = self._request(
            "POST",
            "/api/frm-part1/progress/flashcard-status",
            {"item_id": item_id, "card_id": card1_id, "status": "mastered"},
        )
        self.assertEqual(st_stat, 200)

        st_upd, upd_res = self._request(
            "POST",
            "/api/frm-part1/progress/flashcard-update",
            {"item_id": item_id, "id": card1_id, "front": "State Bayes updating rule", "back": "Posterior equals likelihood times prior divided by evidence.", "tag": "bayes"},
        )
        self.assertEqual(st_upd, 200)
        self.assertEqual(upd_res["card"]["tag"], "bayes")

        st_404, _ = self._request(
            "POST",
            "/api/frm-part1/progress/flashcard-update",
            {"item_id": item_id, "id": "missing-id", "front": "a", "back": "b"},
        )
        self.assertEqual(st_404, 404)

        for cid in (card1_id, card2_id):
            st_del, del_res = self._request(
                "POST",
                "/api/frm-part1/progress/flashcard-delete",
                {"item_id": item_id, "id": cid},
            )
            self.assertEqual(st_del, 200)
            self.assertNotIn(cid, del_res["progress"]["flashcard_status"])

    def test_flashcard_draft_prompts_and_non_mutating_draft_handler(self) -> None:
        ctx = self._registry.get("frm-part1")
        mod = ctx.curriculum["modules"][0]
        item_id = mod["id"]
        prog_before = progress.load_progress(ctx.progress_path)

        pts = ai_flows._gather_module_checklist_points(ctx, prog_before, "module", mod, focus="all")
        self.assertTrue(len(pts) >= 1)
        self.assertEqual(pts[0]["status"], "lo")

        sys_p, usr_p = prompts.build_flashcard_draft_prompts(
            mod,
            pts,
            prompts.module_linked_skills(ctx.curriculum, mod),
            "Module overview text",
            6,
            ctx.manifest,
            style="formulas",
            source_scope="checklist_and_notes",
            user_sources_text="Bayes note content",
            error_log_text="- trap on joint vs conditional",
            focus_prompt="focus on posterior odds",
            existing_fronts=["What is joint probability?"],
        )
        self.assertIn("source_ref", sys_p)
        self.assertIn("Checklist & Learning Objectives to Cover:", usr_p)
        self.assertIn("Bayes note content", usr_p)
        self.assertIn("focus on posterior odds", usr_p)
        self.assertIn("What is joint probability?", usr_p)

        fake_payload = {
            "flashcards": [
                {"front": "State joint probability product rule", "back": "$P(A \\cap B) = P(A|B)P(B)$", "tag": "prob", "card_type": "formula", "source_ref": "LO 2"},
                {"front": "State joint probability product rule", "back": "Duplicate should drop", "tag": "prob"},
                {"front": "Compare mutually exclusive vs independent events", "back": "Mutually exclusive events cannot co-occur; independent events have P(A|B)=P(A).", "tag": "traps", "card_type": "compare", "source_ref": "LO 1"},
            ]
        }
        with patch.object(ai_flows, "require_api_key", return_value=("test-key", "env")), \
             patch.object(ai_flows, "_ask_json", return_value=(fake_payload, "gemini-3.8-flash")):
            res = ai_flows.handle_draft_flashcards(
                ctx,
                {"item_id": item_id, "count": 6, "style": "formulas", "source_scope": "checklist_only"},
            )
            self.assertEqual(len(res["drafts"]), 2)
            self.assertEqual(res["meta"]["skipped_duplicates"], 1)
            self.assertEqual(res["drafts"][0]["card_type"], "formula")
            self.assertEqual(progress.load_progress(ctx.progress_path).get("custom_flashcards", {}).get(item_id), prog_before.get("custom_flashcards", {}).get(item_id))

            with self.assertRaises(ai_flows.ApiError) as err_ctx:
                ai_flows.handle_draft_flashcards(
                    ctx,
                    {"item_id": item_id, "source_scope": "notes_only"},
                )
            self.assertEqual(err_ctx.exception.status, 400)

    def test_bullet_notes_paragraph_extraction_and_handler(self) -> None:
        raw_html = (
            "<h2>Core Concept</h2>"
            "<p>First paragraph &amp; rule.</p>"
            "<p>Second paragraph with <code>SELECT *</code>.</p>"
            "<ul><li>Bullet A</li><li>Bullet B</li></ul>"
            "<script>alert(1)</script>"
        )
        extracted = prompts.extract_structured_paragraphs(raw_html)
        self.assertEqual(
            extracted,
            "Core Concept\nFirst paragraph & rule.\nSecond paragraph with SELECT *.\nBullet A\nBullet B",
        )

        unit_sample = {
            "id": "u-test",
            "index": 1,
            "title": "Sample Unit",
            "html": "<p>Intro paragraph one.</p><p>Intro paragraph two.</p>",
            "sections": [{"title": "Details", "html": "<p>Section detail.</p>"}],
        }
        collected = ai_flows._collect_unit_source_text(unit_sample, limit=5000, preserve_paragraphs=True)
        self.assertIn("Intro paragraph one.\nIntro paragraph two.", collected)
        self.assertIn("## Details\n\nSection detail.", collected)

        sys_p, _ = prompts.build_study_note_prompts("bullet_notes", "unit", "Sample Unit", collected)
        self.assertIn("EVERY paragraph", sys_p)
        self.assertIn('"bullets"', sys_p)

        ctx = self._registry.get("frm-part1")
        mod = ctx.curriculum["modules"][0]
        unit = mod["units"][0]
        fake_payload = {
            "sections": [
                {
                    "heading": "Overview",
                    "bullets": [
                        {"point": "Concise point 1", "subpoints": ["Sub-detail A"]},
                        "Plain string bullet 2",
                        {"point": "", "subpoints": []},
                    ],
                }
            ]
        }
        with patch.object(ai_flows, "require_api_key", return_value=("test-key", "env")), \
             patch.object(ai_flows, "_ask_json", return_value=(fake_payload, "gemini-3.8-flash")):
            res = ai_flows.handle_study_note(
                ctx,
                {"scope": "unit", "target_id": unit["id"], "module_id": mod["id"], "mode": "bullet_notes"},
            )
        note = res["note"]
        self.assertEqual(note["mode"], "bullet_notes")
        self.assertEqual(len(note["sections"]), 1)
        self.assertEqual(note["sections"][0]["heading"], "Overview")
        self.assertEqual(len(note["sections"][0]["bullets"]), 2)
        self.assertEqual(note["sections"][0]["bullets"][0]["subpoints"], ["Sub-detail A"])
        self.assertEqual(note["sections"][0]["bullets"][1]["point"], "Plain string bullet 2")
        saved = progress.load_progress(ctx.progress_path)["study_notes"][f"unit:{unit['id']}"]["bullet_notes"]
        self.assertEqual(saved["sections"][0]["heading"], "Overview")

    def test_ask_selection_followups_extraction_and_handler(self) -> None:
        raw = (
            "VaR estimates the maximum expected loss at a given confidence level.\n\n"
            '[[FOLLOWUPS]] ["How does ES differ from VaR?", "Give a 99% VaR example", "Why is VaR not subadditive?"] [[/FOLLOWUPS]]'
        )
        cleaned, followups = ai_flows._extract_followups_from_reply(raw)
        self.assertEqual(cleaned, "VaR estimates the maximum expected loss at a given confidence level.")
        self.assertEqual(len(followups), 3)
        self.assertEqual(followups[0], "How does ES differ from VaR?")

        ctx = self._registry.get("frm-part1")
        with patch.object(ai_flows, "require_api_key", return_value=("test-key", "env")), \
             patch.object(ai_flows, "call_gemini_api", return_value=raw), \
             patch.object(ai_flows, "upsert_conversation"):
            res = ai_flows.handle_ask_selection(
                ctx,
                {"free_chat": True, "question": "What is VaR?"},
            )
        self.assertEqual(res["reply"], "VaR estimates the maximum expected loss at a given confidence level.")
        self.assertEqual(res["followups"], followups)
        self.assertEqual(res["conversation"]["followups"], followups)
        self.assertEqual(res["conversation"]["turns"][-1]["followups"], followups)

    def test_voice_reflect_sessions_and_iterative_turns(self) -> None:
        ctx = self._registry.get("frm-part1")
        mod = ctx.curriculum["modules"][0]
        unit = mod["units"][0]
        fb1 = {
            "summary": "Good start on the core idea.",
            "covered_well": ["Explained basic risk intuition"],
            "missed_points": ["Mentioned confidence level"],
            "followups": ["Why does 99% VaR exceed 95% VaR?", "How is ES different from VaR?"],
            "next_prompt": "Try explaining what confidence level means here.",
            "understanding_level": "getting_there",
        }
        fb2 = {
            "summary": "Much clearer now!",
            "covered_well": ["Explained basic risk intuition", "Covered 95% vs 99% confidence"],
            "missed_points": [],
            "next_prompt": "",
            "understanding_level": "solid",
        }
        fake_audio = base64.b64encode(b"RIFF0000WAVEfmt ").decode("ascii")
        with patch.object(ai_flows, "require_api_key", return_value=("test-key", "env")), \
             patch.object(ai_flows, "call_gemini_json", side_effect=[fb1, fb2, fb1]):
            r1 = ai_flows.handle_voice_reflect(
                ctx,
                {"module_id": mod["id"], "unit_id": unit["id"], "audio_base64": fake_audio, "mime_type": "audio/webm"},
            )
            sid = r1["session"]["id"]
            self.assertEqual(len(r1["session"]["turns"]), 1)
            self.assertEqual(r1["turn"]["feedback"]["understanding_level"], "getting_there")

            # Continue same session
            r2 = ai_flows.handle_voice_reflect(
                ctx,
                {"module_id": mod["id"], "unit_id": unit["id"], "session_id": sid, "audio_base64": fake_audio, "mime_type": "audio/webm"},
            )
            self.assertEqual(r2["session"]["id"], sid)
            self.assertEqual(len(r2["session"]["turns"]), 2)
            self.assertEqual(r2["turn"]["feedback"]["understanding_level"], "solid")

            # Start a fresh session
            r3 = ai_flows.handle_voice_reflect(
                ctx,
                {"module_id": mod["id"], "unit_id": unit["id"], "session_id": "", "audio_base64": fake_audio, "mime_type": "audio/webm"},
            )
            self.assertNotEqual(r3["session"]["id"], sid)
            sessions = progress.load_progress(ctx.progress_path)["voice_reflections"][unit["id"]]
            self.assertEqual(len(sessions), 2)

            del_res = progress.handle_voice_reflect_delete(ctx, {"unit_id": unit["id"], "session_id": sid})
            self.assertTrue(del_res["removed"])
            self.assertEqual(len(r1["turn"]["feedback"]["followups"]), 2)

        ask_payload = {
            "heard_question": "What is expected shortfall?",
            "answer": "Expected shortfall averages losses beyond the VaR threshold.",
            "followups": ["Give a quick numerical example"],
        }
        with patch.object(ai_flows, "require_api_key", return_value=("test-key", "env")), \
             patch.object(ai_flows, "call_gemini_json", return_value=ask_payload):
            va1 = ai_flows.handle_voice_ask(
                ctx,
                {"module_id": mod["id"], "unit_id": unit["id"], "audio_base64": fake_audio, "mime_type": "audio/webm"},
            )
            self.assertEqual(va1["turn"]["question"], "What is expected shortfall?")
            self.assertEqual(va1["turn"]["followups"], ["Give a quick numerical example"])

        with patch.object(ai_flows, "require_api_key", return_value=("test-key", "env")), \
             patch.object(ai_flows, "call_gemini_tts", return_value={"audio_base64": "UklGRg==", "mime_type": "audio/wav"}):
            tts_res = ai_flows.handle_tts(ctx, {"text": "Hello learner", "model": "gemini-2.5-flash-preview-tts", "voice": "Kore"})
            self.assertEqual(tts_res["mime_type"], "audio/wav")
            self.assertEqual(tts_res["voice"], "Kore")

    def test_unit_mcq_easy_and_kaplan_prompt_modes(self) -> None:
        ctx = self._registry.get("frm-part1")
        mod = ctx.curriculum["modules"][0]
        unit = mod["units"][0]

        easy_sys, easy_user = prompts.build_unit_mcq_prompts(
            ctx.curriculum, mod, unit, 5, [], {}, ctx.manifest, difficulty="easy"
        )
        self.assertIn("EASY RECALL MODE", easy_sys)
        self.assertIn("EASY recall questions", easy_user)

        kap_sys, kap_user = prompts.build_unit_mcq_prompts(
            ctx.curriculum, mod, unit, 5, [], {}, ctx.manifest, difficulty="kaplan"
        )
        self.assertIn("KAPLAN-STYLE EXAM ITEM MODE", kap_sys)
        self.assertIn("Based only on the information provided", kap_sys)
        self.assertIn("Kaplan-style", kap_user)

    def test_learn_mode_study_note_prompt_and_handler(self) -> None:
        ctx = self._registry.get("frm-part1")
        mod = ctx.curriculum["modules"][0]
        unit = mod["units"][0]
        sys_p, _ = prompts.build_study_note_prompts("learn_mode", "unit", unit["title"], "Sample bullets", ctx.manifest)
        self.assertIn("plain English", sys_p)
        self.assertIn("derivation", sys_p)
        self.assertIn("memory_hook", sys_p)

        fake_resp = {
            "big_picture": "Risk is about unexpected loss variability.",
            "lessons": [
                {
                    "bullet": "Expected Loss",
                    "plain_english": "Average loss you can budget for in normal times.",
                    "derivation": "$$\\text{EL} = \\text{PD} \\times \\text{EAD} \\times \\text{LGD}$$",
                    "example": "PD 2%, EAD 100, LGD 50% -> EL = 1.",
                    "memory_hook": "EL = expected cost, UL = economic capital.",
                    "mermaid": "flowchart LR\n  PD --> EL",
                    "desmos_label": "SML line",
                    "desmos_exprs": ["y = 0.04 + 0.05*x"],
                }
            ],
        }
        with patch.object(ai_flows, "require_api_key", return_value=("test-key", "env")), \
             patch.object(ai_flows, "call_gemini_json", return_value=fake_resp):
            res = ai_flows.handle_study_note(
                ctx, {"scope": "unit", "target_id": unit["id"], "module_id": mod["id"], "mode": "learn_mode"}
            )
            self.assertEqual(res["note"]["mode"], "learn_mode")
            self.assertEqual(len(res["note"]["lessons"]), 1)
            self.assertEqual(res["note"]["lessons"][0]["bullet"], "Expected Loss")
            self.assertIn("flowchart LR", res["note"]["lessons"][0]["mermaid"])
            self.assertEqual(res["note"]["lessons"][0]["desmos_exprs"], ["y = 0.04 + 0.05*x"])


if __name__ == "__main__":
    unittest.main()
