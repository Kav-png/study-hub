# Environment-Agnostic Runtime & CI/CD Guide

`study-hub/` is self-contained, zero-dependency, and portable across local macOS/Linux Python, Docker Compose, Google Cloud Run, and generic container hosts (Fly.io, Railway, Render, or any VPS).

---

## 1. Pipeline Overview

```mermaid
flowchart LR
    Local["Local Dev (Makefile / Compose)"] --> PR["PR / Push CI (validate.py + unittest + Docker smoke)"]
    PR --> Build["Immutable Image Build (SHA tag + STUDY_HUB_VERSION)"]
    Build --> Canary["Deploy Canary Revision (0% traffic, tag=canary)"]
    Canary --> Probe["Health Probe (/api/health == ok)"]
    Probe -->|pass| Promote["Promote 100% Traffic (--to-latest)"]
    Probe -->|fail| SafeStop["Abort (Production Unchanged)"]
```

---

## 2. Environment Variables Reference

Copy [`.env.example`](../.env.example) to `.env.local` for local overrides or inject variables directly via your container runtime. Process environment variables always take precedence over `.env.local`, which overrides `.env`. Set `STUDY_HUB_DISABLE_DOTENV=1` in hermetic CI or test runs.

| Variable | Default | Purpose |
|---|---|---|
| `STUDY_HUB_ENV` | Auto (`local` or `production`) | Explicit environment (`local`, `staging`, `production`). Overrides platform auto-detection (`K_SERVICE`, `FLY_APP_NAME`, `RAILWAY_ENVIRONMENT`, `RENDER`, etc.). |
| `HOST` | `127.0.0.1` (`0.0.0.0` if `PORT` set) | HTTP bind address. |
| `PORT` | `8750` (`8080` in Docker) | HTTP listening port. |
| `STUDY_HUB_VERSION` | `VERSION` file | Overrides reported app version (set automatically in CI/Cloud Build via build arg). |
| `STUDY_HUB_DATA_DIR` | Bundled `core/data` | External persistent volume for `core/` runtime state and `subjects/<slug>/progress.json` (e.g. `/mnt/study-data`). |
| `STUDY_HUB_ASSETS_DIR` | Unset | Optional external directory containing `<slug>/{images,media}` overrides. |
| `STUDY_HUB_ASSETS_BASE_URL` | Unset | Optional CDN/bucket base URL exposed in `/api/config`. |
| `GEMINI_API_KEY` | Unset | Google AI Studio Gemini API key (can also be saved in local Settings when running locally). |
| `STUDY_HUB_CLOUD_URL` | Unset | Remote deployment base URL used by the local sidebar **sync progress** button. |
| `PUBLIC_BASE_URL` | Unset | Canonical external HTTPS URL for OAuth callbacks behind reverse proxies. |
| `ALLOWED_EMAILS` | Unset | Comma-separated Google account allowlist enabling the Google OAuth 2.0 gate. |
| `GOOGLE_CLIENT_ID` | Unset | OAuth 2.0 Web Client ID (from GCP Console). |
| `GOOGLE_CLIENT_SECRET` | Unset | OAuth 2.0 Web Client Secret (store in Secret Manager). |
| `SESSION_SECRET` | Ephemeral per-boot | 32-byte hex HMAC key for persistent 30-day session cookies across container restarts. |
| `ACCESS_CODE` | Unset | Optional standalone secret passcode enabling passwordless owner unlock alongside or without Google OAuth. |
| `GCP_PROJECT` | `gcloud` default | Target Google Cloud project used by `deploy/deploy.sh`. |
| `GCP_REGION` | `us-central1` | Artifact Registry and Cloud Run region. |
| `AR_REPO` | `study-hub` | Artifact Registry repository name. |
| `CLOUD_RUN_SERVICE` | `study-hub` | Target Cloud Run service name. |
| `GCS_DATA_BUCKET` | Unset | GCS bucket name used by `scripts/sync_assets.py` and `deploy/configure-gcs-versioning.sh`. |

---

## 3. Running Study Hub Anywhere

### Option A — Local Python (Zero Dependencies)

```bash
make dev
# or
./start_local.sh 8750
```

Local-only helpers such as `scripts/push_notebooklm.py` check `is_local_env()` and refuse to run when `STUDY_HUB_ENV` is non-local or any cloud runtime variable (`K_SERVICE`, `FLY_APP_NAME`, `STUDY_HUB_DATA_DIR`, etc.) is set.

### Option B — Local Docker Compose (Matches Production Container)

```bash
cp .env.example .env.local
# Populate GEMINI_API_KEY or optional STUDY_HUB_CLOUD_URL in .env.local
make docker-dev
```

Compose mounts `./local-data` at `/mnt/study-data` so local container progress persists across rebuilds without touching tracked repo files.

### Option C — Generic Container Hosts (Fly.io, Railway, Render, VPS)

Because `Dockerfile` builds directly from `study-hub/` as a non-root user (`appuser`) with a built-in `/api/health` `HEALTHCHECK`:

```bash
docker build --build-arg STUDY_HUB_VERSION="$(cat VERSION)" -t study-hub:latest .
docker run -d -p 8080:8080 \
  -e STUDY_HUB_ENV=production \
  -e STUDY_HUB_DATA_DIR=/mnt/study-data \
  -e SESSION_SECRET="$(openssl rand -hex 32)" \
  -e ACCESS_CODE="your-passcode" \
  -e GEMINI_API_KEY="your-key" \
  -v study-data:/mnt/study-data \
  study-hub:latest
```

---

## 4. Subject Static Asset Modes

`core/backend/registry.py` resolves each subject's `images` and `media` folders in priority order:

1. `$STUDY_HUB_ASSETS_DIR/<slug>/{images,media}` (if mounted externally)
2. `$STUDY_HUB_DATA_DIR/static-{images,media}/<slug>` (e.g. synced into the Cloud Run GCS mount so container images stay ~20 MiB)
3. Bundled `subjects/<slug>/{images,media}` (created by `scripts/sync_assets.py --target local --apply` for standalone image builds; git-ignored)
4. Relative `images_dir` / `media_dir` in `subjects/<slug>/subject.json` (e.g. sibling `../dp750-scraper/output/images` on your laptop)

Preview or run asset sync anytime with:

```bash
python3 -B scripts/sync_assets.py --target local --dry-run
python3 -B scripts/sync_assets.py --target gcs --bucket your-data-bucket --apply
```

---

## 5. GitHub Actions CI & Canary CD Setup

### Workflows Included
- [`.github/workflows/ci.yml`](../.github/workflows/ci.yml): runs on every push to `main` and every pull request:
  1. `python3 -B scripts/validate.py` (Python compile, `node --check`, ES module cycle check, CSS brace balance, zero-emoji check, secret/ignore leak check, all subject manifest/curriculum/study_notes schemas).
  2. `python3 -B -m unittest discover -s tests -v` (env detection, dotenv precedence, Python vs Node JS decay & checklist parity, priority queue, in-process HTTP path traversal & `ACCESS_CODE` auth).
  3. Standalone Docker build + live HTTP smoke test against `/api/health`, `/`, `/api/subjects`, and `/api/dp-750/study-notes`.
- [`.github/workflows/cd.yml`](../.github/workflows/cd.yml): runs on push to `main`, `v*` git tags, or manual `workflow_dispatch` (`staging` or `production`), building immutable `v<VERSION>-<sha>` tags, deploying `--no-traffic --tag=canary`, verifying `https://canary---.../api/health`, and only then routing 100% traffic via `--to-latest`.
- [`.github/dependabot.yml`](../.github/dependabot.yml): weekly automated PRs for base Docker image and GitHub Actions versions.

### One-Time GCP Workload Identity Federation (WIF) Setup

Use keyless OIDC authentication instead of long-lived JSON keys:

1. Create a Workload Identity Pool & Provider trusted to your GitHub repo (`attribute.repository == "OWNER/REPO"`).
2. Create a deployer Service Account with `roles/run.developer`, `roles/artifactregistry.writer`, and `roles/iam.serviceAccountUser` on the Cloud Run runtime service account, and bind `roles/iam.workloadIdentityUser` from your repo's WIF principal.
3. Configure GitHub Environments (`production`, optionally `staging`):
   - **Secrets:**
     - `GCP_WORKLOAD_IDENTITY_PROVIDER`: full resource name (`projects/PROJECT_NUMBER/locations/global/workloadIdentityPools/POOL/providers/PROVIDER`)
     - `GCP_SERVICE_ACCOUNT`: deployer service account email
   - **Variables:**
     - `GCP_PROJECT`: GCP project ID
     - `GCP_REGION`: e.g. `us-central1`
     - `AR_REPO`: e.g. `study-hub`
     - `CLOUD_RUN_SERVICE`: e.g. `study-hub` (or `study-hub-staging` in `staging`)

---

## 6. Operational Safety, Rollback & Data Recovery

### Manual Parameterized Deploy with Canary Gate

```bash
GCP_PROJECT=your-project GCP_REGION=us-central1 ./deploy/deploy.sh
```

Set `BUMP_VERSION=1` to auto-increment the patch number in `VERSION`, or `CANARY_DEPLOY=0` to bypass canary routing.

### Instant Cloud Run Rollback

If an issue is discovered after promotion, route 100% traffic back to a prior healthy revision immediately:

```bash
gcloud run revisions list --service=study-hub --region=us-central1 --project=your-project
gcloud run services update-traffic study-hub --to-revisions=<PREVIOUS_REVISION>=100 --region=us-central1 --project=your-project --quiet
```

### Protecting & Restoring `progress.json` on GCS

Enable GCS Object Versioning + a 30-version lifecycle retention rule on your persistent bucket:

```bash
./deploy/configure-gcs-versioning.sh --bucket your-data-bucket --dry-run
./deploy/configure-gcs-versioning.sh --bucket your-data-bucket --apply
```

List and restore an earlier version of a subject's progress anytime:

```bash
gcloud storage ls -a gs://your-data-bucket/subjects/dp-750/progress.json
gcloud storage cp "gs://your-data-bucket/subjects/dp-750/progress.json#<GENERATION>" gs://your-data-bucket/subjects/dp-750/progress.json
```
