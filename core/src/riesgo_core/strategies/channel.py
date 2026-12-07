"""H7 y H8 (oro-ai spec 003): ruptura del canal de 20 / 55 velas diarias. Portado de oro-ai (`trend`, `candidates`).

Cierre diario por encima del máximo (o por debajo del mínimo) de las n velas previas → entrada a favor de la ruptura.
H7: n=20, stop 2 ATR20, objetivo 4 R, salida a 20 días. H8: n=55, stop 3 ATR20, objetivo 4 R, salida a 40 días.
Parámetros congelados al preregistrar (2026-10-27): no se cambian; un cambio es una hipótesis nueva.
"""

from datetime import datetime

import numpy as np

from ..backtest.simulator import Signal as BtSignal
from ..backtest.strategies import atr
from ..enums import StrategyKind
from ..types import Signal
from ._util import closed_bars, make_signal, symbol_of

DAY = 86400
MINUTES_DAY = 1440
ATR_N = 20
TARGET_R = 4.0
FRESH = 6 * 3600  # una señal sigue vigente 6 h tras el cierre diario (como en oro-ai)


def breakouts(bars: np.ndarray, n: int, stop_atr: float):
    """[(índice, lado, distancia al stop)] de cada vela cuyo cierre rompe el canal de las n previas. Causal."""
    a = atr(bars, ATR_N)
    out = []
    for i in range(n, len(bars)):
        if not np.isfinite(a[i]) or a[i] <= 0:
            continue
        hi, lo = bars[i - n : i, 2].max(), bars[i - n : i, 3].min()
        side = 1 if bars[i, 4] > hi else -1 if bars[i, 4] < lo else 0
        if side:
            out.append((i, side, stop_atr * float(a[i])))
    return out


class ChannelSource:
    kind = StrategyKind.SWING
    symbols = ["XAUUSD"]
    timeframe = "D1"
    fresh_seconds = FRESH
    lookback_bars = 120  # velas diarias que necesita (n + ATR) con margen

    def __init__(self, key: str, name: str, n: int, stop_atr: float, hold_days: int):
        self.key, self.name = key, name
        self.n, self.stop_atr, self.hold_days = n, stop_atr, hold_days
        self.params = {
            "n": n,
            "stop_atr": stop_atr,
            "atr_n": ATR_N,
            "target_r": TARGET_R,
            "hold_days": hold_days,
            "sides": "ambos",
        }

    def generate(self, candles, now: datetime) -> list[Signal]:
        bars = closed_bars(candles, DAY, now)
        if len(bars) <= self.n:
            return []
        last = len(bars) - 1
        closed_at = bars[last, 0] + DAY
        if not 0 <= now.timestamp() - closed_at <= FRESH:
            return []
        window = bars[-(self.n + ATR_N + 5) :]  # el ATR20 y el canal solo miran hacia atrás
        for i, side, stop in breakouts(window, self.n, self.stop_atr):
            if i == len(window) - 1:
                return [
                    make_signal(
                        self.key,
                        symbol_of(candles, self.symbols),
                        side,
                        float(bars[last, 4]),
                        stop,
                        TARGET_R * stop,
                        closed_at,
                        FRESH,
                        {"max_minutes": self.hold_days * MINUTES_DAY, "hold_days": self.hold_days, "canal": self.n},
                    )
                ]
        return []

    def backtest_signals(self, bars: np.ndarray, frame_seconds: int) -> list[BtSignal]:
        """Mismas reglas, todas las velas del historial (señal en el cierre de la vela que rompe)."""
        return [
            BtSignal(
                int(bars[i, 0]) + frame_seconds,
                side,
                stop,
                TARGET_R * stop,
                self.hold_days * MINUTES_DAY,
                self.key,
            )
            for i, side, stop in breakouts(bars, self.n, self.stop_atr)
        ]


H7 = ChannelSource("H7", "Canal 20 días", 20, 2.0, 20)
H8 = ChannelSource("H8", "Canal 55 días", 55, 3.0, 40)
