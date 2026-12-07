"""Utilidades comunes de las fuentes: DataFrame de velas ↔ array (n, 5) y construcción de señales."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from ..enums import Side
from ..types import Signal


def closed_bars(candles: pd.DataFrame, frame_seconds: int, now: datetime) -> np.ndarray:
    """DataFrame (time = inicio UTC de la vela, open, high, low, close) → array (n, 5) [t s, o, h, l, c] con SOLO las
    velas cerradas antes de `now` (inicio + marco <= now). Así una vela en formación nunca entra al cálculo."""
    if candles is None or len(candles) == 0:
        return np.empty((0, 5))
    t = pd.to_datetime(candles["time"], utc=True).dt.as_unit("s").astype("int64").to_numpy()
    arr = np.column_stack(
        [t, *(candles[c].to_numpy(dtype=float) for c in ("open", "high", "low", "close"))],
    )
    return arr[arr[:, 0] + frame_seconds <= now.timestamp()]


def symbol_of(candles: pd.DataFrame, symbols: list[str]) -> str:
    """El generador marca el símbolo en `candles.attrs["symbol"]`; sin marca, el primero de la fuente."""
    return str(candles.attrs.get("symbol") or symbols[0])


def make_signal(
    key: str,
    symbol: str,
    side: int,
    entry: float,
    stop: float,
    target: float,
    closed_at: float,
    valid_seconds: int,
    context: dict,
) -> Signal:
    """Señal con precios absolutos en Bid; `closed_at` = cierre de la vela que la decide (UTC s)."""
    generated = datetime.fromtimestamp(closed_at, UTC)
    return Signal(
        strategy_key=key,
        symbol=symbol,
        side=Side.BUY if side > 0 else Side.SELL,
        entry=entry,
        sl=entry - side * stop,
        tp=entry + side * target,
        generated_at=generated,
        expires_at=generated + timedelta(seconds=valid_seconds),
        context=context,
    )
