# Inquira API: FastAPI + LangGraph on Python 3.12, SQLite in /data.
#   docker build -t inquira-api backend
#   docker run -p 8000:8000 --env-file backend/.env -v inquira-data:/data inquira-api
# Hosts that set $PORT (Render, Railway, Hugging Face Spaces) are followed automatically.

FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.12-slim
RUN useradd --create-home --uid 1000 inquira && mkdir /data && chown inquira /data
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY app ./app
COPY demo ./demo
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    DATABASE_URL=sqlite+aiosqlite:////data/inquira.db \
    CHECKPOINT_DB=/data/checkpoints.db \
    SEED_DEMO_RUNS=true \
    PORT=8000
USER inquira
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health', timeout=4)"
# one worker: runs, their events and the rate limiter live in this process
CMD ["sh", "-c", "python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
