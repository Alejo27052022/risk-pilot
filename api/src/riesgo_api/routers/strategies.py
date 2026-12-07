from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from ..backtests import overview
from ..deps import CurrentUser, Db
from ..models import Strategy

router = APIRouter(prefix="/strategies", tags=["estrategias"])


class RuinOut(BaseModel):
    capital: float
    lot: float
    p_ruin: float
    dd_p95: float | None
    horizon_trades: int
    n_paths: int
    ruin_definition: str


class BacktestOut(BaseModel):
    symbol: str
    partition: str
    cost_scenario: str
    n_trades: int
    expectancy_r: float | None
    metrics: dict[str, Any]
    code_version: str
    params_hash: str
    created_at: datetime
    ruin: list[RuinOut]


class StrategyOut(BaseModel):
    key: str
    name: str
    source: str
    kind: str
    symbols: list[str]
    timeframe: str
    status: str
    status_reason: str
    hypothesis: str
    backtests: list[BacktestOut]


def _out(item: dict) -> StrategyOut:
    r = item["row"]
    return StrategyOut(
        key=r.key,
        name=r.name,
        source=r.source,
        kind=r.kind,
        symbols=list(r.symbols),
        timeframe=r.timeframe,
        status=r.status,
        status_reason=r.status_reason,
        hypothesis=r.hypothesis,
        backtests=item["backtests"],
    )


@router.get("", response_model=list[StrategyOut])
def list_strategies(db: Db, user: CurrentUser):
    rows = list(db.scalars(select(Strategy).order_by(Strategy.key)))
    return [_out(i) for i in overview(db, rows)]


@router.get("/{key}", response_model=StrategyOut)
def get_strategy(key: str, db: Db, user: CurrentUser):
    row = db.scalar(select(Strategy).where(Strategy.key == key))
    if row is None:
        raise HTTPException(404, "Estrategia no encontrada")
    return _out(overview(db, [row])[0])
