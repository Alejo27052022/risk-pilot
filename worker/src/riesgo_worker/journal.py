"""Diario automático (F6): una entrada por posición cerrada, vinculada al plan si existe."""

import logging

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from riesgo_api.db import session_factory
from riesgo_api.models import Account, Deal, JournalEntry, Position, TradePlanRow

from .base import Job

log = logging.getLogger("riesgo_worker")


def sync_entries(db: Session) -> int:
    """Crea entradas faltantes. Idempotente (índice único cuenta+posición). Devuelve cuántas creó."""
    closed = db.execute(
        select(Deal.account_id, Deal.position_id, Account.user_id)
        .join(Account, Account.id == Deal.account_id)
        .where(Deal.entry.in_(("out", "inout")))
        .where(
            ~select(JournalEntry.id)
            .where(JournalEntry.account_id == Deal.account_id, JournalEntry.position_id == Deal.position_id)
            .exists()
        )
        .where(
            ~select(Position.id)
            .where(Position.account_id == Deal.account_id, Position.ticket == Deal.position_id)
            .exists()
        )
        .distinct()
    ).all()
    created = 0
    for account_id, position_id, user_id in closed:
        plan_id = db.scalar(
            select(TradePlanRow.id)
            .where(TradePlanRow.user_id == user_id, TradePlanRow.position_ticket == position_id)
            .where((TradePlanRow.account_id == account_id) | (TradePlanRow.account_id.is_(None)))
            .order_by(TradePlanRow.id.desc())
            .limit(1)
        )
        res = db.execute(
            insert(JournalEntry)
            .values(user_id=user_id, account_id=account_id, position_id=position_id, plan_id=plan_id)
            .on_conflict_do_nothing(index_elements=["account_id", "position_id"])
        )
        created += res.rowcount or 0
    db.commit()
    return created


def run() -> None:
    with session_factory()() as db:
        n = sync_entries(db)
    if n:
        log.info("diario: %d entradas nuevas", n)


JOBS: list[Job] = [Job("journal", run, seconds=60)]
