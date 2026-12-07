"""GET /recommendations: solo filas de `recommendations` (señal + decisión del motor), nunca `signals` sueltas.
Todo elemento devuelto lleva decisión y versión de reglas; las estrategias no habilitadas jamás salen PERMITIDAS."""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import and_, case, or_, select

from riesgo_core.enums import DecisionStatus, StrategyStatus

from ..deps import CurrentUser, Db
from ..models import Account, Recommendation, RuleSet, SignalRow, Strategy, Symbol
from ..recommend import SOLO_OBSERVACION

router = APIRouter(prefix="/recommendations", tags=["recomendaciones"])


class RecommendationOut(BaseModel):
    id: int
    signal_id: int
    account_id: int | None
    symbol: str
    side: str
    entry: float
    sl: float
    tp: float
    strategy_key: str
    strategy_name: str
    strategy_status: str
    decision: str
    reasons: list[dict[str, Any]]
    rule_set_version: int
    lot: float | None
    risk_usd: float | None
    risk_pct: float | None
    rr_net: float | None
    hist_stats: dict[str, Any]
    generated_at: datetime
    expires_at: datetime | None
    vigente: bool  # la señal aún no vence
    created_at: datetime


_COLS = (Recommendation, SignalRow, Strategy, Symbol.code, RuleSet.version)


def _base(user_id: int):
    return (
        select(*_COLS)
        .join(SignalRow, SignalRow.id == Recommendation.signal_id)
        .join(Strategy, Strategy.id == SignalRow.strategy_id)
        .join(Symbol, Symbol.id == SignalRow.symbol_id)
        .join(RuleSet, RuleSet.id == Recommendation.rule_set_id)
        .outerjoin(Account, Account.id == Recommendation.account_id)
        .where(or_(Recommendation.account_id.is_(None), Account.user_id == user_id))
    )


def f(x) -> float | None:
    return float(x) if x is not None else None


def _effective():
    """Decisión efectiva en SQL: una fila PERMITIDA de una estrategia no habilitada cuenta como bloqueada."""
    return case(
        (
            and_(
                Recommendation.decision == DecisionStatus.PERMITIDO.value, Strategy.status != StrategyStatus.HABILITADA
            ),
            DecisionStatus.BLOQUEADO.value,
        ),
        else_=Recommendation.decision,
    )


def _out(row, now: datetime) -> RecommendationOut:
    rec, sig, strat, symbol, version = row
    decision, reasons = rec.decision, list(rec.reasons or [])
    if strat.status != StrategyStatus.HABILITADA and decision == DecisionStatus.PERMITIDO:
        decision = DecisionStatus.BLOQUEADO.value  # defensa: nunca "Permitida" sin ventaja demostrada
        reasons.append({"code": "solo_observacion", "message": SOLO_OBSERVACION})
    return RecommendationOut(
        id=rec.id,
        signal_id=rec.signal_id,
        account_id=rec.account_id,
        symbol=symbol,
        side=sig.side,
        entry=float(sig.entry),
        sl=float(sig.sl),
        tp=float(sig.tp),
        strategy_key=strat.key,
        strategy_name=strat.name,
        strategy_status=strat.status,
        decision=decision,
        reasons=reasons,
        rule_set_version=version,
        lot=f(rec.lot),
        risk_usd=f(rec.risk_usd),
        risk_pct=rec.risk_pct,
        rr_net=rec.rr_net,
        hist_stats=rec.hist_stats or {"disponible": False},
        generated_at=sig.generated_at,
        expires_at=sig.expires_at,
        vigente=sig.expires_at is None or sig.expires_at > now,
        created_at=rec.created_at,
    )


@router.get("", response_model=list[RecommendationOut])
def list_recommendations(
    db: Db,
    user: CurrentUser,
    estado: DecisionStatus | None = None,
    symbol: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[RecommendationOut]:
    q = _base(user.id)
    if estado is not None:
        q = q.where(_effective() == estado.value)
    if symbol:
        q = q.where(Symbol.code == symbol.upper())
    rows = db.execute(q.order_by(Recommendation.created_at.desc(), Recommendation.id.desc()).limit(limit)).all()
    now = datetime.now(UTC)
    return [_out(r, now) for r in rows]


@router.get("/{rec_id}", response_model=RecommendationOut)
def get_recommendation(rec_id: int, db: Db, user: CurrentUser) -> RecommendationOut:
    row = db.execute(_base(user.id).where(Recommendation.id == rec_id)).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Recomendación no encontrada")
    return _out(row, datetime.now(UTC))
