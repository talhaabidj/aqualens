#!/usr/bin/env bash
# Deploy a released AquaLens version to Cloud Run. Run by the `deploy-production` CI job (manual:
# starting it is the production approval). Keyless: GitLab's OIDC token is exchanged for a
# short-lived token of the deployer service account (Workload Identity Federation).
#
# Needs: RELEASE_TAG, GCP_PROJECT_ID, GCP_REGION, GCP_WIF_PROVIDER, GCP_DEPLOYER_SA, GCP_RUNTIME_SA,
# GCP_ID_TOKEN (the job's id_token), CI_REGISTRY_IMAGE. Writes deploy.env (dotenv) with the URLs and
# reports/restatement/summary.md (what this release restated, from the public API).
set -euo pipefail

: "${RELEASE_TAG:?}" "${GCP_PROJECT_ID:?}" "${GCP_REGION:?}" "${GCP_WIF_PROVIDER:?}"
: "${GCP_DEPLOYER_SA:?}" "${GCP_RUNTIME_SA:?}" "${GCP_ID_TOKEN:?}" "${CI_REGISTRY_IMAGE:?}"

CRANE_VERSION=v0.22.1
CRANE_SHA256=0ab7a1d6932a213aed964ce97666c3077fe691c8606413674a8b3e0b9ec4cda0
AR_HOST="$GCP_REGION-docker.pkg.dev"
AR="$AR_HOST/$GCP_PROJECT_ID/aqualens"
PROJECT_NUMBER="$(cut -d/ -f2 <<<"$GCP_WIF_PROVIDER")"
API_URL="https://aqualens-api-$PROJECT_NUMBER.$GCP_REGION.run.app"
WEB_URL="https://aqualens-web-$PROJECT_NUMBER.$GCP_REGION.run.app"
gc() { gcloud --project "$GCP_PROJECT_ID" --quiet "$@"; }

echo "==> Authenticate (Workload Identity Federation, no keys)"
printf '%s' "$GCP_ID_TOKEN" >"$PWD/.gcp_oidc_token"
cat >"$PWD/.gcp_credentials.json" <<JSON
{
  "type": "external_account",
  "audience": "//iam.googleapis.com/$GCP_WIF_PROVIDER",
  "subject_token_type": "urn:ietf:params:oauth:token-type:jwt",
  "token_url": "https://sts.googleapis.com/v1/token",
  "credential_source": {"file": "$PWD/.gcp_oidc_token"},
  "service_account_impersonation_url": "https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/$GCP_DEPLOYER_SA:generateAccessToken"
}
JSON
gcloud auth login --quiet --cred-file="$PWD/.gcp_credentials.json"

echo "==> Promote the approved candidate images to Artifact Registry under the release tag (no rebuild)"
curl -sSfL -o /tmp/crane.tgz \
  "https://github.com/google/go-containerregistry/releases/download/$CRANE_VERSION/go-containerregistry_Linux_x86_64.tar.gz"
echo "$CRANE_SHA256  /tmp/crane.tgz" | sha256sum -c -
tar -xzf /tmp/crane.tgz -C /tmp crane
gcloud auth print-access-token | /tmp/crane auth login "$AR_HOST" -u oauth2accesstoken --password-stdin
for image in api web; do
  /tmp/crane copy "$CI_REGISTRY_IMAGE/$image:${CI_COMMIT_SHA:?}" "$AR/$image:$RELEASE_TAG"
done

SECRETS="DATABASE_URL=aqualens-database-url:latest,GOOGLE_API_KEY=aqualens-gemini-api-key:latest"
# GOOGLE_API_KEY_FALLBACKS: comma-separated Gemini keys used only when the main key is out of quota.
# bootstrap.sh creates the secret with a blank first version (no fallbacks). A project bootstrapped
# before this secret existed must re-run bootstrap.sh (idempotent) before deploying (README).
API_SECRETS="$SECRETS,AQUALENS_VAPID_PRIVATE_KEY=aqualens-vapid-private-key:latest,AQUALENS_ADMIN_TOKEN=aqualens-admin-token:latest,GOOGLE_API_KEY_FALLBACKS=aqualens-gemini-api-key-fallbacks:latest"

echo "==> Migrate the database (Cloud Run job, before the new API serves traffic)"
gc run jobs deploy aqualens-migrate --region "$GCP_REGION" --image "$AR/api:$RELEASE_TAG" \
  --service-account "$GCP_RUNTIME_SA" --set-secrets "$SECRETS" \
  --command alembic --args upgrade,head --max-retries 0 --task-timeout 300s
gc run jobs execute aqualens-migrate --region "$GCP_REGION" --wait

echo "==> API"
# CPU stays allocated while an instance lives: assessments finish in the background after the
# request returns. Scale to zero when idle; at most two instances. 2 GiB: the app is about 230 MiB,
# the scene-cut cache up to 256 MiB, two live month reads about 200 MiB, an assessment about 100 MiB
# (measured on the QA stack); 1 GiB was exceeded by two 12-month views at once.
gc run deploy aqualens-api --region "$GCP_REGION" --image "$AR/api:$RELEASE_TAG" \
  --service-account "$GCP_RUNTIME_SA" --set-secrets "$API_SECRETS" \
  --set-env-vars "CORS_ALLOW_ORIGINS=$WEB_URL,AQUALENS_GRID_REGION=$GCP_REGION,AQUALENS_VERSION=${RELEASE_TAG#v},AQUALENS_REVISION=${CI_COMMIT_SHA:-unknown},AQUALENS_TRUSTED_PROXY_HOPS=${AQUALENS_TRUSTED_PROXY_HOPS:-1},AQUALENS_ENVIRONMENT=production,AQUALENS_GEMINI_CALLS_PER_DAY=${AQUALENS_GEMINI_CALLS_PER_DAY:-350},GITLAB_PROJECT_ID=${CI_PROJECT_ID:-},GITLAB_PROJECT_NAME=${CI_PROJECT_NAME:-}${OTEL_EXPORTER_OTLP_ENDPOINT:+,OTEL_EXPORTER_OTLP_ENDPOINT=$OTEL_EXPORTER_OTLP_ENDPOINT}" \
  --port 8000 --cpu 1 --memory 2Gi --no-cpu-throttling --min-instances 0 --max-instances 2 \
  --allow-unauthenticated

echo "==> Restate past public assessments made with an older science version"
# Same Sentinel-2 scene, current science; a Restatement row records old and new values, the reason
# and this release. Idempotent: assessments already on the current version are left alone.
RELEASE_URL="${CI_PROJECT_URL:-}/-/releases/$RELEASE_TAG"
gc run jobs deploy aqualens-restate --region "$GCP_REGION" --image "$AR/api:$RELEASE_TAG" \
  --service-account "$GCP_RUNTIME_SA" --set-secrets "$SECRETS" \
  --command python \
  --args="-m,app.services.restatement,--reason,Science changes in AquaLens $RELEASE_TAG,--release-url,$RELEASE_URL,--report-dir,/tmp/restatement" \
  --max-retries 0 --task-timeout 1800s
gc run jobs execute aqualens-restate --region "$GCP_REGION" --wait
python3 deploy/gcp/restatement_summary.py "$API_URL" "$RELEASE_TAG" reports/restatement

echo "==> Web"
gc run deploy aqualens-web --region "$GCP_REGION" --image "$AR/web:$RELEASE_TAG" \
  --service-account "$GCP_RUNTIME_SA" --port 3000 --cpu 1 --memory 512Mi \
  --min-instances 0 --max-instances 2 --allow-unauthenticated

rm -f "$PWD/.gcp_oidc_token" "$PWD/.gcp_credentials.json"
printf 'DEPLOY_URL=%s\nAPI_URL=%s\n' "$WEB_URL" "$API_URL" | tee deploy.env
