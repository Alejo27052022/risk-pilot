# F0 · Base (Opus) · CERRADA 2026-12-07

Fuente de requisitos: `D:/Stalin/PERSONAL/oro-ai/specs/008_app_pwa_riesgo.md` y `009_app_arquitectura.md`.

## Stack
| Capa | Elección | Motivo |
|---|---|---|
| Núcleo | Python 3.13 + Pydantic 2 (`riesgo_core`) | Reutiliza simulador/métricas de oro-ai; reglas puras y testeables |
| API | FastAPI, SQLAlchemy 2, Alembic, psycopg 3 | Tipado, OpenAPI automático, migraciones verificadas en CI |
| BD | Postgres 17 | JSONB para reglas versionadas y métricas; ARRAY para etiquetas |
| Tareas | APScheduler 3 en proceso `worker` | Sin broker de colas; suficiente para un usuario |
| Puente | Paquete `MetaTrader5` en Windows | Gratis; solo lectura; MetaApi en F8 detrás del mismo contrato |
| Web | Next.js 16 (App Router), TS, Tailwind 4, pnpm | Stack del usuario; PWA con SW propio y Web Push VAPID |
| Auth | argon2 + JWT en cookie httpOnly (SameSite=Lax), `/api` reescrito al mismo origen | Un usuario, sin CORS de cookies |
| Secretos | `.env`; contraseña de inversor con Fernet | Cifrado en reposo |
| Paquetes | uv workspace (core, api, worker, bridge) | Un lock, instalaciones rápidas |

## Contratos que las fases siguientes NO deben romper
- `riesgo_core.risk.evaluate(plan, account, symbol, config, now, news_blocked_until, news_available) -> Decision`.
- `riesgo_core.sources.SignalSource` (`key, name, kind, symbols, timeframe, generate(candles, now)`).
- `riesgo_core.contracts.BrokerSnapshot` (puente → `POST /bridge/snapshot`, token `Bearer` con scope `bridge`).
- `RuleConfig` se guarda en `rule_sets.values`. Cambiar reglas = nueva versión (`api/src/riesgo_api/rules.py`).
- La web solo lee `recommendations` (ya decididas), nunca `signals`.

## Modelo de datos (fuente de verdad: `api/src/riesgo_api/models.py`)
Acceso: `users`, `api_tokens`. Configuración: `symbols`, `rule_sets`, `capital_profiles`, `audit_log`.
Broker: `accounts`, `balance_snapshots`, `positions`, `orders` (espejos de la última instantánea), `deals` (solo se
añade), `day_states` (caché recalculable). Estrategias: `strategies`, `backtests`, `montecarlo_runs`.
Decisiones: `signals`, `recommendations`, `trade_plans`. Psicología: `checklist_items`, `checklist_responses`,
`emotion_logs`, `journal_entries`. Otros: `news_events`, `alerts` (`dedupe_key` único), `push_subscriptions`, `ai_reviews`.
