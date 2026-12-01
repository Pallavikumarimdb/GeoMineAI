# Multi-stage Dockerfile for GeoMine API (no geospatial pipeline extras)
FROM python:3.11-slim AS builder

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
COPY packages/core/pyproject.toml packages/core/pyproject.toml
COPY packages/core/src packages/core/src
COPY apps/api/pyproject.toml apps/api/pyproject.toml
COPY apps/api/src apps/api/src

RUN uv venv /app/.venv && \
    . /app/.venv/bin/activate && \
    uv pip install --no-cache ./packages/core ./apps/api

FROM python:3.11-slim AS dev

RUN useradd --create-home --shell /bin/bash geomine
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/packages/core/src /app/packages/core/src
COPY --from=builder /app/apps/api/src /app/apps/api/src
COPY config /app/config

ENV PATH="/app/.venv/bin:$PATH" \
    ARTIFACTS_DIR=/app/artifacts \
    CONFIG_DIR=/app/config \
    DATA_DIR=/app/data

USER geomine
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["uvicorn", "geomine_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]

FROM dev AS prod
COPY --chown=geomine:geomine artifacts /app/artifacts
