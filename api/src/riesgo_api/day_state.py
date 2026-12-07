"""Recálculo de day_states desde los deals (caché recalculable, spec 009 §3).

El "día" es el de la zona `RuleConfig.timezone`. Las reglas coinciden con `riesgo_core.risk.evaluate`:
límite de operaciones (mín. entre reglas y perfil de capital), pérdida diaria, racha perdedora y pausa tras pérdida.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from riesgo_core.config import RuleConfig
from riesgo_core.enums import DecisionStatus

from .models import Account, BalanceSnapshot, DayState, Deal

_EPS = 1e-9


def deal_pnl(d: Deal) -> float:
    return float(d.profit + d.commission + d.swap + d.fee)


def day_of(now: datetime, tz: str) -> date:
    return now.astimezone(ZoneInfo(tz)).date()


def day_bounds(day: date, tz: str) -> tuple[datetime, datetime]:
    zone = ZoneInfo(tz)
    start = datetime.combine(day, time(0), tzinfo=zone)
    end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=zone)
    return start.astimezone(UTC), end.astimezone(UTC)


@dataclass(frozen=True)
class DayData:
    """Operaciones del día. exits: (hora, pnl) de cada deal de salida; closed: (hora de cierre, pnl total de la
    posición incluida su entrada) de cada posición cerrada, ordenadas por hora; trades: deals de entrada."""

    exits: list[tuple[datetime, float]]
    closed: list[tuple[datetime, float]]
    trades: int


def load_day_data(db: Session, account_id: int, start: datetime, end: datetime) -> DayData:
    deals = list(
        db.scalars(
            select(Deal)
            .where(Deal.account_id == account_id, Deal.executed_at >= start, Deal.executed_at < end)
            .order_by(Deal.executed_at, Deal.ticket)
        )
    )
    exits = [(d.executed_at, deal_pnl(d)) for d in deals if d.entry != "in"]
    out_pos = {d.position_id for d in deals if d.entry != "in"}
    totals: dict[int, float] = {}
    last_exit: dict[int, datetime] = {}
    if out_pos:
        for d in db.scalars(select(Deal).where(Deal.account_id == account_id, Deal.position_id.in_(out_pos))):
            totals[d.position_id] = totals.get(d.position_id, 0.0) + deal_pnl(d)
    for d in deals:
        if d.entry != "in":
            last_exit[d.position_id] = d.executed_at
    closed = sorted((last_exit[p], totals[p]) for p in out_pos)
    return DayData(exits=exits, closed=closed, trades=sum(1 for d in deals if d.entry == "in"))


def consecutive_losses(closed: list[tuple[datetime, float]]) -> int:
    """Racha de posiciones perdedoras al final de la lista (una ganadora la corta; las de resultado 0 se ignoran)."""
    n = 0
    for _, pnl in reversed(closed):
        if pnl < 0:
            n += 1
        elif pnl > 0:
            break
    return n


def evaluate_day(
    data: DayData, balance: float, start_balance: float, cfg: RuleConfig, now: datetime
) -> tuple[DecisionStatus, datetime | None, list[str]]:
    """(estado, pausado_hasta, motivos) con los datos del día. Bloqueado manda sobre en_pausa."""
    reasons: list[str] = []
    profile = cfg.profile_for(balance) if balance > 0 else None
    limit = min(cfg.max_trades_day, profile.max_trades_day) if profile else cfg.max_trades_day
    pnl = sum(p for _, p in data.exits)
    streak = consecutive_losses(data.closed)
    if data.trades >= limit:
        reasons.append(f"Ya hiciste {data.trades} de {limit} operaciones permitidas hoy")
    if pnl <= -cfg.daily_loss_pct / 100 * start_balance + _EPS:
        reasons.append(f"Pérdida diaria de {cfg.daily_loss_pct:g} % alcanzada")
    if streak >= cfg.stop_day_consecutive_losses:
        reasons.append(f"{streak} pérdidas seguidas")
    if reasons:
        return DecisionStatus.BLOQUEADO, None, reasons
    losses = [t for t, p in data.exits if p < 0]
    if losses and cfg.pause_after_loss_min > 0:
        until = max(losses) + timedelta(minutes=cfg.pause_after_loss_min)
        if now < until:
            return DecisionStatus.EN_PAUSA, until, [f"Pausa de {cfg.pause_after_loss_min} min tras una pérdida"]
    return DecisionStatus.PERMITIDO, None, []


def before(data: DayData, when: datetime) -> DayData:
    """Datos del día anteriores a `when` (para saber en qué estado estaba la cuenta al abrir una operación)."""
    return DayData(
        exits=[e for e in data.exits if e[0] < when],
        closed=[c for c in data.closed if c[0] < when],
        trades=0,
    )


def start_balance_of(
    db: Session, account_id: int, start: datetime, end: datetime, data: DayData, fallback_balance: float
) -> float:
    """Balance al inicio del día: primer snapshot del día menos lo realizado antes de él; sin snapshots del día,
    balance actual menos lo realizado hoy."""
    first = db.scalar(
        select(BalanceSnapshot)
        .where(
            BalanceSnapshot.account_id == account_id, BalanceSnapshot.taken_at >= start, BalanceSnapshot.taken_at < end
        )
        .order_by(BalanceSnapshot.taken_at)
        .limit(1)
    )
    if first is not None:
        return float(first.balance) - sum(p for t, p in data.exits if t <= first.taken_at)
    return fallback_balance - sum(p for _, p in data.exits)


def recompute_day_state(db: Session, account: Account, cfg: RuleConfig, now: datetime) -> DayState:
    day = day_of(now, cfg.timezone)
    start, end = day_bounds(day, cfg.timezone)
    last = db.scalar(
        select(BalanceSnapshot)
        .where(BalanceSnapshot.account_id == account.id)
        .order_by(BalanceSnapshot.taken_at.desc())
        .limit(1)
    )
    balance = float(last.balance) if last else 0.0
    data = load_day_data(db, account.id, start, end)
    ds = db.scalar(select(DayState).where(DayState.account_id == account.id, DayState.day == day))
    if ds is None:
        ds = DayState(account_id=account.id, day=day, start_balance=Decimal(0))
        ds.start_balance = Decimal(str(round(start_balance_of(db, account.id, start, end, data, balance), 4)))
        db.add(ds)
    status, paused_until, reasons = evaluate_day(data, balance, float(ds.start_balance), cfg, now)
    ds.trades_count = data.trades
    ds.realized_pnl = Decimal(str(round(sum(p for _, p in data.exits), 4)))
    ds.consecutive_losses = consecutive_losses(data.closed)
    ds.status = status.value
    ds.paused_until = paused_until
    ds.reason = "; ".join(reasons)[:300]
    db.flush()
    return ds
