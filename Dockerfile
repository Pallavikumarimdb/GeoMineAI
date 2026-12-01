# Root multi-stage Dockerfile: builds apps/web + serves it with FastAPI on port 8000
FROM node:20-slim AS web-builder

WORKDIR /web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

FROM python:3.11-slim AS py-builder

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

FROM python:3.11-slim AS app

RUN useradd --create-home --shell /bin/bash geomine
WORKDIR /app
COPY --from=py-builder /app/.venv /app/.venv
COPY --from=py-builder /app/packages/core/src /app/packages/core/src
COPY --from=py-builder /app/apps/api/src /app/apps/api/src
COPY --from=web-builder /web/dist /app/static
COPY config /app/config

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    ARTIFACTS_DIR=/app/artifacts \
    CONFIG_DIR=/app/config \
    DATA_DIR=/app/data \
    STATIC_DIR=/app/static

USER geomine
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["uvicorn", "geomine_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]

FROM ghcr.io/osgeo/gdal:ubuntu-small-3.9.2 AS pipeline

WORKDIR /app
RUN apt-get update && \
    apt-get install -y --no-install-recommends python3-pip python3-venv python3-dev libgdal-dev g++ curl && \
    rm -rf /var/lib/apt/lists/* && \
    pip install --no-cache-dir --break-system-packages uv

COPY pyproject.toml uv.lock ./
COPY packages/core/pyproject.toml packages/core/pyproject.toml
COPY packages/core/src packages/core/src
COPY config /app/config

RUN uv venv /app/.venv && \
    . /app/.venv/bin/activate && \
    uv pip install --no-cache --no-binary rasterio "./packages/core[pipeline]"

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    ARTIFACTS_DIR=/app/artifacts \
    CONFIG_DIR=/app/config \
    DATA_DIR=/app/data

CMD ["sh", "-c", "geomine download && geomine all --profile final"]
