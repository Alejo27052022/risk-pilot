"""Registro de estrategias backtesteables. Al importar se registran las fuentes reales de F3 (H7, H8 y clásicas MT5;
H9 no: su modelo se entrena año a año fuera de la app). `clear()` lo vacía para inyectar otras en tests.

Una estrategia es una función `bars (n, 5) del marco, frame_seconds → [Signal del simulador]` (causal: la señal
en t solo usa velas cerradas hasta t). `from_source` adapta una `SignalSource` reproduciéndola vela a vela.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
import pandas as pd

from ..enums import Side
from ..sources import SignalSource
from .bars import TIMEFRAMES
from .simulator import Signal


@dataclass(frozen=True)
class BacktestStrategy:
    key: str
    symbols: tuple[str, ...]
    timeframe: str  # M5 | M15 | H1 | D1
    signals: Callable[[np.ndarray, int], list[Signal]]
    params: dict | None = None  # entra en params_hash

    def __post_init__(self):
        if self.timeframe not in TIMEFRAMES:
            raise ValueError(f"marco no soportado: {self.timeframe}")


_REGISTRY: dict[str, BacktestStrategy] = {}


def register(strategy: BacktestStrategy) -> None:
    _REGISTRY[strategy.key] = strategy


def registered() -> list[BacktestStrategy]:
    return list(_REGISTRY.values())


def clear() -> None:
    _REGISTRY.clear()


def from_source(source: SignalSource, symbol: str, warmup: int = 50, window: int | None = 500) -> BacktestStrategy:
    """Reproduce `source.generate` en cada vela cerrada (lento; pensado para marcos H1/D1 o estrategias simples)."""

    def signals(bars: np.ndarray, frame_seconds: int) -> list[Signal]:
        df = pd.DataFrame(bars, columns=["t", "open", "high", "low", "close"])
        df.insert(0, "time", pd.to_datetime(df.pop("t"), unit="s", utc=True))
        out: list[Signal] = []
        for i in range(warmup, len(df)):
            close_t = int(bars[i, 0]) + frame_seconds
            now = datetime.fromtimestamp(close_t, UTC)
            view = df.iloc[max(0, i + 1 - window) : i + 1] if window else df.iloc[: i + 1]
            for s in source.generate(view, now):
                if s.symbol != symbol:
                    continue
                stop, target = abs(s.entry - s.sl), abs(s.tp - s.entry)
                if stop <= 0:
                    continue
                out.append(
                    Signal(
                        close_t,
                        1 if s.side == Side.BUY else -1,
                        stop,
                        target,
                        int(s.context.get("max_minutes", 0)),
                        source.key,
                    )
                )
        return out

    return BacktestStrategy(source.key, (symbol,), source.timeframe, signals)


def register_defaults() -> None:
    """Registra las fuentes reales con su función de señales nativa (vectorizada: rápida sobre años de historia)."""
    from ..strategies import backtest_specs

    for key, symbols, timeframe, fn, params in backtest_specs():
        register(BacktestStrategy(key, symbols, timeframe, fn, params))


register_defaults()
