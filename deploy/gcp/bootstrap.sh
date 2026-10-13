#!/usr/bin/env bash
# One-time, idempotent Google Cloud setup for AquaLens.
#
# Creates (only if missing) in europe-west9 (Paris: Cloud Run Tier 1 pricing,
# 16 gCO2e/kWh location-based grid intensity, 96 % CFE — Google 2025 data):
#   - Artifact Registry (Docker) for the backend and frontend images
#   - Cloud SQL for PostgreSQL 16, smallest shared-core tier (PostGIS + pgvector)
#   - Secret Manager secrets (database URL; Gemini key is added by the owner)
#   - Two service accounts: runtime (least privilege) and CI deployer
#   - Workload Identity Federation for GitLab CI (OIDC): no service-account keys
#   - Budget alerts at 10 / 50 / 100 USD
#
# Usage (owner, after `gcloud auth login`):
#   PROJECT_ID=... BILLING_ACCOUNT=... ./deploy/gcp/bootstrap.sh
# Prints the non-secret values to store as GitLab CI/CD variables at the end.
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
: "${BILLING_ACCOUNT:?set BILLING_ACCOUNT (gcloud billing accounts list)}"
REGION="${REGION:-europe-west9}"
GITLAB_PROJECT_PATH="${GITLAB_PROJECT_PATH:-gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens}"
SQL_INSTANCE="${SQL_INSTANCE:-aqualens-pg}"
SQL_TIER="${SQL_TIER:-db-f1-micro}"
DB_NAME=aqualens
DB_USER=aqualens
AR_REPO=aqualens
RUNTIME_SA=aqualens-runtime
DEPLOYER_SA=aqualens-deployer
WIF_POOL=gitlab-pool
WIF_PROVIDER=gitlab

gc() { gcloud --project "$PROJECT_ID" --quiet "$@"; }
exists() { "$@" >/dev/null 2>&1; }

echo "==> APIs"
gc services enable run.googleapis.com sqladmin.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com iamcredentials.googleapis.com sts.googleapis.com \
  cloudscheduler.googleapis.com monitoring.googleapis.com billingbudgets.googleapis.com \
  cloudresourcemanager.googleapis.com

echo "==> Artifact Registry"
exists gc artifacts repositories describe "$AR_REPO" --location "$REGION" ||
  gc artifacts repositories create "$AR_REPO" --repository-format docker --location "$REGION" \
    --description "AquaLens images"
# Keep only the 10 most recent images per package to bound storage.
gc artifacts repositories set-cleanup-policies "$AR_REPO" --location "$REGION" --policy=- <<'JSON' || true
[{"name":"keep-recent","action":{"type":"Keep"},"mostRecentVersions":{"keepCount":10}},
 {"name":"delete-old","action":{"type":"Delete"},"condition":{"olderThan":"2592000s"}}]
JSON

echo "==> Cloud SQL (PostgreSQL 16, $SQL_TIER)"
if ! exists gc sql instances describe "$SQL_INSTANCE"; then
  gc sql instances create "$SQL_INSTANCE" --database-version POSTGRES_16 --edition ENTERPRISE \
    --tier "$SQL_TIER" --region "$REGION" --storage-size 10 --storage-type SSD \
    --no-storage-auto-increase --availability-type zonal --backup-start-time 03:00
fi
exists gc sql databases describe "$DB_NAME" --instance "$SQL_INSTANCE" ||
  gc sql databases create "$DB_NAME" --instance "$SQL_INSTANCE"
if ! exists gc secrets describe aqualens-database-url; then
  DB_PASS="$(openssl rand -base64 30 | tr -d '/+=' | cut -c1-32)"
  gc sql users create "$DB_USER" --instance "$SQL_INSTANCE" --password "$DB_PASS"
  CONN="$(gc sql instances describe "$SQL_INSTANCE" --format 'value(connectionName)')"
  printf 'postgresql+psycopg://%s:%s@/%s?host=/cloudsql/%s' "$DB_USER" "$DB_PASS" "$DB_NAME" "$CONN" |
    gc secrets create aqualens-database-url --data-file=- --replication-policy automatic
  unset DB_PASS
fi
exists gc secrets describe aqualens-gemini-api-key ||
  gc secrets create aqualens-gemini-api-key --replication-policy automatic

echo "==> Service accounts"
for sa in "$RUNTIME_SA" "$DEPLOYER_SA"; do
  exists gc iam service-accounts describe "$sa@$PROJECT_ID.iam.gserviceaccount.com" ||
    gc iam service-accounts create "$sa" --display-name "AquaLens $sa"
done
RUNTIME="$RUNTIME_SA@$PROJECT_ID.iam.gserviceaccount.com"
DEPLOYER="$DEPLOYER_SA@$PROJECT_ID.iam.gserviceaccount.com"
for role in roles/cloudsql.client roles/secretmanager.secretAccessor roles/monitoring.metricWriter; do
  gc projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$RUNTIME" --role "$role" >/dev/null
done
for role in roles/run.admin roles/artifactregistry.writer roles/cloudsql.client roles/monitoring.viewer; do
  gc projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$DEPLOYER" --role "$role" >/dev/null
done
gc iam service-accounts add-iam-policy-binding "$RUNTIME" --member "serviceAccount:$DEPLOYER" \
  --role roles/iam.serviceAccountUser >/dev/null

echo "==> Workload Identity Federation for GitLab CI"
PROJECT_NUMBER="$(gc projects describe "$PROJECT_ID" --format 'value(projectNumber)')"
exists gc iam workload-identity-pools describe "$WIF_POOL" --location global ||
  gc iam workload-identity-pools create "$WIF_POOL" --location global --display-name "GitLab CI"
exists gc iam workload-identity-pools providers describe "$WIF_PROVIDER" --location global --workload-identity-pool "$WIF_POOL" ||
  gc iam workload-identity-pools providers create-oidc "$WIF_PROVIDER" --location global \
    --workload-identity-pool "$WIF_POOL" --issuer-uri https://gitlab.com \
    --allowed-audiences https://gitlab.com \
    --attribute-mapping 'google.subject=assertion.sub,attribute.project_path=assertion.project_path,attribute.ref=assertion.ref,attribute.ref_type=assertion.ref_type' \
    --attribute-condition "assertion.project_path == '$GITLAB_PROJECT_PATH'"
gc iam service-accounts add-iam-policy-binding "$DEPLOYER" --role roles/iam.workloadIdentityUser \
  --member "principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$WIF_POOL/attribute.project_path/$GITLAB_PROJECT_PATH" >/dev/null

echo "==> Budget alerts (10 / 50 / 100 USD)"
if ! gcloud billing budgets list --billing-account "$BILLING_ACCOUNT" --format 'value(displayName)' 2>/dev/null | grep -qx 'AquaLens hackathon'; then
  gcloud billing budgets create --billing-account "$BILLING_ACCOUNT" --display-name 'AquaLens hackathon' \
    --budget-amount 100USD --filter-projects "projects/$PROJECT_ID" \
    --threshold-rule percent=0.10 --threshold-rule percent=0.50 --threshold-rule percent=1.0
fi

cat <<EOF

Done. Store these as GitLab CI/CD variables (not secret):
  GCP_PROJECT_ID          = $PROJECT_ID
  GCP_REGION              = $REGION
  GCP_WIF_PROVIDER        = projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$WIF_POOL/providers/$WIF_PROVIDER
  GCP_DEPLOYER_SA         = $DEPLOYER
  GCP_RUNTIME_SA          = $RUNTIME
  GCP_SQL_CONNECTION      = $(gc sql instances describe "$SQL_INSTANCE" --format 'value(connectionName)')
  GCP_AR_REPO             = $REGION-docker.pkg.dev/$PROJECT_ID/$AR_REPO

Owner step (keeps the key out of logs, chat and shell history): run the command
below, paste the Gemini key, press Enter, then Ctrl-D.
  gcloud --project $PROJECT_ID secrets versions add aqualens-gemini-api-key --data-file=-
EOF
