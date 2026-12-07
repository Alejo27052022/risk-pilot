"""Métricas de resultados en R y en USD con lote fijo (oro-ai spec 002; spec 008 §4.3)."""

from collections import defaultdict
from datetime import UTC, datetime

import numpy as np

from ..types import SymbolSpec
from .simulator import round_lot, trade_usd

SESSIONS = ((0, 7, "Asia"), (7, 12, "Londres"), (12, 17, "Londres+NY"), (17, 21, "NY"), (21, 24, "Cierre"))


def session(t):
    hour = datetime.fromtimestamp(t, UTC).hour
    return next(name for a, b, name in SESSIONS if a <= hour < b)


def bootstrap(r, n=10_000, seed=7, chunk=500):
    """IC 95 % del R medio y p unilateral (proporción de medias remuestreadas ≤ 0). Por bloques: memoria acotada."""
    r = np.asarray(r, dtype=float)
    rng = np.random.default_rng(seed)
    means = np.concatenate(
        [r[rng.integers(0, len(r), (min(chunk, n - i), len(r)))].mean(axis=1) for i in range(0, n, chunk)]
    )
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))], float((means <= 0).mean())


def streak(r):
    best = run = 0
    for x in r:
        run = run + 1 if x < 0 else 0
        best = max(best, run)
    return best


def max_drawdown(values) -> float:
    """Máxima caída (positiva) de la suma acumulada de `values`, partiendo de 0."""
    cum = np.r_[0.0, np.cumsum(values)]
    return float((np.maximum.accumulate(cum) - cum).max())


def summary(trades, risk_usd=100.0):
    if not trades:
        return {"operaciones": 0}
    r = np.array([x.r for x in trades])
    cum = np.cumsum(r)
    ci, p = bootstrap(r)
    gains, losses = r[r > 0].sum(), -r[r < 0].sum()
    months = (trades[-1].exit_t - trades[0].entry_t) / (30.44 * 86400) or 1
    by_year, by_session = defaultdict(list), defaultdict(list)
    for x in trades:
        by_year[datetime.fromtimestamp(x.entry_t, UTC).year].append(x.r)
        by_session[session(x.signal.t)].append(x.r)

    def group(d):
        return {k: {"n": len(v), "r_medio": round(float(np.mean(v)), 3)} for k, v in sorted(d.items())}

    return {
        "operaciones": len(r),
        "acierto": round(float((r > 0).mean()), 3),
        "r_medio": round(float(r.mean()), 4),
        "ic95": [round(x, 4) for x in ci],
        "p": round(p, 4),
        "neto_r": round(float(r.sum()), 2),
        "neto_usd": round(float(r.sum() * risk_usd), 2),
        "factor_beneficio": round(float(gains / losses), 3) if losses else None,
        "max_caida_r": round(float((np.maximum.accumulate(np.r_[0, cum]) - np.r_[0, cum]).max()), 2),
        "racha_perdedora": streak(r),
        "por_mes": round(len(r) / months, 1),
        "exposicion": round(sum(x.exit_t - x.entry_t + 60 for x in trades) / (months * 30.44 * 86400), 3),
        "salidas": {k: int(v) for k, v in zip(*np.unique([x.reason for x in trades], return_counts=True), strict=True)},
        "por_año": group(by_year),
        "por_sesion": group(by_session),
    }


def usd_summary(trades, spec: SymbolSpec, lot: float = 0.01):
    """Win rate, expectativa, factor de beneficio, caída máx., racha y n en USD con lote fijo."""
    if not trades:
        return {"operaciones": 0, "lote": round_lot(lot, spec)}
    pnl = np.array([trade_usd(t, spec, lot) for t in trades])
    gains, losses = pnl[pnl > 0].sum(), -pnl[pnl < 0].sum()
    return {
        "operaciones": len(pnl),
        "lote": round_lot(lot, spec),
        "win_rate": round(float((pnl > 0).mean()), 4),
        "expectativa_usd": round(float(pnl.mean()), 4),
        "neto_usd": round(float(pnl.sum()), 2),
        "factor_beneficio": round(float(gains / losses), 3) if losses else None,
        "max_caida_usd": round(max_drawdown(pnl), 2),
        "racha_perdedora": streak(pnl),
    }


def evaluate(trades, spec: SymbolSpec, lot: float = 0.01):
    """Bloque completo que se guarda en backtests.metrics."""
    return {"r": summary(trades), "usd": usd_summary(trades, spec, lot)}
