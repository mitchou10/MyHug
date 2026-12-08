# Backend

FastAPI, fully async (SQLAlchemy 2 + asyncpg, aioboto3), with small layers that each only know the one below:

```
app/routers/        HTTP only: read the request, call a service, build the response (deps.py wires a service together)
app/schemas/        pydantic models of what goes out (and in): no logic, no database
app/services/       the rules: no HTTP, no SQL. Raise their own errors (services/errors.py), routers map them to HTTP
app/repositories/   the database, nothing else (one class per table)
app/models/         SQLAlchemy tables (Base, UserProfile)
app/storage/        object storage: an ObjectStore interface and its S3 implementation, nothing else knows about S3
app/auth/           login (OIDC BFF), sessions, the current user
app/config.py       every setting, from the environment (pydantic-settings)
migrations/         Alembic
```

**Add a feature**: a model (and a migration), a repository, a service, a schema, a router, one line in `main.py`.
Pydantic models are used at every border (settings, requests, responses, the current user, sessions).

## Configuration

Every setting is an environment variable, read by `app/config.py` (and from a `.env` or `.env.local` file in `backend/`).
The defaults suit local development; **change the ones marked \*** before any real deployment.

| Variable | Default | What it is |
| --- | --- | --- |
| `APP_NAME` | `app` | Title of the API (and of its `/api/docs`) |
| `DATABASE_URL` | `postgresql+asyncpg://app:app@localhost:5432/app` | PostgreSQL, through asyncpg \* |
| `AWS_ENDPOINT_URL` | `http://localhost:9000` | The S3-compatible storage (RustFS here) |
| `AWS_PUBLIC_ENDPOINT_URL` | empty | The storage as the browser reaches it, for the signed addresses of uploads and downloads (empty: same as `AWS_ENDPOINT_URL`) |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `rustfsadmin` | Its credentials \* |
| `AWS_REGION`, `AWS_BUCKET` | `us-east-1`, `app` | Region, and the bucket (created on first use) |
| `AVATAR_MAX_BYTES` | 2 MiB | Largest profile photo |
| `FEEDBACK_MAX_ATTACHMENTS` | `5` | Screenshots per feedback or answer |
| `FEEDBACK_ATTACHMENT_MAX_BYTES` | 5 MiB | Largest screenshot |
| `PAGE_SIZE_MAX` | `50` | Largest `limit` a list or a follow-up can ask for |
| `DATASET_UPLOAD_MAX_BYTES` | 50 GiB | Largest file sent to a dataset (it goes straight to the storage, in parts) |
| `UPLOAD_PART_BYTES` | 64 MiB | Size of a part of an upload (bigger for a file that would need more than 10 000 parts) |
| `UPLOAD_SESSION_HOURS` | `24` | How long an upload can take before it is given up |
| `SIGNED_ADDRESS_SECONDS` | `3600` | How long a signed address of the storage works |
| `REDIS_URL` | `redis://localhost:6379/0` | Where the API queues the jobs of the worker (it only sends the name of the task) |
| `WORKER_API_KEY` | empty | The key the worker calls `/api/internal` with, 16 characters at least (empty: the worker is refused) |
| `MLFLOW_TRACKING_URI` | empty | The MLflow server of the models' versions and artifacts, reached only from inside the compose (empty: models are not available) |
| `MLFLOW_PUBLIC_URL` | empty | Where people who can edit a model open it in MLflow (a link on the model page). MLflow has no login: behind a signing-in proxy in production. Empty: no link |
| `MLFLOW_API_KEY` | empty | Sent as a bearer token if a proxy in front of MLflow asks for one |
| `PROCESSING_STALE_MINUTES` | `30` | A version read for longer than this is taken to have lost its worker, and is read again |
| `PROCESSING_MAX_ATTEMPTS` | `3` | How many times a version is taken in hand before it is given up as `failed` |
| `DERIVATIVE_MIN_BYTES` | 8 MiB | A csv, tsv or jsonl file at least this big gets a Parquet copy, made by the worker (below it the copy gains nothing) |
| `DERIVATIVE_MAX_SOURCE_BYTES` | 20 GiB | A source over this is left as it is |
| `DERIVATIVE_PART_BYTES` | 16 MiB | The size of the parts the worker sends a copy in |
| `STORAGE_GC_ENABLED` | `true` | Kill switch of the collection of the objects that nothing points to |
| `STORAGE_GC_DRY_RUN` | `true` | The collection only says what it would delete, until this is turned off |
| `STORAGE_GC_GRACE_HOURS` | `0` | An object younger than this is never touched. 0: an upload session plus 12 h. Never less than that |
| `STORAGE_GC_MAX_SCANNED` | `20000` | Objects looked at in one pass |
| `STORAGE_GC_MAX_DELETIONS` | `5000` | Objects deleted in one pass |
| `STORAGE_GC_CHECK_ROWS` | `200` | Files of versions whose object is checked to be there, in the first pass |
| `DATASET_FILE_MAX_BYTES`, `DATASET_VERSION_MAX_FILES` | 100 MiB, `100` | Largest file, and most files, of a version sent through the API (small files) |
| `NOTIFICATION_API_KEYS` | empty | The applications allowed to emit notifications, as `name=key` pairs separated by commas (a key under 16 characters is ignored); the name becomes the `source` \* |
| `AUTH_MODE` | `oidc` | `oidc`, or `full-access`: no login, a fixed admin (development and tests only) |
| `OIDC_ISSUER` | empty | The provider's issuer URL; empty means no login is possible |
| `OIDC_DISCOVERY_URL` | `<issuer>/.well-known/openid-configuration` | Where to read the discovery document when the provider is not reached on its public address |
| `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | `app-backend`, empty | The client registered in the provider \* |
| `OIDC_SCOPES` | `openid profile email` | Scopes asked at login |
| `OIDC_ROLES_CLAIM`, `OIDC_GROUPS_CLAIM` | `roles`, `groups` | Where the roles and the groups are in the claims (dotted path, e.g. `realm_access.roles`) |
| `OIDC_ADMIN_ROLE` | `admin` | The role that makes a user an admin |
| `SESSION_COOKIE_NAME` | `session` | Name of the session cookie |
| `SESSION_COOKIE_SECURE` | `true` | Send the cookie over HTTPS only: turn it off for plain-HTTP development only \* |
| `SESSION_COOKIE_SAMESITE` | `lax` | `lax`, `strict` or `none` |
| `SESSION_TTL_SECONDS` | 8 hours | Lifetime of a session |
| `LOGIN_STATE_SECRET` | `dev-only-secret-not-for-prod` | Signs the cookie of the login redirect \* |
| `BACKEND_PUBLIC_URL` | `http://localhost:8000` | The address the browser reaches the backend on: the callback to register in the provider is `<it>/api/auth/callback` |
| `FRONTEND_URL` | `http://localhost:5173` | Where the browser lands after login and logout |

The frontend keeps a copy of three limits to answer without sending the file: 2 MiB for a photo (`AVATAR_MAX_BYTES` in
`src/profile/useAvatar.ts`), and 5 screenshots of 5 MiB (`ScreenshotPicker.tsx`). The backend always checks them again.

## Database and migrations

PostgreSQL, `DATABASE_URL=postgresql+asyncpg://user:password@host:5432/db`. The schema only changes through Alembic:

```bash
cd backend
uv run alembic revision --autogenerate -m "add something"   # after changing a model, then read the file
uv run alembic upgrade head
uv run alembic check                                          # fails if the models and the migrations differ
```

With `docker compose up`, the `migrate` service brings the database to the latest migration before the backend starts.

## Object storage

RustFS in development, any S3-compatible service in production. The usual `AWS_*` variables:
`AWS_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, plus `AWS_BUCKET` (the bucket is
created on first use). RustFS console: http://localhost:9001 (`rustfsadmin` / `rustfsadmin`).

## Profile photo

`GET /api/me/profile`, then `GET` / `PUT` / `DELETE /api/me/avatar`. PNG, JPEG or WebP, 2 MB at most
(`AVATAR_MAX_BYTES`): the type is read from the bytes, not from what the client says, and SVG is refused. The image
is in the bucket under `avatars/<user>/<random>`, the database holds its key. In the frontend: the settings page, and
the profile at the bottom of the sidebar.

## Tests

They run against a real PostgreSQL (the schema is built by the migrations) and a simulated S3:

```bash
docker compose -f docker-compose.test.yaml up -d --wait     # PostgreSQL on :55433
cd backend && uv run pytest --cov
```

## The OpenAPI schema

`openapi.json` at the root is the contract of the API (the routes of the worker, `/api/internal`, are left out). The frontend
types and the future SDK are generated from it, so change a route, then regenerate **both**:

```bash
cd backend && uv run python scripts/export_openapi.py   # writes ../openapi.json
cd ../frontend && pnpm generate:api                     # writes src/lib/schema.ts
```

CI fails when `openapi.json` is not what the backend produces (a backend test) or when `src/lib/schema.ts` is not what
`openapi.json` gives (`pnpm check:api`).

## The SDK and the generated files

`sdk/` is the Python client of the API for programs (`Client(url, token)`, not published anywhere: it is installed from the repository): see [sdk/README.md](../sdk/README.md). Its models are generated from `openapi.json`, so a change of a route regenerates three things: `openapi.json`, the frontend types and the SDK models (CI fails for each one that is stale).
