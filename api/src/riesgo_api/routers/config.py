from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from riesgo_core.config import RuleConfig

from ..deps import CurrentUser, Db
from ..models import RuleSet
from ..rules import change_rules, current_rule_set, pending_rule_set

router = APIRouter(prefix="/config", tags=["configuración"])


class RuleSetOut(BaseModel):
    version: int
    effective_from: datetime
    note: str
    values: dict[str, Any]


class RulesOut(BaseModel):
    current: RuleSetOut
    next: RuleSetOut | None = None


class RulesIn(BaseModel):
    values: RuleConfig
    note: str = ""


class RulesChangeOut(RuleSetOut):
    loosened: list[str]
    immediate: bool


def _out(rs: RuleSet) -> RuleSetOut:
    return RuleSetOut(version=rs.version, effective_from=rs.effective_from, note=rs.note, values=rs.values)


@router.get("/rules", response_model=RulesOut)
def get_rules(db: Db, user: CurrentUser) -> RulesOut:
    now = datetime.now(UTC)
    cur = current_rule_set(db, user.id, now)
    if cur is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sin reglas: ejecuta `riesgo-api seed`")
    nxt = pending_rule_set(db, user.id, now)
    return RulesOut(current=_out(cur), next=_out(nxt) if nxt else None)


@router.put("/rules", response_model=RulesChangeOut)
def put_rules(body: RulesIn, db: Db, user: CurrentUser) -> RulesChangeOut:
    now = datetime.now(UTC)
    try:
        rs, loosened = change_rules(db, user.id, body.values, now, body.note)
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return RulesChangeOut(**_out(rs).model_dump(), loosened=loosened, immediate=rs.effective_from <= now)
