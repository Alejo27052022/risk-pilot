# F1 · Motor de riesgo · Opus (núcleo) + Sonnet (casos de test)

Rama `feature/F1-motor-riesgo` desde `develop`. Leer solo: `core/src/riesgo_core/{types,config,risk,enums}.py`,
`api/src/riesgo_api/{rules,models,deps}.py`, `api/tests/conftest.py`.

## Implementar `riesgo_core.risk.evaluate` (puro, determinista)
1. Calculadora (E = precio de gráfico, s = spread, c = contrato, L = lote, k = comisión por lote y lado):
   riesgo_por_lote = (|E−SL| + s)·c + 2k · riesgo = riesgo_por_lote·L · beneficio_neto = ((|TP−E| − s)·c − 2k)·L ·
   R:R = beneficio_neto/riesgo · riesgo_% = riesgo/balance ·
   lote_máx = piso(balance·riesgo_máx% / riesgo_por_lote, paso).
   Validar el lado: en compra SL < E < TP; en venta TP < E < SL. Si no → BLOQUEADO "SL/TP del lado equivocado".
2. Si `plan.lot` es None se usa `lote_máx`. Si `lote_máx < min_lot` → `NO_VIABLE` "No viable con este capital".
3. Reglas (cada una devuelve `Reason` con `code` estable y mensaje en español). Se acumulan TODAS las violaciones:
   `sin_sl`, `riesgo_excedido` (vs mínimo entre `max_risk_pct` y el del perfil), `rr_insuficiente`,
   `max_operaciones` (perfil y modo corto), `perdida_diaria` (realized_pnl ≤ −daily_loss_pct·day_start_balance → BLOQUEADO
   hasta el día siguiente), `pausa_tras_perdida` (EN_PAUSA hasta last_loss_at + N min), `racha_perdedora`,
   `emocion` (etiquetas de `stop_day_emotion_tags`), `noticias` (EN_PAUSA hasta news_blocked_until; sin calendario y
   `news_fail_closed` → BLOQUEADO), `checklist_incompleto`, `estrategia_no_permitida` (tipo fuera del perfil).
4. Prioridad del estado: NO_VIABLE > BLOQUEADO > EN_PAUSA > PERMITIDO. `paused_until` = el máximo de las pausas.

## API
- `POST /risk/evaluate` (TradePlan → Decision). Arma `AccountState` desde `day_states`/`balance_snapshots`; sin
  cuenta sincronizada acepta `balance` manual en el cuerpo. Guarda `trade_plans` con `rule_set_id`.
- `GET /config/rules` (vigente y próxima), `PUT /config/rules` (nueva versión). Si `loosen_next_day` y algún
  valor se relaja → `effective_from` = próximo inicio de día en `timezone`; si solo endurece → ahora. Escribir `audit_log`.
- `GET/PUT /symbols/{code}` (contrato, spread, comisión, lotes).

## Aceptación
- Tests de núcleo (Sonnet), parametrizados para XAUUSD (c=100, s=0,55) y BTCUSD (c=1, s=40). Reproducir la tabla §5 de
  `oro-ai/docs/informe-paso0-app.md` (20 USD no viable en ambos; 100 USD → XAU 2,45 y BTC 260 de distancia máx.).
- Casos de cada regla, combinación de motivos, prioridad de estados, relajar vs endurecer.
- `uv run pytest` verde, `alembic check` limpio.
