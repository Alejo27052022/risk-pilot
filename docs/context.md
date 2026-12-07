# Estado actual · leer primero

Actualizado: 2026-12-07. Repo `D:/Stalin/PERSONAL/risk-pilot`. Requisitos: oro-ai specs 008 y 009 (aprobada 07-12).

## Fase actual: F1–F7 + PWA + producción autoalojada listos (rama `develop`) → pruebas reales con el usuario

## Funciona
- `docker compose up -d --build`: db :5433, api :8000 (30 rutas, `/docs`), worker (7 jobs), web :3001 (`WEB_PORT`).
- F1 motor: `POST /risk/evaluate`, `GET/PUT /config/rules` (relajar → 00:00 siguiente), `GET/PUT /symbols/{code}`.
- F2 validación: `riesgo_core.backtest` (simulador por símbolo, métricas, Monte Carlo de ruina), `GET /strategies`,
  job `backtests` 03:00 UTC solo exploración mientras `BACKTEST_OPEN_GUARDED=false`. BTC sin particiones (`BTC_PARTITIONS`).
- F3: 27 fuentes (H7, H8, H9, 24 clásicas H1) en observación; job `news` (ForexFactory, cada hora, vigencia 6 h);
  job `recommendations` (5 min) → `GET /recommendations`. Sin `habilitada` nunca sale PERMITIDO.
- F5: puente `riesgo-bridge` (solo lectura, inversor) → `POST /bridge/snapshot`; `/accounts`, `/push/*`, job `alerts` (30 s).
- F6: `/psychology/*` (checklist, emociones, stop-day), `/journal/*` (diario automático, capturas), `/dashboard`.
- F7: `/ai/review-plan`, `/ai/weekly`, `/ai/reviews` (prompt sin predicciones).
- Web (:3001): `/registro` (solo si no hay usuarios), `/login`, `proxy.ts`; 5 pestañas (Inicio, Calcular, Ideas, Diario, Más)
  y secciones de Más. Base en `web/components/ui.tsx`, `web/lib/*`; brief `specs/F4_pantallas.md`. Tipos: `pnpm gen:api`.
  PWA: `app/manifest.ts`, `public/sw.js` (no cachea /api), iconos.
- Producción: `docker compose -f docker-compose.prod.yml up -d --build` (proyecto `risk-pilot-prod`; Caddy HTTPS
  en 80/443, `DOMAIN`, `TLS_MODE=tls internal` en LAN; `deploy/backup.sh`). Ver README › Producción.
- CI: `pnpm typecheck` = `next typegen && tsc` (`next-env.d.ts` no se versiona); job `docker` construye imágenes prod.
- Tests: `scripts/test.sh <sufijo>` (BD propia) → 360 aprobados; ruff y `alembic check` limpios.

## Decisiones vigentes
- Límites app 3 % / 5 %, separados de los bots de oro-ai. Spread aparte; beneficio neto lo descuenta.
- Relajar reglas: día siguiente. Ruina MC: balance < riesgo de 1 operación con lote mínimo.
- Recomendaciones sin checklist (se exige al planear en `/risk/evaluate`); sin cuenta, balance de referencia 100.
- Solo se portaron `news.py` y clásicas de iq-option-ai. Local primero; MetaApi/Fargate en F8.

## Pendiente del usuario
Token del puente + MT5 inversor; VAPID; `ANTHROPIC_API_KEY`; particiones BTC; abrir validación/reserva;
costos reales BTCUSD; ¿24 variantes clásicas o 12? Checklist en `docs/plan.md`.
