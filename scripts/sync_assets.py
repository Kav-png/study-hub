#!/usr/bin/env python3
"""Sync subject images/media from manifest source paths into bundled directories or GCS.

Discovers every `subjects/*/subject.json` dynamically (no hardcoded subject slugs).
Default mode is `--dry-run` unless `--apply` is specified, or pass `--dry-run` explicitly.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parent.parent
SUBJECTS_DIR = REPO_DIR / "subjects"


def _discover_subjects() -> list[tuple[str, Path, dict[str, Any]]]:
    items: list[tuple[str, Path, dict[str, Any]]] = []
    if not SUBJECTS_DIR.is_dir():
        return items
    for sub_dir in sorted(SUBJECTS_DIR.iterdir()):
        manifest_path = sub_dir / "subject.json"
        if not sub_dir.is_dir() or sub_dir.name.startswith((".", "_")) or not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        items.append((sub_dir.name, sub_dir, manifest))
    return items


def _needs_copy(src: Path, dst: Path) -> bool:
    if not dst.exists():
        return True
    s_stat, d_stat = src.stat(), dst.stat()
    return s_stat.st_size != d_stat.st_size or int(s_stat.st_mtime) != int(d_stat.st_mtime)


def _sync_local_dir(src_dir: Path, dst_dir: Path, apply: bool) -> tuple[int, int]:
    copied, skipped = 0, 0
    for root, _, files in os.walk(src_dir):
        rel_root = Path(root).relative_to(src_dir)
        for name in files:
            src_file = Path(root) / name
            dst_file = dst_dir / rel_root / name
            if _needs_copy(src_file, dst_file):
                if apply:
                    dst_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_file, dst_file)
                copied += 1
            else:
                skipped += 1
    return copied, skipped


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync subject static assets to local subject folders or GCS.")
    parser.add_argument("--target", choices=("local", "gcs"), default="local", help="Destination target (default: local)")
    parser.add_argument("--bucket", default=os.environ.get("GCS_DATA_BUCKET", ""), help="GCS bucket name (required for --target gcs)")
    parser.add_argument("--include-media", action="store_true", help="Also sync large video/audio directories defined by media_dir")
    parser.add_argument("--apply", action="store_true", help="Execute file copies or gcloud storage rsync commands")
    parser.add_argument("--dry-run", action="store_true", help="Preview actions without modifying files (default when --apply is omitted)")
    args = parser.parse_args()

    apply = bool(args.apply) and not bool(args.dry_run)
    bucket = str(args.bucket or "").strip().removeprefix("gs://").rstrip("/")
    if args.target == "gcs" and not bucket:
        raise SystemExit("--bucket (or GCS_DATA_BUCKET env var) is required when --target gcs is used.")

    subjects = _discover_subjects()
    if not subjects:
        print("No subjects discovered under subjects/.")
        return 0

    kinds = [("images", "images_dir", "static-images")]
    if args.include_media:
        kinds.append(("media", "media_dir", "static-media"))

    mode_label = "APPLY" if apply else "DRY-RUN"
    print(f"sync_assets [{mode_label}] target={args.target} subjects={len(subjects)}")

    for slug, sub_dir, manifest in subjects:
        for kind, manifest_key, gcs_prefix in kinds:
            raw_rel = str(manifest.get(manifest_key) or kind).strip()
            src_dir = (sub_dir / raw_rel).resolve()
            try:
                is_src_dir = src_dir.is_dir()
            except OSError as exc:
                print(f"  - {slug}/{kind}: cannot access source ({src_dir}: {exc}), skipping")
                continue
            if not is_src_dir:
                print(f"  - {slug}/{kind}: source not found ({src_dir}), skipping")
                continue

            if args.target == "local":
                dst_dir = (sub_dir / kind).resolve()
                if src_dir == dst_dir:
                    print(f"  - {slug}/{kind}: already points to bundled folder, skipping")
                    continue
                copied, skipped = _sync_local_dir(src_dir, dst_dir, apply=apply)
                verb = "copied" if apply else "would copy"
                print(f"  - {slug}/{kind}: {verb} {copied} file(s), {skipped} unchanged ({src_dir} -> {dst_dir})")
            else:
                gcs_uri = f"gs://{bucket}/{gcs_prefix}/{slug}/"
                cmd = ["gcloud", "storage", "rsync", "-r", str(src_dir), gcs_uri, "--quiet"]
                if not apply:
                    print(f"  - {slug}/{kind}: would run: {' '.join(cmd)}")
                else:
                    env = dict(os.environ)
                    env["CLOUDSDK_METRICS_REQUEST_ATTRIBUTION"] = "agent-skills/1.0 (skill:gcloud; plugin:google-cloud-developer)"
                    print(f"  - {slug}/{kind}: syncing to {gcs_uri}")
                    res = subprocess.run(cmd, env=env, check=False)
                    if res.returncode != 0:
                        return res.returncode

    return 0


if __name__ == "__main__":
    sys.exit(main())
