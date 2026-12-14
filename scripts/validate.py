#!/usr/bin/env python3
"""Zero-dependency repository validator for Study Hub (CI + local pre-flight).

Checks:
1. Python syntax compilation across server.py, core/backend/, scripts/, tests/
2. JS syntax via `node --check` across core/web/js/ and launcher/ (unless --skip-node)
3. Acyclic ES module import graph under core/web/js/
4. CSS brace balance across core/web/styles.css and launcher/launcher.css
5. Zero-emoji policy across code, scripts, tests, workflows, and docs
6. Secret-leak & ignore guard across tracked/source files
7. Subject schema validity (subject.json, curriculum.json, optional study_notes.json)
"""

from __future__ import annotations

import argparse
import json
import py_compile
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Iterable

REPO_DIR = Path(__file__).resolve().parent.parent

EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
STATIC_IMPORT_RE = re.compile(
    r"""^\s*(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]""",
    re.MULTILINE,
)

SECRET_PATTERNS = (
    ("Google/Gemini API key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("Google OAuth client secret", re.compile(r"GOCSPX-[0-9A-Za-z_-]{16,}")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
)

TEXT_SUFFIXES = {
    ".py", ".js", ".css", ".html", ".json", ".md", ".sh", ".yml", ".yaml", ".txt", ".example",
}

EXCLUDED_SECRET_FILES = {
    "core/data/config.json",
    "core/data/gcal.json",
    "core/data/usage.json",
    "core/data/conversations.json",
}


def _iter_repo_files(include_subjects_data: bool = False) -> Iterable[Path]:
    skip_dirs = {".git", "__pycache__", ".pytest_cache", "vendor", "node_modules", "local-data"}
    for path in sorted(REPO_DIR.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(REPO_DIR)
        if any(part in skip_dirs for part in rel.parts):
            continue
        if rel.name.startswith(".env") and rel.name != ".env.example":
            continue
        if rel.as_posix() in EXCLUDED_SECRET_FILES:
            continue
        if len(rel.parts) == 4 and rel.parts[0] == "subjects" and rel.parts[2] == "data" and rel.parts[3] == "progress.json":
            continue
        if not include_subjects_data and rel.parts[0] == "subjects" and rel.suffix == ".json":
            continue
        yield path


def check_python_syntax() -> list[str]:
    errors: list[str] = []
    targets: list[Path] = [REPO_DIR / "server.py"]
    for sub in ("core/backend", "scripts", "tests"):
        d = REPO_DIR / sub
        if d.is_dir():
            targets.extend(sorted(p for p in d.rglob("*.py") if "__pycache__" not in p.parts))
    for path in targets:
        if not path.is_file():
            continue
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(f"py_compile failed for {path.relative_to(REPO_DIR)}: {exc.msg}")
    return errors


def check_js_syntax(skip_node: bool = False) -> tuple[list[str], str]:
    js_files: list[Path] = []
    for sub in ("core/web/js", "launcher"):
        d = REPO_DIR / sub
        if d.is_dir():
            js_files.extend(sorted(d.rglob("*.js")))
    if skip_node:
        return [], f"skipped ({len(js_files)} files)"
    node_bin = shutil.which("node")
    if not node_bin:
        return ["`node` binary not found in PATH (pass --skip-node to skip JS syntax check)"], "missing"
    errors: list[str] = []
    for js in js_files:
        res = subprocess.run([node_bin, "--check", str(js)], capture_output=True, text=True, check=False)
        if res.returncode != 0:
            err = (res.stderr or res.stdout).strip()
            errors.append(f"node --check failed for {js.relative_to(REPO_DIR)}: {err}")
    return errors, f"{len(js_files)} files ok"


def check_es_module_cycles() -> tuple[list[str], int]:
    js_root = REPO_DIR / "core" / "web" / "js"
    graph: dict[Path, list[Path]] = {}
    for path in sorted(js_root.rglob("*.js")):
        resolved = path.resolve()
        deps: list[Path] = []
        txt = path.read_text(encoding="utf-8")
        for match in STATIC_IMPORT_RE.finditer(txt):
            spec = match.group(1)
            if not spec.startswith("."):
                continue
            target = (path.parent / spec).resolve()
            if target.is_file():
                deps.append(target)
        graph[resolved] = deps

    state: dict[Path, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[Path] = []
    errors: list[str] = []

    def dfs(node: Path) -> None:
        state[node] = 1
        stack.append(node)
        for dep in graph.get(node, ()):
            st = state.get(dep, 0)
            if st == 1:
                idx = stack.index(dep)
                cycle = " -> ".join(str(p.relative_to(REPO_DIR)) for p in [*stack[idx:], dep])
                errors.append(f"ES module import cycle: {cycle}")
            elif st == 0:
                dfs(dep)
        stack.pop()
        state[node] = 2

    for mod in graph:
        if state.get(mod, 0) == 0:
            dfs(mod)

    return errors, len(graph)


def _strip_css_comments_and_strings(css: str) -> str:
    out: list[str] = []
    i, n = 0, len(css)
    while i < n:
        ch = css[i]
        if ch == "/" and i + 1 < n and css[i + 1] == "*":
            end = css.find("*/", i + 2)
            i = n if end == -1 else end + 2
        elif ch in ('"', "'"):
            quote = ch
            i += 1
            while i < n:
                if css[i] == "\\":
                    i += 2
                    continue
                if css[i] == quote:
                    i += 1
                    break
                i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def check_css_braces() -> list[str]:
    errors: list[str] = []
    for rel in ("core/web/styles.css", "launcher/launcher.css"):
        path = REPO_DIR / rel
        if not path.is_file():
            errors.append(f"Missing CSS file: {rel}")
            continue
        cleaned = _strip_css_comments_and_strings(path.read_text(encoding="utf-8"))
        depth = 0
        for ch in cleaned:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth < 0:
                    errors.append(f"Unmatched '}}' in {rel}")
                    break
        if depth > 0:
            errors.append(f"Unclosed '{{' (depth={depth}) in {rel}")
    return errors


def check_zero_emojis() -> list[str]:
    errors: list[str] = []
    roots = ("core", "launcher", "scripts", "tests", "deploy", ".github", ".agents", "README.md", "AGENTS.md")
    skip_dirs = {"vendor", "__pycache__", ".pytest_cache"}
    files: list[Path] = []
    for name in roots:
        p = REPO_DIR / name
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and not any(part in skip_dirs for part in child.relative_to(REPO_DIR).parts):
                    files.append(child)
    for path in files:
        if path.suffix not in TEXT_SUFFIXES and path.name not in ("Dockerfile", "Makefile"):
            continue
        if path.relative_to(REPO_DIR).as_posix() == "scripts/validate.py":
            continue
        txt = path.read_text(encoding="utf-8", errors="ignore")
        if m := EMOJI_RE.search(txt):
            errors.append(f"Emoji detected in {path.relative_to(REPO_DIR)}: {repr(m.group(0))}")
    return errors


def check_secrets_and_ignores() -> list[str]:
    errors: list[str] = []
    required_ignores = ("core/data/config.json", "core/data/gcal.json", "subjects/*/data/progress.json")
    for ig_name in (".gitignore", ".dockerignore"):
        ig_path = REPO_DIR / ig_name
        if not ig_path.is_file():
            errors.append(f"Missing ignore file: {ig_name}")
            continue
        ig_txt = ig_path.read_text(encoding="utf-8")
        for req in required_ignores:
            if req not in ig_txt:
                errors.append(f"{ig_name} is missing required ignore pattern: {req}")

    for path in _iter_repo_files(include_subjects_data=True):
        if path.suffix not in TEXT_SUFFIXES and path.name not in ("Dockerfile", "Makefile", ".env.example"):
            continue
        if path.relative_to(REPO_DIR).as_posix() == "scripts/validate.py":
            continue
        txt = path.read_text(encoding="utf-8", errors="ignore")
        for label, pat in SECRET_PATTERNS:
            if pat.search(txt):
                errors.append(f"Potential {label} found in {path.relative_to(REPO_DIR)}")
    return errors


def check_subjects_schema() -> tuple[list[str], int]:
    errors: list[str] = []
    subjects_dir = REPO_DIR / "subjects"
    if not subjects_dir.is_dir():
        return ["Missing subjects/ directory"], 0

    count = 0
    for sub_dir in sorted(subjects_dir.iterdir()):
        if not sub_dir.is_dir() or sub_dir.name.startswith((".", "_")):
            continue
        manifest_path = sub_dir / "subject.json"
        if not manifest_path.is_file():
            continue
        count += 1
        rel_sub = sub_dir.relative_to(REPO_DIR)

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            errors.append(f"{rel_sub}/subject.json invalid JSON: {exc}")
            continue

        if manifest.get("slug") != sub_dir.name:
            errors.append(f"{rel_sub}/subject.json slug={manifest.get('slug')!r} does not match folder {sub_dir.name!r}")
        if not str(manifest.get("title") or "").strip():
            errors.append(f"{rel_sub}/subject.json missing non-empty title")
        accent = str(manifest.get("accent") or "")
        if not HEX_COLOR_RE.match(accent):
            errors.append(f"{rel_sub}/subject.json invalid hex accent {accent!r}")

        cur_path = sub_dir / "data" / "curriculum.json"
        if not cur_path.is_file():
            errors.append(f"{rel_sub}/data/curriculum.json is missing")
            continue
        try:
            cur = json.loads(cur_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            errors.append(f"{rel_sub}/data/curriculum.json invalid JSON: {exc}")
            continue

        for key in ("domains", "objectives", "learning_paths", "modules"):
            if not isinstance(cur.get(key), list):
                errors.append(f"{rel_sub}/data/curriculum.json field {key!r} must be a list")

        seen_mods: set[str] = set()
        seen_units: set[str] = set()
        for mod in (cur.get("modules") or []):
            mid = str(mod.get("id") or "").strip()
            if not mid:
                errors.append(f"{rel_sub}/data/curriculum.json contains a module without id")
            elif mid in seen_mods:
                errors.append(f"{rel_sub}/data/curriculum.json duplicate module id {mid!r}")
            else:
                seen_mods.add(mid)
            for unit in (mod.get("units") or []):
                uid = str(unit.get("id") or "").strip()
                if not uid:
                    errors.append(f"{rel_sub}/data/curriculum.json module {mid!r} contains a unit without id")
                elif uid in seen_units:
                    errors.append(f"{rel_sub}/data/curriculum.json duplicate unit id {uid!r}")
                else:
                    seen_units.add(uid)

        notes_path = sub_dir / "data" / "study_notes.json"
        if notes_path.is_file():
            try:
                notes = json.loads(notes_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError) as exc:
                errors.append(f"{rel_sub}/data/study_notes.json invalid JSON: {exc}")
                continue
            if not isinstance(notes.get("paths"), list):
                errors.append(f"{rel_sub}/data/study_notes.json 'paths' must be a list")
                continue
            for p_idx, lp in enumerate(notes["paths"]):
                if not isinstance(lp.get("modules"), list):
                    errors.append(f"{rel_sub}/data/study_notes.json paths[{p_idx}] 'modules' must be a list")
                    continue
                for m_idx, nm in enumerate(lp["modules"]):
                    if not str(nm.get("title") or "").strip():
                        errors.append(f"{rel_sub}/data/study_notes.json paths[{p_idx}].modules[{m_idx}] missing title")
                    if "diagram" in nm and nm["diagram"] is not None:
                        diag = nm["diagram"]
                        if isinstance(diag, dict):
                            if not str(diag.get("code") or "").strip():
                                errors.append(f"{rel_sub}/data/study_notes.json paths[{p_idx}].modules[{m_idx}] diagram missing code")
                        elif isinstance(diag, str) and not diag.strip():
                            errors.append(f"{rel_sub}/data/study_notes.json paths[{p_idx}].modules[{m_idx}] empty diagram")

    return errors, count


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Study Hub code, assets, hygiene, and schemas.")
    parser.add_argument("--skip-node", action="store_true", help="Skip `node --check` (useful in Python-only build stages)")
    args = parser.parse_args()

    all_errors: list[str] = []

    py_errs = check_python_syntax()
    all_errors.extend(py_errs)
    print(f"[check] python syntax: {'OK' if not py_errs else f'{len(py_errs)} error(s)'}")

    js_errs, js_note = check_js_syntax(skip_node=args.skip_node)
    all_errors.extend(js_errs)
    print(f"[check] js syntax: {js_note if not js_errs else f'{len(js_errs)} error(s)'}")

    cycle_errs, mod_count = check_es_module_cycles()
    all_errors.extend(cycle_errs)
    print(f"[check] es module graph ({mod_count} modules): {'OK (acyclic)' if not cycle_errs else f'{len(cycle_errs)} cycle(s)'}")

    css_errs = check_css_braces()
    all_errors.extend(css_errs)
    print(f"[check] css braces: {'OK' if not css_errs else f'{len(css_errs)} error(s)'}")

    emoji_errs = check_zero_emojis()
    all_errors.extend(emoji_errs)
    print(f"[check] zero-emoji policy: {'OK' if not emoji_errs else f'{len(emoji_errs)} violation(s)'}")

    sec_errs = check_secrets_and_ignores()
    all_errors.extend(sec_errs)
    print(f"[check] secrets & ignore guard: {'OK' if not sec_errs else f'{len(sec_errs)} issue(s)'}")

    sub_errs, sub_count = check_subjects_schema()
    all_errors.extend(sub_errs)
    print(f"[check] subject schemas ({sub_count} subjects): {'OK' if not sub_errs else f'{len(sub_errs)} error(s)'}")

    if all_errors:
        print("\nValidation FAILED:")
        for err in all_errors:
            print(f"  - {err}")
        return 1

    print("\nAll Study Hub validation checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
