"""Reusable NotebookLM Source Pack builder (clean Markdown & course ZIP bundles from any Study Hub workspace)."""

from __future__ import annotations

import html as html_lib
import io
import re
import zipfile
from http import HTTPStatus
from typing import Any

from core.backend.config import ApiError


def _slug(text: str, max_len: int = 44) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return (s[:max_len].strip("-")) or "source"


def _html_to_md(raw_html: str) -> str:
    """Convert cleaned curriculum HTML into crisp NotebookLM-friendly Markdown while preserving LaTeX."""
    if not raw_html or not raw_html.strip():
        return ""
    s = raw_html
    s = re.sub(r"<(script|style|noscript)[^>]*>[\s\S]*?</\1>", " ", s, flags=re.I)
    s = re.sub(r"<pre[^>]*><code[^>]*>([\s\S]*?)</code></pre>", lambda m: f"\n```\n{html_lib.unescape(m.group(1)).strip()}\n```\n", s, flags=re.I)
    s = re.sub(r"<code[^>]*>([\s\S]*?)</code>", lambda m: f"`{html_lib.unescape(m.group(1)).strip()}`", s, flags=re.I)
    s = re.sub(r"<h([1-4])[^>]*>([\s\S]*?)</h\1>", lambda m: f"\n{'#' * min(5, int(m.group(1)) + 1)} {_strip_inline(m.group(2))}\n", s, flags=re.I)
    s = re.sub(r"<li[^>]*>([\s\S]*?)</li>", lambda m: f"\n- {_strip_inline(m.group(1))}", s, flags=re.I)
    s = re.sub(r"<(?:p|div|tr|br)\b[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"</(?:p|div|table|ul|ol)>", "\n", s, flags=re.I)
    s = re.sub(r"<(?:td|th)[^>]*>", " | ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html_lib.unescape(s)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.splitlines()]
    out = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def _strip_inline(raw: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", raw or ""))).strip()


def _format_transcript_cues(cues: list[dict[str, Any]], raw_text: str = "") -> str:
    """Group short caption cues into clean timestamped paragraphs (~7 cues each) ideal for NotebookLM."""
    if not cues:
        return (raw_text or "").strip()
    paras: list[str] = []
    buf: list[str] = []
    start_ts = ""
    for cue in cues:
        txt = str(cue.get("text") or "").strip()
        if not txt:
            continue
        if not buf:
            start_ts = str(cue.get("ts_label") or "").strip()
        buf.append(txt)
        if len(buf) >= 7 or (len(buf) >= 4 and txt.endswith((".", "?", "!"))):
            prefix = f"[{start_ts}] " if start_ts else ""
            paras.append(prefix + " ".join(buf))
            buf = []
    if buf:
        prefix = f"[{start_ts}] " if start_ts else ""
        paras.append(prefix + " ".join(buf))
    return "\n\n".join(paras)


def _render_video_md(v: dict[str, Any], idx: int) -> str:
    title = str(v.get("title") or f"Lecture Video {idx}").strip()
    cues = v.get("transcript_cues") or []
    t_text = _format_transcript_cues(cues, str(v.get("transcript_text") or ""))
    lines = [f"#### Video {idx}: {title}"]
    if v.get("youtube_url"):
        lines.append(f"Source video: {v['youtube_url']}")
    elif v.get("mp4_url"):
        lines.append(f"Source video: {v['mp4_url']}")
    if t_text:
        lines.append("")
        lines.append(t_text)
    else:
        lines.append("\n_(No transcript available for this video.)_")
    return "\n".join(lines)


def _render_slide_md(sl: dict[str, Any]) -> str:
    label = str(sl.get("label") or sl.get("filename") or "Lecture Slides").strip()
    pages = sl.get("pages") or []
    lines = [f"#### Slides: {label} ({len(pages)} pages)"]
    for pg in pages:
        pg_txt = str(pg.get("text") or "").strip()
        if pg_txt:
            lines.append(f"- **Slide {pg.get('page')}:** {re.sub(r'\\s+', ' ', pg_txt)}")
    return "\n".join(lines)


def _render_problem_md(p: dict[str, Any], idx: int) -> str:
    title = str(p.get("title") or f"Problem {idx}").strip()
    lines = [f"#### Practice Problem {idx}: {title}"]
    if stem := _html_to_md(p.get("prompt_html") or ""):
        lines.append(stem)
    if choices := (p.get("choices") or []):
        for ci, ch in enumerate(choices):
            lines.append(f"  - {chr(65 + ci)}. {_strip_inline(str(ch))}")
    for pt in (p.get("parts") or []):
        lbl = str(pt.get("label") or f"Part {pt.get('part_index', '')}").strip()
        pt_prompt = _html_to_md(pt.get("prompt") or "")
        if lbl or pt_prompt:
            lines.append(f"- **{lbl}**: {pt_prompt}".strip())
        for ci, ch in enumerate(pt.get("choices") or []):
            lines.append(f"  - {chr(65 + ci)}. {_strip_inline(str(ch))}")
    if sol := _html_to_md(p.get("solution_html") or ""):
        lines.append(f"\n**Solution:** {sol}")
    return "\n".join(lines)


def _render_unit_sections(unit: dict[str, Any]) -> tuple[str, dict[str, int]]:
    stats = {"units": 1, "videos": 0, "transcript_cues": 0, "slides": 0, "problems": 0}
    parts: list[str] = [f"## Unit {unit.get('index', '')}: {unit.get('title', 'Unit')}"]
    secs = unit.get("sections") or []

    if secs:
        for si, sec in enumerate(secs, 1):
            if sec_title := str(sec.get("title") or "").strip():
                parts.append(f"### {sec_title}")
            for vi, v in enumerate(sec.get("videos") or [], 1):
                stats["videos"] += 1
                stats["transcript_cues"] += len(v.get("transcript_cues") or [])
                parts.append(_render_video_md(v, vi))
            for sl in (sec.get("slides") or []):
                stats["slides"] += len(sl.get("pages") or [])
                parts.append(_render_slide_md(sl))
            if md_body := _html_to_md(sec.get("html") or ""):
                parts.append(md_body)
            for pi, p in enumerate(sec.get("problems") or [], 1):
                stats["problems"] += 1
                parts.append(_render_problem_md(p, pi))
    else:
        for vi, v in enumerate(unit.get("videos") or [], 1):
            stats["videos"] += 1
            stats["transcript_cues"] += len(v.get("transcript_cues") or [])
            parts.append(_render_video_md(v, vi))
        for sl in (unit.get("slides") or []):
            stats["slides"] += len(sl.get("pages") or [])
            parts.append(_render_slide_md(sl))
        if md_body := _html_to_md(unit.get("html") or ""):
            parts.append(md_body)
        for pi, p in enumerate(unit.get("problems") or [], 1):
            stats["problems"] += 1
            parts.append(_render_problem_md(p, pi))

    return "\n\n".join(p for p in parts if p.strip()), stats


def _count_words(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def _find_module(curriculum: dict[str, Any], mod_id: str) -> dict[str, Any]:
    mod = next((m for m in (curriculum.get("modules") or []) if m.get("id") == mod_id), None)
    if not mod:
        raise ApiError(HTTPStatus.NOT_FOUND, f"module not found: {mod_id}")
    return mod


def _find_unit(curriculum: dict[str, Any], module_id: str, unit_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    mods = [m for m in (curriculum.get("modules") or []) if not module_id or m.get("id") == module_id]
    for m in mods:
        for u in (m.get("units") or []):
            if u.get("id") == unit_id:
                return m, u
    raise ApiError(HTTPStatus.NOT_FOUND, f"unit not found: {unit_id}")


def build_unit_markdown(ctx: Any, module_id: str, unit_id: str) -> tuple[str, str, dict[str, Any]]:
    mod, unit = _find_unit(ctx.curriculum, module_id, unit_id)
    course_title = str(ctx.manifest.get("title") or ctx.slug)
    body, st = _render_unit_sections(unit)
    header = (
        f"# {course_title} — {mod['title']} (Unit {unit['index']}: {unit['title']})\n\n"
        f"_Source pack formatted for Google NotebookLM · Workspace: `{ctx.slug}`_\n"
    )
    md = header + "\n" + body + "\n"
    st["words"] = _count_words(md)
    st["chars"] = len(md)
    fname = f"{ctx.slug}-m{int(mod.get('index') or 0):02d}-u{int(unit.get('index') or 0):02d}-{_slug(unit['title'], 32)}.md"
    return fname, md, st


def build_module_markdown(ctx: Any, module_id: str) -> tuple[str, str, dict[str, Any]]:
    mod = _find_module(ctx.curriculum, module_id)
    course_title = str(ctx.manifest.get("title") or ctx.slug)
    blocks = [
        f"# {course_title} — Module {int(mod.get('index') or 0):02d}: {mod['title']}",
        f"_Source pack formatted for Google NotebookLM · Workspace: `{ctx.slug}` · {len(mod.get('units') or [])} lessons_",
    ]
    totals = {"units": 0, "videos": 0, "transcript_cues": 0, "slides": 0, "problems": 0}
    for u in (mod.get("units") or []):
        body, st = _render_unit_sections(u)
        blocks.append(body)
        for k in totals:
            totals[k] += st[k]
    md = "\n\n---\n\n".join(blocks) + "\n"
    totals["words"] = _count_words(md)
    totals["chars"] = len(md)
    fname = f"{ctx.slug}-m{int(mod.get('index') or 0):02d}-{_slug(mod['title'], 36)}.md"
    return fname, md, totals


def build_video_markdown(ctx: Any, module_id: str, unit_id: str, video_title: str = "", video_idx: int = 0) -> tuple[str, str, dict[str, Any]]:
    mod, unit = _find_unit(ctx.curriculum, module_id, unit_id)
    all_vids = [
        *(v for sec in (unit.get("sections") or []) for v in (sec.get("videos") or [])),
        *(unit.get("videos") or []),
    ]
    chosen = None
    if video_title:
        chosen = next((v for v in all_vids if str(v.get("title") or "").strip().lower() == video_title.strip().lower()), None)
    if chosen is None and 0 <= video_idx < len(all_vids):
        chosen = all_vids[video_idx]
    if chosen is None:
        raise ApiError(HTTPStatus.NOT_FOUND, "video not found in unit")
    course_title = str(ctx.manifest.get("title") or ctx.slug)
    vtitle = str(chosen.get("title") or "lecture video").strip()
    md = (
        f"# {course_title} — {mod['title']} · {unit['title']}\n\n"
        f"_Single-video transcript source pack for Google NotebookLM · Workspace: `{ctx.slug}`_\n\n"
        f"{_render_video_md(chosen, video_idx + 1)}\n"
    )
    stats = {
        "units": 1,
        "videos": 1,
        "transcript_cues": len(chosen.get("transcript_cues") or []),
        "slides": 0,
        "problems": 0,
        "words": _count_words(md),
        "chars": len(md),
    }
    fname = f"{ctx.slug}-vid-{_slug(vtitle, 36)}.md"
    return fname, md, stats


def build_course_zip(ctx: Any) -> tuple[str, bytes, dict[str, Any]]:
    modules = ctx.curriculum.get("modules") or []
    course_title = str(ctx.manifest.get("title") or ctx.slug)
    totals = {"modules": 0, "units": 0, "videos": 0, "transcript_cues": 0, "slides": 0, "problems": 0, "words": 0}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        readme = (
            f"NotebookLM Source Pack — {course_title}\n"
            f"{'=' * 56}\n\n"
            "How to import into Google NotebookLM (https://notebooklm.google.com/):\n"
            "1. Unzip this folder.\n"
            "2. Create a new notebook at https://notebooklm.google.com/.\n"
            "3. Drag and drop all .md files from this folder into Sources.\n"
            "   (Each module is packaged as 1 clean Markdown file with timestamped\n"
            "    video transcripts, slide text, formulas, and practice problems.)\n"
            "4. Generate Audio Overviews (podcasts), Study Guides, Mind Maps, or\n"
            "   cross-lecture Q&A across the entire course!\n"
        )
        zf.writestr("00-HOW-TO-IMPORT-TO-NOTEBOOKLM.txt", readme)
        for m in modules:
            fname, md, st = build_module_markdown(ctx, m["id"])
            zf.writestr(fname, md.encode("utf-8"))
            totals["modules"] += 1
            for k in ("units", "videos", "transcript_cues", "slides", "problems", "words"):
                totals[k] += int(st.get(k) or 0)
    return f"{ctx.slug}-notebooklm-pack.zip", buf.getvalue(), totals
