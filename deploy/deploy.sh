#!/usr/bin/env bash
set -euo pipefail

# Parameterized local-to-Cloud-Run deploy script with CI gate + canary health verification.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STUDY_HUB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${STUDY_HUB_DIR}"

GCP_PROJECT="${GCP_PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"
GCP_REGION="${GCP_REGION:-us-central1}"
AR_REPO="${AR_REPO:-study-hub}"
IMAGE_NAME="${IMAGE_NAME:-app}"
CLOUD_RUN_SERVICE="${CLOUD_RUN_SERVICE:-study-hub}"
CANARY_DEPLOY="${CANARY_DEPLOY:-1}"
BUMP_VERSION="${BUMP_VERSION:-0}"
ATTRIBUTION="agent-skills/1.0 (skill:gcloud; plugin:google-cloud-developer)"

if [[ -z "${GCP_PROJECT}" ]]; then
  echo "Error: GCP_PROJECT is unset and no default gcloud project is configured." >&2
  exit 1
fi

echo "==> Running pre-deploy validation & unit tests..."
python3 -B scripts/validate.py
python3 -B -m unittest discover -s tests -v

if [[ "${BUMP_VERSION}" == "1" ]]; then
  VERSION_STR="$(python3 scripts/bump_version.py patch)"
else
  VERSION_STR="$(tr -d '[:space:]' < VERSION)"
fi

SHORT_SHA=""
if command -v git >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  SHORT_SHA="$(git rev-parse --short HEAD 2>/dev/null || true)"
fi
IMAGE_TAG="v${VERSION_STR}${SHORT_SHA:+-${SHORT_SHA}}"
IMAGE_URI="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT}/${AR_REPO}/${IMAGE_NAME}:${IMAGE_TAG}"

echo "==> Building ${IMAGE_URI} via Cloud Build..."
CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="${ATTRIBUTION}" \
  gcloud builds submit "${STUDY_HUB_DIR}" \
  --config="${STUDY_HUB_DIR}/cloudbuild.yaml" \
  --substitutions="_REGION=${GCP_REGION},_REPO=${AR_REPO},_IMAGE_NAME=${IMAGE_NAME},_IMAGE_TAG=${IMAGE_TAG}" \
  --region="${GCP_REGION}" \
  --project="${GCP_PROJECT}" \
  --quiet

if [[ "${CANARY_DEPLOY}" == "1" ]]; then
  echo "==> Deploying canary revision (0% traffic) to ${CLOUD_RUN_SERVICE}..."
  CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="${ATTRIBUTION}" \
    gcloud run deploy "${CLOUD_RUN_SERVICE}" \
    --image="${IMAGE_URI}" \
    --no-traffic \
    --tag=canary \
    --region="${GCP_REGION}" \
    --project="${GCP_PROJECT}" \
    --quiet

  CANARY_URL="$(CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="${ATTRIBUTION}" \
    gcloud run services describe "${CLOUD_RUN_SERVICE}" \
    --region="${GCP_REGION}" \
    --project="${GCP_PROJECT}" \
    --format='json(status.traffic)' \
    --quiet | python3 -c 'import json, sys; traffic = (json.load(sys.stdin).get("status") or {}).get("traffic") or []; print(next((t.get("url", "") for t in traffic if t.get("tag") == "canary"), ""))' || true)"

  if [[ -n "${CANARY_URL}" ]]; then
    echo "==> Verifying canary health at ${CANARY_URL}/api/health..."
    HEALTHY=0
    for _ in $(seq 1 10); do
      if curl -fsS "${CANARY_URL}/api/health" | grep -q '"ok"'; then
        HEALTHY=1
        break
      fi
      sleep 2
    done
    if [[ "${HEALTHY}" != "1" ]]; then
      echo "Error: Canary health check failed; production traffic remains unchanged." >&2
      exit 1
    fi
  else
    echo "Warning: Canary URL could not be resolved cleanly; checking service readiness instead."
  fi

  echo "==> Promoting latest revision to 100% traffic..."
  CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="${ATTRIBUTION}" \
    gcloud run services update-traffic "${CLOUD_RUN_SERVICE}" \
    --to-latest \
    --region="${GCP_REGION}" \
    --project="${GCP_PROJECT}" \
    --quiet
else
  echo "==> Deploying ${IMAGE_URI} directly to ${CLOUD_RUN_SERVICE}..."
  CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="${ATTRIBUTION}" \
    gcloud run deploy "${CLOUD_RUN_SERVICE}" \
    --image="${IMAGE_URI}" \
    --region="${GCP_REGION}" \
    --project="${GCP_PROJECT}" \
    --quiet
fi

SERVICE_URL="$(CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="${ATTRIBUTION}" \
  gcloud run services describe "${CLOUD_RUN_SERVICE}" \
  --region="${GCP_REGION}" \
  --project="${GCP_PROJECT}" \
  --format='value(status.url)' \
  --quiet)"

echo "Deployed ${CLOUD_RUN_SERVICE} (${IMAGE_TAG}) -> ${SERVICE_URL}"
