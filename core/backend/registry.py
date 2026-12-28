"""Subject discovery, manifest loading, live launcher summaries, and workspace scaffolder."""

from __future__ import annotations

import json, re, subprocess, sys
from dataclasses import dataclass
from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path
from typing import Any

from core.backend.config import (
    ASSETS_DIR,
    EXTERNAL_DATA_ROOT,
    SLUG_RE,
    SUBJECTS_DIR,
    ApiError,
    atomic_write_json,
    resolve_subject_progress_path,
    utc_now,
)
from core.backend.progress import compute_decayed_score, compute_module_decayed_score, default_progress, load_progress


@dataclass
class SubjectContext:
    slug: str
    manifest: dict[str, Any]
    root_dir: Path
    curriculum_path: Path
    study_notes_path: Path
    progress_path: Path
    images_dir: Path
    media_dir: Path
    curriculum: dict[str, Any]
    study_notes: dict[str, Any]


def _normalize_manifest(slug: str, raw: dict[str, Any]) -> dict[str, Any]:
    short = str(raw.get("short_name") or slug).strip()
    title = str(raw.get("title") or f"{short} study hub").strip()
    accent = str(raw.get("accent") or "#0a84ff").strip()
    if not re.match(r"^#[0-9a-fA-F]{6}$", accent):
        accent = "#0a84ff"
    raw_phases = raw.get("session_phases") or []
    session_phases = [
        {
            "label": str(p.get("label") or "").strip(),
            "minutes": max(1, min(480, int(p.get("minutes") or 0))),
            "cue": str(p.get("cue") or "").strip(),
        }
        for p in raw_phases
        if isinstance(p, dict) and str(p.get("label") or "").strip() and int(p.get("minutes") or 0) > 0
    ]
    raw_deadlines = raw.get("default_deadlines") or []
    default_deadlines = [
        {
            "id": str(d.get("id") or "").strip(),
            "title": str(d.get("title") or "").strip()[:120],
            "date": str(d.get("date") or "").strip(),
            "time": str(d.get("time") or "").strip(),
            "note": str(d.get("note") or "").strip()[:300],
        }
        for d in raw_deadlines
        if isinstance(d, dict) and str(d.get("title") or "").strip() and str(d.get("date") or "").strip()
    ]
    review_weekdays = [
        int(d) for d in (raw.get("review_weekdays") or []) if isinstance(d, int) and 0 <= d <= 6
    ]
    return {
        "slug": slug,
        "short_name": short,
        "title": title,
        "readiness_title": str(raw.get("readiness_title") or f"{short} readiness").strip(),
        "subtitle": str(raw.get("subtitle") or "modular learning workspace").strip(),
        "category": str(raw.get("category") or "study track").strip(),
        "badge": str(raw.get("badge") or "workspace").strip(),
        "icon": str(raw.get("icon") or "book-marked").strip(),
        "accent": accent,
        "hero_gradient": str(raw.get("hero_gradient") or ""),
        "exam_date": str(raw.get("exam_date") or "").strip(),
        "daily_target": max(1, min(10, int(raw.get("daily_target") or 2))),
        "daily_study_minutes": max(0, min(480, int(raw.get("daily_study_minutes") or 0))),
        "exam_duration_minutes": max(30, min(480, int(raw.get("exam_duration_minutes") or 120))),
        "review_weekdays": review_weekdays,
        "session_phases": session_phases,
        "default_deadlines": default_deadlines,
        "pace_target_sec": int(raw.get("pace_target_sec") or 90),
        "example_label": str(raw.get("example_label") or f"in {short}").strip(),
        "order": int(raw.get("order") or 50),
        "hidden": bool(raw.get("hidden", False)),
        "ai_persona": dict(raw.get("ai_persona") or {}),
        "concept_hubs": list(raw.get("concept_hubs") or []),
        "links": list(raw.get("links") or []),
        "question_styles": list(raw.get("question_styles") or ["mcq"]),
        "images_dir": str(raw.get("images_dir") or "images"),
        "media_dir": str(raw.get("media_dir") or "media"),
    }


def _load_subject_dir(sub_dir: Path, rebuild: bool = False) -> SubjectContext | None:
    slug = sub_dir.name
    if slug.startswith("_") or slug.startswith(".") or not SLUG_RE.match(slug):
        return None
    manifest_path = sub_dir / "subject.json"
    if not manifest_path.exists():
        return None
    try:
        raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    manifest = _normalize_manifest(slug, raw_manifest)
    data_dir = sub_dir / "data"
    curriculum_path = data_dir / "curriculum.json"
    study_notes_path = data_dir / "study_notes.json"
    progress_path = resolve_subject_progress_path(slug, data_dir / "progress.json")
    build_script = sub_dir / "build_content.py"

    if (rebuild or not curriculum_path.exists()) and build_script.exists():
        subprocess.run([sys.executable, "-B", str(build_script)], cwd=str(sub_dir), check=False)

    if curriculum_path.exists():
        try:
            curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            curriculum = _starter_curriculum(manifest)
    else:
        curriculum = _starter_curriculum(manifest)
        atomic_write_json(curriculum_path, curriculum)

    study_notes: dict[str, Any] = {"paths": []}
    if study_notes_path.exists():
        try:
            raw_notes = json.loads(study_notes_path.read_text(encoding="utf-8"))
            if isinstance(raw_notes, dict) and isinstance(raw_notes.get("paths"), list):
                study_notes = raw_notes
        except (json.JSONDecodeError, OSError):
            study_notes = {"paths": []}

    def _resolve_asset_dir(kind: str, manifest_key: str, gcs_subdir: str) -> Path:
        if ASSETS_DIR:
            ext_asset_dir = ASSETS_DIR / slug / kind
            if ext_asset_dir.exists():
                return ext_asset_dir
        if EXTERNAL_DATA_ROOT:
            gcs_dir = EXTERNAL_DATA_ROOT / gcs_subdir / slug
            if gcs_dir.exists():
                return gcs_dir
        bundled_dir = sub_dir / kind
        if bundled_dir.exists():
            return bundled_dir
        raw_rel = manifest.get(manifest_key) or kind
        return (sub_dir / raw_rel).resolve()

    images_dir = _resolve_asset_dir("images", "images_dir", "static-images")
    media_dir = _resolve_asset_dir("media", "media_dir", "static-media")
    return SubjectContext(
        slug=slug,
        manifest=manifest,
        root_dir=sub_dir,
        curriculum_path=curriculum_path,
        study_notes_path=study_notes_path,
        progress_path=progress_path,
        images_dir=images_dir,
        media_dir=media_dir,
        curriculum=curriculum,
        study_notes=study_notes,
    )


def _starter_curriculum(manifest: dict[str, Any]) -> dict[str, Any]:
    slug = manifest["slug"]
    title = manifest["title"]
    subtitle = manifest["subtitle"]
    return {
        "meta": {
            "title": title,
            "subtitle": subtitle,
            "generated_at": utc_now(),
            "total_domains": 1,
            "total_objectives": 1,
            "total_skills": 3,
            "total_modules": 1,
            "total_units": 2,
        },
        "skills_measured": {
            "audience_html": (
                f"<p>{subtitle}. edit <code>subjects/{slug}/data/curriculum.json</code> or add a custom "
                "<code>build_content.py</code> in that folder to populate domains, objectives, modules, units, and flashcards.</p>"
            ),
        },
        "domains": [
            {
                "id": f"{slug}-dom-1",
                "code": "d1",
                "title": "core foundations",
                "weight_label": "100%",
                "weight": 100,
                "weight_min": 100,
                "weight_max": 100,
                "icon": manifest["icon"],
                "objective_ids": [f"{slug}-obj-1"],
                "module_ids": [f"{slug}-mod-01"],
            }
        ],
        "objectives": [
            {
                "id": f"{slug}-obj-1",
                "index": 1,
                "domain_id": f"{slug}-dom-1",
                "domain_title": "core foundations",
                "domain_weight": 100,
                "domain_weight_label": "100%",
                "title": f"master core {manifest['short_name']} concepts",
                "skills": [
                    f"understand fundamental architecture and mental models for {manifest['short_name']}",
                    f"apply best practices and avoid common pitfalls in {manifest['short_name']}",
                    "use active recall flashcards, adaptive quizzes, and quick learn sheets",
                ],
                "linked_modules": [
                    {"id": f"{slug}-mod-01", "index": 1, "title": f"getting started with {manifest['short_name']}", "icon": manifest["icon"]}
                ],
                "quiz_questions": [],
                "gemini_prompt": f"Quiz me interactively on {title} ({subtitle}) and grade me out of 100 with JSON feedback.",
                "study_questions": [
                    f"what are the three most important mental models in {manifest['short_name']}?",
                ],
                "flashcards": [
                    {
                        "id": f"{slug}-fc-1",
                        "front": f"how is {manifest['short_name']} wired into the universal study hub?",
                        "back": f"all shared ui primitives and apis live in core/, while subjects/{slug}/ holds only subject.json and data/.",
                        "tag": "workspace architecture",
                        "unit_index": 1,
                        "match_type": "heading",
                        "match_key": "how this workspace works",
                    }
                ],
            }
        ],
        "learning_paths": [
            {
                "id": f"{slug}-lp-1",
                "index": 1,
                "code": "lp1",
                "domain_id": f"{slug}-dom-1",
                "title": f"{manifest['short_name']} fundamentals",
                "url": "",
                "module_ids": [f"{slug}-mod-01"],
            }
        ],
        "modules": [
            {
                "id": f"{slug}-mod-01",
                "slug": f"getting-started-{slug}",
                "index": 1,
                "title": f"getting started with {manifest['short_name']}",
                "icon": manifest["icon"],
                "domain_id": f"{slug}-dom-1",
                "learning_path_title": f"{manifest['short_name']} fundamentals",
                "learning_path_url": "",
                "linked_objective_ids": [f"{slug}-obj-1"],
                "unit_count": 2,
                "image_count": 0,
                "url": "",
                "gemini_prompt": f"Test my understanding of {title} and grade me out of 100.",
                "units": [
                    {
                        "id": f"{slug}-mod-01-u01",
                        "index": 1,
                        "title": "overview & setup",
                        "is_quiz": False,
                        "is_exercise": False,
                        "url": "",
                        "headings": [{"title": "how this workspace works"}, {"title": "study workflow"}],
                        "search_text": f"welcome to {title}. {subtitle}. every feature from core works automatically here: guided read aloud, inline flashcards, adaptive unit quizzes, spaced repetition decay, obsidian knowledge graph, and gemini coaching.",
                        "html": (
                            f"<p>welcome to <strong>{title}</strong> — {subtitle}.</p>"
                            "<h3>how this workspace works</h3>"
                            f"<p>this workspace lives in <code>subjects/{slug}/</code> and inherits every reusable component from <code>core/</code>. "
                            "updates to the shared components, read-aloud player, 3d outline rail, knowledge graph, or gemini coaching automatically apply here.</p>"
                            "<div class=\"notion-callout callout-info\"><span class=\"callout-icon\" data-icon=\"info\"></span>"
                            "<div class=\"callout-body\"><div class=\"callout-title\">ready to customize</div>"
                            f"<p>populate <code>subjects/{slug}/data/curriculum.json</code> with your own domains, modules, and units, or add a <code>build_content.py</code> script to compile markdown notes directly.</p>"
                            "</div></div>"
                            "<h3>study workflow</h3>"
                            "<ul><li>highlight any sentence to <strong>explain simply</strong>, <strong>speak</strong> aloud, or <strong>make flashcard</strong>.</li>"
                            "<li>click <strong>read aloud</strong> to step through each paragraph with live boxed focus.</li>"
                            "<li>mark units read to earn completion chimes, confetti, and spaced-repetition tracking.</li></ul>"
                        ),
                    },
                    {
                        "id": f"{slug}-mod-01-u02",
                        "index": 2,
                        "title": "key concepts & next steps",
                        "is_quiz": False,
                        "is_exercise": False,
                        "url": "",
                        "headings": [{"title": "adding custom content"}],
                        "search_text": f"adding custom content to {title}. add modules, objectives, concept hubs, and local images inside subjects/{slug}/.",
                        "html": (
                            "<h3>adding custom content</h3>"
                            f"<p>edit <code>subjects/{slug}/subject.json</code> to tune the accent color, icon, ai coach persona, exam pace target, and knowledge graph concept hubs.</p>"
                            "<p>then open the <strong>practice & mastery studio</strong> below to generate custom mcqs and flashcards with gemini, or test the <strong>unit quiz</strong> right underneath this unit.</p>"
                        ),
                    },
                ],
                "quiz_questions": [],
                "study_questions": [
                    f"explain the core goal and architecture of {manifest['short_name']}.",
                ],
                "flashcards": [
                    {
                        "id": f"{slug}-mfc-1",
                        "front": "where do shared components live across all workspaces?",
                        "back": "in core/web/js/components and core/backend/ — edit once and every subject workspace updates immediately.",
                        "tag": "architecture",
                        "unit_index": 1,
                        "match_type": "heading",
                        "match_key": "how this workspace works",
                    }
                ],
            }
        ],
    }


def summarize_subject(ctx: SubjectContext) -> dict[str, Any]:
    cur = ctx.curriculum
    prog = load_progress(ctx.progress_path)
    modules = cur.get("modules") or []
    objectives = cur.get("objectives") or []
    domains = cur.get("domains") or []
    read_units = prog.get("read_units") or {}
    assessments = prog.get("assessments") or {}

    total_units = sum(len(m.get("units") or []) for m in modules)
    read_count = sum(1 for m in modules for u in (m.get("units") or []) if read_units.get(u["id"]))
    now_dt = datetime.now(timezone.utc)

    # Compute weighted readiness + due recall count matching core/web/js/domain.js (50/50 module scoring)
    due_recall = 0
    scored_items = 0
    item_decays: dict[str, dict[str, Any]] = {}
    for o in objectives:
        a = assessments.get(o["id"])
        dec = (
            compute_decayed_score(a.get("score"), a.get("last_recalled_at") or a.get("updated_at"), float(a.get("stability_days") or 4.0), now_dt=now_dt)
            if (a and isinstance(a.get("score"), (int, float)))
            else compute_decayed_score(None, None, 4.0, now_dt=now_dt)
        )
        item_decays[o["id"]] = dec
        if dec["effective_score"] is not None:
            scored_items += 1
            if dec["state"] in ("fading", "due"):
                due_recall += 1
    for m in modules:
        dec = compute_module_decayed_score(m, prog, now_dt=now_dt)
        item_decays[m["id"]] = dec
        if dec["effective_score"] is not None:
            scored_items += 1
            if dec["state"] in ("fading", "due"):
                due_recall += 1

    # Match dashboard weighted readiness (65% objectives / 35% modules per domain when both scored)
    weighted_sum = 0.0
    total_weight = 0.0
    for d in domains:
        obj_effs = [item_decays[o["id"]]["effective_score"] for o in objectives if o.get("domain_id") == d["id"] and item_decays[o["id"]]["effective_score"] is not None]
        mod_effs = [item_decays[m["id"]]["effective_score"] for m in modules if m.get("domain_id") == d["id"] and item_decays[m["id"]]["effective_score"] is not None]
        all_effs = [*obj_effs, *mod_effs]
        w = float(d.get("weight") or d.get("weight_pct") or 25)
        total_weight += w
        if obj_effs and mod_effs:
            d_score = round((sum(obj_effs) / len(obj_effs)) * 0.65 + (sum(mod_effs) / len(mod_effs)) * 0.35)
            weighted_sum += w * d_score
        elif all_effs:
            d_score = round(sum(all_effs) / len(all_effs))
            weighted_sum += w * d_score

    readiness = int(round(weighted_sum / total_weight)) if total_weight > 0 else 0

    return {
        **ctx.manifest,
        "url": f"/{ctx.slug}",
        "stats": {
            "modules": len(modules),
            "objectives": len(objectives),
            "units_total": total_units,
            "units_read": read_count,
            "readiness": readiness,
            "scored_items": scored_items,
            "due_recall": due_recall,
            "updated_at": prog.get("updated_at") or "",
        },
    }


class SubjectRegistry:
    def __init__(self) -> None:
        self._subjects: dict[str, SubjectContext] = {}

    def load_all(self, rebuild: bool = False) -> None:
        SUBJECTS_DIR.mkdir(parents=True, exist_ok=True)
        loaded: dict[str, SubjectContext] = {}
        for child in sorted(SUBJECTS_DIR.iterdir()):
            if child.is_dir() and (ctx := _load_subject_dir(child, rebuild=rebuild)):
                loaded[ctx.slug] = ctx
        self._subjects = loaded

    def list_contexts(self) -> list[SubjectContext]:
        return sorted(self._subjects.values(), key=lambda c: (int(c.manifest.get("order", 50)), c.slug))

    def list_summaries(self, include_hidden: bool = False) -> list[dict[str, Any]]:
        return [
            summarize_subject(c)
            for c in self.list_contexts()
            if include_hidden or not c.manifest.get("hidden")
        ]

    def get(self, slug: str) -> SubjectContext | None:
        return self._subjects.get(slug)

    def require(self, slug: str) -> SubjectContext:
        if ctx := self._subjects.get(slug):
            return ctx
        raise ApiError(HTTPStatus.NOT_FOUND, f"unknown workspace: /{slug}")

    def create(self, body: dict[str, Any]) -> dict[str, Any]:
        raw_slug = str(body.get("slug") or "").strip().lower()
        raw_slug = re.sub(r"[^a-z0-9-]+", "-", raw_slug).strip("-")
        if not raw_slug or not SLUG_RE.match(raw_slug) or raw_slug in ("core", "launcher", "api", "images", "subjects", "auth"):
            raise ApiError(HTTPStatus.BAD_REQUEST, "choose a valid lowercase url slug (letters, numbers, hyphens, not reserved).")
        if raw_slug in self._subjects or (SUBJECTS_DIR / raw_slug).exists():
            raise ApiError(HTTPStatus.CONFLICT, f"workspace '/{raw_slug}' already exists.")

        title = str(body.get("title") or f"{raw_slug} study hub").strip()[:72]
        short_name = str(body.get("short_name") or raw_slug).strip()[:28]
        subtitle = str(body.get("subtitle") or "custom study & mastery workspace").strip()[:160]
        category = str(body.get("category") or "study track").strip()[:32]
        icon = str(body.get("icon") or "book-marked").strip()[:32]
        accent = str(body.get("accent") or "#0a84ff").strip()
        if not re.match(r"^#[0-9a-fA-F]{6}$", accent):
            accent = "#0a84ff"

        manifest = _normalize_manifest(raw_slug, {
            "slug": raw_slug,
            "short_name": short_name,
            "title": title,
            "readiness_title": f"{short_name} readiness",
            "subtitle": subtitle,
            "category": category,
            "badge": "custom workspace",
            "icon": icon,
            "accent": accent,
            "order": 20 + len(self._subjects),
            "pace_target_sec": max(30, min(240, int(body.get("pace_target_sec") or 90))),
            "example_label": f"in {short_name}",
            "ai_persona": {
                "role": f"expert {title} mentor and exam coach",
                "focus": subtitle,
                "distractor_hint": f"subtle {short_name} trade-offs and edge cases",
                "example_field_hint": f"concrete {short_name} example connecting the analogy back to practice",
            },
            "concept_hubs": [],
            "links": [],
        })

        sub_dir = SUBJECTS_DIR / raw_slug
        (sub_dir / "data").mkdir(parents=True, exist_ok=True)
        atomic_write_json(sub_dir / "subject.json", manifest)
        atomic_write_json(sub_dir / "data" / "curriculum.json", _starter_curriculum(manifest))
        atomic_write_json(sub_dir / "data" / "progress.json", default_progress())

        ctx = _load_subject_dir(sub_dir)
        if not ctx:
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "failed to load newly created workspace.")
        self._subjects[ctx.slug] = ctx
        return summarize_subject(ctx)
