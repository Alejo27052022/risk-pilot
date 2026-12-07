"""H9 (oro-ai spec 003): modelo de 15 minutos. Portado de oro-ai (`features`, `model`, `m15`). Solo predice.

Parámetros congelados al registrar H9 (2026-10-27): 18 variables causales, HistGradientBoosting entrenado fuera de
esta app (lote nocturno de oro-ai, `VERSION` H9-v1); compra si p >= 0,55, venta si p <= 0,45; SL = TP = 1,5 ATR14;
salida a los 60 min. El modelo entrenado (joblib) se lee de `H9_MODEL_PATH`; si falta o su versión no coincide, la
fuente no emite señales y lo registra (no falla). No hay backtest propio: exige entrenamiento año a año (oro-ai).
"""

import logging
from datetime import datetime
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from ..backtest.strategies import atr
from ..enums import StrategyKind
from ..types import Signal
from ._util import closed_bars, make_signal, symbol_of

log = logging.getLogger("riesgo_core.strategies.h9")

FRAME = 900
LONG, SHORT = 0.55, 0.45
STOP_ATR = TARGET_ATR = 1.5
HOLD_MINUTES = 60
VERSION = "H9-v1"
MIN_BARS = 130  # historia que piden las variables más largas (96 velas + ATR96)
NAMES = [
    "ret1", "ret2", "ret4", "ret8", "ret16", "ret32", "pos16", "pos96", "ma20", "ma96",
    "body", "range", "upper", "lower", "vol_ratio", "hour_sin", "hour_cos", "dow",
]  # fmt: skip


def _rolling(x, n, fn):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1 :] = fn(sliding_window_view(x, n), axis=1)
    return out


def _shift(x, k):
    out = np.full(len(x), np.nan)
    out[k:] = x[:-k]
    return out


def build_features(b: np.ndarray) -> np.ndarray:
    """b: velas (n, 5) [inicio, o, h, l, c] → X (n, 18) con NaN donde falta historia. Causal."""
    t, o, h, low, c = (b[:, i] for i in range(5))
    a14, a96 = atr(b, 14), atr(b, 96)
    safe = np.where(a14 > 0, a14, np.nan)
    rng = np.where(h - low > 0, h - low, np.nan)
    cols = [(c - _shift(c, k)) / safe for k in (1, 2, 4, 8, 16, 32)]
    for n in (16, 96):
        hi, lo = _rolling(h, n, np.max), _rolling(low, n, np.min)
        cols.append((c - lo) / np.where(hi - lo > 0, hi - lo, np.nan))
    for n in (20, 96):
        cols.append((c - _rolling(c, n, np.mean)) / safe)
    cols += [
        (c - o) / safe,
        (h - low) / safe,
        (h - np.maximum(o, c)) / rng,
        (np.minimum(o, c) - low) / rng,
        a14 / np.where(a96 > 0, a96, np.nan),
    ]
    minutes = ((t + FRAME) % 86400) / 60  # hora de cierre de la vela
    cols += [
        np.sin(2 * np.pi * minutes / 1440),
        np.cos(2 * np.pi * minutes / 1440),
        (((t + FRAME) // 86400 + 3) % 7).astype(float),  # 0 = lunes
    ]
    return np.column_stack(cols)


class H9Source:
    key = "H9"
    name = "Modelo 15 min"
    kind = StrategyKind.INTRADIA
    symbols = ["XAUUSD"]
    timeframe = "M15"
    fresh_seconds = FRAME  # vigente hasta que cierra la vela siguiente
    lookback_bars = 300
    params = {
        "version": VERSION,
        "features": len(NAMES),
        "long": LONG,
        "short": SHORT,
        "stop_atr": STOP_ATR,
        "target_atr": TARGET_ATR,
        "atr_n": 14,
        "hold_minutes": HOLD_MINUTES,
    }

    def __init__(self, model_path: str | Path | None = None):
        self.model_path = Path(model_path) if model_path else None
        self._bundle = None
        self._stamp = None

    def _load(self):
        """Modelo joblib o None. Se recarga si el archivo cambia (el lote nocturno lo reentrena)."""
        p = self.model_path
        if p is None or not p.is_file():
            if self._stamp != "missing":
                log.warning("H9: no hay modelo entrenado (H9_MODEL_PATH=%s); la fuente no emite señales", p)
            self._bundle, self._stamp = None, "missing"
            return None
        stamp = p.stat().st_mtime_ns
        if stamp != self._stamp:
            import joblib

            self._stamp = stamp
            try:
                bundle = joblib.load(p)
            except Exception as e:  # archivo dañado: no se cae el generador
                log.warning("H9: no se pudo leer el modelo (%s); la fuente no emite señales", type(e).__name__)
                bundle = None
            if bundle is not None and bundle.get("version") != VERSION:
                log.warning("H9: el modelo es %s y se esperaba %s; no emite señales", bundle.get("version"), VERSION)
                bundle = None
            self._bundle = bundle
        return self._bundle

    def generate(self, candles, now: datetime) -> list[Signal]:
        bars = closed_bars(candles, FRAME, now)
        if len(bars) < MIN_BARS:
            return []
        closed_at = bars[-1, 0] + FRAME
        if not 0 <= now.timestamp() - closed_at <= FRAME:
            return []
        bundle = self._load()
        if bundle is None:
            return []
        window = bars[-MIN_BARS * 2 :]
        x = build_features(window)[-1:]
        if not np.isfinite(x).all():
            return []
        p = float(bundle["model"].predict_proba(x)[:, 1][0])
        side = 1 if p >= LONG else -1 if p <= SHORT else 0
        a = float(atr(window, 14)[-1])
        if not side or not np.isfinite(a) or a <= 0:
            return []
        return [
            make_signal(
                self.key,
                symbol_of(candles, self.symbols),
                side,
                float(window[-1, 4]),
                STOP_ATR * a,
                TARGET_ATR * a,
                closed_at,
                FRAME,
                {"p": round(p, 4), "max_minutes": HOLD_MINUTES, "model_version": VERSION},
            )
        ]
