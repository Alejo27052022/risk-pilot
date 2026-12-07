# Producción: api + worker. Sin --reload, usuario no root. Código copiado (no montado).
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
COPY core/pyproject.toml core/pyproject.toml
COPY api/pyproject.toml api/pyproject.toml
COPY worker/pyproject.toml worker/pyproject.toml
COPY bridge/pyproject.toml bridge/pyproject.toml
COPY core core
COPY api api
COPY worker worker
RUN uv sync --frozen --no-dev --package riesgo-api --package riesgo-worker
ENV PATH="/app/.venv/bin:$PATH"
# uid 1000: coincide con el usuario habitual de Linux para escribir en ./data
RUN useradd --uid 1000 --create-home app && mkdir -p /app/data && chown app:app /app/data
USER app
