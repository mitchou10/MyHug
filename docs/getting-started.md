# Getting started

How the repository is laid out, how to start it, and how to make a copy of it. For what MyHug is, read the
[README](../README.md).

backend/    FastAPI + uv        (own version, own CHANGELOG.md)
frontend/   React + Vite + pnpm + Tailwind + shadcn/ui + i18next   (own version, own CHANGELOG.md)
.github/
  workflows/ci.yml       pull requests: lint, types, tests, scans, image builds, one `gate` check
  workflows/release.yml  release-please, then image build + scan + dev sync
  releases/              release-please configs and manifests (stable on main, rc on dev)
```

## Local development

```bash
docker compose up --build     # backend :8000, frontend :5173
cd backend && uv sync && uv run pytest   # needs the test database, see [Backend > Tests](backend.md#tests)
cd frontend && pnpm install && pnpm test
```

## Using the template

The project grew out of a template (a FastAPI backend, a React frontend, and a CI/CD built on the reusable workflows of
[Mitchou10/github-workflow](https://github.com/Mitchou10/github-workflow)). To make a copy of it:

1. Click **Use this template** (or copy the folder), then rename `app-backend` / `app-frontend`
   in `backend/pyproject.toml`, `frontend/package.json` and `.github/releases/*.json`.
2. Settings → Actions → General: **Read and write permissions** and **Allow GitHub Actions to create and approve pull requests**.
3. Create the `dev` branch from `main`.
4. Branch protection on `main` and `dev`: require the single `gate` check.
5. Optional: add `APP_CLIENT_ID` / `APP_PRIVATE_KEY` secrets and uncomment `secrets:` in `release.yml`
   so release PRs trigger the CI.
