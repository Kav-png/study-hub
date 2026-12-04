# Study Hub — Universal Portfolio & Learning Workspace

A zero-dependency, local-first, multi-workspace study platform built around a **3-folder architecture** (`core/`, `launcher/`, `subjects/`). Launch into a **PS5-style keyboard-driven home screen at `/`** to glide across all your study tracks and custom workspaces with arrow keys, and open any subject at **`/<slug>`** (for example, `/dp-750` or `/template`).

> Coding agents working in this repository should read [`AGENTS.md`](./AGENTS.md) first — all shared UI primitives and backend logic live in `core/`, and changes should be made there unless explicitly scoped to a single subject.

---

## 1. Quick Start

Run from the `study-hub/` directory:

```bash
# Optional: supply a Gemini API key (or configure it in-app via Settings)
export GEMINI_API_KEY="your-api-key"

python3 -B server.py
```

- **PS5 Launcher:** `http://127.0.0.1:8750/` (`←`/`→` arrows to browse, `Enter` to open, `1`–`9` to jump, `n` to create a new workspace)
- **DP-750 Workspace:** `http://127.0.0.1:8750/dp-750`
- **MITx 18.6501x Statistics Workspace:** `http://127.0.0.1:8750/mitx-stats`
- **MITx 6.431x Probability Workspace:** `http://127.0.0.1:8750/mitx-prob`
- **Starter Template Workspace:** `http://127.0.0.1:8750/template`

CLI flags:

```bash
python3 -B server.py --host 127.0.0.1 --port 8750 --rebuild
```

---

## 2. The 3-Folder Architecture

```text
study-hub/
├── server.py                      # Slim CLI entrypoint (--host, --port, --rebuild; honors Cloud Run $PORT)
├── Dockerfile                     # Self-contained Cloud Run image (excludes local config.json)
├── deploy/cloud-run-guide.md      # Private Google Cloud Run + Google Sign-In + GCS persistence guide
├── README.md                      # Human-oriented architecture & usage guide
├── AGENTS.md                      # Best practices for coding agents (edit core/ by default)
├── core/                          # FOLDER 1: Shared Universal Engine (single source of truth)
│   ├── backend/
│   │   ├── auth.py                # Optional stdlib Google Sign-In OAuth2 gate (ALLOWED_EMAILS allowlist)
│   │   ├── config.py              # Shared paths (+ STUDY_HUB_DATA_DIR for GCS mounts), ApiError, Gemini config
│   │   ├── gemini.py              # Shared Gemini REST client, cost ledger, monthly forecast & Ask threads
│   │   ├── progress.py            # Per-subject progress persistence, Ebbinghaus decay, video notes & pace scoring
│   │   ├── prompts.py             # Subject-parameterized Gemini prompt builders (coach, video notes, Ask, textbook, proofs)
│   │   ├── ai_flows.py            # Subject-scoped /api/<slug>/gemini/* endpoints
│   │   ├── notebooklm.py          # Clean Markdown & full-course ZIP source pack builder for NotebookLM
│   │   ├── registry.py            # Auto-discovers subjects/*/subject.json + workspace creator
│   │   └── http_app.py            # Serves /, /launcher/*, /core/*, /<slug>, /<slug>/media/*, /api/<slug>/*
│   ├── data/                      # Shared config.json (chmod 0600, gitignored), usage.json & conversations.json
│   └── web/                       # Reusable frontend mounted at /core/* for every workspace
│       ├── index.html             # Universal SPA shell parameterized from subject.json
│       ├── styles.css             # Clean macOS Dark lowercase theme (shared across all workspaces)
│       ├── vendor/katex/          # Offline KaTeX math renderer bundle (zero external CDN calls)
│       └── js/
│           ├── main.js            # Bootstraps /<slug>, applies subject accent/title/icon
│           ├── state.js           # Reactive workspace store
│           ├── api.js             # Auto-prefixes subject API calls with /api/<slug>/...
│           ├── icons.js           # Offline inline Lucide SVG set + DOM hydrator (zero emojis)
│           ├── math.js            # Offline KaTeX rendering, brace repair, currency-safe $, & math expression grader
│           ├── domain.js          # Decay math, readiness, Start Next, parameterized graph model
│           ├── components/        # Reusable UI primitives (ui + renderTrajectoryChart, modal, mcq, flashcard, evalCard, problem, askThread)
│           ├── features/          # Shared capabilities (shell, quickLearn, videoStudy, notebooklm, textbook, unitQuiz, studio, highlights, selectionCoach, readAloud, celebration, tocDock)
│           └── views/             # Shared screens (dashboard, graph, skills, objective, module, usage, modals)
├── launcher/                      # FOLDER 2: PS5-Style Spatial Home Screen (served at /)
│   ├── index.html                 # Full-bleed ambient hero + horizontal squircle tile carousel
│   ├── launcher.css               # PS5 dark glass tile dock, ambient glow, telemetry layout
│   └── launcher.js                # Arrow-key/keyboard nav, Web Audio ticks, live stats, + new workspace modal
└── subjects/                      # FOLDER 3: Pluggable Workspaces (each folder = /<slug>)
    ├── dp-750/                    # Azure Databricks DP-750 workspace (/dp-750)
    ├── mitx-stats/                # MITx 18.6501x Fundamentals of Statistics (/mitx-stats)
    ├── mitx-prob/                 # MITx 6.431x Probability (/mitx-prob)
    └── template/                  # Minimal live starter blueprint (/template)
        ├── subject.json           # Manifest (title, accent, icon, ai_persona, concept_hubs, images_dir, media_dir)
        └── data/
            ├── curriculum.json    # Compiled domains, objectives, modules, units (videos/slides/problems), flashcards
            └── progress.json      # Isolated study history, decay state, notes, video_notes, custom cards/links
```

---

## 3. Why This Structure?

- **Edit once in `core/`, upgrade every workspace:** Reusable UI primitives (`components/` — including the multi-turn `askThread` modal, `problem` STEM grader, and `renderTrajectoryChart` SVG spend forecaster), interactive capabilities (`features/` — per-video 3-mode transcript AI bar, hover-selection `ask` with follow-ups & flashcard conversion, textbook synthesizer, read-aloud, 3D spatial outline rail, confetti/chimes, flashcards, adaptive quizzes, knowledge graph), and backend persistence/AI flows live exclusively in `core/`.
- **Clean URL routing per workspace:** `/` opens the PS5 launcher; every folder inside `subjects/<slug>/` automatically mounts at `/<slug>` with isolated `data/progress.json`, isolated `/<slug>/images/*` & `/<slug>/media/*` (HTTP Range video streaming), and shared Gemini settings, monthly spend trajectory forecast, and saved Ask conversations on `#usage`.
- **Zero dependencies & zero build step:** Python 3.11+ stdlib + native browser ES modules + vendored offline KaTeX + Web Speech API + Web Audio API + Canvas2D.

---

## 4. Adding a New Subject or Study App

### Option A — Right from the PS5 Launcher
Press `→` to the **`new workspace`** tile (or press `n`), choose a title, URL slug (e.g. `system-design`), accent color, and icon, and click **create & open**. The backend scaffolds `subjects/<slug>/` live on disk without restarting the server.

### Option B — Manually in `subjects/`
1. Copy `subjects/template/` to `subjects/<your-slug>/`.
2. Update `subject.json` (`slug`, `short_name`, `title`, `subtitle`, `accent`, `icon`, `ai_persona`, `concept_hubs`).
3. Populate `data/curriculum.json` directly or add a subject-specific `build_content.py` script.
4. Restart `python3 -B server.py` and open `http://127.0.0.1:8750/<your-slug>`.

---

## 5. Private Cloud Run Hosting & Redeploying

Study Hub is also hosted privately on Google Cloud Run (locked to the owner's Google account via built-in OAuth 2.0 in `core/backend/auth.py`, scaling to zero when idle, with persistent `progress.json` / `usage.json` / `conversations.json` on Cloud Storage):

- **Live URL:** `https://study-hub-524952011055.us-central1.run.app` (sign out at `/auth/logout`)
- **GCP Project / Region:** `gen-lang-client-0676830015` (`Study`) · `us-central1`
- **Persistent Bucket:** `gs://study-hub-data-0676830015` mounted at `/mnt/study-data` (`STUDY_HUB_DATA_DIR`)
- **Secrets (Secret Manager):** `study-hub-gemini-api-key`, `study-hub-session-secret`, `study-hub-google-client-secret`

To rebuild and push local edits live (run from the parent workspace root):

```bash
gcloud builds submit . --config=study-hub/cloudbuild.yaml --ignore-file=.dockerignore --region=us-central1 --project=gen-lang-client-0676830015 --quiet
gcloud run deploy study-hub --image=us-central1-docker.pkg.dev/gen-lang-client-0676830015/study-hub/app:latest --region=us-central1 --project=gen-lang-client-0676830015 --quiet
```

See [`deploy/cloud-run-guide.md`](./deploy/cloud-run-guide.md) for the full initial setup reference.
