# The worker

`worker/` is a service of its own (its own `pyproject.toml`, image, tests and releases, `worker-vX.Y.Z`). It has no
database and no storage key: it reads the jobs in Redis, asks the backend (`/api/internal`, with `X-Api-Key`) what to read,
downloads the files from the storage with the signed addresses the backend gives it, and tells the backend what it found
(fingerprint, rows, columns). The backend keeps every record and every decision. See
[docs/backend-datasets.md](backend-datasets.md), section 6 bis.

It also computes the **metrics of the evaluations** (`models.evaluate`): it reads the predictions that a person sent and the
ground truth of the dataset side by side, as the rows go by, and tells the backend the numbers. The platform publishes no
number it did not compute this way; the definitions are in `worker/worker/metrics.py` and
[docs/backend-models.md](backend-models.md). `EVALUATION_MAX_KEYS` bounds the predictions held when the items are told
apart by a key.

| Variable | Default | |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | Where the jobs wait |
| `BACKEND_URL` | `http://localhost:8000` | The backend |
| `WORKER_API_KEY` | empty | Its key (the same as the backend's) |
| `WORKER_TEMP_DIR` | empty (system) | Where a file is kept while it is read or converted: room for the source **and** its copy |
| `ROW_GROUP_ROWS` | `50000` | Rows in a row group of a Parquet copy (what a page of the preview reads) |
| `BATCH_BYTES` | 64 MiB | The most memory a batch of rows takes before it is written, whatever the rows |
| `COLLECT_STORAGE_SECONDS` | `86400` | How often the worker asks the backend to collect the objects that nothing points to |
| `COLLECT_MAX_PASSES` | `200` | The most passes of one collection (each is bounded on the backend) |
| `SWEEP_SECONDS` | `60` | How often the versions nobody reads are queued again |
| `EXPIRE_UPLOADS_SECONDS` | `900` | How often the abandoned uploads are given up |

```bash
cd worker
uv sync
uv run pytest                                   # no Redis, no backend: they are played by the tests
uv run celery -A worker.celery_app worker -Q datasets
uv run celery -A worker.celery_app beat         # one only
```

`docker compose up` starts `redis`, `worker` and `beat`. The image has no HTTP health check: the worker listens to nothing.
