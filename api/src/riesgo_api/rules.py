"""Versionado de reglas: endurecer = inmediato; relajar = próximo inicio de día (spec 009 §2.1)."""

from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from riesgo_core.config import RuleConfig
from riesgo_core.risk import loosened_fields, next_day_start

from .models import AuditLog, CapitalProfileRow, RuleSet


def create_rule_set(db: Session, user_id: int, config: RuleConfig, effective_from: datetime, note: str = "") -> RuleSet:
    last = db.scalar(select(func.max(RuleSet.version)).where(RuleSet.user_id == user_id)) or 0
    rs = RuleSet(
        user_id=user_id,
        version=last + 1,
        values=config.model_dump(mode="json"),
        effective_from=effective_from,
        note=note,
    )
    rs.profiles = [
        CapitalProfileRow(
            name=p.name,
            min_balance=p.min_balance,
            max_balance=p.max_balance,
            max_trades_day=p.max_trades_day,
            max_risk_pct=p.max_risk_pct,
            allowed_kinds=[k.value for k in p.allowed_kinds],
        )
        for p in config.profiles
    ]
    db.add(rs)
    db.flush()
    return rs


def current_rule_set(db: Session, user_id: int, now: datetime) -> RuleSet | None:
    return db.scalar(
        select(RuleSet)
        .where(RuleSet.user_id == user_id, RuleSet.effective_from <= now)
        .order_by(RuleSet.effective_from.desc(), RuleSet.version.desc())
        .limit(1)
    )


def pending_rule_set(db: Session, user_id: int, now: datetime) -> RuleSet | None:
    return db.scalar(
        select(RuleSet)
        .where(RuleSet.user_id == user_id, RuleSet.effective_from > now)
        .order_by(RuleSet.effective_from.desc(), RuleSet.version.desc())
        .limit(1)
    )


def config_of(rs: RuleSet) -> RuleConfig:
    return RuleConfig.model_validate(rs.values)


def change_rules(
    db: Session, user_id: int, new: RuleConfig, now: datetime, note: str = ""
) -> tuple[RuleSet, list[str]]:
    """Registra una nueva versión. Sustituye cualquier versión pendiente (si no, una relajación programada
    para mañana anularía un endurecimiento hecho hoy). Devuelve la versión creada y los campos relajados."""
    cur = current_rule_set(db, user_id, now)
    if cur is None:
        raise ValueError("El usuario no tiene reglas vigentes")
    old = config_of(cur)
    loosened = loosened_fields(old, new)
    # Manda la regla vigente: desactivar loosen_next_day también cuenta como relajar y se difiere.
    effective = next_day_start(now, old.timezone) if loosened and old.loosen_next_day else now
    for p in db.scalars(select(RuleSet).where(RuleSet.user_id == user_id, RuleSet.effective_from > now)):
        _audit(db, user_id, "rule_sets", p.id, "cancelar", p.values, None)
    db.execute(delete(RuleSet).where(RuleSet.user_id == user_id, RuleSet.effective_from > now))
    rs = create_rule_set(db, user_id, new, effective, note)
    _audit(db, user_id, "rule_sets", rs.id, "crear", cur.values, rs.values | {"_relajados": loosened})
    return rs, loosened


def _audit(db: Session, user_id: int, entity: str, entity_id: object, action: str, before, after) -> None:
    db.add(
        AuditLog(user_id=user_id, entity=entity, entity_id=str(entity_id), action=action, before=before, after=after)
    )
