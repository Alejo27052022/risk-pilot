"""Datos iniciales idempotentes: símbolos, reglas v1, checklist y estrategias en observación."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from riesgo_core.config import DEFAULT_CHECKLIST, DEFAULT_SYMBOLS, RuleConfig
from riesgo_core.strategies import catalog

from .models import ChecklistItem, RuleSet, Strategy, Symbol
from .rules import create_rule_set

# Una fila por fuente de `riesgo_core.strategies` (H7, H8, H9 y clásicas MT5 en observación). Estado por defecto:
# observación; solo la regla de habilitación (F2) puede promoverlas.
STRATEGIES = catalog()


def seed_global(db: Session) -> None:
    for s in DEFAULT_SYMBOLS:
        if not db.scalar(select(Symbol).where(Symbol.code == s["code"])):
            db.add(Symbol(**s))
    for s in STRATEGIES:
        row = db.scalar(select(Strategy).where(Strategy.key == s["key"]))
        if row is None:
            db.add(Strategy(**s))
        elif not row.params:  # filas de F0 sin parámetros declarados
            row.params = s["params"]


def seed_user(db: Session, user_id: int) -> None:
    if not db.scalar(select(RuleSet.id).where(RuleSet.user_id == user_id).limit(1)):
        create_rule_set(db, user_id, RuleConfig(), datetime.now(UTC), note="Valores por defecto spec 008")
    if not db.scalar(select(ChecklistItem.id).where(ChecklistItem.user_id == user_id).limit(1)):
        db.add_all(ChecklistItem(user_id=user_id, text=t, position=i) for i, t in enumerate(DEFAULT_CHECKLIST))
