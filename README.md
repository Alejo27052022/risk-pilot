# risk-pilot

PWA para hacer cumplir la gestión de riesgo y la disciplina de trading (Exness MT5, XAUUSD y BTCUSD).
**Ninguna recomendación llega al usuario sin pasar por el motor de riesgo.** No promete ganancias. La app solo
lee las cuentas (contraseña de inversor) y no envía órdenes.

## Arquitectura
```
core/    riesgo_core: motor de riesgo, calculadora, contratos, interfaz de estrategias. Puro (sin BD ni red).
api/     riesgo_api: FastAPI + SQLAlchemy 2 + Alembic + Postgres. Auth de un usuario (cookie httpOnly).
worker/  riesgo_worker: APScheduler. Señales → motor → recomendaciones, noticias, backtests, alertas, Web Push.
bridge/  riesgo_bridge: solo Windows, fuera de Docker. Lee MT5 y envía instantáneas a la API. Sin órdenes.
web/     Next.js 16 + TypeScript + Tailwind 4. PWA mobile-first en español. Sin lógica de riesgo propia.
```
Flujo: `señal → core.evaluate() → recomendación (Permitida | Bloqueada + motivo) → web`.
Detalle: `specs/F0_base.md`. Fases: `docs/plan.md`.

## Arranque (desarrollo)
Requisitos: Docker, [uv](https://docs.astral.sh/uv/), Node 22 + pnpm.
```bash
cp .env.example .env            # rellenar POSTGRES_PASSWORD, SECRET_KEY, FERNET_KEY (comandos en el archivo)
docker compose up -d --build    # db :5433, api :8000, web :3000, worker
docker compose exec api riesgo-api create-user --email tu@correo.com   # pide contraseña (≥ 12)
```
Abrir http://localhost:3000 (debe decir "API: conectada"). Docs de la API: http://localhost:8000/docs.

## Tests
```bash
uv sync --all-packages
docker compose up -d db
uv run --env-file .env pytest      # los de API usan TEST_DATABASE_URL (se crea sola)
uv run ruff check . && uv run ruff format --check .
cd web && pnpm install && pnpm typecheck && pnpm build
```

## Migraciones
```bash
cd api && uv run --env-file ../.env alembic revision --autogenerate -m "descripcion"
uv run --env-file ../.env alembic upgrade head
```

## Ramas
`main` (estable) ← `release` (candidata) ← `develop` (integración) ← `feature/*`. Ver `CLAUDE.md`.
