# AGENTS.md — Universal Study Hub (`study-hub/`)

Compact operating guide for coding agents. Detailed file/API maps live in `.agents/skills/study-hub-dev/SKILL.md` (load on demand to save context).

## 1. 3-Folder Rule

1. **`core/`** — Single source of truth for ALL backend routes, Gemini flows, scoring/decay, styles, and reusable UI primitives. Edit here by default so every `/<slug>` workspace inherits changes.
2. **`launcher/`** — PS5-style workspace carousel at `/`. Reuses `/core/` CSS, icons, modals, and SFX.
3. **`subjects/<slug>/`** — Pure subject config & data ONLY (`subject.json`, `data/{curriculum,progress}.json`, optional `data/study_notes.json`, optional `build_content.py`). Never copy `core/` code into a subject folder.

## 2. Hard Constraints

- **Zero external deps / zero build step:** Python 3.11+ stdlib + native ES modules + vendored offline KaTeX (`core/web/vendor/katex/`) + offline Mermaid (`core/web/vendor/mermaid/`).
- **UI aesthetic:** Unboxy macOS Dark, all-lowercase copy (preserve case in `code`, `pre`, `textarea`, raw inputs/selects, `.chat-msg`, `.chat-md`, `.katex`, `.tb-formula-block`), inline Lucide SVGs (`core/web/js/icons.js`), **ZERO emojis** anywhere in code, workflows, or docs.
- **No subject hardcoding in `core/`:** Read branding, accent, pace target, persona, concept hubs, and links from `ctx.manifest` / `state.subject`.
- **Environment-agnostic runtime & standalone builds:** Detect runtime via `get_env_name()` / `is_local_env()` (`STUDY_HUB_ENV`, falling back to cloud platform vars) instead of hardcoding `K_SERVICE` or personal URLs. Keep `Dockerfile` build context self-contained inside `study-hub/` (resolve subject media via `STUDY_HUB_ASSETS_DIR`, `STUDY_HUB_DATA_DIR`, bundled `subjects/<slug>/{images,media}`, or manifest relative paths).
- **Protect user data:** Never print/commit `.env*`, `core/data/config.json` (`chmod 0600`), `core/data/gcal.json`, `core/data/usage.json`, `core/data/conversations.json`, or `subjects/*/data/progress.json`.
- **Acyclic ES modules:** Route cross-layer shell callbacks through `appHooks` in `core/web/js/features/shell.js`.
- **Scoring & UTC parity:** Keep `compute_decayed_score` / `compute_bullet_retention` / `compute_checklist_stats` / `compute_module_decayed_score` (`core/backend/progress.py`) synced with `computeDecay` / `computeBulletRetention` / `computeChecklistStats` / `getItemDecay` (`core/web/js/domain.js` — 50% unit quizzes or combined checklist + 50% end test, provisional when only one half exists).
- **Default Gemini model:** `DEFAULT_MODEL = "gemini-3.8-flash"` (never downgrade default to legacy `2.5-flash`; use `resolve_cheapest_model()` for lightweight `"very low"` tier endpoints like `gemini/flashcard`).
- **Borderless 3D outline rail:** Never add background fills or hover boxes to `.toc-rail`, `.toc-status-card`, `.toc-link`, `.toc-item-3d`.
- **Path safety:** Always keep `Path.resolve().is_relative_to(...)` guards in `core/backend/http_app.py`.

## 3. Running & Verifying

```bash
# Run from study-hub/
python3 -B scripts/validate.py                   # syntax, ES cycles, CSS braces, zero emojis, secret/ignore guard, schemas
python3 -B -m unittest discover -s tests -v      # stdlib unit + Node JS parity + HTTP security/auth tests
make smoke                                       # ephemeral server smoke test with temp STUDY_HUB_DATA_DIR

# Live server (run outside sandbox if outbound Gemini/gcloud HTTPS is needed)
python3 -B -u server.py --port 8750
```

Before finishing: ensure `scripts/validate.py` and `unittest discover -s tests` pass with 0 errors, and run a live browser smoke check for UI edits. Keep `README.md`, `AGENTS.md`, `deploy/*.md`, and `.agents/skills/study-hub-dev/SKILL.md` updated when adding reusable primitives, routes, or workflow infrastructure.
