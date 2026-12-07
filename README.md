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

## Producción (autoalojada, HTTPS)
HTTPS es obligatorio para instalar la PWA en el móvil y para Web Push. Caddy es la única entrada (80/443) y obtiene el
certificado solo; el resto (db, api, worker, web) no publica puertos.

**Requisitos:** Docker con Compose en un PC/VPS encendido 24/7; un dominio (o subdominio) con registro DNS A hacia la IP
pública; puertos 80 y 443 abiertos en el cortafuegos y reenviados en el router (NAT) al servidor.

**Primer arranque**
```bash
cp .env.example .env     # rellenar POSTGRES_PASSWORD, SECRET_KEY, FERNET_KEY, DOMAIN, ACME_EMAIL (+ VAPID, ANTHROPIC_API_KEY)
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps     # esperar a "healthy"
```
Abrir `https://TU_DOMINIO/registro` y crear la cuenta (solo se permite si aún no hay usuarios). El compose fuerza
`COOKIE_SECURE=true` y `CORS_ORIGINS=https://$DOMAIN`. `ORO_DATA_DIR` (velas y modelo de oro-ai) se monta en solo lectura.
En Linux, `./data` debe poder escribirlo el uid 1000 (`sudo chown -R 1000 data`).

**Modo LAN / pruebas:** `DOMAIN=localhost` (o un nombre local) y `TLS_MODE=tls internal` en `.env`: Caddy usa su propia CA
(el navegador avisará hasta confiar en ella). Para convivir con otro servidor web: `HTTP_PORT=8080`, `HTTPS_PORT=8443`.

**Backups de Postgres:** `deploy/backup.sh` crea `backups/riesgo-FECHA.sql.gz` y borra los de más de 14 días
(cron diario: `0 3 * * * cd /ruta/risk-pilot && deploy/backup.sh`). Restaurar: instrucción al final del script.
Copiar también `./data` (capturas) y `.env` fuera del servidor.

**Actualizar:** `git pull && docker compose -f docker-compose.prod.yml up -d --build` (las migraciones corren al iniciar la API).

**Logs:** `docker compose -f docker-compose.prod.yml logs -f --tail=100 api worker web caddy` (rotación 10 MB x 5 por servicio).

**Puente MT5 (Windows):** `API_URL=https://TU_DOMINIO/api` en el `.env` del puente.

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
