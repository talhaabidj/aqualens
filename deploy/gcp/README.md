# Deploying AquaLens to Google Cloud ($0 target)

Production runs on **Cloud Run** in **us-west1**, with images copied from the GitLab release into
**Artifact Registry**, secrets in **Secret Manager**, and a free external **PostgreSQL** (PostGIS and
pgvector) such as Neon. GitLab CI deploys with **Workload Identity Federation**: no service-account
key exists anywhere, and only this project's `main` branch can deploy.

| Piece | Free tier it stays inside |
|---|---|
| Cloud Run (API + web, scale to zero, max 2 instances) | 180,000 vCPU-s, 360,000 GiB-s, 2 M requests per month |
| Artifact Registry (5 newest images kept) | 0.5 GB storage |
| Secret Manager (5 secrets: database URL, Gemini key, fallback Gemini keys, Web Push signing key, operator key) | 6 active secret versions, 10,000 accesses per month (a sixth version, such as a rotated key, is the most the free tier holds; disable old versions after a rotation) |
| Database | provider's free plan (e.g. Neon) |

A budget alert at 5 USD (10 / 50 / 100 %) warns long before any real cost.

## One-time setup (owner, about 10 minutes)

1. **Google Cloud:** create a project with billing enabled (the free trial is fine).
2. **Database:** create a free Postgres database (e.g. Neon, region US West) and keep its
   connection string. The migrations enable the `postgis` and `vector` extensions themselves.
3. **Bootstrap**, in Google Cloud Shell (https://shell.cloud.google.com):
   ```bash
   git clone https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens.git
   PROJECT_ID=<project> BILLING_ACCOUNT=<id> aqualens/deploy/gcp/bootstrap.sh
   ```
   It is idempotent. It also generates the Web Push signing key for watch alerts directly inside
   Secret Manager (nobody sees it). At the end it prints five non-secret values and two commands.
4. **Secrets:** run the two printed `gcloud secrets versions add` commands and paste the database
   URL (`postgresql+psycopg://USER:PASSWORD@HOST/DB?sslmode=require`) and the Gemini API key when
   asked. Nothing is echoed or stored in shell history. A third printed command is optional: it adds
   fallback Gemini keys (comma-separated, used only while the main key is out of quota).
5. **GitLab:** add the five printed values as CI/CD variables (Settings > CI/CD > Variables:
   `GCP_PROJECT_ID`, `GCP_REGION`, `GCP_WIF_PROVIDER`, `GCP_DEPLOYER_SA`, `GCP_RUNTIME_SA`). They are
   not secret.

## Every release

`deploy.sh` passes every secret `bootstrap.sh` creates. When an update adds a secret (the fallback
Gemini keys did), re-run `bootstrap.sh` once before the next production deploy; it is idempotent
and only adds what is missing. Otherwise the API deploy stops on the missing secret.

Merging a release merge request (Release Scribe) runs the release pipeline: images are built,
scanned and published with their evidence bundle. **deploy-staging** (manual, needs no cloud
account) can first deploy those exact images inside the pipeline: PostGIS, migrations, the API and
the web app on the job's Docker-in-Docker host, then `verify.sh` and one live assessment on Sentinel-2
imagery ([`deploy/staging/`](../staging/)). It is recorded as the `staging` environment. To stage
`main` without a release, run a pipeline on `main` with the `staging` input set to true and start
the job. The pipeline then waits at **deploy-production**,
a manual job: starting it is the production approval. It copies the release images to Artifact
Registry, migrates the database (Cloud Run job), deploys the API and the web app, and
**monitor-production** checks the live service, including Earth Truth on the deployed build, and
**production-health** repeats the same check every day on the scheduled pipeline (from the moment the
Google Cloud variables exist). Each run keeps `reports/production-health/health.json` (timings,
build, science version, Earth Truth) and a `production_up` metric, so the job history is the uptime
record until the judging ends. It also checks that the configured Gemini models are still served,
and a failing run opens (or adds to) one `production-incident` issue with the evidence; a person
decides what to do and closes it.

URLs are deterministic: `https://aqualens-web-<project number>.us-west1.run.app` and
`https://aqualens-api-<project number>.us-west1.run.app` (the web image is built with the API URL).

## Demo data (once, after the first deployment)

A fresh database is empty. To give visitors real examples, run the seed against the live API from
any machine with Python 3.11 and the repository checked out:

    cd backend && AQUALENS_ADMIN_TOKEN="$(gcloud secrets versions access latest --secret aqualens-admin-token)" \
      python -m app.demo --api https://aqualens-api-<project number>.us-west1.run.app

It traces seven lakes from the JRC surface-water map (Lake Erie's western basin, Rawal Lake and Lake
Taihu flagged as drinking-water sources) and runs one real assessment per month for the last four
months, through the public API. A month with no usable scene is reported and its failed run removed.
Run it again any time: finished months are skipped. The operator key is needed because the seed
flags drinking-water sources.

## Protection

Visitors can start assessments and add field evidence, within limits: 6 new assessments per client
and 60 for the whole service per hour (`AQUALENS_ASSESSMENTS_PER_IP_PER_HOUR`,
`AQUALENS_ASSESSMENTS_PER_HOUR`); over the limit the API answers 429 with Retry-After. Deleting or
editing shared water bodies needs the operator key (`AQUALENS_ADMIN_TOKEN`, generated into Secret
Manager by `bootstrap.sh`; read it with
`gcloud secrets versions access latest --secret aqualens-admin-token`). `deploy.sh` assumes one proxy
hop in front of the API when reading the client address; after the first deployment, confirm it with
a request carrying a forged `X-Forwarded-For` and set `AQUALENS_TRUSTED_PROXY_HOPS` if it differs.

Scripts: [`bootstrap.sh`](bootstrap.sh) (one-time), [`deploy.sh`](deploy.sh) (CI),
[`verify.sh`](verify.sh) (CI, post-deploy).
