"""Estrategias clásicas de MetaTrader 5 como fuentes de señal. Portado de iq-option-ai (`mt5_strategies`), solo señales.

Reglas de los asesores/indicadores estándar de MT5 sobre velas H1. Una señal en la vela i (+1 compra, −1 venta)
se emite al cierre de i. Salidas por ATR(14): SL = 1,5 ATR; TP = 1,5 ATR (1:1) o 3 ATR (1:2).
Claves estables `CL_<nombre>_1R` / `CL_<nombre>_2R`. Ninguna está preregistrada: arrancan en observación.
"""

from datetime import datetime

import numpy as np
import pandas as pd

from ..backtest.simulator import Signal as BtSignal
from ..enums import StrategyKind
from ..types import Signal
from ._util import closed_bars, make_signal, symbol_of

FRAME = 3600
SL_ATR = 1.5
TP_ATR = {"1R": 1.5, "2R": 3.0}  # 1:1 y 1:2 respecto al stop de 1,5 ATR
WARMUP = 210  # las señales de las primeras velas no son fiables
ATR_N = 14
LOOKBACK_BARS = 600
NAMES = {
    "ma_cross": "Moving Average (EA de MT5, SMA 12)",
    "macd_sample": "MACD Sample (EA de MT5)",
    "rsi": "RSI 14 (30/70)",
    "stochastic": "Estocástico 5,3,3 (20/80)",
    "bollinger": "Bandas de Bollinger 20,2 (rebote)",
    "sar": "Parabolic SAR 0,02/0,2",
    "adx": "ADX 14 (+DI/−DI, ADX>25)",
    "ichimoku": "Ichimoku (Tenkan/Kijun + nube)",
    "alligator": "Alligator de Bill Williams",
    "cci": "CCI 14 (±100)",
    "donchian": "Canal de precio 20 (ruptura)",
    "ema_rsi": "Tendencia EMA 50/200 + retroceso RSI",
}


def _smma(x, n):
    return x.ewm(alpha=1 / n, adjust=False).mean()


def _cross_up(a, b):
    return (a > b) & (a.shift(1) <= b.shift(1))


def _cross_dn(a, b):
    return (a < b) & (a.shift(1) >= b.shift(1))


def _side(up, dn):
    return np.where(up.fillna(False).to_numpy(), 1, np.where(dn.fillna(False).to_numpy(), -1, 0)).astype(np.int64)


def atr_series(df: pd.DataFrame, n: int = ATR_N) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)
    return _smma(tr, n)


def _rsi(close, n=14):
    d = close.diff()
    up, dn = _smma(d.clip(lower=0), n), _smma(-d.clip(upper=0), n)
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _sar(high, low, step=0.02, top=0.2):
    h, lo = high.to_numpy(), low.to_numpy()
    trend = np.zeros(len(h), dtype=np.int64)
    up, af, ep, sar = True, step, h[0], lo[0]
    for i in range(len(h)):
        if i:
            sar = sar + af * (ep - sar)
            if up:
                sar = min(sar, lo[i - 1], lo[i - 2] if i > 1 else lo[i - 1])
                if lo[i] < sar:
                    up, sar, ep, af = False, ep, lo[i], step
                elif h[i] > ep:
                    ep, af = h[i], min(top, af + step)
            else:
                sar = max(sar, h[i - 1], h[i - 2] if i > 1 else h[i - 1])
                if h[i] > sar:
                    up, sar, ep, af = True, ep, h[i], step
                elif lo[i] < ep:
                    ep, af = lo[i], min(top, af + step)
        trend[i] = 1 if up else -1
    return pd.Series(trend, index=high.index)


def signals(df: pd.DataFrame) -> dict[str, np.ndarray]:
    """nombre → array (+1 compra / −1 venta / 0) para un DataFrame OHLC ascendente. Causal (solo mira atrás)."""
    c, h, lo, o = df["close"], df["high"], df["low"], df["open"]
    out = {}
    ma = c.rolling(12).mean().shift(6)  # EA Moving Average de MT5: SMA 12, desplazamiento 6
    out["ma_cross"] = _side((o < ma) & (c > ma), (o > ma) & (c < ma))
    ema12, ema26 = c.ewm(span=12, adjust=False).mean(), c.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    sig = macd.ewm(span=9, adjust=False).mean()
    trend = ema26 > ema26.shift(1)
    out["macd_sample"] = _side((macd < 0) & _cross_up(macd, sig) & trend, (macd > 0) & _cross_dn(macd, sig) & ~trend)
    rsi = _rsi(c)
    out["rsi"] = _side(_cross_up(rsi, pd.Series(30, index=c.index)), _cross_dn(rsi, pd.Series(70, index=c.index)))
    lo5, hi5 = lo.rolling(5).min(), h.rolling(5).max()
    k = (100 * (c - lo5) / (hi5 - lo5).replace(0, np.nan)).rolling(3).mean()
    d = k.rolling(3).mean()
    out["stochastic"] = _side(_cross_up(k, d) & (d < 20), _cross_dn(k, d) & (d > 80))
    mid, sd = c.rolling(20).mean(), c.rolling(20).std(ddof=0)
    lower, upper = mid - 2 * sd, mid + 2 * sd
    out["bollinger"] = _side((c.shift(1) < lower.shift(1)) & (c > lower), (c.shift(1) > upper.shift(1)) & (c < upper))
    st = _sar(h, lo)
    out["sar"] = _side((st == 1) & (st.shift(1) == -1), (st == -1) & (st.shift(1) == 1))
    up_move, dn_move = h.diff(), -lo.diff()
    plus = pd.Series(np.where((up_move > dn_move) & (up_move > 0), up_move, 0.0), index=c.index)
    minus = pd.Series(np.where((dn_move > up_move) & (dn_move > 0), dn_move, 0.0), index=c.index)
    a = atr_series(df)
    pdi, mdi = 100 * _smma(plus, 14) / a, 100 * _smma(minus, 14) / a
    adx = _smma(100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan), 14)
    out["adx"] = _side(_cross_up(pdi, mdi) & (adx > 25), _cross_dn(pdi, mdi) & (adx > 25))
    tenkan = (h.rolling(9).max() + lo.rolling(9).min()) / 2
    kijun = (h.rolling(26).max() + lo.rolling(26).min()) / 2
    span_a = ((tenkan + kijun) / 2).shift(26)
    span_b = ((h.rolling(52).max() + lo.rolling(52).min()) / 2).shift(26)
    top, bottom = np.maximum(span_a, span_b), np.minimum(span_a, span_b)
    out["ichimoku"] = _side(_cross_up(tenkan, kijun) & (c > top), _cross_dn(tenkan, kijun) & (c < bottom))
    median = (h + lo) / 2
    jaw, teeth, lips = _smma(median, 13).shift(8), _smma(median, 8).shift(5), _smma(median, 5).shift(3)
    bull, bear = (lips > teeth) & (teeth > jaw), (lips < teeth) & (teeth < jaw)
    out["alligator"] = _side(bull & ~bull.shift(1, fill_value=False), bear & ~bear.shift(1, fill_value=False))
    tp = (h + lo + c) / 3
    mad = tp.rolling(14).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    cci = (tp - tp.rolling(14).mean()) / (0.015 * mad.replace(0, np.nan))
    out["cci"] = _side(_cross_up(cci, pd.Series(-100, index=c.index)), _cross_dn(cci, pd.Series(100, index=c.index)))
    out["donchian"] = _side(c > h.rolling(20).max().shift(1), c < lo.rolling(20).min().shift(1))
    e50, e200 = c.ewm(span=50, adjust=False).mean(), c.ewm(span=200, adjust=False).mean()
    out["ema_rsi"] = _side(
        (e50 > e200) & _cross_up(rsi, pd.Series(40, index=c.index)),
        (e50 < e200) & _cross_dn(rsi, pd.Series(60, index=c.index)),
    )
    for v in out.values():
        v[:WARMUP] = 0  # calentamiento de los indicadores
    return out


_cache: dict = {}


def _computed(bars: np.ndarray) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """(señales de las 12 estrategias, ATR14) para un array de velas; recuerda el último cálculo (las 24 fuentes
    comparten las mismas velas)."""
    key = (bars.shape, hash(bars.tobytes()))
    if _cache.get("key") != key:
        df = pd.DataFrame(bars[:, 1:], columns=["open", "high", "low", "close"])
        _cache.clear()
        _cache.update(key=key, value=(signals(df), atr_series(df).to_numpy()))
    return _cache["value"]


class ClassicSource:
    kind = StrategyKind.INTRADIA
    symbols = ["XAUUSD", "BTCUSD"]
    timeframe = "H1"
    fresh_seconds = FRAME
    lookback_bars = LOOKBACK_BARS

    def __init__(self, name: str, exit_: str):
        self.indicator, self.exit = name, exit_
        self.key = f"CL_{name}_{exit_}"
        self.name = f"{NAMES[name]} · TP {'1:1' if exit_ == '1R' else '1:2'}"
        self.params = {"indicator": name, "frame": "H1", "sl_atr": SL_ATR, "tp_atr": TP_ATR[exit_], "atr_n": ATR_N}

    def generate(self, candles, now: datetime) -> list[Signal]:
        bars = closed_bars(candles, FRAME, now)
        if len(bars) <= WARMUP + 1:
            return []
        closed_at = bars[-1, 0] + FRAME
        if not 0 <= now.timestamp() - closed_at <= FRAME:
            return []
        sides, a = _computed(bars)
        side, atr_last = int(sides[self.indicator][-1]), float(a[-1])
        if not side or not np.isfinite(atr_last) or atr_last <= 0:
            return []
        return [
            make_signal(
                self.key,
                symbol_of(candles, self.symbols),
                side,
                float(bars[-1, 4]),
                SL_ATR * atr_last,
                TP_ATR[self.exit] * atr_last,
                closed_at,
                FRAME,
                {"indicator": self.indicator, "exit": self.exit},
            )
        ]

    def backtest_signals(self, bars: np.ndarray, frame_seconds: int) -> list[BtSignal]:
        sides, a = _computed(bars)
        idx = np.flatnonzero((sides[self.indicator] != 0) & np.isfinite(a) & (a > 0))
        return [
            BtSignal(
                int(bars[i, 0]) + frame_seconds,
                int(sides[self.indicator][i]),
                SL_ATR * float(a[i]),
                TP_ATR[self.exit] * float(a[i]),
                0,
                self.key,
            )
            for i in idx
        ]


CLASSICS = [ClassicSource(n, e) for n in NAMES for e in TP_ATR]
