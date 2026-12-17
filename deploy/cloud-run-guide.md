# Hosting Study Hub Privately on Google Cloud Run

Deploy `study-hub/` onto Google Cloud Run (scales to zero when idle) locked strictly to **your account** via built-in Google Sign-In OAuth 2.0 and/or an optional `ACCESS_CODE` passcode, backed by persistent Cloud Storage (GCS) progress files.

> Local development stays unchanged: auth stays disabled locally unless `GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET` + `ALLOWED_EMAILS`, or `ACCESS_CODE`, are set. See [`ci-cd-guide.md`](./ci-cd-guide.md) for GitHub Actions CI/CD, Docker Compose, and generic container hosting.

---

## 1. One-Time GCP Project & OAuth Setup

1. **Create or select a GCP project** with billing enabled in [Google Cloud Console](https://console.cloud.google.com/).
2. **Enable APIs:** Cloud Run Admin API, Cloud Build API, Artifact Registry API, Cloud Storage API, Secret Manager API.
3. **Create an Artifact Registry Docker repository** (e.g. `study-hub` in `us-central1`).
4. **Create a Cloud Storage bucket** (e.g. `study-hub-data-<your-id>`, Standard class, matching region `us-central1`, Public access prevention ON).
   - Enable object versioning + 30-version retention so `progress.json` history is recoverable:
     ```bash
     ./deploy/configure-gcs-versioning.sh --bucket study-hub-data-<your-id> --apply
     ```
   - Sync subject static images into the bucket (optional, keeps container images small):
     ```bash
     python3 -B scripts/sync_assets.py --target gcs --bucket study-hub-data-<your-id> --apply
     ```
5. **Create a Google OAuth 2.0 Client ID** (APIs & Services -> Credentials -> Create Credentials -> OAuth client ID -> **Web application**):
   - Configure the OAuth consent screen as **External** -> **Testing**, and add **only your Gmail address** under *Test users*.
   - After your first Cloud Run deploy, add `https://<your-service-url>/auth/callback` under **Authorized redirect URIs**.

---

## 2. Environment Variables & Secrets on Cloud Run

Configure these via Secret Manager + Cloud Run (or customize [`service.yaml.example`](./service.yaml.example)):

| Variable | Type | Value |
|---|---|---|
| `STUDY_HUB_ENV` | Plain env var | `production` |
| `STUDY_HUB_DATA_DIR` | Plain env var | `/mnt/study-data` (GCS bucket mounted at `/mnt/study-data`) |
| `ALLOWED_EMAILS` | Plain env var | `your-email@gmail.com` (strict allowlist) |
| `GOOGLE_CLIENT_ID` | Plain env var | Your OAuth 2.0 Web Client ID |
| `GOOGLE_CLIENT_SECRET` | **Secret Manager** | Your OAuth 2.0 Client Secret |
| `SESSION_SECRET` | **Secret Manager** | Random 32-byte hex string (`openssl rand -hex 32`) |
| `GEMINI_API_KEY` | **Secret Manager** | Your Google AI Studio Gemini API key |
| `ACCESS_CODE` | **Secret Manager** | Optional passcode to unlock without Google OAuth login (ensure runtime SA has `roles/secretmanager.secretAccessor`) |

*(Optional: set `PUBLIC_BASE_URL=https://...` if attaching a custom domain.)*

---

## 3. Standalone Build & Canary Deploy

`Dockerfile` and `cloudbuild.yaml` build directly from `study-hub/` (using `.dockerignore` so local `config.json`, `gcal.json`, `usage.json`, `conversations.json`, `.env*`, and `subjects/*/data/progress.json` never enter the build context). If you want images bundled directly inside the container instead of synced to GCS, run `python3 -B scripts/sync_assets.py --target local --apply` first.

1. Verify leaf `gcloud` CLI flags with `gcloud help builds submit` and `gcloud help run deploy`.
2. Deploy with pre-flight CI validation + Cloud Build + zero-downtime canary probe + traffic promotion:

```bash
GCP_PROJECT=your-gcp-project GCP_REGION=us-central1 ./deploy/deploy.sh
```

Or run the Cloud Build + Cloud Run steps explicitly from `study-hub/`:

```bash
VERSION_TAG="v$(tr -d '[:space:]' < VERSION)"
gcloud builds submit . \
  --config=cloudbuild.yaml \
  --substitutions=_REGION=us-central1,_REPO=study-hub,_IMAGE_NAME=app,_IMAGE_TAG="${VERSION_TAG}" \
  --region=us-central1 --project=your-gcp-project --quiet

gcloud run deploy study-hub \
  --image=us-central1-docker.pkg.dev/your-gcp-project/study-hub/app:"${VERSION_TAG}" \
  --no-traffic --tag=canary \
  --region=us-central1 --project=your-gcp-project --quiet
```

Cloud Run service defaults recommended:
- Container port `8080`, Memory `512Mi`, CPU `1`
- Min instances `0`, Max instances `1` (avoids concurrent JSON file writes on GCS FUSE)
- Allow unauthenticated HTTP invocations on Cloud Run so `/auth/login` can render; every app and `/api/*` route enforces your session cookie (`/api/health` returns only `{"ok": true}` when locked).
- Volume mount: your GCS bucket mounted at `/mnt/study-data`.

---

## 4. Declarative Manifest & Security Checklist

- Use [`service.yaml.example`](./service.yaml.example) as a baseline for declarative `gcloud run services replace` deployments with startup/liveness probes on `/api/health`.
- Signing in with any Google account outside `ALLOWED_EMAILS` returns `403 Access Denied`.
- Cookies are `HttpOnly; SameSite=Lax; Secure` (over HTTPS) and signed with HMAC-SHA256 (`SESSION_SECRET`).
- Sign out anytime by visiting `/auth/logout`.

---

## 5. Connecting Gemini UI via Remote MCP

Study Hub exposes a Streamable HTTP MCP server at `https://<your-service-url>/mcp` protected by OAuth 2.1 + PKCE + Dynamic Client Registration (DCR):

1. Ensure `SESSION_SECRET` is configured via Secret Manager so OAuth client registrations and tokens survive Cloud Run cold starts.
2. If you want Gemini to read/sync Google Calendar and Google Tasks, open any Study Hub workspace's **calendar** view once and complete the Google Calendar OAuth connection (`gcal.json`).
3. In `gemini.google.com`, go to **Settings -> Connected Apps -> Custom apps -> Add a custom app** and enter `https://<your-service-url>/mcp`.
4. Complete the Study Hub sign-in + MCP consent prompt to authorize `mcp:read` (read-only Study Hub dates, progress, notes, and resources) and `mcp:gcal` (Google Calendar and Google Tasks sync).
5. If your client requires pre-registered OAuth credentials instead of DCR, set `MCP_OAUTH_CLIENT_ID`, `MCP_OAUTH_CLIENT_SECRET`, and optionally `MCP_OAUTH_REDIRECT_URIS`.
