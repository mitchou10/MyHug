# syntax=docker/dockerfile:1

FROM python:3.13-slim AS builder
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev --no-install-project
COPY worker ./worker
RUN uv sync --frozen --no-dev

# Local development (docker-compose.yaml). Not an image to ship.
FROM python:3.13-slim AS dev
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev --no-install-project
ENV PATH="/app/.venv/bin:$PATH"
# ffmpeg looks into the sounds and the videos and makes their peaks and their light copy.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY worker ./worker
CMD ["celery", "-A", "worker.celery_app", "worker", "-Q", "datasets", "--loglevel=info"]

# The worker listens to nothing: no port, no HTTP health check. It is run as `worker` (the default) or, for the clock of
# the safety nets (one only), with the command `celery -A worker.celery_app beat`.
FROM python:3.13-slim AS runtime
# The base image is rebuilt now and then: take the security fixes of Debian published since.
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
# ffmpeg looks into the sounds and the videos and makes their peaks and their light copy.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
# pip is a build tool: the runtime image never installs anything.
RUN python -m pip uninstall -y pip
RUN useradd --create-home --uid 1000 app
WORKDIR /app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/worker /app/worker
USER app
ENV PATH="/app/.venv/bin:$PATH"
CMD ["celery", "-A", "worker.celery_app", "worker", "-Q", "datasets", "--loglevel=info"]
