# syntax=docker/dockerfile:1
# API and exam pool image (same image; EXAMVERSE_API_ROLE selects the app). Build from the repository root:
#   docker build -f apps/api/Dockerfile -t examverse-api .
FROM ghcr.io/astral-sh/uv:0.13.15 AS uv

FROM python:3.13-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY apps/api/src ./src
COPY apps/api/alembic.ini ./alembic.ini
COPY apps/api/migrations ./migrations
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.13-slim
RUN useradd --system --uid 10001 --no-create-home app
WORKDIR /app
COPY --from=build --chown=root:root /app /app
# The image defaults to production; only the local Compose file overrides it. Production settings refuse to start
# without https origins, Valkey, the breached-password check and real keys.
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 EXAMVERSE_ENVIRONMENT=production
USER 10001
EXPOSE 8000
# --proxy-headers: client IPs come from Caddy only (FORWARDED_ALLOW_IPS is set to Caddy's address in Compose).
# Keep-alive longer than the proxy's idle timeout, so the proxy never reuses a socket uvicorn just closed.
# --no-access-log: uvicorn's own access line has the raw path, query and client IP (guardian tokens, searched
# emails). The app's structured log records route templates instead (ADR-030).
CMD ["uvicorn", "examverse_api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-access-log", "--timeout-keep-alive", "75"]
