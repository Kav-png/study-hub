# Hosting Study Hub Privately on Google Cloud Run (Personal Google Account)

Deploy `study-hub/` onto Google Cloud Run (scales to zero when idle, typically \$0–\$2/month inside GCP's Free Tier / \$300 credit) locked strictly to **your single Google account** via built-in Google Sign-In OAuth 2.0 + persistent Cloud Storage (GCS) progress storage.

> Local development stays 100% unchanged: Google Sign-In activates **only** when `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `ALLOWED_EMAILS` are set.

---

## 1. One-Time GCP Project & OAuth Setup (Google Cloud Console)

1. **Create or select a GCP project** linked to your \$300 free-trial billing account in [Google Cloud Console](https://console.cloud.google.com/).
2. **Enable APIs:** Cloud Run Admin API, Cloud Build API, Artifact Registry API, Cloud Storage API, Secret Manager API.
3. **Create a Cloud Storage bucket** (e.g. `study-hub-data-<your-id>`, Standard class, single region matching Cloud Run such as `us-central1`, Public access prevention ON).
   - Mounted inside Cloud Run at `/mnt/study-data` via `STUDY_HUB_DATA_DIR=/mnt/study-data` so `progress.json`, `usage.json`, and `conversations.json` persist across restarts (first boot automatically seeds from the bundled files).
4. **Create a Google OAuth 2.0 Client ID** (APIs & Services -> Credentials -> Create Credentials -> OAuth client ID -> **Web application**):
   - First configure the **OAuth consent screen** as **External** -> **Testing** mode, and add **only your Gmail address** under *Test users* (double protection alongside `ALLOWED_EMAILS`!).
   - After creating the Web Client ID, save the **Client ID** and **Client Secret**.
   - Once Cloud Run gives you your service URL (`https://study-hub-xxxx.run.app`), add this Authorized Redirect URI to the OAuth Client:
     `https://study-hub-xxxx.run.app/auth/callback`

---

## 2. Required Environment Variables & Secrets on Cloud Run

Configure these in **Cloud Run -> Edit & Deploy New Revision -> Variables & Secrets**:

| Variable | Type | Value |
|---|---|---|
| `ALLOWED_EMAILS` | Plain env var | `your-email@gmail.com` (strict single-account allowlist) |
| `GOOGLE_CLIENT_ID` | Plain env var | Your OAuth 2.0 Web Client ID |
| `STUDY_HUB_DATA_DIR` | Plain env var | `/mnt/study-data` (mount your GCS bucket here under **Volumes**) |
| `GOOGLE_CLIENT_SECRET` | **Secret Manager** | Your OAuth 2.0 Client Secret |
| `SESSION_SECRET` | **Secret Manager** | Random 32-byte hex string (`openssl rand -hex 32`) |
| `GEMINI_API_KEY` | **Secret Manager** | Your Google AI Studio Gemini API key |

*(Optional: set `PUBLIC_BASE_URL=https://study-hub-xxxx.run.app` if you attach a custom domain.)*

---

## 3. Deploying (Google Cloud Shell or Local `gcloud` CLI)

1. Verify `gcloud` CLI is installed (`gcloud --version`) or open **Google Cloud Shell** in your browser.
2. Validate leaf command flags with `gcloud help run deploy` and `gcloud help builds submit` before executing.
3. Build the container image from the repository root using `study-hub/Dockerfile` (which respects `.dockerignore` and strips `config.json`) and push to Artifact Registry.
4. Deploy to Cloud Run with:
   - Container port `8080`
   - Min instances `0` (scales to zero when idle), Max instances `1` (avoids concurrent JSON file writes across containers on GCS FUSE)
   - Memory `512Mi`, CPU `1`
   - Allow unauthenticated HTTP invocations on Cloud Run itself (so the built-in `/auth/login` Google Sign-In screen is reachable; every app & API route is locked behind your verified `ALLOWED_EMAILS` session cookie)
   - Volume mount: your GCS bucket mounted at `/mnt/study-data`
5. Copy the resulting `https://...run.app` URL into your OAuth Client's **Authorized redirect URIs** as `https://...run.app/auth/callback`.

---

## 4. Redeploying Future Updates (Live Service)

- **Service:** `study-hub` in project `gen-lang-client-0676830015` (`us-central1`)
- **Live URL:** `https://study-hub-524952011055.us-central1.run.app`
- **Persistent Bucket:** `gs://study-hub-data-0676830015` (`/mnt/study-data`)

Run from `/Users/kavyakapadia/Developer/Claude/Scripts`:

```bash
gcloud builds submit . --config=study-hub/cloudbuild.yaml --ignore-file=.dockerignore --region=us-central1 --project=gen-lang-client-0676830015 --quiet
gcloud run deploy study-hub --image=us-central1-docker.pkg.dev/gen-lang-client-0676830015/study-hub/app:latest --region=us-central1 --project=gen-lang-client-0676830015 --quiet
```

---

## 5. Security Checklist

- Anyone visiting your URL without a valid signed session cookie sees only the **Sign in with Google** screen (`/api/*` returns `401`; `/api/health` returns only `{"ok": true}`).
- Signing in with any Google account other than `ALLOWED_EMAILS` returns `403 Access Denied`.
- Cookies are `HttpOnly; SameSite=Lax; Secure` (over HTTPS) and signed with HMAC-SHA256 (`SESSION_SECRET`).
- Sign out anytime by visiting `/auth/logout`.
