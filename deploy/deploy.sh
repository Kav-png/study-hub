#!/usr/bin/env bash
set -euo pipefail

# Auto-bump version before every Cloud Build + Cloud Run deploy
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STUDY_HUB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
SCRIPTS_ROOT="$(cd "${STUDY_HUB_DIR}/.." && pwd)"

NEW_VER="$(python3 "${STUDY_HUB_DIR}/scripts/bump_version.py" patch)"
echo "Deploying study-hub v${NEW_VER}..."

IGNORE_TMP="$(mktemp)"
trap 'rm -f "${IGNORE_TMP}"' EXIT
cat > "${IGNORE_TMP}" <<'EOF'
*
!study-hub/
!study-hub/**
study-hub/**/__pycache__/
study-hub/**/*.pyc
study-hub/**/.DS_Store
study-hub/core/data/config.json
study-hub/core/data/usage.json
study-hub/core/data/conversations.json
study-hub/subjects/*/data/progress.json
!mitx-scraper/
!mitx-scraper/output/
!mitx-scraper/output/mitx-stats/
!mitx-scraper/output/mitx-stats/images/
!mitx-scraper/output/mitx-stats/images/**
!dp750-scraper/
!dp750-scraper/output/
!dp750-scraper/output/images/
!dp750-scraper/output/images/**
EOF

CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="agent-skills/1.0 (skill:gcloud)" \
  gcloud builds submit "${SCRIPTS_ROOT}" \
  --config="${STUDY_HUB_DIR}/cloudbuild.yaml" \
  --ignore-file="${IGNORE_TMP}" \
  --region=us-central1 \
  --project=gen-lang-client-0676830015 \
  --quiet

CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="agent-skills/1.0 (skill:gcloud)" \
  gcloud run deploy study-hub \
  --image=us-central1-docker.pkg.dev/gen-lang-client-0676830015/study-hub/app:latest \
  --region=us-central1 \
  --project=gen-lang-client-0676830015 \
  --quiet

echo "Deployed study-hub v${NEW_VER}"
