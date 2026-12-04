# AGENTS.md — Universal Study Hub (`study-hub/`)

Compact operating guide for coding agents. Detailed file/API maps live in `.agents/skills/study-hub-dev/SKILL.md` (load on demand to save context).

## 1. 3-Folder Rule

1. **`core/`** — Single source of truth for ALL backend routes, Gemini flows, scoring/decay, styles, and reusable UI primitives. Edit here by default so every `/<slug>` workspace inherits changes.
2. **`launcher/`** — PS5-style workspace carousel at `/`. Reuses `/core/` CSS, icons, modals, and SFX.
3. **`subjects/<slug>/`** — Pure subject config & data ONLY (`subject.json`, `data/{curriculum,progress}.json`, optional `build_content.py`). Never copy `core/` code into a subject folder.

## 2. Hard Constraints

- **Zero external deps / zero build step:** Python 3.11+ stdlib + native ES modules + vendored offline KaTeX (`core/web/vendor/katex/`).
- **UI aesthetic:** Unboxy macOS Dark, all-lowercase copy (preserve case in `code`, `pre`, `textarea`, raw inputs/selects, `.chat-msg`, `.chat-md`, `.katex`, `.tb-formula-block`), inline Lucide SVGs (`core/web/js/icons.js`), **ZERO emojis** anywhere in code or docs.
- **No subject hardcoding in `core/`:** Read branding, accent, pace target, persona, concept hubs, and links from `ctx.manifest` / `state.subject`.
- **Protect user data:** Never print/commit `core/data/config.json` (`chmod 0600`), never overwrite real `usage.json`, `conversations.json`, or `subjects/*/data/progress.json`.
- **Acyclic ES modules:** Route cross-layer shell callbacks through `appHooks` in `core/web/js/features/shell.js`.
- **Scoring & UTC parity:** Keep `compute_decayed_score` / `compute_module_decayed_score` (`core/backend/progress.py`) synced with `computeDecay` / `getItemDecay` (`core/web/js/domain.js` — 50% unit quizzes avg + 50% end test, provisional when only one half exists).
- **Default Gemini model:** `DEFAULT_MODEL = "gemini-3.8-flash"` (never downgrade default to legacy `2.5-flash`; use `resolve_cheapest_model()` for lightweight `"very low"` tier endpoints like `gemini/flashcard`).
- **Borderless 3D outline rail:** Never add background fills or hover boxes to `.toc-rail`, `.toc-status-card`, `.toc-link`, `.toc-item-3d`.
- **Path safety:** Always keep `Path.resolve().is_relative_to(...)` guards in `core/backend/http_app.py`.

## 3. Running & Verifying

```bash
# Syntax check (run from repo root or study-hub/)
python3 -B -m py_compile study-hub/server.py study-hub/core/backend/*.py
find study-hub/core/web/js study-hub/launcher -name '*.js' -exec node --check {} +

# Live server (run outside sandbox so outbound Gemini HTTPS succeeds)
python3 -B -u study-hub/server.py --port 8750
```

Before finishing: verify 0 syntax/import/cycle/CSS-brace errors, 0 emojis, and live browser smoke check with 0 console/page/network errors. Keep `README.md`, `AGENTS.md`, and `.agents/skills/` updated when adding reusable primitives or routes.
