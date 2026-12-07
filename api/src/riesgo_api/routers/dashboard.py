from datetime import UTC, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select

from riesgo_core.enums import Partition

from ..deps import CurrentUser, Db
from ..models import (
    Account,
    Backtest,
    BalanceSnapshot,
    DayState,
    Deal,
    JournalEntry,
    Strategy,
    TradePlanRow,
)
from ..rules import config_of, current_rule_set
from ..stats import (
    NO_STRATEGY,
    PNL,
    day_status,
    expectancy_by_strategy,
    mistakes_ranking,
    period_starts,
    pnl_by_period,
    trades_remaining,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

OUT_OF_SAMPLE = (Partition.VALIDACION.value, Partition.RESERVA.value)
MAX_CURVE_POINTS = 500


class ReasonOut(BaseModel):
    code: str
    message: str


class PnlDayOut(BaseModel):
    day: str
    pnl: float


class PnlPeriodsOut(BaseModel):
    day: float
    week: float
    month: float
    by_day: list[PnlDayOut]


class CurvePointOut(BaseModel):
    at: datetime
    balance: float
    equity: float


class DayOut(BaseModel):
    status: str
    reasons: list[ReasonOut]
    paused_until: datetime | None
    trades_used: int
    trades_limit: int
    trades_remaining: int
    profile: str | None
    daily_loss_limit_pct: float
    timezone: str


class MistakeCountOut(BaseModel):
    mistake: str
    count: int


class BacktestRowOut(BaseModel):
    partition: str
    symbol: str
    n_trades: int
    expectancy_r: float | None


class StrategyRowOut(BaseModel):
    strategy: str
    n_trades: int
    win_rate: float
    total_pnl: float
    avg_pnl: float
    expectancy_r: float | None
    n_with_risk: int
    backtest: list[BacktestRowOut]


class DashboardOut(BaseModel):
    account_id: int
    balance: float | None
    pnl: PnlPeriodsOut
    balance_curve: list[CurvePointOut]
    day: DayOut
    mistakes: list[MistakeCountOut]
    strategies: list[StrategyRowOut]


def _backtests(db: Db, keys: list[str]) -> dict[str, list[dict]]:
    """Último backtest fuera de muestra (validación y reserva) por estrategia."""
    rows = db.execute(
        select(Strategy.key, Backtest)
        .join(Backtest, Backtest.strategy_id == Strategy.id)
        .where(Strategy.key.in_(keys), Backtest.partition.in_(OUT_OF_SAMPLE))
        .order_by(Backtest.created_at.desc(), Backtest.id.desc())
    )
    seen: set[tuple[str, str, str]] = set()
    out: dict[str, list[dict]] = {}
    for key, b in rows:
        if (key, b.partition, b.symbol) in seen:
            continue
        seen.add((key, b.partition, b.symbol))
        out.setdefault(key, []).append(
            {"partition": b.partition, "symbol": b.symbol, "n_trades": b.n_trades, "expectancy_r": b.expectancy_r}
        )
    return out


@router.get("", response_model=DashboardOut)
def dashboard(
    account_id: int,
    db: Db,
    user: CurrentUser,
    curve_days: Annotated[int, Query(ge=1, le=365)] = 30,
):
    now = datetime.now(UTC)
    acc = db.get(Account, account_id)
    if acc is None or acc.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cuenta no encontrada")
    rs = current_rule_set(db, user.id, now)
    if rs is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Sin reglas vigentes: ejecuta `riesgo-api seed`")
    cfg = config_of(rs)
    tz = cfg.timezone
    starts = period_starts(now, tz)

    # P&L por periodo
    since = min(starts.values()) - timedelta(days=1)
    deal_rows = [
        (at, float(p))
        for at, p in db.execute(
            select(Deal.executed_at, PNL).where(Deal.account_id == acc.id, Deal.executed_at >= since)
        )
    ]
    pnl = pnl_by_period(deal_rows, now, tz)
    pnl["by_day"] = [
        d for d in pnl["by_day"] if d["day"] >= starts["month"].astimezone(ZoneInfo(tz)).date().isoformat()
    ]

    # curva de balance
    snaps = list(
        db.execute(
            select(BalanceSnapshot.taken_at, BalanceSnapshot.balance, BalanceSnapshot.equity)
            .where(BalanceSnapshot.account_id == acc.id, BalanceSnapshot.taken_at >= now - timedelta(days=curve_days))
            .order_by(BalanceSnapshot.taken_at)
        )
    )
    if len(snaps) > MAX_CURVE_POINTS:
        step = -(-len(snaps) // MAX_CURVE_POINTS)
        snaps = snaps[::step] + ([snaps[-1]] if snaps[-1] not in snaps[::step] else [])
    curve = [{"at": t, "balance": float(b), "equity": float(e)} for t, b, e in snaps]
    last = db.scalar(
        select(BalanceSnapshot.balance)
        .where(BalanceSnapshot.account_id == acc.id)
        .order_by(BalanceSnapshot.taken_at.desc())
        .limit(1)
    )
    balance = float(last) if last is not None else None

    # estado del día
    today = starts["day"].astimezone(ZoneInfo(tz)).date()
    ds = db.scalar(select(DayState).where(DayState.account_id == acc.id, DayState.day == today))
    if ds is not None:
        used, day_pnl, start_balance = ds.trades_count, float(ds.realized_pnl), float(ds.start_balance)
    else:
        used = (
            db.scalar(
                select(func.count()).where(
                    Deal.account_id == acc.id, Deal.entry != "out", Deal.executed_at >= starts["day"]
                )
            )
            or 0
        )
        day_pnl = pnl["day"]
        start_balance = (balance - day_pnl) if balance is not None else 0.0
    profile = cfg.profile_for(balance if balance is not None else start_balance)
    limit = min(cfg.max_trades_day, profile.max_trades_day) if profile else cfg.max_trades_day
    remaining = trades_remaining(limit, used)
    loss_hit = start_balance > 0 and day_pnl <= -(cfg.daily_loss_pct / 100) * start_balance
    st, why = day_status(
        ds.status if ds else None, ds.paused_until if ds else None, now, remaining, loss_hit, ds.reason if ds else ""
    )
    day = {
        "status": st.value,
        "reasons": why,
        "paused_until": ds.paused_until if ds and st.value == "en_pausa" else None,
        "trades_used": used,
        "trades_limit": limit,
        "trades_remaining": remaining,
        "profile": profile.name if profile else None,
        "daily_loss_limit_pct": cfg.daily_loss_pct,
        "timezone": tz,
    }

    # errores más repetidos
    mistakes = mistakes_ranking(
        db.scalars(
            select(JournalEntry.mistakes).where(JournalEntry.user_id == user.id, JournalEntry.account_id == acc.id)
        )
    )

    # expectativa real por estrategia: posiciones cerradas ↔ plan vinculado
    closed = db.execute(
        select(Deal.position_id, func.sum(PNL))
        .where(Deal.account_id == acc.id)
        .group_by(Deal.position_id)
        .having(func.bool_or(Deal.entry.in_(("out", "inout"))))
    )
    plans = {
        p.position_ticket: p
        for p in db.scalars(
            select(TradePlanRow)
            .where(
                TradePlanRow.user_id == user.id,
                TradePlanRow.account_id == acc.id,
                TradePlanRow.position_ticket.is_not(None),
            )
            .order_by(TradePlanRow.id)
        )
    }
    rows = []
    for pos, total in closed:
        m = plans[pos].metrics if pos in plans else {}
        key = (m.get("plan") or {}).get("strategy_key")
        rows.append((key, float(total), m.get("risk_usd")))
    real = expectancy_by_strategy(rows)
    bts = _backtests(db, [k for k in real if k != NO_STRATEGY])
    strategies = [{"strategy": k, **v, "backtest": bts.get(k, [])} for k, v in sorted(real.items())]

    return {
        "account_id": acc.id,
        "balance": balance,
        "pnl": pnl,
        "balance_curve": curve,
        "day": day,
        "mistakes": mistakes,
        "strategies": strategies,
    }
