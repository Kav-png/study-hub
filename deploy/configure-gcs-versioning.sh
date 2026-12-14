#!/usr/bin/env bash
set -euo pipefail

# Configure GCS Object Versioning + 30-version lifecycle retention on the persistent data bucket.
# Safe by default: previews commands unless --apply is passed.

BUCKET="${GCS_DATA_BUCKET:-}"
APPLY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bucket)
      BUCKET="${2:-}"
      shift 2
      ;;
    --apply)
      APPLY=1
      shift
      ;;
    --dry-run)
      APPLY=0
      shift
      ;;
    *)
      echo "Usage: $0 --bucket <bucket-name> [--apply | --dry-run]" >&2
      exit 1
      ;;
  esac
done

BUCKET="${BUCKET#gs://}"
BUCKET="${BUCKET%/}"

if [[ -z "${BUCKET}" ]]; then
  echo "Error: --bucket <name> or GCS_DATA_BUCKET env var is required." >&2
  exit 1
fi

LIFECYCLE_JSON="$(mktemp)"
trap 'rm -f "${LIFECYCLE_JSON}"' EXIT
cat > "${LIFECYCLE_JSON}" <<'EOF'
{
  "rule": [
    {
      "action": { "type": "Delete" },
      "condition": {
        "isLive": false,
        "numNewerVersions": 30
      }
    }
  ]
}
EOF

ATTRIBUTION="agent-skills/1.0 (skill:gcloud; plugin:google-cloud-developer)"

if [[ "${APPLY}" != "1" ]]; then
  echo "[dry-run] Commands that would run against gs://${BUCKET}:"
  echo "  gcloud storage buckets update gs://${BUCKET} --versioning --quiet"
  echo "  gcloud storage buckets update gs://${BUCKET} --lifecycle-file=${LIFECYCLE_JSON} --quiet"
  echo "Lifecycle rule preview:"
  cat "${LIFECYCLE_JSON}"
  exit 0
fi

echo "Enabling object versioning on gs://${BUCKET}..."
CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="${ATTRIBUTION}" \
  gcloud storage buckets update "gs://${BUCKET}" --versioning --quiet

echo "Applying 30-noncurrent-version lifecycle retention policy..."
CLOUDSDK_METRICS_REQUEST_ATTRIBUTION="${ATTRIBUTION}" \
  gcloud storage buckets update "gs://${BUCKET}" --lifecycle-file="${LIFECYCLE_JSON}" --quiet

echo "Done: gs://${BUCKET} object versioning + lifecycle policy configured."
