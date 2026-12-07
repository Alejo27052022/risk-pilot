"""Monte Carlo de ruina por bootstrap de operaciones (función pura, semilla fija).

Ruina (aprobada por el usuario 2026-12-07): antes de una operación, el balance es menor que el riesgo de esa
operación con el lote mínimo (distancia al stop × contrato × lote). No se compra más riesgo del que se tiene.
"""

from dataclasses import dataclass

import numpy as np

RUIN_DEFINITION = "El balance es menor que el riesgo de la siguiente operación con el lote mínimo"
CAPITALS = (20, 50, 100)
N_PATHS = 10_000
SEED = 7


@dataclass(frozen=True)
class RuinResult:
    capital: float
    n_paths: int
    horizon: int
    p_ruin: float
    dd_p95: float  # caída máxima (USD, positiva) del percentil 95 de las trayectorias


def trades_per_year(n_trades: int, first_t: int, last_t: int) -> int:
    """Operaciones esperadas en 1 año según el ritmo de la muestra (mínimo 1)."""
    years = max((last_t - first_t) / (365.25 * 86400), 0.25)  # muestras < 3 meses se tratan como 3 meses
    return max(1, round(n_trades / years))


def ruin_simulation(
    pnl_usd, risk_usd, capital: float, horizon: int, n_paths: int = N_PATHS, seed: int = SEED, chunk: int = 1000
) -> RuinResult:
    """pnl_usd/risk_usd: resultado neto y riesgo al stop (USD, mismo lote) de cada operación fuera de muestra."""
    pnl, risk = np.asarray(pnl_usd, dtype=float), np.asarray(risk_usd, dtype=float)
    if len(pnl) == 0 or len(pnl) != len(risk):
        raise ValueError("se requieren operaciones con pnl y riesgo del mismo tamaño")
    if horizon < 1 or n_paths < 1:
        raise ValueError("horizonte y trayectorias deben ser >= 1")
    rng = np.random.default_rng(seed)
    ruined, dds = 0, []
    for start in range(0, n_paths, chunk):
        m = min(chunk, n_paths - start)
        idx = rng.integers(0, len(pnl), (m, horizon))
        p, rk = pnl[idx], risk[idx]
        before = capital + np.cumsum(p, axis=1) - p  # balance antes de cada operación
        broke = before < rk
        hit = broke.any(axis=1)
        first = np.where(hit, broke.argmax(axis=1), horizon)  # operación en la que cae en ruina
        ruined += int(hit.sum())
        p = np.where(np.arange(horizon)[None, :] < first[:, None], p, 0.0)  # la trayectoria se detiene
        eq = np.concatenate([np.full((m, 1), capital), capital + np.cumsum(p, axis=1)], axis=1)
        dds.append((np.maximum.accumulate(eq, axis=1) - eq).max(axis=1))
    return RuinResult(
        capital=float(capital),
        n_paths=n_paths,
        horizon=horizon,
        p_ruin=ruined / n_paths,
        dd_p95=float(np.percentile(np.concatenate(dds), 95)),
    )


def ruin_table(pnl_usd, risk_usd, horizon: int, capitals=CAPITALS, n_paths: int = N_PATHS, seed: int = SEED):
    return [ruin_simulation(pnl_usd, risk_usd, c, horizon, n_paths, seed) for c in capitals]
