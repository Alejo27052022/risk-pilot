# F3 · Recomendaciones · Sonnet

Rama `feature/F3-recomendaciones`. Requiere F1 y F2.

## Fuentes (implementan `riesgo_core.sources.SignalSource`, en `core/src/riesgo_core/strategies/`)
- H7, H8: reescribir desde `oro-ai/app/trend.py` (`fresh_signals`) + `app/candidates.py`. Sin MT5 ni órdenes.
- H9: desde `oro-ai/app/m15.py`, `model.py`, `features.py`. El modelo entrenado se lee de una ruta en `.env`.
- Clásicas MT5: portar `iq-option-ai/app/mt5_strategies.py` (`signals`, `atr`, SL 1,5 ATR, TP 1:1/1:2) con tests propios.
  Autorizado por el usuario el 2026-12-07 (solo como fuente de señal).

## Noticias
Portar `iq-option-ai/app/news.py` (ForexFactory `ff_calendar_thisweek.json`, caché, `currencies(symbol)`: el oro y el BTC
siguen al USD) → job del worker que guarda `news_events` cada hora. `news_available=False` si la última descarga correcta
tiene más de 6 h.

## Generador (job del worker)
Por cada estrategia y símbolo: velas cerradas → `generate()` → `signals` → `evaluate()` con la cuenta del usuario →
`recommendations` (decisión, motivos, lote, riesgo, R:R neto, `hist_stats` = win rate y expectativa fuera de muestra
de F2 en forma de escenarios). Estrategias en observación: se guardan con la etiqueta, nunca como "Permitida".

## API
`GET /recommendations?estado=` (solo filas de `recommendations`).

## Aceptación
Test: no existe camino por el que una señal llegue a la API sin decisión. Test de noticias con fixture JSON (sin red).
