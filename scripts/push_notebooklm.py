#!/usr/bin/env python3
"""Local-only CLI to push any Study Hub workspace (curriculum + study_notes) into Google NotebookLM.

Strictly refuses to run inside Google Cloud Run or any hosted container environment.
Requires local `notebooklm-py` (`pip install "notebooklm-py[browser]"` + `notebooklm login`).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

STUDY_HUB_DIR = Path(__file__).resolve().parent.parent
if str(STUDY_HUB_DIR) not in sys.path:
    sys.path.insert(0, str(STUDY_HUB_DIR))

from core.backend.config import CLOUD_PLATFORM_ENV_VARS, get_env_name, is_local_env  # noqa: E402
from core.backend.notebooklm import build_module_markdown  # noqa: E402
from core.backend.registry import SubjectRegistry  # noqa: E402

CLOUD_ENV_VARS = CLOUD_PLATFORM_ENV_VARS + ("STUDY_HUB_DATA_DIR",)


def _assert_local_only() -> None:
    found = [k for k in CLOUD_ENV_VARS if os.environ.get(k, "").strip()]
    if found or not is_local_env():
        reasons = found or [f"STUDY_HUB_ENV={get_env_name()}"]
        raise SystemExit(
            f"Refusing to run outside local environment ({', '.join(reasons)}). "
            "push_notebooklm.py is strictly local-only."
        )


def _slugify(text: str, max_len: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return (s[:max_len].strip("-")) or "item"


def _build_blueprint_markdown(ctx: Any) -> str:
    cur = ctx.curriculum or {}
    sn = ctx.study_notes or {}
    title = str(ctx.manifest.get("title") or ctx.slug).strip()
    subtitle = str(ctx.manifest.get("subtitle") or "").strip()

    lines: list[str] = [
        f"# {title} — Exam Blueprint, Essential Notes & Flashcards",
        "",
        f"_{subtitle}_",
        "",
        "## Official Exam Domains & Objectives (Skills Measured)",
        "",
    ]

    obj_by_id = {o["id"]: o for o in (cur.get("objectives") or []) if isinstance(o, dict) and o.get("id")}
    for dom in (cur.get("domains") or []):
        lines.append(f"### {dom.get('code', '').upper()}: {dom.get('title', '')} ({dom.get('weight_label', '')})")
        for oid in (dom.get("objective_ids") or []):
            obj = obj_by_id.get(oid)
            if not obj:
                continue
            lines.append(f"- **Objective:** {obj.get('title', '')}")
            for sk in (obj.get("skills") or []):
                lines.append(f"  - Skill: {sk}")
        lines.append("")

    paths = sn.get("paths") or []
    if paths:
        lines.extend(["---", "", "## Distilled Essential Study Notes & Flashcards", ""])
        for p in paths:
            lines.append(f"### Learning Path {p.get('index', '')}: {p.get('title', '')} ({p.get('weight_label', '')})")
            if p.get("summary"):
                lines.append(f"- **Overview:** {p['summary']}")
            lines.append("")
            for m in (p.get("modules") or []):
                lines.append(f"#### Module {int(m.get('index') or 0):02d}: {m.get('title', '')}")
                if m.get("tldr"):
                    lines.append(f"- **TL;DR:** {m['tldr']}")
                for c in (m.get("essential_concepts") or []):
                    lines.append(f"- **Concept — {c.get('topic', '')}**")
                    if c.get("layman"):
                        lines.append(f"  - Plain English: {c['layman']}")
                    for b in (c.get("must_know") or []):
                        lines.append(f"  - Must Know: {b}")
                    if c.get("example"):
                        ex = str(c["example"]).replace("\n", " | ")
                        lines.append(f"  - Example: {ex}")
                    if c.get("exam_trap"):
                        lines.append(f"  - Watch Out (Exam Trap): {c['exam_trap']}")
                if m.get("nice_to_know"):
                    lines.append("- **Nice to Know (Optional Depth):**")
                    for n in m["nice_to_know"]:
                        lines.append(f"  - {n.get('point', '')}: {n.get('detail', '')}")
                if m.get("flashcards"):
                    lines.append("- **Essential Flashcards (Q&A):**")
                    for fc in m["flashcards"]:
                        lines.append(f"  - Q: {fc.get('front', '')} -> A: {fc.get('back', '')}")
                lines.append("")

    return "\n".join(lines).strip() + "\n"


def _build_persona_and_prompts(ctx: Any) -> tuple[str, str]:
    short = str(ctx.manifest.get("short_name") or ctx.slug).upper()
    title = str(ctx.manifest.get("title") or ctx.slug)
    persona_cfg = ctx.manifest.get("ai_persona") or {}
    role = str(persona_cfg.get("role") or f"{title} exam coach")
    focus = str(persona_cfg.get("focus") or ctx.manifest.get("subtitle") or title)
    trap_hint = str(persona_cfg.get("distractor_hint") or "subtle architectural and syntax distinctions")

    persona = (
        f"You are an expert {role}. Ground every answer strictly in the uploaded {short} sources. "
        f"Focus on {focus}. When asked for practice questions, write realistic scenario-based certification questions "
        f"with 4 plausible choices testing {trap_hint}, give the exact answer, cite the relevant module/objective, "
        "and briefly explain why each distractor is wrong."
    )[:9500]

    prompts_note = "\n".join([
        f"# {short} Exam Question & Study Prompts",
        "",
        "Copy-paste any prompt below into the NotebookLM chat:",
        "",
        "1. **Weighted 10-Question Mock Exam:**",
        f"   > Generate 10 realistic {short} scenario-based multiple-choice questions weighted across all exam domains. Do NOT reveal the answers yet — wait for my replies, then grade me out of 100 and explain every missed distractor.",
        "",
        "2. **Domain / Objective Drill:**",
        "   > Quiz me on 5 hard questions specifically for Objective <X / e.g. Secure Unity Catalog objects or Lakeflow Spark Declarative Pipelines>. Include exact SQL, PySpark, or CLI syntax traps.",
        "",
        "3. **Exam Trap & Confusable Contrast Check:**",
        "   > List the top 10 pairs of easily confused concepts in the sources (e.g., Managed vs External, Standard vs Dedicated access mode, STREAMING TABLE vs MATERIALIZED VIEW, OPTIMIZE vs VACUUM, Repair run vs Run now) and test me with 1 trick scenario for each.",
        "",
        "4. **Code & Config Bug Hunt:**",
        "   > Give me 5 short broken SQL / PySpark / Databricks Asset Bundle (`databricks.yml`) snippets based on the uploaded sources and ask me to spot the exact bug before showing the fix.",
        "",
        "5. **Layman Intuition Check:**",
        "   > Explain <topic> in plain everyday English first, then list the exact exam rules, defaults, and limitations I must memorize.",
        "",
    ])
    return persona, prompts_note


def export_sources(ctx: Any, out_dir: Path) -> list[tuple[Path, str]]:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    exported: list[tuple[Path, str]] = []
    bp_path = out_dir / f"00-{ctx.slug}-blueprint-and-essential-notes.md"
    bp_path.write_text(_build_blueprint_markdown(ctx), encoding="utf-8")
    exported.append((bp_path, f"00 - {ctx.manifest.get('short_name', ctx.slug)} Exam Blueprint & Essential Notes"))

    for mod in (ctx.curriculum.get("modules") or []):
        fname, md, _stats = build_module_markdown(ctx, mod["id"])
        # Also append module knowledge check questions so NotebookLM has them directly
        q_list = mod.get("quiz_questions") or []
        if q_list:
            q_lines = ["\n---\n\n## Official Knowledge Check Questions\n"]
            for qi, q in enumerate(q_list, 1):
                q_lines.append(f"**Q{qi}. {q.get('question', '')}**")
                for ci, ch in enumerate(q.get("choices") or []):
                    q_lines.append(f"- {chr(65 + ci)}. {ch}")
                if q.get("explanation"):
                    q_lines.append(f"- _Explanation:_ {q['explanation']}")
                q_lines.append("")
            md = md + "\n".join(q_lines)
        dest = out_dir / fname
        dest.write_text(md, encoding="utf-8")
        exported.append((dest, f"{int(mod.get('index') or 0):02d} - {mod.get('title', mod['id'])}"))

    return exported


def _run_nlm(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(cmd, text=True, capture_output=True)
    if check and res.returncode != 0:
        detail = (res.stderr or res.stdout or "").strip()
        raise RuntimeError(f"Command failed ({' '.join(cmd)}): {detail}")
    return res


def main() -> int:
    _assert_local_only()

    parser = argparse.ArgumentParser(description="Export a Study Hub subject and push all sources to local NotebookLM CLI.")
    parser.add_argument("slug", nargs="?", default="dp-750", help="Subject slug (default: dp-750)")
    parser.add_argument("--title", default="", help="Notebook title when creating a new notebook")
    parser.add_argument("--notebook-id", default="", help="Existing NotebookLM notebook ID (skip creating a new notebook)")
    parser.add_argument("--out-dir", default="", help="Directory for exported .md files (default: /tmp/study-hub-nlm-<slug>)")
    parser.add_argument("--export-only", action="store_true", help="Only export clean Markdown files without calling notebooklm CLI")
    parser.add_argument("--skip-configure", action="store_true", help="Skip setting persona and prompt note")
    args = parser.parse_args()

    registry = SubjectRegistry()
    registry.load_all()
    ctx = registry.require(args.slug)

    out_dir = Path(args.out_dir) if args.out_dir else Path(f"/tmp/study-hub-nlm-{ctx.slug}")
    exported = export_sources(ctx, out_dir)
    print(f"Exported {len(exported)} Markdown source files to {out_dir}")

    if args.export_only:
        return 0

    nlm_bin = shutil.which("notebooklm")
    if not nlm_bin:
        print("Error: `notebooklm` CLI not found. Install with: pip install \"notebooklm-py[browser]\" && notebooklm login", file=sys.stderr)
        return 1

    nb_id = args.notebook_id.strip()
    if not nb_id:
        nb_title = args.title.strip() or f"{ctx.manifest.get('short_name', ctx.slug).upper()} Study Hub — Complete Exam Prep"
        print(f"Creating NotebookLM notebook: {nb_title!r}")
        res = _run_nlm([nlm_bin, "create", nb_title, "--json"])
        try:
            payload = json.loads(res.stdout)
            nb_id = str(payload.get("id") or payload.get("notebook", {}).get("id") or "").strip()
        except json.JSONDecodeError:
            nb_id = ""
        if not nb_id:
            raise RuntimeError(f"Could not parse notebook ID from `notebooklm create`: {res.stdout!r}")

    _run_nlm([nlm_bin, "use", nb_id])
    print(f"Active NotebookLM notebook: {nb_id}")

    for idx, (path, src_title) in enumerate(exported, 1):
        print(f"[{idx}/{len(exported)}] Adding source: {src_title} ({path.stat().st_size:,} bytes)")
        _run_nlm([nlm_bin, "source", "add", str(path), "-n", nb_id, "--type", "file", "--title", src_title, "--timeout", "90"])

    if not args.skip_configure:
        persona, prompts_note = _build_persona_and_prompts(ctx)
        print("Configuring exam coach persona...")
        _run_nlm([nlm_bin, "configure", "-n", nb_id, "--persona", persona, "--response-length", "longer"])
        print("Creating pinned exam prompts note...")
        short = str(ctx.manifest.get("short_name") or ctx.slug).upper()
        _run_nlm([nlm_bin, "note", "create", prompts_note, "-n", nb_id, "-t", f"{short} Exam Question & Study Prompts"])

    print(f"\nDone! Open in NotebookLM: https://notebooklm.google.com/notebook/{nb_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
