"""Environment detection, version override, dotenv precedence, and local-only script guards."""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

import server  # noqa: E402
from core.backend import config  # noqa: E402
from scripts import push_notebooklm  # noqa: E402


class EnvConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_env = dict(os.environ)
        for key in ("STUDY_HUB_ENV", "STUDY_HUB_VERSION", "STUDY_HUB_DATA_DIR", "STUDY_HUB_CLOUD_URL", *config.CLOUD_PLATFORM_ENV_VARS):
            os.environ.pop(key, None)

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._orig_env)

    def test_explicit_study_hub_env_and_aliases(self) -> None:
        self.assertEqual(config.get_env_name(), "local")
        self.assertTrue(config.is_local_env())

        for raw, expected, is_loc in (
            ("local", "local", True),
            ("dev", "local", True),
            ("development", "local", True),
            ("staging", "staging", False),
            ("preview", "staging", False),
            ("prod", "production", False),
            ("production", "production", False),
            ("cloud", "production", False),
        ):
            os.environ["STUDY_HUB_ENV"] = raw
            self.assertEqual(config.get_env_name(), expected)
            self.assertEqual(config.is_local_env(), is_loc)

    def test_cloud_platform_auto_detection(self) -> None:
        for var in ("K_SERVICE", "FLY_APP_NAME", "RAILWAY_ENVIRONMENT", "RENDER"):
            os.environ.pop(var, None)
        for var in ("K_SERVICE", "FLY_APP_NAME", "RAILWAY_ENVIRONMENT", "RENDER"):
            os.environ[var] = "study-hub"
            self.assertEqual(config.get_env_name(), "production")
            self.assertFalse(config.is_local_env())
            os.environ.pop(var, None)

        # Explicit STUDY_HUB_ENV overrides platform vars
        os.environ["K_SERVICE"] = "study-hub"
        os.environ["STUDY_HUB_ENV"] = "staging"
        self.assertEqual(config.get_env_name(), "staging")

    def test_version_override_and_fallback(self) -> None:
        file_ver = config.VERSION_PATH.read_text(encoding="utf-8").strip().lstrip("v")
        self.assertEqual(config.get_app_version(), file_ver)

        os.environ["STUDY_HUB_VERSION"] = "v2.3.4-sha123"
        self.assertEqual(config.get_app_version(), "2.3.4-sha123")

    def test_dotenv_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            (tmp / ".env").write_text("STUDY_HUB_TEST_A=from_env\nSTUDY_HUB_TEST_B=from_env\n# comment\nexport STUDY_HUB_TEST_C='quoted'\n", encoding="utf-8")
            (tmp / ".env.local").write_text('STUDY_HUB_TEST_B="from_local"\n', encoding="utf-8")
            os.environ["STUDY_HUB_TEST_A"] = "from_process"
            os.environ.pop("STUDY_HUB_TEST_B", None)
            os.environ.pop("STUDY_HUB_TEST_C", None)
            os.environ.pop("STUDY_HUB_DISABLE_DOTENV", None)

            server._load_dotenv_defaults(tmp)
            self.assertEqual(os.environ.get("STUDY_HUB_TEST_A"), "from_process")
            self.assertEqual(os.environ.get("STUDY_HUB_TEST_B"), "from_local")
            self.assertEqual(os.environ.get("STUDY_HUB_TEST_C"), "quoted")

    def test_notebooklm_refuses_non_local_envs(self) -> None:
        push_notebooklm._assert_local_only()
        for var in ("K_SERVICE", "FLY_APP_NAME", "STUDY_HUB_DATA_DIR"):
            os.environ[var] = "yes"
            with self.assertRaises(SystemExit):
                push_notebooklm._assert_local_only()
            os.environ.pop(var, None)

        os.environ["STUDY_HUB_ENV"] = "production"
        with self.assertRaises(SystemExit):
            push_notebooklm._assert_local_only()

    def test_external_data_dir_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            os.environ["STUDY_HUB_DATA_DIR"] = tmpdir
            reloaded = importlib.reload(config)
            try:
                self.assertEqual(reloaded.SHARED_DATA_DIR, Path(tmpdir) / "core")
                resolved = reloaded.resolve_subject_progress_path("dp-750", REPO_DIR / "subjects" / "dp-750" / "data" / "progress.json")
                self.assertEqual(resolved, Path(tmpdir) / "subjects" / "dp-750" / "progress.json")
            finally:
                os.environ.pop("STUDY_HUB_DATA_DIR", None)
                importlib.reload(config)


if __name__ == "__main__":
    unittest.main()
