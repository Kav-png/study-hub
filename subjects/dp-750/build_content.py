#!/usr/bin/env python3
"""Build structured curriculum JSON (with pre-rendered HTML, cross-links,
extracted Knowledge Check questions, and tailored Gemini prompts) from the
scraped DP-750 Markdown files in ../dp750-scraper/output/.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
SCRAPER_OUT = APP_DIR.parent.parent.parent / "dp750-scraper" / "output"
SCRAPER_PROGRESS = APP_DIR.parent.parent.parent / "dp750-scraper" / "progress.json"
DATA_DIR = APP_DIR / "data"
CURRICULUM_PATH = DATA_DIR / "curriculum.json"


# Official DP-750 Exam Domains (midpoint weights sum to 100%)
EXAM_DOMAINS = [
    {
        "id": "domain-1",
        "code": "d1",
        "title": "Set up and configure an Azure Databricks environment",
        "weight_label": "15–20%",
        "weight_min": 15,
        "weight_max": 20,
        "weight": 17.5,
        "icon": "cpu",
        "lp_slug": "set-up-and-configure-an-azure-databricks-environment",
    },
    {
        "id": "domain-2",
        "code": "d2",
        "title": "Secure and govern Unity Catalog objects",
        "weight_label": "15–20%",
        "weight_min": 15,
        "weight_max": 20,
        "weight": 17.5,
        "icon": "shield",
        "lp_slug": "secure-and-govern-unity-catalog-objects-in-azure-databricks",
    },
    {
        "id": "domain-3",
        "code": "d3",
        "title": "Prepare and process data",
        "weight_label": "30–35%",
        "weight_min": 30,
        "weight_max": 35,
        "weight": 32.5,
        "icon": "database",
        "lp_slug": "prepare-and-process-data-with-azure-databricks",
    },
    {
        "id": "domain-4",
        "code": "d4",
        "title": "Deploy and maintain data pipelines and workloads",
        "weight_label": "30–35%",
        "weight_min": 30,
        "weight_max": 35,
        "weight": 32.5,
        "icon": "rocket",
        "lp_slug": "deploy-and-maintain-data-pipelines-and-workloads-with-azure-databricks",
    },
]

# Exact cross-link mapping between official Skills Measured sub-objective titles
# and the scraped module slugs (in order).
OBJECTIVE_TO_MODULES: dict[str, list[str]] = {
    "Select and configure compute in a workspace": [
        "select-and-configure-compute",
        "explore-azure-databricks",
        "understand-azure-databricks-architecture",
    ],
    "Create and organize objects in Unity Catalog": [
        "create-and-organize-objects-in-unity-catalog",
        "understand-azure-databricks-architecture",
        "understand-azure-databricks-integrations",
    ],
    "Secure Unity Catalog objects": ["secure-unity-catalog-objects"],
    "Govern Unity Catalog objects": ["govern-unity-catalog-objects"],
    "Design and implement data modeling in Unity Catalog": [
        "design-implement-data-modeling-unity-catalog",
    ],
    "Ingest data into Unity Catalog": ["ingest-data-into-unity-catalog"],
    "Cleanse, transform, and load data into Unity Catalog": [
        "cleanse-transform-load-data-into-unity-catalog",
    ],
    "Implement and manage data quality constraints in Unity Catalog": [
        "implement-manage-data-quality-constraints-unity-catalog",
    ],
    "Design and implement data pipelines": ["design-implement-data-pipelines"],
    "Implement Lakeflow Jobs": ["implement-lakeflow-jobs"],
    "Implement development lifecycle processes in Azure Databricks": [
        "implement-development-lifecycle-processes-in-azure-databricks",
    ],
    "Monitor, troubleshoot, and optimize workloads in Azure Databricks": [
        "monitor-troubleshoot-optimize-workloads-azure-databricks",
    ],
}

MODULE_ICONS = [
    "compass", "server", "plug", "cpu", "folder-tree",
    "lock", "scroll-text", "layers", "download", "filter",
    "check-circle-2", "workflow", "clock", "git-branch", "activity",
]


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return s or "section"


# ---------------------------------------------------------------------------
# Clean, Self-Contained Markdown -> Notion-Styled HTML Renderer
# ---------------------------------------------------------------------------


def _render_inline(text: str) -> str:
    """Render inline Markdown (code spans, images, links, bold, italic) safely."""
    placeholders: list[str] = []

    def stash(html_snippet: str) -> str:
        key = f"\x00PH{len(placeholders)}\x00"
        placeholders.append(html_snippet)
        return key

    # 1. Inline code spans first so inner chars are untouched
    def repl_code(m: re.Match[str]) -> str:
        return stash(f"<code>{html.escape(m.group(1))}</code>")

    text = re.sub(r"`([^`\n]+)`", repl_code, text)

    # 2. Images: ![alt](src)
    def repl_img(m: re.Match[str]) -> str:
        alt = html.escape(m.group(1), quote=True)
        src = m.group(2).strip()
        if src.startswith("images/"):
            src = "/" + src
        src_esc = html.escape(src, quote=True)
        cap = f'<figcaption>{alt}</figcaption>' if alt else ""
        return stash(
            f'<figure class="md-figure">'
            f'<img src="{src_esc}" alt="{alt}" loading="lazy" class="zoomable-img" />'
            f"{cap}</figure>"
        )

    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", repl_img, text)

    # 3. Links: [label](url)
    def repl_link(m: re.Match[str]) -> str:
        label = _render_inline_basic(m.group(1))
        url = m.group(2).strip()
        if url.startswith(("http://", "https://")):
            return stash(
                f'<a href="{html.escape(url, quote=True)}" target="_blank" '
                f'rel="noopener noreferrer" class="ext-link">{label}</a>'
            )
        return stash(f'<a href="{html.escape(url, quote=True)}">{label}</a>')

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", repl_link, text)

    # 4. Auto-link bare URLs
    def repl_bare_url(m: re.Match[str]) -> str:
        url = m.group(0).rstrip(".,;:")
        tail = m.group(0)[len(url):]
        esc = html.escape(url, quote=True)
        return stash(
            f'<a href="{esc}" target="_blank" rel="noopener noreferrer" class="ext-link">{esc}</a>'
        ) + html.escape(tail)

    text = re.sub(r"https?://[^\s<>()]+", repl_bare_url, text)

    # 5. Escape remaining raw HTML and apply bold/italic
    text = _render_inline_basic(text)

    # 6. Restore stashed HTML tokens (may be nested once)
    for _ in range(2):
        for i, snippet in enumerate(placeholders):
            text = text.replace(f"\x00PH{i}\x00", snippet)
    return text


def _render_inline_basic(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"__(.+?)__", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"(?<!\w)_([^_\n]+)_(?!\w)", r"<em>\1</em>", escaped)
    return escaped


def _is_table_sep(line: str) -> bool:
    s = line.strip()
    if "|" not in s:
        return False
    cells = [c.strip() for c in s.strip("|").split("|")]
    return len(cells) >= 2 and all(re.match(r"^:?-{2,}:?$", c) for c in cells)


def _split_table_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def markdown_to_html(md: str, id_prefix: str = "") -> tuple[str, list[dict[str, Any]]]:
    """Convert Markdown to clean Notion-flavored HTML and return (html, toc_headings)."""
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    headings: list[dict[str, Any]] = []
    seen_ids: dict[str, int] = {}
    i = 0
    n = len(lines)

    def make_id(text: str) -> str:
        base = f"{id_prefix}-{slugify(text)}" if id_prefix else slugify(text)
        count = seen_ids.get(base, 0)
        seen_ids[base] = count + 1
        return base if count == 0 else f"{base}-{count}"

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Blank line
        if not stripped:
            i += 1
            continue

        # Fenced code block
        fence_match = re.match(r"^(\s*)(```|~~~)\s*([a-zA-Z0-9_+#.-]*)\s*$", line)
        if fence_match:
            fence = fence_match.group(2)
            lang = fence_match.group(3) or "text"
            code_lines: list[str] = []
            i += 1
            while i < n and not re.match(rf"^\s*{re.escape(fence)}\s*$", lines[i]):
                code_lines.append(lines[i])
                i += 1
            i += 1  # consume closing fence
            code_body = html.escape("\n".join(code_lines))
            lang_esc = html.escape(lang)
            out.append(
                f'<div class="code-block">'
                f'<div class="code-block-header">'
                f'<span class="code-lang">{lang_esc}</span>'
                f'<button type="button" class="copy-code-btn" data-copy-code>Copy</button>'
                f'</div>'
                f'<pre><code class="language-{lang_esc}">{code_body}</code></pre>'
                f'</div>'
            )
            continue

        # Horizontal rule
        if re.match(r"^(\-{3,}|\*{3,}|_{3,})$", stripped):
            out.append('<hr class="md-hr" />')
            i += 1
            continue

        # ATX Heading
        h_match = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", stripped)
        if h_match:
            level = len(h_match.group(1))
            raw_title = h_match.group(2).strip()
            # Filter noisy "Next unit: ..." footer headings left in Unit 1
            if raw_title.lower().startswith("next unit:"):
                i += 1
                continue
            hid = make_id(raw_title)
            headings.append({"level": level, "title": raw_title, "id": hid})
            out.append(f'<h{level} id="{hid}" class="md-h{level}">{_render_inline(raw_title)}</h{level}>')
            i += 1
            continue

        # Blockquote / Notion Callout
        if stripped.startswith(">"):
            bq_lines: list[str] = []
            while i < n and (lines[i].strip().startswith(">") or (lines[i].strip() == "" and i + 1 < n and lines[i + 1].strip().startswith(">"))):
                cur = lines[i].strip()
                if cur.startswith(">"):
                    bq_lines.append(re.sub(r"^>\s?", "", cur))
                else:
                    bq_lines.append("")
                i += 1
            first_non_empty = next((l.strip() for l in bq_lines if l.strip()), "")
            callout_map = {
                "note": ("note", "info", "note"),
                "tip": ("tip", "sparkles", "tip"),
                "important": ("important", "bookmark", "important"),
                "warning": ("warning", "alert", "warning"),
                "caution": ("warning", "alert", "caution"),
            }
            low = first_non_empty.strip("*_: ").lower()
            if low in callout_map:
                kind, icon, label = callout_map[low]
                body_lines = []
                skipped = False
                for bl in bq_lines:
                    if not skipped and bl.strip() == first_non_empty:
                        skipped = True
                        continue
                    body_lines.append(bl)
                inner_html, _ = markdown_to_html("\n".join(body_lines))
                out.append(
                    f'<div class="notion-callout callout-{kind}">'
                    f'<span class="callout-icon" data-icon="{icon}"></span>'
                    f'<div class="callout-body"><div class="callout-title">{label}</div>{inner_html}</div>'
                    f'</div>'
                )
            else:
                inner_html, _ = markdown_to_html("\n".join(bq_lines))
                out.append(f'<blockquote class="md-quote">{inner_html}</blockquote>')
            continue

        # Markdown Table
        if "|" in stripped and i + 1 < n and _is_table_sep(lines[i + 1]):
            headers = _split_table_row(lines[i])
            i += 2
            rows: list[list[str]] = []
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append(_split_table_row(lines[i]))
                i += 1
            thead = "".join(f"<th>{_render_inline(h)}</th>" for h in headers)
            tbody_rows = []
            for row in rows:
                # Pad/trim to header length
                padded = row + [""] * max(0, len(headers) - len(row))
                tds = "".join(f"<td>{_render_inline(c)}</td>" for c in padded[: len(headers)])
                tbody_rows.append(f"<tr>{tds}</tr>")
            out.append(
                f'<div class="table-wrap"><table class="md-table">'
                f"<thead><tr>{thead}</tr></thead>"
                f'<tbody>{"".join(tbody_rows)}</tbody>'
                f"</table></div>"
            )
            continue

        # Lists (unordered & ordered, supporting indentation)
        if re.match(r"^\s*([-*+]|\d+\.)\s+", line):
            list_lines: list[str] = []
            while i < n:
                cur = lines[i]
                if not cur.strip():
                    # Keep blank line only if followed by another indented/list line
                    if i + 1 < n and re.match(r"^\s*([-*+]|\d+\.)\s+", lines[i + 1]):
                        i += 1
                        continue
                    break
                if re.match(r"^\s*([-*+]|\d+\.)\s+", cur) or (cur.startswith("  ") and not cur.strip().startswith("#")):
                    list_lines.append(cur)
                    i += 1
                else:
                    break
            out.append(_render_list_block(list_lines))
            continue

        # Paragraph
        para_lines: list[str] = [stripped]
        i += 1
        while i < n:
            nxt = lines[i]
            nxt_s = nxt.strip()
            if (
                not nxt_s
                or nxt_s.startswith(("#", ">", "```", "~~~"))
                or re.match(r"^(\-{3,}|\*{3,}|_{3,})$", nxt_s)
                or re.match(r"^\s*([-*+]|\d+\.)\s+", nxt)
                or ("|" in nxt_s and i + 1 < n and _is_table_sep(lines[i + 1]))
            ):
                break
            para_lines.append(nxt_s)
            i += 1
        joined = " ".join(para_lines)
        # Skip noisy pivot switcher text left in Module 1
        if joined.lower() == "choose your preferred content format":
            continue
        rendered = _render_inline(joined)
        if rendered.startswith('<figure class="md-figure">') and rendered.endswith("</figure>"):
            out.append(rendered)
        else:
            out.append(f"<p>{rendered}</p>")

    return "\n".join(out), headings


def _render_list_block(lines: list[str]) -> str:
    """Render nested bullet/numbered lists into clean HTML."""
    items: list[tuple[int, bool, str]] = []  # (indent, is_ordered, text)
    for line in lines:
        m = re.match(r"^(\s*)([-*+]|(\d+)\.)\s+(.*)$", line)
        if m:
            indent = len(m.group(1).expandtabs(2))
            is_ordered = m.group(3) is not None
            items.append((indent, is_ordered, m.group(4).strip()))
        elif items:
            # Continuation line for previous item
            prev_ind, prev_ord, prev_txt = items[-1]
            items[-1] = (prev_ind, prev_ord, prev_txt + " " + line.strip())

    if not items:
        return ""

    # Filter Microsoft Learn's noisy format switcher list ("Video" / "Text and images")
    texts_lower = [t.lower() for _, _, t in items]
    if texts_lower == ["video", "text and images"]:
        return ""

    html_parts: list[str] = []
    stack: list[tuple[int, str]] = []  # (indent, "ul"|"ol")

    for idx, (indent, is_ordered, text) in enumerate(items):
        tag = "ol" if is_ordered else "ul"
        if not stack:
            html_parts.append(f"<{tag}>")
            stack.append((indent, tag))
        elif indent > stack[-1][0]:
            html_parts.append(f"<{tag}>")
            stack.append((indent, tag))
        else:
            html_parts.append("</li>")
            while len(stack) > 1 and indent < stack[-1][0]:
                _, closed = stack.pop()
                html_parts.append(f"</{closed}></li>")
            if stack[-1][1] != tag and indent == stack[-1][0]:
                _, closed = stack.pop()
                html_parts.append(f"</{closed}><{tag}>")
                stack.append((indent, tag))
        html_parts.append(f"<li>{_render_inline(text)}")

    while stack:
        _, closed = stack.pop()
        html_parts.append(f"</li></{closed}>")
    return "".join(html_parts)


# ---------------------------------------------------------------------------
# Parse Skills Measured, Modules, Units, & Knowledge Check Questions
# ---------------------------------------------------------------------------


def parse_skills_measured() -> dict[str, Any]:
    path = SCRAPER_OUT / "00_DP-750_Skills_Measured.md"
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    audience_lines: list[str] = []
    domains_by_title: dict[str, dict[str, Any]] = {d["title"].lower(): d for d in EXAM_DOMAINS}

    objectives: list[dict[str, Any]] = []
    cur_domain: dict[str, Any] | None = None
    cur_obj: dict[str, Any] | None = None
    in_audience = False
    cur_bullet: str | None = None

    def flush_bullet() -> None:
        nonlocal cur_bullet
        if cur_bullet and cur_obj is not None:
            cur_obj["skills"].append(re.sub(r"\s+", " ", cur_bullet).strip())
        cur_bullet = None

    for line in lines:
        s = line.strip()
        if s.startswith("### Audience profile"):
            in_audience = True
            continue
        if s.startswith("### Skills at a glance"):
            in_audience = False
            continue
        if in_audience:
            audience_lines.append(line)
            continue

        # Domain heading: ### <Title> (15–20%)
        m_dom = re.match(r"^###\s+(.+?)\s*\(\d+[–-]\d+%\)\s*$", s)
        if m_dom:
            flush_bullet()
            title_clean = m_dom.group(1).strip()
            cur_domain = domains_by_title.get(title_clean.lower())
            cur_obj = None
            continue

        # Objective heading: #### <Objective Title>
        m_obj = re.match(r"^####\s+(.+)$", s)
        if m_obj and cur_domain is not None:
            flush_bullet()
            obj_title = m_obj.group(1).strip()
            obj_num = len(objectives) + 1
            cur_obj = {
                "id": f"obj-{obj_num:02d}-{slugify(obj_title)}",
                "index": obj_num,
                "domain_id": cur_domain["id"],
                "domain_title": cur_domain["title"],
                "domain_weight_label": cur_domain["weight_label"],
                "domain_weight": cur_domain["weight"],
                "title": obj_title,
                "skills": [],
                "module_slugs": OBJECTIVE_TO_MODULES.get(obj_title, []),
            }
            objectives.append(cur_obj)
            continue

        if cur_obj is not None:
            if s.startswith("- "):
                flush_bullet()
                cur_bullet = s[2:].strip()
            elif s and cur_bullet is not None and not s.startswith("#"):
                cur_bullet += " " + s
            elif not s:
                flush_bullet()

    flush_bullet()

    audience_html, _ = markdown_to_html("\n".join(audience_lines), id_prefix="audience")
    full_skills_html, _ = markdown_to_html(text, id_prefix="skills")

    return {
        "source_url": "https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/dp-750",
        "audience_html": audience_html,
        "full_html": full_skills_html,
        "domains": EXAM_DOMAINS,
        "objectives": objectives,
    }


def extract_knowledge_check_questions(unit_md: str) -> list[dict[str, Any]]:
    """Extract multiple-choice questions from a Knowledge Check / Module assessment unit."""
    lines = unit_md.splitlines()

    # Pattern A: Questions interleaved with bullet choices
    interleaved: list[dict[str, Any]] = []
    cur_q: dict[str, Any] | None = None

    # Pattern B (common in scraped MS Learn fieldsets): numbered questions first, then flat bullets
    question_stems: list[str] = []
    flat_bullets: list[str] = []

    expect_next_stem = False
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#") or s.startswith(">"):
            continue
        if re.match(r"^\d+\.\s*$", s):
            expect_next_stem = True
            continue
        m_bullet = re.match(r"^-\s+(.+)$", s)
        if m_bullet:
            choice = m_bullet.group(1).strip()
            if choice and choice.lower() not in {"video", "text and images"}:
                flat_bullets.append(choice)
                if cur_q is not None:
                    cur_q["choices"].append(choice)
            expect_next_stem = False
            continue

        m_inline_q = re.match(r"^(?:\d+\.\s+)(.+)$", s)
        stem = None
        if expect_next_stem:
            stem = re.sub(r"\*\*|__", "", s).strip()
            expect_next_stem = False
        elif m_inline_q:
            stem = re.sub(r"\*\*|__", "", m_inline_q.group(1)).strip()
        elif s.endswith("?") and len(s) > 15:
            stem = re.sub(r"\*\*|__", "", s).strip()

        if stem and len(stem) > 12 and not stem.lower().startswith("unit url"):
            question_stems.append(stem)
            if cur_q and cur_q["choices"]:
                interleaved.append(cur_q)
            cur_q = {"question": stem, "choices": []}

    if cur_q and cur_q["choices"]:
        interleaved.append(cur_q)

    # Prefer interleaved if multiple questions already received choices directly
    if len(interleaved) >= 2:
        return interleaved

    # Otherwise pair question_stems evenly with flat_bullets
    if question_stems and flat_bullets:
        q_count = len(question_stems)
        per_q = max(1, len(flat_bullets) // q_count)
        paired: list[dict[str, Any]] = []
        for idx, stem in enumerate(question_stems):
            start = idx * per_q
            end = (idx + 1) * per_q if idx < q_count - 1 else len(flat_bullets)
            paired.append({"question": stem, "choices": flat_bullets[start:end]})
        return paired

    return [{"question": q, "choices": []} for q in question_stems]


def _clean_plain(md_text: str) -> str:
    txt = re.sub(r"```[\s\S]*?```", " ", md_text)
    txt = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", txt)
    txt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", txt)
    txt = re.sub(r"[*_`#>]", "", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def extract_module_flashcards(mod_index: int, mod_title: str, raw_units: list[tuple[int, str, str]]) -> list[dict[str, Any]]:
    """Build crisp, high-signal flashcards directly from scraped unit definitions & headings,
    preserving exact unit_index and match_key anchors for inline reading highlights."""
    cards: list[dict[str, Any]] = []
    seen_fronts: set[str] = set()

    def add_card(
        front: str,
        back: str,
        tag: str,
        unit_index: int,
        match_type: str,
        match_key: str,
    ) -> None:
        f_clean = re.sub(r"\s+", " ", front).strip()
        b_clean = _clean_plain(back)
        if not f_clean or len(b_clean) < 28:
            return
        if len(b_clean) > 360:
            cut = b_clean[:360]
            last_dot = cut.rfind(".")
            b_clean = cut[: last_dot + 1] if last_dot > 160 else cut.rstrip() + "…"
        key = f_clean.lower()[:70]
        if key in seen_fronts:
            return
        seen_fronts.add(key)
        cards.append(
            {
                "id": f"fc-m{mod_index:02d}-{len(cards) + 1:02d}",
                "front": f_clean,
                "back": b_clean,
                "tag": tag,
                "unit_index": unit_index,
                "match_type": match_type,
                "match_key": match_key.strip().lower(),
            }
        )

    for unit_index, unit_title, body_md in raw_units:
        low_title = unit_title.lower()
        if any(k in low_title for k in ("knowledge check", "module assessment", "exercise", "summary")):
            continue

        lines = body_md.splitlines()

        # 1. Extract bold term definitions from bullet lists: `- **Term**: definition` or `- **Term** – definition`
        for line in lines:
            m_def = re.match(r"^\s*-\s+\*\*([^*]{3,65})\*\*\s*(?::|[-–—])\s+(.+)$", line)
            if m_def:
                term = m_def.group(1).strip().rstrip(":")
                defn = m_def.group(2).strip()
                if len(defn) >= 24 and not term.lower().startswith(("source", "note", "tip")):
                    add_card(f"what is {term}?", defn, unit_title, unit_index, "definition", term)

        # 2. Extract subsection heading (`### Heading`) + its first non-empty explanation paragraph
        for i, line in enumerate(lines):
            m_h = re.match(r"^###\s+(.+)$", line.strip())
            if not m_h:
                continue
            heading = m_h.group(1).strip()
            if heading.lower() in {"learn more", "next steps", "check your knowledge", "summary"}:
                continue
            para: list[str] = []
            for nxt in lines[i + 1 : i + 12]:
                s = nxt.strip()
                if not s:
                    if para:
                        break
                    continue
                if s.startswith(("#", ">", "```", "![", "|", "- ")):
                    if para:
                        break
                    continue
                para.append(s)
            if para:
                front = heading if heading.endswith("?") else f"explain: {heading}"
                add_card(front, " ".join(para), unit_title, unit_index, "heading", heading)

    return cards[:22]


def parse_module_file(
    mod_index: int,
    mod_meta: dict[str, Any],
    objectives_by_slug: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    filename = mod_meta["filename"]
    path = SCRAPER_OUT / filename
    raw = path.read_text(encoding="utf-8")

    # Split by level-2 headings `## <Unit Title>` (each scraped unit starts with `## `)
    # First extract module title & metadata
    m_title = re.match(r"^#\s+(.+)$", raw, re.MULTILINE)
    title = m_title.group(1).strip() if m_title else mod_meta.get("title", mod_meta["slug"])

    # Split into units on `^## `
    parts = re.split(r"(?m)^##\s+", raw)
    units: list[dict[str, Any]] = []
    raw_units: list[tuple[int, str, str]] = []
    extracted_quiz: list[dict[str, Any]] = []
    image_count = 0

    for u_idx, part in enumerate(parts[1:], start=1):
        p_lines = part.splitlines()
        unit_title = p_lines[0].strip()
        rest_lines = p_lines[1:]
        unit_url = ""
        body_start = 0
        for idx_l, l in enumerate(rest_lines[:6]):
            m_u = re.match(r"^>\s*Unit URL:\s*(https?://\S+)", l.strip())
            if m_u:
                unit_url = m_u.group(1).strip()
                body_start = idx_l + 1
                break
        body_md = "\n".join(rest_lines[body_start:]).strip()
        # Strip trailing `---` + `### Next unit: ...` artifacts if present
        body_md = re.sub(r"\n+---\n+###\s+Next unit:.*$", "", body_md, flags=re.DOTALL).strip()
        raw_units.append((u_idx, unit_title, body_md))

        image_count += len(re.findall(r"!\[[^\]]*\]\([^)]+\)", body_md))

        is_quiz = any(
            kw in unit_title.lower()
            for kw in ("knowledge check", "module assessment")
        )
        if is_quiz:
            extracted_quiz.extend(extract_knowledge_check_questions(body_md))

        unit_id = f"mod-{mod_index:02d}-u{u_idx:02d}-{slugify(unit_title)[:40]}"
        unit_html, unit_headings = markdown_to_html(body_md, id_prefix=unit_id)

        # Plain text excerpt for full-text search (compact)
        plain_text = re.sub(r"```[\s\S]*?```", " ", body_md)
        plain_text = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", plain_text)
        plain_text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain_text)
        plain_text = re.sub(r"[#*>`|_~-]", " ", plain_text)
        plain_text = re.sub(r"\s+", " ", plain_text).strip()

        units.append(
            {
                "id": unit_id,
                "index": u_idx,
                "title": unit_title,
                "url": unit_url,
                "is_quiz": is_quiz,
                "is_exercise": "exercise" in unit_title.lower(),
                "html": unit_html,
                "headings": unit_headings,
                "search_text": plain_text[:2500],
            }
        )

    slug = mod_meta["slug"]
    lp_title = mod_meta.get("learning_path_title") or ""
    lp_url = mod_meta.get("learning_path_url") or ""

    # Determine domain
    domain_id = "domain-1"
    for d in EXAM_DOMAINS:
        if d["lp_slug"] in lp_url or d["title"].lower() in lp_title.lower():
            domain_id = d["id"]
            break

    linked_objs = objectives_by_slug.get(slug, [])

    # Build targeted reflection/mastery questions and pre-built flashcards for this module
    study_questions = _build_module_questions(title, units, linked_objs, extracted_quiz)
    flashcards = extract_module_flashcards(mod_index, title, raw_units)
    gemini_prompt = _build_gemini_prompt(
        kind="module",
        title=title,
        domain_title=next(d["title"] for d in EXAM_DOMAINS if d["id"] == domain_id),
        domain_weight=next(d["weight_label"] for d in EXAM_DOMAINS if d["id"] == domain_id),
        topics=[u["title"] for u in units if not u["is_quiz"] and u["title"].lower() not in {"introduction", "summary"}],
        skills=[s for o in linked_objs for s in o["skills"]],
        questions=study_questions,
    )

    return {
        "id": f"mod-{mod_index:02d}-{slug}",
        "index": mod_index,
        "slug": slug,
        "title": title,
        "icon": MODULE_ICONS[(mod_index - 1) % len(MODULE_ICONS)],
        "filename": filename,
        "url": mod_meta["url"],
        "domain_id": domain_id,
        "learning_path_title": lp_title,
        "learning_path_url": lp_url,
        "unit_count": len(units),
        "image_count": image_count,
        "linked_objective_ids": [o["id"] for o in linked_objs],
        "units": units,
        "quiz_questions": extracted_quiz,
        "flashcards": flashcards,
        "study_questions": study_questions,
        "gemini_prompt": gemini_prompt,
    }


def _build_module_questions(
    module_title: str,
    units: list[dict[str, Any]],
    linked_objs: list[dict[str, Any]],
    quiz_questions: list[dict[str, Any]],
) -> list[str]:
    qs: list[str] = []
    # Include scenario-based questions derived from content units
    content_units = [
        u for u in units
        if not u["is_quiz"]
        and not u["is_exercise"]
        and u["title"].lower() not in {"introduction", "summary"}
    ]
    for u in content_units[:6]:
        qs.append(
            f"Explain how '{u['title']}' works in Azure Databricks and when you would choose or configure it in a production DP-750 scenario."
        )
    # Add skill-specific prompts if linked objectives exist
    for o in linked_objs:
        for skill in o["skills"][:3]:
            q = f"How do you {skill[0].lower() + skill[1:]}? Give concrete SQL, Python, or Azure Databricks UI/CLI steps."
            if q not in qs:
                qs.append(q)
    # Include the module's scraped knowledge check stems as well
    for q in quiz_questions:
        if q["question"] not in qs:
            qs.append(q["question"])
    return qs[:10]


def _build_objective_questions(obj: dict[str, Any]) -> list[str]:
    qs: list[str] = []
    for skill in obj["skills"]:
        clean = skill.strip().rstrip(".")
        qs.append(
            f"Demonstrate mastery: How would you {clean[0].lower() + clean[1:]} in Azure Databricks? Include key trade-offs, syntax/configuration details, and common exam pitfalls."
        )
    return qs


def _build_gemini_prompt(
    kind: str,
    title: str,
    domain_title: str,
    domain_weight: str,
    topics: list[str],
    skills: list[str],
    questions: list[str],
) -> str:
    bullet_skills = "\n".join(f"- {s}" for s in skills) if skills else "\n".join(f"- {t}" for t in topics)
    bullet_topics = "\n".join(f"- {t}" for t in topics)
    sample_qs = "\n".join(f"{i}. {q}" for i, q in enumerate(questions[:6], 1))

    return f"""You are an expert Microsoft Certified Azure Databricks Data Engineer (DP-750) exam coach and grader.

I just finished studying this DP-750 {kind}:
- **Topic:** {title}
- **Exam Domain:** {domain_title} ({domain_weight} of the DP-750 exam)

### Official Skills & Topics I Need to Satisfy
{bullet_skills}

{f"### Covered Study Units{chr(10)}{bullet_topics}{chr(10)}" if topics and skills else ""}### How I Want You to Coach & Assess Me
1. Ask me **one focused question at a time** (mix of conceptual, real-world DP-750 scenario, and SQL/PySpark/CLI configuration questions) covering all the skills listed above. Start with question 1 now.
2. Wait for my answer after each question. Give concise, honest feedback (correcting any misconceptions or missing edge cases) before moving to the next question.
3. Ask 5–7 questions total (or until I say "grade me now").
4. At the end, evaluate my overall mastery strictly against DP-750 exam readiness and output **ONLY** the following JSON block (inside ```json ... ```) so I can import my score and feedback directly back into my DP-750 Study Hub app:

```json
{{
  "score": 85,
  "summary": "2-3 sentence overall evaluation of my readiness for DP-750 on this topic.",
  "strengths": [
    "Specific concept or skill I answered accurately"
  ],
  "gaps": [
    "Specific skill, syntax detail, or edge case I missed or need to review"
  ],
  "next_steps": [
    "Concrete action or drill to close the gaps"
  ]
}}
```

### Reference Questions to Draw From (adapt to my answers)
{sample_qs}
"""


def main() -> None:
    if not SCRAPER_PROGRESS.exists():
        raise SystemExit(f"Missing {SCRAPER_PROGRESS}; run dp750-scraper first.")

    progress = json.loads(SCRAPER_PROGRESS.read_text(encoding="utf-8"))
    skills_data = parse_skills_measured()

    # Index objectives by module slug for cross-linking
    objectives_by_slug: dict[str, list[dict[str, Any]]] = {}
    for obj in skills_data["objectives"]:
        for slug in obj["module_slugs"]:
            objectives_by_slug.setdefault(slug, []).append(obj)

    modules: list[dict[str, Any]] = []
    modules_by_slug: dict[str, dict[str, Any]] = {}

    for idx, mod_spec in enumerate(progress["discovered_modules"], start=1):
        rec = progress["completed_modules"].get(mod_spec["url"])
        if not rec:
            continue
        mod_meta = {**mod_spec, **rec}
        mod_obj = parse_module_file(idx, mod_meta, objectives_by_slug)
        modules.append(mod_obj)
        modules_by_slug[mod_obj["slug"]] = mod_obj

    # Enrich each Skills Measured objective with linked modules, questions, and Gemini prompt
    for obj in skills_data["objectives"]:
        linked_mods = [
            {
                "id": modules_by_slug[s]["id"],
                "slug": s,
                "index": modules_by_slug[s]["index"],
                "title": modules_by_slug[s]["title"],
                "icon": modules_by_slug[s]["icon"],
                "unit_count": modules_by_slug[s]["unit_count"],
            }
            for s in obj["module_slugs"]
            if s in modules_by_slug
        ]
        obj["linked_modules"] = linked_mods
        obj["study_questions"] = _build_objective_questions(obj)
        # Collect quiz questions and flashcards from primary linked module(s)
        primary_mod = (
            modules_by_slug[obj["module_slugs"][0]]
            if obj["module_slugs"] and obj["module_slugs"][0] in modules_by_slug
            else None
        )
        obj["quiz_questions"] = primary_mod["quiz_questions"] if primary_mod else []
        obj_cards: list[dict[str, Any]] = []
        for s_slug in obj["module_slugs"]:
            m_src = modules_by_slug.get(s_slug)
            if m_src:
                for c in m_src.get("flashcards", []):
                    if len(obj_cards) < 16:
                        obj_cards.append({**c, "id": f"fc-{obj['id']}-{len(obj_cards) + 1:02d}"})
        obj["flashcards"] = obj_cards
        obj["gemini_prompt"] = _build_gemini_prompt(
            kind="exam objective",
            title=obj["title"],
            domain_title=obj["domain_title"],
            domain_weight=obj["domain_weight_label"],
            topics=[m["title"] for m in linked_mods],
            skills=obj["skills"],
            questions=obj["study_questions"],
        )

    # Group modules by Learning Path (preserving exact syllabus order)
    learning_paths: list[dict[str, Any]] = []
    lp_lookup: dict[str, dict[str, Any]] = {}
    for mod in modules:
        lp_url = mod["learning_path_url"]
        if lp_url not in lp_lookup:
            lp_num = len(learning_paths) + 1
            lp_entry = {
                "id": f"lp-{lp_num:02d}",
                "index": lp_num,
                "title": mod["learning_path_title"],
                "url": lp_url,
                "domain_id": mod["domain_id"],
                "module_ids": [],
            }
            lp_lookup[lp_url] = lp_entry
            learning_paths.append(lp_entry)
        lp_lookup[lp_url]["module_ids"].append(mod["id"])

    # Attach objective_ids and module_ids to each domain
    domains_out = []
    for d in EXAM_DOMAINS:
        d_copy = dict(d)
        d_copy["objective_ids"] = [
            o["id"] for o in skills_data["objectives"] if o["domain_id"] == d["id"]
        ]
        d_copy["module_ids"] = [m["id"] for m in modules if m["domain_id"] == d["id"]]
        domains_out.append(d_copy)

    curriculum = {
        "meta": {
            "exam_code": "DP-750",
            "exam_title": "Implementing Data Engineering Solutions Using Azure Databricks",
            "certification_url": "https://learn.microsoft.com/en-us/credentials/certifications/implementing-data-engineering-solutions-using-azure-databricks/",
            "study_guide_url": "https://learn.microsoft.com/en-us/credentials/certifications/resources/study-guides/dp-750",
            "course_url": "https://learn.microsoft.com/en-us/training/courses/dp-750t00",
            "total_domains": len(domains_out),
            "total_objectives": len(skills_data["objectives"]),
            "total_skills": sum(len(o["skills"]) for o in skills_data["objectives"]),
            "total_learning_paths": len(learning_paths),
            "total_modules": len(modules),
            "total_units": sum(m["unit_count"] for m in modules),
            "total_images": sum(m["image_count"] for m in modules),
        },
        "skills_measured": {
            "source_url": skills_data["source_url"],
            "audience_html": skills_data["audience_html"],
            "full_html": skills_data["full_html"],
        },
        "domains": domains_out,
        "objectives": skills_data["objectives"],
        "learning_paths": learning_paths,
        "modules": modules,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CURRICULUM_PATH.write_text(
        json.dumps(curriculum, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    print(
        f"Built {CURRICULUM_PATH} ({CURRICULUM_PATH.stat().st_size:,} bytes): "
        f"{curriculum['meta']['total_domains']} domains, "
        f"{curriculum['meta']['total_objectives']} objectives ({curriculum['meta']['total_skills']} skills), "
        f"{curriculum['meta']['total_modules']} modules ({curriculum['meta']['total_units']} units, "
        f"{curriculum['meta']['total_images']} images)"
    )


if __name__ == "__main__":
    main()
