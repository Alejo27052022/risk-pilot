"""Interfaz común de estrategias (spec 009 §2.2). Las fuentes solo producen señales: nunca envían órdenes."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from .enums import StrategyKind
from .types import Signal


@runtime_checkable
class SignalSource(Protocol):
    key: str  # estable, p. ej. "H7"
    name: str
    kind: StrategyKind
    symbols: list[str]
    timeframe: str  # "M15", "D1"...

    def generate(self, candles, now: datetime) -> list[Signal]:
        """candles: pandas.DataFrame (time UTC, open, high, low, close) del marco de la estrategia, solo velas
        cerradas antes de `now`. Devuelve señales con precios absolutos en Bid."""
        ...
