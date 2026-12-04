#!/usr/bin/env python3
"""Increment the Study Hub semantic version stored in VERSION."""

from __future__ import annotations

import argparse
from pathlib import Path

VERSION_FILE = Path(__file__).resolve().parent.parent / "VERSION"


def bump(part: str = "patch") -> str:
    raw = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else "1.0.0"
    pieces = [int(x) for x in raw.lstrip("v").split(".")[:3]]
    while len(pieces) < 3:
        pieces.append(0)
    major, minor, patch = pieces
    if part == "major":
        major, minor, patch = major + 1, 0, 0
    elif part == "minor":
        minor, patch = minor + 1, 0
    else:
        patch += 1
    next_ver = f"{major}.{minor}.{patch}"
    VERSION_FILE.write_text(f"{next_ver}\n", encoding="utf-8")
    return next_ver


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bump Study Hub VERSION file")
    parser.add_argument("part", nargs="?", default="patch", choices=("patch", "minor", "major"))
    args = parser.parse_args()
    print(bump(args.part))
