# MyHug

**Datasets, models and annotation on a platform you run yourself.** Share and version data, keep models with the
evidence of how they behave, and annotate with the help of models, from a web app or from Python.

[Français](README.fr.md) · [SDK](sdk/README.md) · [Documentation](docs/README.md)

## What it does

- **Datasets.** Versioned datasets of text, tables, images, sounds, videos and time series. Resumable uploads of large
  files, a Parquet copy for fast previews, a card (README) for each dataset, public or private, with roles for who may
  read and who may change.
- **Models.** Versions and artifacts kept in [MLflow](https://mlflow.org), the code of a version pinned to a commit, a
  model you can try from the page, and **evaluations**: the platform computes the metrics itself from the predictions you
  send and the ground truth of a dataset, and says where the time and the hardware numbers come from.
- **Annotation.** Tasks on text (classification, entities, questions and answers), tables (row labels, regression, review
  of cells, schema of columns), images (labels, captions, boxes, polygons, keypoints), sounds, videos and series
  (segments, transcription, tracking of objects). Several annotators per row, **agreement** between them, review of the
  disagreements, a consensus, and exports (CSV, JSON, RTTM, WebVTT, SRT, MOT).
- **Pre-annotation.** A model proposes an answer for a row and a person keeps it, corrects it or rejects it. Anyone can
  write a **preannotator** with the SDK: a program that registers itself, says what it can do, and takes the work the
  platform hands out, so nothing has to reach its machine. The statistics tell which version of a model to trust.
- **A Python SDK** for all of it, blocking and asyncio, with access tokens that act as you and never as an administrator.

Three rules hold everywhere:

1. **The platform publishes no figure it did not compute.** What a program says about itself is shown, and marked as
   declared.
2. **A proposal is never an answer.** Nothing counts until a person decides, and the server alone says whether a proposal
   was kept or corrected.
3. **Data leaves only where its owner allows.** A preannotator receives the rows of the runs launched for it, under a
   lease, and the rows of a dataset go to somebody else's program only if the dataset says so.

## Quick start

You need Docker with Compose.

```bash
docker compose up --build
```

| What | Where |
|---|---|
| The app | http://localhost:5173 |
| The API and its documentation | http://localhost:8000/api/docs |
| Login (Keycloak) | http://localhost:8080 — user `dev`, password `dev` |
| Object storage console | http://localhost:9001 |
| MLflow (this machine only) | http://localhost:5000 |

Open the app and sign in with `dev` / `dev`. To work on the backend without a login, run it with `AUTH_MODE=full-access`
(a fixed administrator: development and tests only).

## From Python

```bash
uv pip install ./sdk          # not published on PyPI: installed from the repository
```

Make an access token on the *Access tokens* page of the app, then:

```python
from myhug import Client

with Client("http://localhost:8000", token="mh_...") as client:  # or MYHUG_URL and MYHUG_TOKEN
    for dataset in client.datasets.list(q="sentiment"):
        print(dataset.owner, dataset.name, dataset.rows)
```

A preannotator is a class and a call to `serve`:

```python
from myhug import Failed, Preannotator, serve


class Mood(Preannotator):
    name = "ada/mood"                      # owner/name
    task_types = ("classification",)

    def predict(self, task, items):
        return [
            task.label("pos" if "good" in item.text else "neg", confidence=0.9) if item.text else Failed("empty")
            for item in items
        ]


serve(Mood())                              # registers, takes batches, sends results, leaves on a signal
```

Then, in the annotation space of a task, choose it in the pre-annotation dialog. The SDK README has the whole contract and
runnable examples in [`sdk/examples`](sdk/examples).

## How it is made

```
backend/    FastAPI, async (SQLAlchemy 2, asyncpg), Alembic migrations, uv
frontend/   React, Vite, TanStack Query, Tailwind, shadcn/ui, i18next (English and French)
worker/     Celery: reads the files of datasets, converts them, computes the metrics of evaluations
sdk/        the Python client, its models generated from openapi.json
helm/       a Helm chart: backend, frontend, worker, PostgreSQL, Redis, RustFS, MLflow
docker/     Keycloak realm and theme, MLflow image
docs/       how each part works
```

PostgreSQL keeps the records, RustFS (S3) the files, Redis the jobs, MLflow the artifacts of models,
Keycloak the logins. The backend is the only one that decides: the worker has no database and no storage key.

## Documentation

| | |
|---|---|
| [docs/README.md](docs/README.md) | The index of the documentation |
| [docs/getting-started.md](docs/getting-started.md) | The layout of the repository, starting it locally |
| [docs/backend.md](docs/backend.md) | The backend: configuration, database, tests, the OpenAPI schema |
| [docs/frontend.md](docs/frontend.md) | The frontend: structure, routing, translations |
| [docs/authentication.md](docs/authentication.md) | Login and access tokens |
| [docs/worker.md](docs/worker.md) | The worker |
| [docs/mlflow.md](docs/mlflow.md) | How MLflow is used |
| [docs/releases.md](docs/releases.md) | Commits, releases, images |
| [docs/backend-datasets.md](docs/backend-datasets.md) | Datasets, versions, uploads (in French) |
| [docs/backend-models.md](docs/backend-models.md) | Models, versions, serving, evaluations (in French) |
| [docs/backend-tabular-annotation.md](docs/backend-tabular-annotation.md) | Annotation of text and tables (in French) |
| [docs/backend-timed-media.md](docs/backend-timed-media.md) | Sounds, videos, series, agreement, tracking (in French) |
| [docs/backend-preannotation.md](docs/backend-preannotation.md) | Proposals, preannotators, the queue, trust (in French) |
| [sdk/README.md](sdk/README.md) | The Python SDK |
| [helm/README.md](helm/README.md) | The chart and its values |

## Contributing

The conventions of issues, commits and pull requests are in [CONTRIBUTING.md](CONTRIBUTING.md). To run the tests:

```bash
cd backend && uv sync && uv run pytest     # needs the test database: docker compose -f docker-compose.test.yaml up -d --wait
cd frontend && pnpm install && pnpm test
cd sdk && uv sync && uv run pytest
```

Commits follow [Conventional Commits](https://www.conventionalcommits.org/); release-please opens the release pull
requests and the changelogs. A change of a route regenerates `openapi.json`, the types of the frontend and the models of
the SDK (CI fails for each one that is stale). Open a pull request: one `gate` check says whether it can be merged.

## License

[Apache License 2.0](LICENSE).
