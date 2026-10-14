# History: AquaLens before GitLab

These files are the "before" of this project, kept unchanged so the comparison stays honest.

| File | What it was |
|---|---|
| [`may-2026/github-actions-ci.yml`](may-2026/github-actions-ci.yml) | The GitHub Actions workflow AquaLens shipped with in May 2026. `.gitlab-ci.yml` started as a 1:1 translation of it, measured with Eco CI before any change ([`docs/green.md`](../green.md)). |
| [`may-2026/deployment.md`](may-2026/deployment.md), [`render.yaml`](may-2026/render.yaml), [`vercel.json`](may-2026/vercel.json) | The May 2026 deployment: Vercel (web), Render (API), Supabase (database). It is no longer running. |

Today: production runs on Google Cloud Run, deployed by the GitLab pipeline after a manual approval
([`deploy/gcp/`](../../deploy/gcp/README.md)), and the science is verified on every change (README,
"Life after code").

The original repository, frozen at its May 2026 state: <https://github.com/talhaabidj/aqualens>.
