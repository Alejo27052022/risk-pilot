"""Job `alerts` (cada 30 s): detecta incumplimientos sobre la última instantánea y envía Web Push.

Cada alerta tiene `dedupe_key` única: la misma condición no se repite. Si no hay VAPID o suscripciones, la alerta
queda guardada (sent_at vacío) y se reintenta el envío durante `RETRY_MIN` minutos.
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from riesgo_api.day_state import before, day_bounds, day_of, evaluate_day, load_day_data
from riesgo_api.db import session_factory
from riesgo_api.models import Account, Alert, BalanceSnapshot, DayState, Order, Position, Symbol
from riesgo_api.rules import config_of, current_rule_set
from riesgo_core.config import RuleConfig
from riesgo_core.enums import AlertKind, DecisionStatus
from riesgo_core.risk import reward_per_lot, risk_per_lot
from riesgo_core.types import SymbolSpec

from .base import Job
from .push import send_push

log = logging.getLogger("riesgo_worker.alerts")

RETRY_MIN = 15
_EPS = 1e-6


@dataclass
class Candidate:
    kind: AlertKind
    key: str
    title: str
    body: str
    severity: str = "alta"
    payload: dict = field(default_factory=dict)


def _spec(sym: Symbol) -> SymbolSpec:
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


def _label(p: Position) -> str:
    return f"{p.symbol} {p.side} {float(p.volume):g} (#{p.ticket})"


def detect(db: Session, acc: Account, cfg: RuleConfig, now: datetime) -> list[Candidate]:
    out: list[Candidate] = []
    aid = acc.id
    snap = db.scalar(
        select(BalanceSnapshot).where(BalanceSnapshot.account_id == aid).order_by(BalanceSnapshot.taken_at.desc())
    )
    if snap is None:
        return out
    balance = float(snap.balance)
    day = day_of(now, cfg.timezone)
    ds = db.scalar(select(DayState).where(DayState.account_id == aid, DayState.day == day))
    profile = cfg.profile_for(balance) if balance > 0 else None
    positions = list(db.scalars(select(Position).where(Position.account_id == aid).order_by(Position.ticket)))
    specs = {s.broker_code: _spec(s) for s in db.scalars(select(Symbol))}

    # 1) posición sin SL
    if cfg.require_sl:
        for p in positions:
            if p.sl is None:
                out.append(
                    Candidate(
                        AlertKind.SIN_SL,
                        f"sin_sl:{aid}:{p.ticket}",
                        "Posición sin stop loss",
                        f"{_label(p)} no tiene SL. Colócalo ya.",
                        payload={"ticket": p.ticket, "symbol": p.symbol},
                    )
                )

    # 2) límite de operaciones superado y 3) pérdida diaria
    if ds is not None:
        limit = min(cfg.max_trades_day, profile.max_trades_day) if profile else cfg.max_trades_day
        if ds.trades_count > limit:
            out.append(
                Candidate(
                    AlertKind.LIMITE_OPERACIONES,
                    f"limite_operaciones:{aid}:{day}",
                    "Límite de operaciones superado",
                    f"Llevas {ds.trades_count} operaciones hoy; el máximo es {limit}.",
                    payload={"trades": ds.trades_count, "limit": limit},
                )
            )
        if float(ds.realized_pnl) <= -cfg.daily_loss_pct / 100 * float(ds.start_balance) + _EPS:
            out.append(
                Candidate(
                    AlertKind.PERDIDA_DIARIA,
                    f"perdida_diaria:{aid}:{day}",
                    "Pérdida diaria alcanzada",
                    f"Pérdida de {cfg.daily_loss_pct:g} % del día alcanzada. Deja de operar hoy.",
                    payload={"realized_pnl": float(ds.realized_pnl)},
                )
            )

    # 4) operación abierta que rompe una regla
    risk_cap = min(cfg.max_risk_pct, profile.max_risk_pct) if profile else cfg.max_risk_pct
    day_cache: dict = {}
    for p in positions:
        broken: list[tuple[str, str]] = []
        spec = specs.get(p.symbol)
        if spec and p.sl is not None and balance > 0:
            risk = risk_per_lot(float(p.price_open), float(p.sl), spec) * float(p.volume)
            pct = risk / balance * 100
            if pct > risk_cap + _EPS:
                broken.append(("riesgo", f"riesgo {pct:.2f} % > máximo {risk_cap:g} %"))
            if p.tp is not None and risk > 0:
                rr = reward_per_lot(float(p.price_open), float(p.tp), spec) * float(p.volume) / risk
                if rr < cfg.min_rr - _EPS:
                    broken.append(("rr", f"R:R {rr:.2f} < mínimo {cfg.min_rr:g}"))
        d = day_of(p.opened_at, cfg.timezone)
        if d not in day_cache:
            start, end = day_bounds(d, cfg.timezone)
            ref = ds if ds is not None and ds.day == d else None
            day_cache[d] = (load_day_data(db, aid, start, end), float(ref.start_balance) if ref else balance)
        data, start_bal = day_cache[d]
        status, _, reasons = evaluate_day(before(data, p.opened_at), balance, start_bal, cfg, p.opened_at)
        if status != DecisionStatus.PERMITIDO:
            broken.append(("estado", f"abierta con la cuenta {status.value.replace('_', ' ')}: {'; '.join(reasons)}"))
        for code, msg in broken:
            out.append(
                Candidate(
                    AlertKind.REGLA_ROTA,
                    f"regla_rota:{aid}:{p.ticket}:{code}",
                    "Operación fuera de tus reglas",
                    f"{_label(p)}: {msg}.",
                    payload={"ticket": p.ticket, "rule": code},
                )
            )

    # 5) orden pendiente sin expiración
    if cfg.require_pending_expiration:
        for o in db.scalars(select(Order).where(Order.account_id == aid, Order.expiration.is_(None))):
            out.append(
                Candidate(
                    AlertKind.PENDIENTE_SIN_EXPIRACION,
                    f"pendiente_sin_expiracion:{aid}:{o.ticket}",
                    "Orden pendiente sin expiración",
                    f"{o.symbol} {o.type} (#{o.ticket}) no caduca. Ponle una expiración.",
                    severity="media",
                    payload={"ticket": o.ticket, "symbol": o.symbol},
                )
            )
    return out


def run_alerts(db: Session, now: datetime | None = None, sender=None, settings=None) -> int:
    """Una pasada. Devuelve cuántas alertas nuevas se crearon."""
    now = now or datetime.now(UTC)
    created = 0
    for acc in list(db.scalars(select(Account).where(Account.sync_source == "bridge"))):
        rs = current_rule_set(db, acc.user_id, now)
        if rs is None:
            continue
        for c in detect(db, acc, config_of(rs), now):
            res = db.execute(
                insert(Alert)
                .values(
                    user_id=acc.user_id,
                    account_id=acc.id,
                    kind=c.kind.value,
                    severity=c.severity,
                    dedupe_key=c.key,
                    payload=c.payload | {"title": c.title, "body": c.body},
                )
                .on_conflict_do_nothing(index_elements=["dedupe_key"])
                .returning(Alert.id)
            )
            created += 1 if res.scalar() is not None else 0
    db.commit()
    pending = db.scalars(
        select(Alert).where(Alert.sent_at.is_(None), Alert.created_at >= now - timedelta(minutes=RETRY_MIN))
    )
    for a in list(pending):
        n = send_push(
            db,
            a.user_id,
            {"title": a.payload.get("title", "Alerta"), "body": a.payload.get("body", ""), "kind": a.kind, "id": a.id},
            settings=settings,
            sender=sender,
        )
        if n > 0:
            a.sent_at = now
    db.commit()
    return created


def alerts_job() -> None:
    with session_factory()() as db:
        n = run_alerts(db)
    if n:
        log.info("%d alertas nuevas", n)


JOBS: list[Job] = [Job("alerts", alerts_job, seconds=30)]
