#!/usr/bin/env bash
# One-time, idempotent Google Cloud setup for AquaLens, designed to stay at $0.
#
# Run it in Google Cloud Shell (no local install): open https://shell.cloud.google.com, then
#   git clone https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens.git
#   PROJECT_ID=<your project> BILLING_ACCOUNT=<id from `gcloud billing accounts list`> \
#     aqualens/deploy/gcp/bootstrap.sh
#
# Creates, only if missing, in us-west1 (Cloud Run tier 1; 98 gCO2e/kWh location-based, the
# region the footprint receipts assume):
#   - Artifact Registry (Docker), keeping the 5 newest images per package
#   - Secret Manager secrets for the database URL and the Gemini key (values entered by you,
#     from stdin, so they never reach logs, chat or shell history)
#   - two service accounts: runtime (least privilege) and CI deployer
#   - Workload Identity Federation for GitLab CI: no service-account keys; only pipelines of this
#     project on the main branch can deploy
#   - a budget alert at 5 USD (10 / 50 / 100 %)
# No Cloud SQL (not free): the database is a free external PostgreSQL with PostGIS and pgvector
# (for example Neon). Cloud Run itself runs inside the free tier at this traffic.
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
: "${BILLING_ACCOUNT:?set BILLING_ACCOUNT (gcloud billing accounts list)}"
REGION="${REGION:-us-west1}"
BUDGET_USD="${BUDGET_USD:-5}"
GITLAB_PROJECT_PATH="${GITLAB_PROJECT_PATH:-gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens}"
AR_REPO=aqualens
RUNTIME_SA=aqualens-runtime
DEPLOYER_SA=aqualens-deployer
WIF_POOL=gitlab-pool
WIF_PROVIDER=gitlab

gc() { gcloud --project "$PROJECT_ID" --quiet "$@"; }
exists() { "$@" >/dev/null 2>&1; }

echo "==> APIs"
gc services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com \
  iamcredentials.googleapis.com sts.googleapis.com billingbudgets.googleapis.com \
  cloudresourcemanager.googleapis.com

echo "==> Artifact Registry"
exists gc artifacts repositories describe "$AR_REPO" --location "$REGION" ||
  gc artifacts repositories create "$AR_REPO" --repository-format docker --location "$REGION" \
    --description "AquaLens images (copied from the GitLab release)"
# The free tier covers 0.5 GB of storage: keep only the newest images.
gc artifacts repositories set-cleanup-policies "$AR_REPO" --location "$REGION" --policy=- <<'JSON'
[{"name":"keep-recent","action":{"type":"Keep"},"mostRecentVersions":{"keepCount":5}},
 {"name":"delete-old","action":{"type":"Delete"},"condition":{"olderThan":"604800s"}}]
JSON

echo "==> Secrets (values are added by you below; this only creates the containers)"
for secret in aqualens-database-url aqualens-gemini-api-key aqualens-gemini-api-key-fallbacks aqualens-vapid-private-key aqualens-admin-token; do
  exists gc secrets describe "$secret" || gc secrets create "$secret" --replication-policy automatic
done
# Fallback Gemini keys start blank (a space: no fallbacks), so deploy.sh can always pass the secret.
if [ -z "$(gc secrets versions list aqualens-gemini-api-key-fallbacks --format 'value(name)' --limit 1)" ]; then
  printf ' ' | gc secrets versions add aqualens-gemini-api-key-fallbacks --data-file=- >/dev/null
fi
# The Web Push signing key is generated straight into Secret Manager: nobody ever sees it.
if [ -z "$(gc secrets versions list aqualens-vapid-private-key --format 'value(name)' --limit 1)" ]; then
  openssl ecparam -name prime256v1 -genkey -noout | openssl pkcs8 -topk8 -nocrypt |
    gc secrets versions add aqualens-vapid-private-key --data-file=- >/dev/null
fi
# The operator key (deleting or editing shared water bodies) is generated the same way. Read it when
# you need it: gcloud secrets versions access latest --secret aqualens-admin-token
if [ -z "$(gc secrets versions list aqualens-admin-token --format 'value(name)' --limit 1)" ]; then
  openssl rand -base64 32 | tr -d '\n' | gc secrets versions add aqualens-admin-token --data-file=- >/dev/null
fi

echo "==> Service accounts"
for sa in "$RUNTIME_SA" "$DEPLOYER_SA"; do
  exists gc iam service-accounts describe "$sa@$PROJECT_ID.iam.gserviceaccount.com" ||
    gc iam service-accounts create "$sa" --display-name "AquaLens $sa"
done
RUNTIME="$RUNTIME_SA@$PROJECT_ID.iam.gserviceaccount.com"
DEPLOYER="$DEPLOYER_SA@$PROJECT_ID.iam.gserviceaccount.com"
for secret in aqualens-database-url aqualens-gemini-api-key aqualens-gemini-api-key-fallbacks aqualens-vapid-private-key aqualens-admin-token; do
  gc secrets add-iam-policy-binding "$secret" --member "serviceAccount:$RUNTIME" \
    --role roles/secretmanager.secretAccessor >/dev/null
done
for role in roles/run.admin roles/artifactregistry.writer; do
  gc projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$DEPLOYER" --role "$role" >/dev/null
done
gc iam service-accounts add-iam-policy-binding "$RUNTIME" --member "serviceAccount:$DEPLOYER" \
  --role roles/iam.serviceAccountUser >/dev/null

echo "==> Workload Identity Federation for GitLab CI (main branch only)"
PROJECT_NUMBER="$(gc projects describe "$PROJECT_ID" --format 'value(projectNumber)')"
exists gc iam workload-identity-pools describe "$WIF_POOL" --location global ||
  gc iam workload-identity-pools create "$WIF_POOL" --location global --display-name "GitLab CI"
exists gc iam workload-identity-pools providers describe "$WIF_PROVIDER" --location global --workload-identity-pool "$WIF_POOL" ||
  gc iam workload-identity-pools providers create-oidc "$WIF_PROVIDER" --location global \
    --workload-identity-pool "$WIF_POOL" --issuer-uri https://gitlab.com \
    --allowed-audiences https://gitlab.com \
    --attribute-mapping 'google.subject=assertion.sub,attribute.project_path=assertion.project_path,attribute.ref=assertion.ref,attribute.ref_type=assertion.ref_type' \
    --attribute-condition "assertion.project_path == '$GITLAB_PROJECT_PATH' && assertion.ref == 'main' && assertion.ref_type == 'branch'"
gc iam service-accounts add-iam-policy-binding "$DEPLOYER" --role roles/iam.workloadIdentityUser \
  --member "principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$WIF_POOL/attribute.project_path/$GITLAB_PROJECT_PATH" >/dev/null

echo "==> Budget alert (${BUDGET_USD} USD)"
if ! gcloud billing budgets list --billing-account "$BILLING_ACCOUNT" --format 'value(displayName)' 2>/dev/null | grep -qx 'AquaLens'; then
  gcloud billing budgets create --billing-account "$BILLING_ACCOUNT" --display-name 'AquaLens' \
    --budget-amount "${BUDGET_USD}USD" --filter-projects "projects/$PROJECT_ID" \
    --threshold-rule percent=0.10 --threshold-rule percent=0.50 --threshold-rule percent=1.0
fi

cat <<EOF

Done. Add these GitLab CI/CD variables (Settings > CI/CD > Variables; none of them is secret):
  GCP_PROJECT_ID   = $PROJECT_ID
  GCP_REGION       = $REGION
  GCP_WIF_PROVIDER = projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$WIF_POOL/providers/$WIF_PROVIDER
  GCP_DEPLOYER_SA  = $DEPLOYER
  GCP_RUNTIME_SA   = $RUNTIME

Then store the two secret values. Each command waits for you to paste the value, press Enter,
then Ctrl-D, so the value never appears on screen or in shell history:
  gcloud --project $PROJECT_ID secrets versions add aqualens-database-url --data-file=-
    (format: postgresql+psycopg://USER:PASSWORD@HOST/DB?sslmode=require)
  gcloud --project $PROJECT_ID secrets versions add aqualens-gemini-api-key --data-file=-
  Optional, keys used only when that one is out of quota (comma-separated, same way):
  gcloud --project $PROJECT_ID secrets versions add aqualens-gemini-api-key-fallbacks --data-file=-
EOF
