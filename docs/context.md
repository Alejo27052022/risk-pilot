# Estado actual · leer primero

Actualizado: 2026-12-07. Repo `D:/Stalin/PERSONAL/risk-pilot`. Requisitos: `oro-ai/specs/008_app_pwa_riesgo.md` y
`oro-ai/specs/009_app_arquitectura.md` (aprobada 07-12).

## Fase actual: backend F1–F7 y PWA F4 completos → pruebas reales con el usuario

## Funciona
- `docker compose up -d --build`: db :5433, api :8000 (30 rutas, `/docs`), worker (7 jobs), web :3001 (`WEB_PORT`).
- F1 motor: `POST /risk/evaluate`, `GET/PUT /config/rules` (relajar → 00:00 siguiente), `GET/PUT /symbols/{code}`.
- F2 validación: `riesgo_core.backtest` (simulador por símbolo, métricas, Monte Carlo de ruina), `GET /strategies`,
  job `backtests` 03:00 UTC solo exploración mientras `BACKTEST_OPEN_GUARDED=false`. BTC sin particiones (`BTC_PARTITIONS`).
- F3: 27 fuentes (H7, H8, H9, 24 clásicas H1) en observación; job `news` (ForexFactory, cada hora, vigencia 6 h);
  job `recommendations` (5 min) → `GET /recommendations`. Sin `habilitada` nunca sale PERMITIDO.
- F5: puente `riesgo-bridge` (solo lectura, inversor) → `POST /bridge/snapshot`; `/accounts`, `/push/*`, job `alerts` (30 s).
- F6: `/psychology/*` (checklist, emociones, stop-day), `/journal/*` (diario automático, capturas), `/dashboard`.
- F7: `/ai/review-plan`, `/ai/weekly`, `/ai/reviews` (Haiku 5.5 / Sonnet 5.5, prompt sin predicciones).
- Web (:3001): `/registro` (solo si no hay usuarios), `/login`, `proxy.ts`; 5 pestañas (Inicio, Calcular, Ideas, Diario, Más)
  y secciones de Más. Base en `web/components/ui.tsx`, `web/lib/*`; brief `specs/F4_pantallas.md`. Tipos: `pnpm gen:api`.
  PWA: `app/manifest.ts`, `public/sw.js` (no cachea /api), iconos. Tras cambiar dependencias: `docker compose up -d --build --renew-anon-volumes web`.
- Tests: `scripts/test.sh <sufijo>` (BD propia) → 355 aprobados; ruff y `alembic check` limpios.

## Decisiones vigentes
- Límites app 3 % / 5 %, separados de los bots de oro-ai. Spread aparte; beneficio neto lo descuenta.
- Relajar reglas: día siguiente. Ruina MC: balance < riesgo de 1 operación con lote mínimo.
- Recomendaciones sin checklist (se exige al planear en `/risk/evaluate`); sin cuenta, balance de referencia 100.
- Solo se portaron `news.py` y clásicas de iq-option-ai. Local primero; MetaApi/Fargate en F8.

## Pendiente del usuario
Crear usuario (en /registro); token del puente + MT5 inversor; VAPID; `ANTHROPIC_API_KEY`; particiones BTC; abrir validación/reserva;
costos reales BTCUSD; ¿24 variantes clásicas o 12? Checklist en `docs/plan.md`.
