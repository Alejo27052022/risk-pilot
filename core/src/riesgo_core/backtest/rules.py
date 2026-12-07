"""Regla de habilitación de estrategias (oro-ai spec 003, criterio de aprobación). Función pura.

Por símbolo (todos los símbolos de la estrategia deben aprobar):
 1. Validación: >= 150 operaciones, R medio > 0, p < 0,05 / k (Bonferroni), neto > 0 con costos de
    sensibilidad más caros, máxima caída <= 20 R.
 2. Reserva: R medio > 0 y neto > 0 con costos base.
Sin evidencia fuera de muestra (o hipótesis sin preregistrar) la estrategia queda en observación.
"""

from dataclasses import dataclass

ALPHA = 0.05
MIN_TRADES = 150
MAX_DD_R = 20.0
DEFAULT_REASON = "Sin validación fuera de muestra"


@dataclass(frozen=True)
class SymbolEvidence:
    """Métricas en R (`summary`) por partición; None = aún no se ha corrido."""

    validacion: dict | None = None  # costos base
    validacion_caro: dict | None = None  # costos de sensibilidad
    reserva: dict | None = None  # costos base


def _n(m: dict | None) -> int:
    return int((m or {}).get("operaciones", 0))


def check_symbol(ev: SymbolEvidence, k: int) -> str | None:
    """None si aprueba; si no, el motivo (español)."""
    v, vc, r = ev.validacion, ev.validacion_caro, ev.reserva
    if v is None or r is None or vc is None:
        return "validación o reserva pendientes"
    if _n(v) < MIN_TRADES:
        return f"validación con {_n(v)} operaciones (mínimo {MIN_TRADES})"
    if not v["r_medio"] > 0:
        return f"validación con R medio {v['r_medio']:+.3f} (debe ser > 0)"
    limit = ALPHA / max(1, k)
    if not v["p"] < limit:
        return f"validación con p {v['p']:.4f} (debe ser < {limit:.4f}, k={max(1, k)})"
    if not vc.get("neto_r", 0) > 0:
        return "validación con costos más caros no es rentable"
    if v["max_caida_r"] > MAX_DD_R:
        return f"validación con caída máxima {v['max_caida_r']} R (máximo {MAX_DD_R:g} R)"
    if _n(r) == 0 or not r["r_medio"] > 0 or not r["neto_r"] > 0:
        return f"reserva con R medio {r.get('r_medio', 0):+.3f} (debe ser > 0 con costos base)"
    return None


def decide_status(evidence: dict[str, SymbolEvidence | None], k: int, hypothesis: str = "x") -> tuple[str, str]:
    """(status, status_reason). `evidence[symbol]` None = símbolo no evaluado (p. ej. BTC sin particiones)."""
    if not hypothesis:
        return "observacion", "Sin hipótesis preregistrada (spec 003)"
    if not evidence:
        return "observacion", DEFAULT_REASON
    for symbol, ev in evidence.items():
        reason = "símbolo sin evaluar (datos o particiones no definidos)" if ev is None else check_symbol(ev, k)
        if reason:
            return "observacion", f"{symbol}: {reason}"
    return "habilitada", "Aprobada fuera de muestra (spec 003): validación y reserva con expectativa > 0"
