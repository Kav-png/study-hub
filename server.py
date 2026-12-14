#!/usr/bin/env python3
"""Universal Study Hub CLI entrypoint (PS5 Launcher at / + Subject Workspaces at /<slug>)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path


def _parse_dotenv_file(path: Path) -> None:
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        os.environ.setdefault(key, val)


def _load_dotenv_defaults(repo_dir: Path | None = None) -> None:
    """Load .env.local then .env with os.environ.setdefault so real env > .env.local > .env."""
    if os.environ.get("STUDY_HUB_DISABLE_DOTENV", "").strip().lower() in ("1", "true", "yes"):
        return
    root = repo_dir or Path(__file__).resolve().parent
    _parse_dotenv_file(root / ".env.local")
    _parse_dotenv_file(root / ".env")


_load_dotenv_defaults()

from core.backend.gemini import estimate_cost_usd, summarize_usage  # noqa: E402
from core.backend.http_app import StudyHubHandler, run_server  # noqa: E402
from core.backend.progress import compute_decayed_score, compute_pace_adjusted_score, parse_feedback_payload  # noqa: E402
from core.backend.prompts import _is_near_duplicate  # noqa: E402

__all__ = [
    "StudyHubHandler",
    "run_server",
    "compute_decayed_score",
    "compute_pace_adjusted_score",
    "_is_near_duplicate",
    "estimate_cost_usd",
    "summarize_usage",
    "parse_feedback_payload",
]


def main() -> None:
    default_port = int(os.environ.get("PORT") or 8750)
    default_host = os.environ.get("HOST") or ("0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    parser = argparse.ArgumentParser(description="Universal Study Hub — PS5 Launcher & Pluggable Workspaces")
    parser.add_argument("--host", default=default_host, help="Host to bind (default: 127.0.0.1 locally, 0.0.0.0 when $PORT is set)")
    parser.add_argument("--port", type=int, default=default_port, help="Port to listen on (default: $PORT or 8750)")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild subject curricula before starting")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, rebuild=args.rebuild)


if __name__ == "__main__":
    main()
