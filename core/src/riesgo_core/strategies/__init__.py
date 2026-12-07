"""Fuentes de señal reales (F3): H7, H8, H9 (oro-ai) y clásicas MT5 (iq-option-ai). Solo señales: nunca órdenes."""

from ..sources import SignalSource
from .channel import H7, H8
from .classics import CLASSICS
from .h9 import H9Source

HYPOTHESES = {"H7": "oro-ai spec 003 H7", "H8": "oro-ai spec 003 H8", "H9": "oro-ai spec 003 H9"}


def all_sources(h9_model_path: str | None = None) -> list[SignalSource]:
    """Todas las fuentes. H9 lee el modelo entrenado de `h9_model_path` (sin archivo no emite)."""
    return [H7, H8, H9Source(h9_model_path), *CLASSICS]


def catalog() -> list[dict]:
    """Filas de `strategies` (seed): una por fuente, con sus parámetros declarados. Todas arrancan en observación."""
    out = []
    for s in all_sources():
        classic = s.key.startswith("CL_")
        out.append(
            {
                "key": s.key,
                "name": s.name,
                "source": "iq-option-ai" if classic else "oro-ai",
                "kind": s.kind.value,
                "symbols": list(s.symbols),
                "timeframe": s.timeframe,
                "params": dict(s.params),
                "hypothesis": HYPOTHESES.get(s.key, ""),
            }
        )
    return out


def backtest_specs() -> list[tuple]:
    """(key, símbolos, marco, función de señales, params) de las fuentes con backtest propio (H9 no: requiere
    entrenamiento año a año fuera de esta app)."""
    return [(s.key, tuple(s.symbols), s.timeframe, s.backtest_signals, dict(s.params)) for s in [H7, H8, *CLASSICS]]
