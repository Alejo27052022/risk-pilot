# F2 · Validación de estrategias · Sonnet

Rama `feature/F2-validacion`. Copiar (no importar) desde `D:/Stalin/PERSONAL/oro-ai/app/`: `simulator.py` (179 líneas),
`metrics.py`, `partitions.py`, `bars.py` → `core/src/riesgo_core/backtest/`. Copiar también sus tests de
`oro-ai/tests/` y mantenerlos verdes: son la red de seguridad.

## Tareas
1. Generalizar el simulador por `SymbolSpec` (hoy asume 100 oz/lote): contrato, spread, comisión y swap por símbolo.
2. Resultado en USD con lote fijo (0,01 y redondeo al paso), además de R.
3. Monte Carlo de ruina: remuestreo (bootstrap) de las operaciones fuera de muestra, capital 20/50/100, lote 0,01,
   10 000 trayectorias, horizonte = n.º de ops de 1 año. Ruina = el balance ya no cubre el riesgo de una operación
   con lote mínimo. Guardar en `montecarlo_runs` (`ruin_definition` en texto).
4. Historia BTCUSDm: script en `bridge/` (Windows) que descarga H1 y M1 desde MT5 a `BTC_SQLITE_PATH`
   (misma tabla `candles` que oro-ai: time UTC en segundos, OHLC Bid, spread).
5. Job del worker `backtests` y endpoint `GET /strategies` (con métricas por partición y prob. de ruina).
6. Particiones: exploración 2009–2020, validación 2021–2023, reserva 2024→hoy (oro). Para BTC proponer al usuario
   las particiones ANTES de correr nada. Solo pasa a `habilitada` con expectativa > 0 fuera de muestra según
   `oro-ai/specs/003_hipotesis_preregistro.md`. Hoy se espera que todas queden en observación.

## Aceptación
Métricas spec 008 §4.3 (win rate, expectativa, PF, DD máx., racha, n) por estrategia, símbolo y partición,
con costos `exness`. Tests del simulador generalizado con XAUUSD y BTCUSD.
