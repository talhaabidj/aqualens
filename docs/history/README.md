# History: AquaLens before GitLab

These files are the "before" of this project, kept unchanged so the comparison stays honest.

| File | What it was |
|---|---|
| [`may-2026/github-actions-ci.yml`](may-2026/github-actions-ci.yml) | The GitHub Actions workflow AquaLens shipped with in May 2026. `.gitlab-ci.yml` started as a 1:1 translation of it, measured with Eco CI before any change ([`docs/green.md`](../green.md)). |
| [`may-2026/deployment.md`](may-2026/deployment.md), [`render.yaml`](may-2026/render.yaml), [`vercel.json`](may-2026/vercel.json) | The May 2026 deployment: Vercel (web), Render (API), Supabase (database). It is no longer running. |

Today: a push to `main` on this repository deploys the site at
<https://aqua-lens-ai.vercel.app> and the API at <https://aqualens-api-z0pt.onrender.com>.
The database is Neon (`neondb`, Oregon), set on the Render service. It is not created by
`render.yaml`. The Cloud Run notes in [`deploy/gcp/`](../../deploy/gcp/README.md) are the old layout.
