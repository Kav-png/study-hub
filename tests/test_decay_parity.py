"""Python backend vs Node ESM frontend parity tests for decay, checklist stats & priority queue."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from core.backend import ai_flows, progress  # noqa: E402


class DecayAndChecklistParityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now_dt = datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)
        self.now_ms = int(self.now_dt.timestamp() * 1000)

    def _run_js_domain(self, payload: dict) -> dict:
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available for JS parity check")
        domain_url = (REPO_DIR / "core" / "web" / "js" / "domain.js").resolve().as_uri()
        script = f"""
const fixedNow = {self.now_ms};
Date.now = () => fixedNow;
const dom = await import({json.dumps(domain_url)});
const data = {json.dumps(payload)};
const decayResults = data.decayCases.map(c => dom.computeDecay(c.base, c.ts, c.stability));
const checklistResult = dom.computeChecklistStats(data.checklistPoints);
console.log(JSON.stringify({{ decayResults, checklistResult }}));
"""
        res = subprocess.run(
            [node_bin, "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, f"Node parity runner failed: {res.stderr}")
        return json.loads(res.stdout.strip())

    def test_python_and_js_decay_and_checklist_parity(self) -> None:
        ts_recent = (self.now_dt - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ts_3d = (self.now_dt - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ts_10d = (self.now_dt - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ts_25d = (self.now_dt - timedelta(days=25)).strftime("%Y-%m-%dT%H:%M:%SZ")

        decay_cases = [
            {"base": 100, "ts": ts_recent, "stability": 4.0},
            {"base": 80, "ts": ts_3d, "stability": 4.0},
            {"base": 95, "ts": ts_10d, "stability": 5.5},
            {"base": 100, "ts": ts_25d, "stability": 6.0},
            {"base": None, "ts": None, "stability": 4.0},
        ]
        checklist_points = [
            {"id": "pt-1", "text": "bullet 1", "status": "correct", "last_recalled_at": ts_recent, "stability_days": 4.5},
            {"id": "pt-2", "text": "bullet 2", "status": "correct", "last_recalled_at": ts_10d, "stability_days": 4.0},
            {"id": "pt-3", "text": "bullet 3", "status": "incorrect", "last_tested_at": ts_3d, "stability_days": 2.4, "wrong_count": 2},
            {"id": "pt-4", "text": "bullet 4", "status": "untested"},
            {"id": "pt-5", "text": "bullet 5", "status": "untested"},
        ]

        js_out = self._run_js_domain({"decayCases": decay_cases, "checklistPoints": checklist_points})

        for c, js_dec in zip(decay_cases, js_out["decayResults"]):
            py_dec = progress.compute_decayed_score(c["base"], c["ts"], c["stability"], now_dt=self.now_dt)
            self.assertEqual(py_dec["effective_score"], js_dec["effective"], msg=f"Mismatch for {c}")
            self.assertEqual(py_dec["base_score"], js_dec["base"], msg=f"Base mismatch for {c}")
            self.assertEqual(py_dec["decay"], js_dec["decay"], msg=f"Decay mismatch for {c}")
            self.assertEqual(py_dec["state"], js_dec["state"], msg=f"State mismatch for {c}")

        py_stats = progress.compute_checklist_stats(checklist_points, now_dt=self.now_dt)
        js_stats = js_out["checklistResult"]
        self.assertEqual(py_stats["total"], js_stats["total"])
        self.assertEqual(py_stats["covered_pct"], js_stats["coveredPct"])
        self.assertEqual(py_stats["correct_count"], js_stats["correctCount"])
        self.assertEqual(py_stats["incorrect_count"], js_stats["incorrectCount"])
        self.assertEqual(py_stats["untested_count"], js_stats["untestedCount"])
        self.assertEqual(py_stats["effective_score"], js_stats["effective"])
        self.assertEqual(py_stats["base_score"], js_stats["base"])
        self.assertEqual(py_stats["decay"], js_stats["decay"])
        self.assertEqual(py_stats["state"], js_stats["state"])

    def test_unit_and_module_decayed_scores(self) -> None:
        ts_recent = (self.now_dt - timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ts_12d = (self.now_dt - timedelta(days=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
        prog = progress.default_progress()
        prog["unit_checklists"] = {
            "u-1": {
                "points": [
                    {"id": "p1", "status": "correct", "last_recalled_at": ts_recent, "stability_days": 5.0},
                    {"id": "p2", "status": "incorrect", "last_tested_at": ts_recent, "stability_days": 2.4},
                ]
            },
            "u-2": {
                "points": [
                    {"id": "p3", "status": "correct", "last_recalled_at": ts_12d, "stability_days": 4.0},
                ]
            },
        }
        prog["assessments"] = {
            "mod-1": {"score": 80, "last_recalled_at": ts_recent, "stability_days": 4.0},
        }
        mod = {"id": "mod-1", "units": [{"id": "u-1"}, {"id": "u-2"}]}
        u1_dec = progress.compute_unit_decayed_score("u-1", prog, now_dt=self.now_dt)
        self.assertEqual(u1_dec["effective_score"], 50)
        mod_dec = progress.compute_module_decayed_score(mod, prog, now_dt=self.now_dt)
        self.assertIsNotNone(mod_dec["effective_score"])
        self.assertIsNotNone(mod_dec["base_score"])
        self.assertIn(mod_dec["state"], ("fresh", "good", "fading", "due"))

    def test_priority_queue_and_temp_checklist_submission(self) -> None:
        ts_old = (self.now_dt - timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ts_new = (self.now_dt - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        pool = [
            {"id": "c-fresh", "status": "correct", "last_recalled_at": ts_new, "stability_days": 6.0},
            {"id": "c-stale", "status": "correct", "last_recalled_at": ts_old, "stability_days": 4.0},
            {"id": "inc-low", "status": "incorrect", "wrong_count": 1, "last_tested_at": ts_new},
            {"id": "inc-high", "status": "incorrect", "wrong_count": 3, "last_tested_at": ts_old},
            {"id": "unt-1", "status": "untested"},
        ]
        ordered = ai_flows.select_priority_points(pool, count=5, focus="auto", now_dt=self.now_dt)
        self.assertEqual(
            [p["id"] for p in ordered],
            ["unt-1", "inc-high", "inc-low", "c-stale", "c-fresh"],
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            prog_path = Path(tmpdir) / "progress.json"
            init_prog = progress.default_progress()
            init_prog["unit_checklists"]["u-1"] = {
                "points": [
                    {"id": "pt-a", "text": "A", "status": "untested"},
                    {"id": "pt-b", "text": "B", "status": "untested"},
                ]
            }
            progress.save_progress(prog_path, init_prog)
            ctx = SimpleNamespace(progress_path=prog_path, manifest={"pace_target_sec": 90})

            res = progress.handle_checklist_quiz_submit(
                ctx,
                {
                    "module_id": "mod-x",
                    "timed": True,
                    "attempts": [
                        {"unit_id": "u-1", "point_id": "pt-a", "is_correct": True, "seconds": 30},
                        {"unit_id": "u-1", "point_id": "pt-b", "is_correct": False, "seconds": 40},
                    ],
                },
            )
            self.assertEqual(res["bullet_updates"], {"updated": 2, "right": 1, "wrong": 1})
            pts = {pt["id"]: pt for pt in res["progress"]["unit_checklists"]["u-1"]["points"]}
            self.assertEqual(pts["pt-a"]["status"], "correct")
            self.assertEqual(pts["pt-b"]["status"], "incorrect")
            self.assertEqual(pts["pt-b"]["wrong_count"], 1)


if __name__ == "__main__":
    unittest.main()
