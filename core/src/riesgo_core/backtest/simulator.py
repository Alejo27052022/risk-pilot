"""Simulador por eventos con costos (oro-ai spec 002), generalizado por símbolo. Sin órdenes.

Una estrategia produce señales decididas al CIERRE de una vela (`t` = hora de cierre, segundos UTC).
La ejecución se resuelve sobre velas de 1 minuto: entrada en la apertura del primer minuto con t ≥ señal.
Precios = Bid: una compra paga bid + spread (ask); stops de cortos se activan con el ask.
Si en el mismo minuto se tocan stop y objetivo, se toma el stop. Un hueco que salta el stop sale a la apertura.
Distancias de stop/objetivo en unidades de precio; R = resultado neto / distancia al stop.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_FLOOR, Decimal

import numpy as np

from ..types import SymbolSpec
from .bars import SERVER

LOT = 100  # unidades por lote por defecto (oro: 100 oz); cada símbolo usa Costs.contract


@dataclass(frozen=True)
class Costs:
    spread: float = 0.30  # unidades de precio
    slippage: float = 0.05  # unidades de precio por lado
    swap: float = 0.0002  # fracción del nominal por noche que paga un largo
    commission: float = 0.0  # USD por lote ida y vuelta
    swap_short: float | None = None  # None = igual que `swap`; negativo = abono
    roll: float = 0.0  # unidades de precio por cada cambio de contrato (futuros)
    roll_days: int = 60
    contract: float = LOT  # unidades por lote
    nights: str = "fx"  # "fx": lun-vie, miércoles triple · "diario": 7 noches (cripto)


# Perfiles de costos de oro-ai para XAUUSD (se conservan para los tests portados).
COSTS = {
    "base": Costs(),
    "caro": Costs(spread=0.50, slippage=0.15, swap=0.0004, commission=7.0),
    "barato": Costs(spread=0.20),
    # Exness demo XAUUSDm leído por MT5 (26-10-2026): spread 0,24; largo paga ≈ 0,0118 %/noche, corto 0.
    "exness": Costs(spread=0.24, slippage=0.05, swap=0.000118, swap_short=0.0),
    "exness_caro": Costs(spread=0.40, slippage=0.15, swap=0.000236, swap_short=0.0),
}


@dataclass(frozen=True)
class Signal:
    t: int  # cierre de la vela que decide (UTC s)
    side: int  # +1 compra, −1 venta
    stop: float  # distancia al stop en unidades de precio (> 0) = 1 R
    target: float  # distancia al objetivo (> 0); np.inf sin objetivo
    max_minutes: int = 0  # 0 = sin salida por tiempo
    tag: str = ""


@dataclass
class Trade:
    signal: Signal
    entry_t: int
    exit_t: int
    entry: float
    exit: float
    reason: str  # stop | objetivo | tiempo | fin
    nights: int
    r: float  # resultado neto en múltiplos de R (incluye todos los costos)
    extra: dict = field(default_factory=dict)


def rollovers(t0, t1, mode: str = "fx"):
    """Noches cobradas entre t0 y t1: cada 00:00 del servidor cruzada. "fx": fines de semana gratis y el
    miércoles cuenta 3; "diario": todas las noches cuentan 1."""

    def day(t):
        return datetime.fromtimestamp(int(t), UTC).astimezone(SERVER).date()

    d0, d1 = day(t0), day(t1)
    nights, current = 0, d0
    while current < d1:
        current = current.fromordinal(current.toordinal() + 1)
        prev = current.fromordinal(current.toordinal() - 1)
        if mode == "diario":
            nights += 1
        elif prev.weekday() < 5:
            nights += 3 if prev.weekday() == 2 else 1
    return nights


def first_hit(cond, start, limit):
    """Primer índice ≥ start con cond verdadero, buscando por bloques crecientes; None si no hay antes de limit."""
    size = 1440
    i = start
    while i < limit:
        j = min(limit, i + size)
        hits = np.flatnonzero(cond(i, j))
        if hits.size:
            return i + int(hits[0])
        i, size = j, size * 2
    return None


def execute(m, sig, costs):
    """Ejecuta una señal sobre minutos m (n, 5). Devuelve Trade o None si no hay velas posteriores."""
    t, o, h, low, c = m[:, 0], m[:, 1], m[:, 2], m[:, 3], m[:, 4]
    k = int(np.searchsorted(t, sig.t))
    if k >= len(t):
        return None
    side, sp, sl = sig.side, costs.spread, costs.slippage
    entry = (o[k] + sp + sl) if side > 0 else (o[k] - sl)
    stop = entry - side * sig.stop
    target = entry + side * sig.target
    limit = len(t)
    if sig.max_minutes:
        limit = int(np.searchsorted(t, t[k] + sig.max_minutes * 60))
    # Largo cierra vendiendo al bid; corto cierra comprando al ask (= bid + spread).
    adj = 0.0 if side > 0 else sp
    if side > 0:

        def hit_stop(i, j):
            return low[i:j] <= stop

        def hit_target(i, j):
            return h[i:j] >= target
    else:

        def hit_stop(i, j):
            return h[i:j] + adj >= stop

        def hit_target(i, j):
            return low[i:j] + adj <= target

    s_i = first_hit(hit_stop, k, limit)
    g_i = first_hit(hit_target, k, limit) if np.isfinite(sig.target) else None
    if s_i is not None and (g_i is None or s_i <= g_i):
        i, reason = s_i, "stop"
        opening = o[i] + adj
        price = min(stop, opening) if side > 0 else max(stop, opening)  # hueco: sale peor
    elif g_i is not None:
        i, reason = g_i, "objetivo"
        opening = o[i] + adj
        price = max(target, opening) if side > 0 else min(target, opening)  # hueco a favor: apertura
    else:
        i = limit - 1
        reason = "tiempo" if sig.max_minutes and limit < len(t) else "fin"
        price = c[i] + adj
    exit_price = price - side * sl
    nights = rollovers(t[k], t[i], costs.nights)
    swap = costs.swap if side > 0 or costs.swap_short is None else costs.swap_short
    rolls = int((t[i] - t[k]) // (costs.roll_days * 86400))
    per_unit = (
        side * (exit_price - entry) - nights * swap * entry - costs.commission / costs.contract - rolls * costs.roll
    )
    return Trade(sig, int(t[k]), int(t[i]), float(entry), float(exit_price), reason, nights, per_unit / sig.stop)


def run(m, signals, costs=COSTS["base"], one_at_a_time=True):
    """Simula señales ordenadas; con one_at_a_time ignora las que llegan con una posición abierta."""
    trades, busy_until = [], -1
    for sig in sorted(signals, key=lambda s: s.t):
        if sig.stop <= 0:
            raise ValueError("stop debe ser > 0")
        if one_at_a_time and sig.t < busy_until:
            continue
        trade = execute(m, sig, costs)
        if trade:
            trades.append(trade)
            busy_until = trade.exit_t + 60
    return trades


def equity(trades, capital=10_000.0, risk=0.01):
    """Curva de capital con riesgo fijo sobre el capital vigente (sin martingala)."""
    curve = [capital]
    for trade in trades:
        curve.append(curve[-1] * (1 + risk * trade.r))
    return np.array(curve)


# ------------------------------------------------------------------ USD con lote fijo
def round_lot(lot: float, spec: SymbolSpec) -> float:
    """Lote redondeado hacia abajo al paso del símbolo, nunca por debajo del mínimo."""
    step = Decimal(str(spec.lot_step))
    steps = (Decimal(str(lot)) / step).to_integral_value(rounding=ROUND_FLOOR)
    return float(max(Decimal(str(spec.min_lot)), steps * step))


def trade_usd(trade: Trade, spec: SymbolSpec, lot: float = 0.01) -> float:
    """Resultado neto en USD con lote fijo (R × distancia al stop × contrato × lote). Incluye todos los costos."""
    return trade.r * trade.signal.stop * spec.contract_size * round_lot(lot, spec)


def trade_risk_usd(trade: Trade, spec: SymbolSpec, lot: float = 0.01) -> float:
    """Riesgo en USD de la operación al stop (sin costos) con lote fijo."""
    return trade.signal.stop * spec.contract_size * round_lot(lot, spec)
