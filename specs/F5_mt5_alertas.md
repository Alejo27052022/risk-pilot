# F5 · MT5 y alertas · Sonnet

Rama `feature/F5-mt5`. Solo lectura. `bridge/tests/test_solo_lectura.py` debe seguir pasando.

## Puente (Windows, `bridge/`)
Bucle cada `interval_seconds`: `mt5.initialize` con login/servidor/contraseña de INVERSOR (de `.env` del puente),
`account_info`, `positions_get`, `orders_get`, `history_deals_get` desde la última sincronización, `symbol_info`
de los símbolos configurados → `BrokerSnapshot` → `POST /bridge/snapshot`. Reintentos con espera; log sin secretos.
Base útil: `oro-ai/app/mt5.py` (`symbol_costs`, verificación de cuenta).

## API
`POST /bridge/snapshot` (token `bridge`): upsert de cuenta, `balance_snapshots`, reemplazo de `positions`/`orders`,
inserción idempotente de `deals`, actualización de `symbols` (`source='broker'`), recálculo de `day_states`.
`POST /accounts` guarda la contraseña de inversor cifrada (Fernet); nunca se devuelve.

## Alertas (job del worker, `alerts.dedupe_key` evita repetidas)
Posición sin SL; límite de operaciones superado; pérdida diaria alcanzada; operación que rompe una regla (riesgo,
R:R, en pausa); orden pendiente sin expiración. Envío Web Push con `pywebpush` (VAPID de `.env`); borrar
suscripciones con respuesta 404/410.

## Aceptación
Con la demo Exness: abrir una posición sin SL manualmente → push en menos de 1 min. Tests con instantáneas de ejemplo.
