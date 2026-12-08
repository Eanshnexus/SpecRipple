# Multi-stage Dockerfile for isolated SpecRipple Render free-tier deployment

FROM node:20-alpine AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SPECRIPPLE_ROOT_DIR=/app \
    SPECRIPPLE_PUBLIC_DEMO_MODE=true \
    SPECRIPPLE_ENABLE_LLM=false

WORKDIR /app

RUN groupadd --gid 10001 specripple \
    && useradd --uid 10001 --gid specripple --create-home --shell /usr/sbin/nologin specripple

COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
COPY datasets/manifest.json ./datasets/manifest.json
COPY datasets/samples/ ./datasets/samples/
COPY benchmarks/ground_truth/samples/ ./benchmarks/ground_truth/samples/
COPY models/ ./models/
COPY results/RESULTS.json ./results/RESULTS.json
COPY --from=frontend-builder /build/frontend/dist ./frontend/dist

RUN pip install --no-cache-dir . \
    && mkdir -p /app/data \
    && chown -R specripple:specripple /app

USER specripple

EXPOSE 8000

CMD ["sh", "-c", "exec uvicorn specripple.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --limit-concurrency 64"]
