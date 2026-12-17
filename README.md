# Study Hub — Universal Portfolio & Learning Workspace

A zero-dependency, environment-agnostic, multi-workspace study platform built around a **3-folder architecture** (`core/`, `launcher/`, `subjects/`). Launch into a **PS5-style keyboard-driven home screen at `/`** to glide across all your study tracks and custom workspaces with arrow keys, and open any subject at **`/<slug>`** (for example, `/dp-750` or `/template`).

> Coding agents working in this repository should read [`AGENTS.md`](./AGENTS.md) and [`.agents/skills/study-hub-dev/SKILL.md`](./.agents/skills/study-hub-dev/SKILL.md) first — all shared UI primitives and backend logic live in `core/`.

---

## 1. Quick Start (Local, Docker & Offline-Ready)

### Option A — Native Python (Zero Dependencies, Offline-Ready)

```bash
make dev
# or
./start_local.sh        # starts on port 8751 and opens in your browser
# or directly:
python3 -B server.py --host 127.0.0.1 --port 8750
```

Configuration defaults can live in `.env.local` (see [`.env.example`](./.env.example)), with real process environment variables always taking precedence.

### Option B — Local Container (Matches Cloud Production)

```bash
cp .env.example .env.local
make docker-dev         # builds Dockerfile and persists state in ./local-data
```

### Workspaces & Sync

- **Local <-> Cloud Sync:** When running locally (`STUDY_HUB_ENV=local`) with `STUDY_HUB_CLOUD_URL` set, click **connect & sync** in the sidebar footer to sync progress bi-directionally.
- **PS5 Launcher:** `http://127.0.0.1:8750/` (`<-`/`->` arrows to browse, `Enter` to open, `1`–`9` to jump, `n` to create a new workspace)
- **FRM Part I Workspace:** `http://127.0.0.1:8750/frm-part1`
- **DP-750 Workspace:** `http://127.0.0.1:8750/dp-750`
- **MITx 18.6501x Statistics Workspace:** `http://127.0.0.1:8750/mitx-stats`
- **MITx 6.431x Probability Workspace:** `http://127.0.0.1:8750/mitx-prob`
- **Starter Template Workspace:** `http://127.0.0.1:8750/template`

---

## 2. Repository Structure

```text
study-hub/
├── server.py                          # CLI entrypoint (--host, --port, --rebuild; loads .env / .env.local defaults)
├── Makefile                           # Standardized dev, validate, test, smoke, Docker, sync, and deploy commands
├── Dockerfile                         # Standalone non-root container image built from study-hub/
├── docker-compose.yml                 # Local containerized runtime with ./local-data persistence
├── .dockerignore                      # Excludes local secrets, personal state, tests, and .env files from images
├── .env.example                       # Documented template for all runtime and deployment variables
├── cloudbuild.yaml                    # Parameterized Cloud Build CI gate + immutable image build
├── .github/
│   ├── dependabot.yml                 # Weekly Docker + GitHub Actions version updates
│   └── workflows/
│       ├── ci.yml                     # Static validation, stdlib unit + JS parity tests, Docker smoke check
│       └── cd.yml                     # WIF OIDC auth -> immutable build -> canary deploy -> health probe -> promote
├── deploy/
│   ├── deploy.sh                      # Parameterized CI-gated canary deploy script
│   ├── service.yaml.example           # Declarative Cloud Run Knative service template
│   ├── configure-gcs-versioning.sh    # Idempotent GCS Object Versioning + 30-version lifecycle setup
│   ├── ci-cd-guide.md                 # Environment-agnostic hosting & GitHub Actions CI/CD guide
│   └── cloud-run-guide.md             # Private Google Cloud Run + OAuth/Access Code + GCS persistence guide
├── scripts/
│   ├── validate.py                    # Zero-dep validator (syntax, ES cycles, CSS braces, emojis, secrets, schemas)
│   ├── sync_assets.py                 # Subject asset syncer (bundled local folders or GCS bucket)
│   ├── bump_version.py                # Patch/minor/major bumper for VERSION
│   └── push_notebooklm.py             # Strictly local-only NotebookLM exporter
├── tests/                             # Zero-dep unittest suite (env detection, Python vs JS parity, HTTP security)
├── core/                              # FOLDER 1: Shared Universal Engine (single source of truth)
│   ├── backend/                       # auth, config, gemini, progress, prompts, ai_flows, notebooklm, registry, gcal, planner, mcp, mcp_oauth, http_app
│   ├── data/                          # config.json (chmod 0600, gitignored), usage.json & conversations.json
│   └── web/                           # Universal SPA shell, CSS, vendored offline KaTeX & Mermaid, ES modules
├── launcher/                          # FOLDER 2: PS5-Style Spatial Home Screen (/)
└── subjects/                          # FOLDER 3: Pluggable Workspaces (each folder = /<slug>)
```

---

## 3. Why This Architecture?

- **Edit once in `core/`, upgrade every workspace:** Reusable UI primitives (`components/` — `askThread`, `problem` STEM grader, `renderTrajectoryChart`), interactive capabilities (`features/` — guided daily study timer `studyTimer.js`, 3-mode video notes, hover `ask`, unit/combined learning-objective checklists with coverage-driven quizzes, textbook synthesizer, uploaded/pasted user source notes & flexible custom question generator `sourceMaterials.js`, human-in-the-loop flashcard drafting & deck curation `flashcardReview.js`, read-aloud, 3D spatial outline rail, flashcards, knowledge graph), shared views (`views/errorLog.js`, `views/deadlines.js`, `views/calendar.js`), and backend persistence/AI flows live in `core/`.
- **Clean URL routing per workspace:** `/` opens the PS5 launcher; every folder inside `subjects/<slug>/` mounts at `/<slug>` with isolated `progress.json` (or `$STUDY_HUB_DATA_DIR/subjects/<slug>/progress.json`), `/<slug>/images/*`, `/<slug>/media/*` (HTTP Range video streaming), and shared Gemini spend tracking on `#usage`.
- **Zero dependencies & zero build step:** Python 3.11+ stdlib + native ES modules + vendored offline KaTeX + Mermaid v11.

---

## 4. Validation, Testing & CI/CD

Run all static, schema, parity, security, and HTTP smoke checks locally with zero third-party packages:

```bash
make validate    # Python/JS syntax, acyclic ES modules, CSS braces, zero-emoji, secret guard, subject JSON schemas
make test        # stdlib unittest suite + Node ES module decay/checklist parity + HTTP path-traversal & ACCESS_CODE auth
make smoke       # boots an ephemeral server with a temp data dir and verifies /, /api/health, /api/subjects, /dp-750
```

See [`deploy/ci-cd-guide.md`](./deploy/ci-cd-guide.md) for environment variables, asset sync (`scripts/sync_assets.py`), GitHub Actions Workload Identity Federation setup, GCS bucket versioning (`deploy/configure-gcs-versioning.sh`), and canary rollouts/rollbacks.

---

## 5. Adding a New Subject or Study App

- **Option A — PS5 Launcher:** Press `->` to the **`new workspace`** tile (or press `n`), enter title/slug/accent/icon, and click **create & open**.
- **Option B — Manually:** Copy `subjects/template/` to `subjects/<slug>/`, edit `subject.json` and `data/curriculum.json` (plus optional `data/study_notes.json`), and restart `server.py`.

---

## 6. Deadlines & Google Calendar

- `core/backend/planner.py`: deterministic study-plan builder (`POST /api/<slug>/plan/rebuild`) plus custom deadlines (`plan/deadline-save|toggle|delete`).
- `core/backend/gcal.py`: stdlib Google Calendar & Tasks sync with incremental event diffing (`gcal_last_pushed_at`), idempotent Google Tasks sync, and one-click RFC 5545 `.ics` export (`GET /api/<slug>/cal/export.ics`). Credentials and refresh tokens stay locally in `core/data/gcal.json` (`chmod 0600`, git-ignored).

---

## 7. Gemini UI & MCP Integration

- `core/backend/mcp.py` & `core/backend/mcp_oauth.py`: zero-dependency Streamable HTTP MCP server at `POST /mcp` with OAuth 2.1 + PKCE + Dynamic Client Registration (`/oauth/register`, `/oauth/authorize`, `/oauth/token`, `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`).
- **Read-only Study Hub access:** `list_subjects`, `get_schedule_and_deadlines`, `get_progress_summary`, `get_priority_topics`, `get_curriculum`, `get_study_notes`, `get_resources`, `get_error_log`, `get_content_pack`, `export_schedule_ics`, plus `studyhub://` MCP resources (`mcp:read`).
- **Google Calendar & Tasks sync:** read-only `get_google_calendar_and_tasks` (`mcp:read`) and write sync tools `sync_study_plan_to_google_calendar`, `sync_study_items_to_google_tasks`, `create_google_task`, `update_google_task_status`, `delete_google_task` (`mcp:gcal`).
- **Local vs Hosted:** When auth is disabled locally (`STUDY_HUB_ENV=local`), `POST /mcp` works without OAuth (`http://127.0.0.1:8750/mcp`). When hosted with Google OAuth or `ACCESS_CODE`, `/mcp` requires a Bearer token issued via OAuth 2.1/DCR (never cookies).
