"""POST /risk/evaluate: arma el contexto (reglas vigentes, símbolo, cuenta, noticias) y llama a riesgo_core.evaluate.
Toda evaluación se guarda en trade_plans con la versión de reglas usada."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from riesgo_core.config import RuleConfig
from riesgo_core.enums import StrategyKind
from riesgo_core.risk import evaluate
from riesgo_core.types import AccountState, Decision, SymbolSpec, TradePlan

from ..deps import CurrentUser, Db
from ..models import (
    Account,
    BalanceSnapshot,
    ChecklistItem,
    ChecklistResponse,
    DayState,
    Deal,
    NewsEvent,
    Position,
    Strategy,
    Symbol,
    TradePlanRow,
)
from ..rules import config_of, current_rule_set
from .symbols import get_symbol_row

router = APIRouter(prefix="/risk", tags=["riesgo"])

NEWS_FRESH_HOURS = 6  # calendario más viejo que esto = no disponible


class ManualAccount(BaseModel):
    """Estado de cuenta escrito a mano cuando no hay cuenta sincronizada."""

    balance: float = Field(gt=0)
    day_start_balance: float | None = Field(default=None, gt=0)
    trades_today: int = Field(default=0, ge=0)
    realized_pnl_today: float = 0
    consecutive_losses: int = Field(default=0, ge=0)
    last_loss_at: datetime | None = None


class ChecklistAnswer(BaseModel):
    item_id: int
    checked: bool


class EvaluateIn(BaseModel):
    plan: TradePlan
    account_id: int | None = None
    manual: ManualAccount | None = None
    checklist: list[ChecklistAnswer] | None = None  # si viene, define plan.checklist_ok

    @model_validator(mode="after")
    def _una_fuente(self):
        if (self.account_id is None) == (self.manual is None):
            raise ValueError("Indica account_id (cuenta sincronizada) o manual (balance a mano), no ambos")
        return self


class EvaluateOut(Decision):
    plan_id: int


def _symbol_spec(sym: Symbol) -> SymbolSpec:
    return SymbolSpec(
        code=sym.code,
        broker_code=sym.broker_code,
        contract_size=float(sym.contract_size),
        spread=float(sym.spread),
        commission_per_lot=float(sym.commission_per_lot),
        min_lot=float(sym.min_lot),
        lot_step=float(sym.lot_step),
        digits=sym.digits,
    )


def account_state(db: Session, account: Account, cfg: RuleConfig, now: datetime) -> AccountState:
    snap = db.scalar(
        select(BalanceSnapshot)
        .where(BalanceSnapshot.account_id == account.id)
        .order_by(BalanceSnapshot.taken_at.desc())
        .limit(1)
    )
    if snap is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "La cuenta aún no tiene balance sincronizado")
    day = now.astimezone(ZoneInfo(cfg.timezone)).date()
    ds = db.scalar(select(DayState).where(DayState.account_id == account.id, DayState.day == day))
    pnl = Deal.profit + Deal.commission + Deal.swap + Deal.fee
    last_loss = db.scalar(
        select(func.max(Deal.executed_at)).where(Deal.account_id == account.id, Deal.entry != "in", pnl < 0)
    )
    open_pos = db.scalar(select(func.count()).select_from(Position).where(Position.account_id == account.id))
    balance = float(snap.balance)
    return AccountState(
        balance=balance,
        day_start_balance=float(ds.start_balance) if ds else balance,
        trades_today=ds.trades_count if ds else 0,
        realized_pnl_today=float(ds.realized_pnl) if ds else 0.0,
        consecutive_losses=ds.consecutive_losses if ds else 0,
        last_loss_at=last_loss,
        open_positions=open_pos or 0,
    )


def news_context(db: Session, symbol: str, cfg: RuleConfig, now: datetime) -> tuple[datetime | None, bool]:
    """(bloqueado_hasta, calendario_disponible). Monedas del símbolo: XAUUSD → XAU, USD."""
    fresh = db.scalar(select(func.max(NewsEvent.fetched_at)))
    available = fresh is not None and fresh >= now - timedelta(hours=NEWS_FRESH_HOURS)
    window = timedelta(minutes=cfg.news_block_min)
    last = db.scalar(
        select(func.max(NewsEvent.event_at)).where(
            NewsEvent.currency.in_([symbol[:3], symbol[3:6]]),
            NewsEvent.impact.in_(cfg.news_impacts),
            NewsEvent.event_at.between(now - window, now + window),
        )
    )
    return (last + window if last else None), available


def _checklist_ok(db: Session, user_id: int, answers: list[ChecklistAnswer]) -> bool:
    required = set(
        db.scalars(
            select(ChecklistItem.id).where(
                ChecklistItem.user_id == user_id, ChecklistItem.active, ChecklistItem.required
            )
        )
    )
    checked = {a.item_id for a in answers if a.checked}
    return required <= checked


@router.post("/evaluate", response_model=EvaluateOut)
def evaluate_plan(body: EvaluateIn, db: Db, user: CurrentUser) -> EvaluateOut:
    now = datetime.now(UTC)
    rs = current_rule_set(db, user.id, now)
    if rs is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Sin reglas vigentes: ejecuta `riesgo-api seed`")
    cfg = config_of(rs)
    sym = get_symbol_row(db, body.plan.symbol)
    plan = body.plan.model_copy(update={"symbol": sym.code})

    if body.account_id is not None:
        account = db.get(Account, body.account_id)
        if account is None or account.user_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Cuenta no encontrada")
        state = account_state(db, account, cfg, now)
    else:
        m = body.manual
        state = AccountState(
            **m.model_dump(exclude={"day_start_balance"}), day_start_balance=m.day_start_balance or m.balance
        )

    if plan.strategy_key and plan.strategy_kind is None:
        st = db.scalar(select(Strategy).where(Strategy.key == plan.strategy_key))
        if st is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Estrategia {plan.strategy_key} no existe")
        plan = plan.model_copy(update={"strategy_kind": StrategyKind(st.kind)})
    if body.checklist is not None:
        plan = plan.model_copy(update={"checklist_ok": _checklist_ok(db, user.id, body.checklist)})

    blocked_until, available = news_context(db, sym.code, cfg, now)
    decision = evaluate(plan, state, _symbol_spec(sym), cfg, now, blocked_until, available)
    decision.rule_set_version = rs.version

    row = TradePlanRow(
        user_id=user.id,
        account_id=body.account_id,
        symbol_id=sym.id,
        side=plan.side.value,
        entry=plan.entry,
        sl=plan.sl,
        tp=plan.tp,
        lot=decision.lot,
        rule_set_id=rs.id,
        decision=decision.status.value,
        reasons=[r.model_dump() for r in decision.reasons],
        metrics=decision.model_dump(mode="json", exclude={"status", "reasons"})
        | {"account": state.model_dump(mode="json"), "plan": plan.model_dump(mode="json")},
    )
    db.add(row)
    db.flush()
    for a in body.checklist or []:
        db.add(ChecklistResponse(plan_id=row.id, item_id=a.item_id, checked=a.checked))
    db.commit()
    return EvaluateOut(**decision.model_dump(), plan_id=row.id)
