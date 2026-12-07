"""Conciliación de una instantánea del puente (BrokerSnapshot) con la BD. Idempotente: reenviar la misma
instantánea no duplica nada. La API nunca escribe en el broker; solo refleja lo que el puente lee."""

from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from riesgo_core.config import RuleConfig
from riesgo_core.contracts import BrokerSnapshot

from .day_state import recompute_day_state
from .models import Account, BalanceSnapshot, Deal, Order, Position, Symbol
from .rules import config_of, current_rule_set

BROKER = "exness"


def _d(x: float | Decimal | None) -> Decimal | None:
    return None if x is None else Decimal(str(x))


def _utc(t: datetime) -> datetime:
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)


def upsert_account(db: Session, user_id: int, snap: BrokerSnapshot) -> Account:
    acc = db.scalar(
        select(Account).where(Account.broker == BROKER, Account.server == snap.server, Account.login == snap.login)
    )
    if acc is not None and acc.user_id != user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "La cuenta pertenece a otro usuario")
    if acc is None:
        acc = Account(user_id=user_id, broker=BROKER, login=snap.login, server=snap.server, sync_source="bridge")
        db.add(acc)
    acc.is_demo = snap.is_demo
    acc.currency = snap.currency
    db.flush()
    return acc


def apply_snapshot(db: Session, user_id: int, snap: BrokerSnapshot, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    acc = upsert_account(db, user_id, snap)
    taken = _utc(snap.taken_at)

    db.execute(
        insert(BalanceSnapshot)
        .values(account_id=acc.id, taken_at=taken, balance=_d(snap.balance), equity=_d(snap.equity))
        .on_conflict_do_nothing(index_elements=["account_id", "taken_at"])
    )

    # Posiciones y órdenes: espejo exacto de la última instantánea.
    db.execute(delete(Position).where(Position.account_id == acc.id))
    db.execute(delete(Order).where(Order.account_id == acc.id))
    db.add_all(
        Position(
            account_id=acc.id,
            ticket=p.ticket,
            symbol=p.symbol,
            side=p.side.value,
            volume=_d(p.volume),
            price_open=_d(p.price_open),
            sl=_d(p.sl),
            tp=_d(p.tp),
            opened_at=_utc(p.opened_at),
            profit=_d(p.profit),
            swap=_d(p.swap),
            magic=p.magic,
            comment=p.comment[:100],
        )
        for p in snap.positions
    )
    db.add_all(
        Order(
            account_id=acc.id,
            ticket=o.ticket,
            symbol=o.symbol,
            type=o.type,
            volume=_d(o.volume),
            price=_d(o.price),
            sl=_d(o.sl),
            tp=_d(o.tp),
            expiration=_utc(o.expiration) if o.expiration else None,
            placed_at=_utc(o.placed_at),
        )
        for o in snap.orders
    )

    new_deals = 0
    for d in snap.deals:
        res = db.execute(
            insert(Deal)
            .values(
                account_id=acc.id,
                ticket=d.ticket,
                position_id=d.position_id,
                symbol=d.symbol,
                side=d.side.value,
                entry=d.entry,
                volume=_d(d.volume),
                price=_d(d.price),
                profit=_d(d.profit),
                commission=_d(d.commission),
                swap=_d(d.swap),
                fee=_d(d.fee),
                magic=d.magic,
                executed_at=_utc(d.executed_at),
            )
            .on_conflict_do_nothing(index_elements=["account_id", "ticket"])
            .returning(Deal.id)
        )
        new_deals += 1 if res.scalar() is not None else 0

    for spec in snap.symbols:
        if spec.contract_size <= 0:
            continue
        for sym in db.scalars(select(Symbol).where(Symbol.broker_code == spec.broker_code)):
            sym.contract_size = _d(spec.contract_size)
            sym.spread = _d(spec.spread)
            sym.min_lot = _d(spec.min_lot)
            sym.lot_step = _d(spec.lot_step)
            sym.digits = spec.digits
            sym.source = "broker"

    acc.last_sync_at = now
    db.flush()
    rs = current_rule_set(db, user_id, now)
    cfg = config_of(rs) if rs else RuleConfig()
    ds = recompute_day_state(db, acc, cfg, now)
    db.commit()
    return {
        "account_id": acc.id,
        "positions": len(snap.positions),
        "orders": len(snap.orders),
        "deals_new": new_deals,
        "day_status": ds.status,
    }
