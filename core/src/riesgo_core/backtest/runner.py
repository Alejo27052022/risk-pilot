"""Backtest de una estrategia sobre un símbolo: particiones × escenarios de costos. Puro (arrays → trades)."""

from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np

from ..types import SymbolSpec
from .bars import FRAMES, TIMEFRAMES, resample
from .costs import SCENARIOS, costs_for, profile_for
from .registry import BacktestStrategy
from .simulator import Trade, run


def slice_minutes(minutes: np.ndarray, start: datetime, end: datetime) -> np.ndarray:
    a, b = np.searchsorted(minutes[:, 0], [start.timestamp(), end.timestamp()])
    return minutes[a:b]


def backtest(
    minutes: np.ndarray,
    strategy: BacktestStrategy,
    spec: SymbolSpec,
    table: dict[str, tuple[datetime, datetime]],
    partitions: Sequence[str],
    scenarios: Sequence[str] = SCENARIOS,
) -> dict[tuple[str, str], list[Trade]]:
    """Devuelve {(partición, escenario): trades}. Las señales se calculan una vez sobre todo el historial
    (causales) y cada partición se simula solo con sus velas de 1 minuto."""
    frame = TIMEFRAMES[strategy.timeframe]
    bars = resample(minutes, frame, ZoneInfo(profile_for(spec).day_tz))
    signals = strategy.signals(bars, FRAMES[frame])
    out: dict[tuple[str, str], list[Trade]] = {}
    for name in partitions:
        start, end = table[name]
        m = slice_minutes(minutes, start, end)
        sigs = [s for s in signals if start.timestamp() <= s.t < end.timestamp()]
        for sc in scenarios:
            out[(name, sc)] = run(m, sigs, costs_for(spec, sc)) if len(m) else []
    return out
