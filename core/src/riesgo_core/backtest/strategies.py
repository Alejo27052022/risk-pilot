"""Estrategias de referencia y comprobación de no mirar el futuro (oro-ai spec 002)."""

import numpy as np

from .simulator import Signal


def atr(bars, n=14):
    """ATR causal (media simple del rango verdadero de las n velas previas, incluida la actual)."""
    h, low, c = bars[:, 2], bars[:, 3], bars[:, 4]
    prev = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - low, np.maximum(abs(h - prev), abs(low - prev)))
    out = np.full(len(tr), np.nan)
    csum = np.cumsum(tr)
    out[n - 1 :] = (csum[n - 1 :] - np.r_[0, csum[:-n]]) / n
    return out


def random_entries(bars, frame_seconds, every=20, seed=1, stop_atr=1.0, target_r=1.0):
    """Línea base: dirección al azar cada `every` velas, stop 1 ATR y objetivo 1 R. Esperado: R ≈ −costos."""
    rng = np.random.default_rng(seed)
    a = atr(bars)
    out = []
    for i in range(20, len(bars), every):
        if np.isfinite(a[i]) and a[i] > 0:
            out.append(
                Signal(
                    int(bars[i, 0] + frame_seconds),
                    int(rng.choice((-1, 1))),
                    float(stop_atr * a[i]),
                    float(target_r * stop_atr * a[i]),
                    tag="aleatoria",
                )
            )
    return out


def assert_causal(strategy, bars, cut, **kw):
    """Las señales hasta `cut` deben ser idénticas con y sin las velas posteriores a `cut`."""
    full = [s for s in strategy(bars, **kw) if s.t <= bars[cut, 0]]
    prefix = [s for s in strategy(bars[: cut + 1], **kw) if s.t <= bars[cut, 0]]
    if full != prefix:
        raise AssertionError("La estrategia usa velas futuras")
