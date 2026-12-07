"""Lectura de MT5 → contratos de `riesgo_core.contracts`. Solo funciones de lectura del módulo MetaTrader5.

Los tipos de MT5 son enteros documentados (se fijan aquí para no depender del módulo real en los tests):
  POSITION_TYPE: 0 compra, 1 venta.
  ORDER_TYPE: 0 buy, 1 sell, 2 buy_limit, 3 sell_limit, 4 buy_stop, 5 sell_stop, 6 buy_stop_limit,
              7 sell_stop_limit, 8 close_by.
  DEAL_TYPE: 0 compra, 1 venta, >= 2 operaciones de balance/crédito/comisión (se ignoran).
  DEAL_ENTRY: 0 in, 1 out, 2 inout, 3 out_by (se envía como `out`).
  ACCOUNT_TRADE_MODE: 0 demo, 1 concurso, 2 real.
Los tiempos de MT5 son segundos "de servidor" que se interpretan como UTC más `server_utc_offset_hours`.
"""

import logging
from datetime import UTC, datetime, timedelta

from riesgo_core.contracts import BrokerSnapshot, DealIn, OrderIn, PositionIn, SymbolSpecIn
from riesgo_core.enums import Side

from .settings import BridgeSettings

log = logging.getLogger("riesgo_bridge")

TRADE_MODE_DEMO = 0
ORDER_TYPES = {
    0: "buy",
    1: "sell",
    2: "buy_limit",
    3: "sell_limit",
    4: "buy_stop",
    5: "sell_stop",
    6: "buy_stop_limit",
    7: "sell_stop_limit",
    8: "close_by",
}
DEAL_ENTRIES = {0: "in", 1: "out", 2: "inout", 3: "out"}


class Mt5Error(Exception):
    pass


class ReadOnlyViolation(Mt5Error):
    """La sesión podría operar: la app exige contraseña de inversor."""


def connect(mt5, s: BridgeSettings) -> None:
    """initialize + login con la contraseña de inversor. Verifica que la sesión no pueda operar."""
    kwargs: dict = {}
    if s.mt5_path:
        kwargs["path"] = s.mt5_path
    if s.mt5_login and s.mt5_server:
        kwargs |= {"login": s.mt5_login, "server": s.mt5_server, "password": s.mt5_password.get_secret_value()}
    if not mt5.initialize(**kwargs):
        raise Mt5Error(f"MT5 no inicializa: {mt5.last_error()}")
    verify_read_only(mt5.account_info())


def verify_read_only(info) -> None:
    """Con contraseña de inversor MT5 informa `trade_allowed = False`. Si la cuenta no es DEMO y se puede operar,
    se rechaza. En DEMO se tolera (solo se avisa), porque solo se lee."""
    if info is None:
        raise Mt5Error("MT5 no devuelve account_info (¿terminal desconectado?)")
    if info.trade_mode != TRADE_MODE_DEMO and getattr(info, "trade_allowed", True):
        raise ReadOnlyViolation("Cuenta no DEMO con permiso de trading: usa la contraseña de INVERSOR")
    if getattr(info, "trade_allowed", False):
        log.warning("La sesión tiene permiso de trading (cuenta demo). La app solo lee; usa contraseña de inversor.")


def to_utc(ts: int | float, offset_hours: int = 0) -> datetime:
    return datetime.fromtimestamp(ts, UTC) - timedelta(hours=offset_hours)


def _opt(x: float) -> float | None:
    return float(x) if x else None  # MT5 usa 0 para "sin SL/TP"


def read_snapshot(mt5, s: BridgeSettings, since: datetime | None, now: datetime | None = None) -> BrokerSnapshot:
    now = now or datetime.now(UTC)
    off = s.server_utc_offset_hours
    info = mt5.account_info()
    verify_read_only(info)

    positions = [
        PositionIn(
            ticket=p.ticket,
            symbol=p.symbol,
            side=Side.BUY if p.type == 0 else Side.SELL,
            volume=p.volume,
            price_open=p.price_open,
            sl=_opt(p.sl),
            tp=_opt(p.tp),
            opened_at=to_utc(p.time, off),
            profit=p.profit,
            swap=p.swap,
            magic=p.magic,
            comment=p.comment or "",
        )
        for p in (mt5.positions_get() or ())
    ]
    orders = [
        OrderIn(
            ticket=o.ticket,
            symbol=o.symbol,
            type=ORDER_TYPES.get(o.type, f"tipo_{o.type}"),
            volume=o.volume_current,
            price=o.price_open,
            sl=_opt(o.sl),
            tp=_opt(o.tp),
            expiration=to_utc(o.time_expiration, off) if o.time_expiration else None,
            placed_at=to_utc(o.time_setup, off),
        )
        for o in (mt5.orders_get() or ())
    ]

    frm = (since - timedelta(minutes=5)) if since else now - timedelta(days=s.history_days)  # solape: idempotente
    deals = [
        DealIn(
            ticket=d.ticket,
            position_id=d.position_id,
            symbol=d.symbol,
            side=Side.BUY if d.type == 0 else Side.SELL,
            entry=DEAL_ENTRIES.get(d.entry, "out"),
            volume=d.volume,
            price=d.price,
            profit=d.profit,
            commission=d.commission,
            swap=d.swap,
            fee=getattr(d, "fee", 0.0),
            magic=d.magic,
            executed_at=to_utc(d.time, off),
        )
        for d in (mt5.history_deals_get(frm + timedelta(hours=off), now + timedelta(days=1)) or ())
        if d.type in (0, 1)
    ]

    specs: list[SymbolSpecIn] = []
    for code in s.symbols:
        mt5.symbol_select(code, True)  # añade al Market Watch (no modifica la cuenta)
        si = mt5.symbol_info(code)
        if si is None:
            log.warning("Símbolo %s no disponible en este broker", code)
            continue
        specs.append(
            SymbolSpecIn(
                broker_code=code,
                contract_size=si.trade_contract_size,
                spread=round(si.spread * si.point, 8),
                min_lot=si.volume_min,
                lot_step=si.volume_step,
                digits=si.digits,
            )
        )

    return BrokerSnapshot(
        login=info.login,
        server=info.server,
        is_demo=info.trade_mode == TRADE_MODE_DEMO,
        taken_at=now,
        balance=info.balance,
        equity=info.equity,
        currency=info.currency or "USD",
        positions=positions,
        orders=orders,
        deals=deals,
        symbols=specs,
    )
