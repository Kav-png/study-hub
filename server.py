#!/usr/bin/env python3
"""Universal Study Hub CLI entrypoint (PS5 Launcher at / + Subject Workspaces at /<slug>)."""

from __future__ import annotations

import argparse
import os

from core.backend.gemini import estimate_cost_usd, summarize_usage
from core.backend.http_app import StudyHubHandler, run_server
from core.backend.progress import compute_decayed_score, compute_pace_adjusted_score, parse_feedback_payload
from core.backend.prompts import _is_near_duplicate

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
