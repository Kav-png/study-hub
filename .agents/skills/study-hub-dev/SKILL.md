# Study Hub Development Reference (`study-hub-dev`)

Load this guide when implementing new features, backend routes, CI/CD changes, or subject workspaces in `study-hub/`.

## 1. Architecture Map

- **`server.py`**: CLI entrypoint; loads `.env.local` -> `.env` defaults unless `STUDY_HUB_DISABLE_DOTENV=1`, then boots `ThreadingHTTPServer`.
- **`core/backend/`**:
  - `config.py`: `get_env_name()`, `is_local_env()`, `get_app_version()`, `load_config()`, `save_config()`, `resolve_subject_progress_path()`, `resolve_cheapest_model()`.
  - `auth.py`: optional Google OAuth 2.0 (`ALLOWED_EMAILS` + `GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET`) and/or `ACCESS_CODE` HMAC session cookie gate.
  - `registry.py`: discovers `subjects/*/subject.json`, preserves scheduling/cockpit manifest keys (`exam_date`, `daily_target`, `daily_study_minutes`, `exam_duration_minutes`, `review_weekdays`, `session_phases`, `default_deadlines`), resolves asset paths (`STUDY_HUB_ASSETS_DIR` -> `STUDY_HUB_DATA_DIR/static-*` -> `subjects/<slug>/{images,media}` -> manifest paths).
  - `progress.py`: atomic JSON updates, Ebbinghaus decay, bullet retention, unit & combined checklist stats, 50/50 module decay, pace-adjusted quiz scoring, one-time `default_deadlines` seeding, `study_sessions` log, `error_log` CRUD, `source_materials` upload/paste CRUD (`source-{add,update,toggle,delete}`), and curated flashcard CRUD (`flashcards-commit`, `flashcard-{update,delete}`).
  - `planner.py` & `gcal.py`: deterministic study-plan builder supporting multi-day `study_days` modules and dedicated `review_weekdays`, plus incremental Google Calendar sync (`gcal_last_pushed_at`, chapter titles + LO previews, horizon window) and RFC 5545 `.ics` export (`/cal/export.ics`).
  - `ai_flows.py` & `prompts.py`: Gemini endpoints + `select_priority_points()` (Untested -> Incorrect -> Lowest-Retention Decayed) + flexible custom practice generation (`style`, `difficulty`, `source_scope`, `focus_prompt`, stacked `custom_mcqs`, user sources & error-log traps) + non-mutating flashcard drafting (`/gemini/draft-flashcards`) grounded in checklist/LO bullets, notes & error log for human review before committing.
  - `http_app.py`: `/api/health`, `/api/subjects`, `/api/config`, `/api/usage`, `/api/conversations`, `/api/<slug>/*` (including `/progress/session-log`, `/progress/error-log-{add,toggle,delete}`, `/progress/source-{add,update,toggle,delete}`, `/progress/flashcards-commit`, `/progress/flashcard-{update,delete}`, `/gemini/draft-flashcards`, `/cal/export.ics`), `/mcp`, `/.well-known/oauth-*`, `/oauth/{register,authorize,token}`, `/core/*`, `/launcher/*`, `/<slug>/{images,media}/*` with `is_relative_to()` traversal checks.
  - `mcp.py` & `mcp_oauth.py`: zero-dependency Streamable HTTP MCP server (10 read-only Study Hub tools, 1 read-only Calendar/Tasks tool, 5 Google Calendar/Tasks sync tools, `studyhub://` resources) with OAuth 2.1 + PKCE + stateless DCR.
- **`core/web/js/`**:
  - `state.js`, `api.js`, `icons.js`, `math.js`, `mermaid.js`, `domain.js`.
  - `components/`: `ui.js`, `modal.js`, `mcq.js`, `flashcard.js`, `evalCard.js`, `problem.js`, `askThread.js`.
  - `features/`: `shell.js` (`appHooks`), `studyTimer.js`, `unitQuiz.js`, `moduleChecklist.js`, `sourceMaterials.js`, `flashcardReview.js`, `quickLearn.js`, `videoStudy.js`, `textbook.js`, `notebooklm.js`, `studio.js`, `highlights.js`, `selectionCoach.js`, `readAloud.js`, `celebration.js`, `tocDock.js`.
  - `views/`: `dashboard.js`, `studyNotes.js`, `errorLog.js`, `deadlines.js`, `calendar.js`, `graph.js`, `skills.js`, `objective.js`, `module.js`, `usage.js`, `modals.js`.

## 2. CI/CD, Scripts & Tests

- **`scripts/validate.py`**: static check gate (Python compile, `node --check`, ES import DFS cycle check, CSS braces, zero emojis, secret/ignore guard, subject manifest/curriculum/study_notes schemas).
- **`tests/`**:
  - `test_config_env.py`: `STUDY_HUB_ENV`, platform vars, `STUDY_HUB_VERSION`, dotenv precedence, `push_notebooklm` local guard.
  - `test_decay_parity.py`: Python vs `node` ESM `domain.js` numerical parity + checklist priority queue + submission test.
  - `test_http_security.py`: in-process HTTP checks for `/api/health`, workspace routes, traversal blocking, and `ACCESS_CODE` auth gate.
  - `test_planner_and_cockpit.py`: `frm-part1` manifest/curriculum checks, multi-day & weekend-review planner tests, and HTTP tests for deadline seeding, session logging, and error-log CRUD.
  - `test_mcp.py`: Streamable HTTP MCP protocol, read-only tool & non-mutation checks, mocked Google Calendar/Tasks sync, and OAuth 2.1 + PKCE + DCR + scope enforcement tests.
- **`scripts/sync_assets.py`**: copies or `gcloud storage rsync`s subject images/media without hardcoding slugs.
- **`.github/workflows/ci.yml` & `cd.yml`**, **`cloudbuild.yaml`**, **`deploy/deploy.sh`**, **`deploy/service.yaml.example`**, **`deploy/configure-gcs-versioning.sh`**: parameterized build/test/canary deploy pipeline.

## 3. Rules

- Never use external runtime or test dependencies.
- Never include emojis in code, docs, workflows, or scripts.
- Never read/modify/commit real `core/data/{config,gcal,usage,conversations}.json`, `.env*`, or `subjects/*/data/progress.json`.
