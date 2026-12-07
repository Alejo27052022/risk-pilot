"""Agregados de psicología, diario y dashboard (F6). Las funciones puras no tocan la BD."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from riesgo_core.enums import DecisionStatus

from .models import Deal

NO_STRATEGY = "sin estrategia"

# P&L de un deal: beneficio + comisión + swap + fee (los costos ya vienen con signo).
PNL = Deal.profit + Deal.commission + Deal.swap + Deal.fee


# ---------------------------------------------------------------- tiempo
def day_start_utc(now: datetime, tz: str) -> datetime:
    """Inicio (00:00 local) del día de trading que contiene `now`, en UTC."""
    zone = ZoneInfo(tz)
    return datetime.combine(now.astimezone(zone).date(), time(0), tzinfo=zone).astimezone(UTC)


def period_starts(now: datetime, tz: str) -> dict[str, datetime]:
    """Inicios (UTC) de día, semana (lunes) y mes en la zona `tz`."""
    zone = ZoneInfo(tz)
    today = now.astimezone(zone).date()
    week = today - timedelta(days=today.weekday())
    month = today.replace(day=1)
    return {
        k: datetime.combine(d, time(0), tzinfo=zone).astimezone(UTC)
        for k, d in {"day": today, "week": week, "month": month}.items()
    }


# ---------------------------------------------------------------- agregados puros
def pnl_by_period(rows: Iterable[tuple[datetime, float]], now: datetime, tz: str) -> dict:
    """rows = (executed_at, pnl). Devuelve totales de día/semana/mes y serie por día local."""
    starts = period_starts(now, tz)
    zone = ZoneInfo(tz)
    out = {"day": 0.0, "week": 0.0, "month": 0.0}
    by_day: dict[date, float] = {}
    for at, pnl in rows:
        if at > now:
            continue
        for k, s in starts.items():
            if at >= s:
                out[k] += pnl
        d = at.astimezone(zone).date()
        by_day[d] = by_day.get(d, 0.0) + pnl
    return {
        **{k: round(v, 2) for k, v in out.items()},
        "by_day": [{"day": d.isoformat(), "pnl": round(v, 2)} for d, v in sorted(by_day.items())],
    }


def loss_streak(pnls_chronological: Sequence[float]) -> int:
    """Pérdidas consecutivas al final de la serie (cronológica)."""
    n = 0
    for p in reversed(pnls_chronological):
        if p < 0:
            n += 1
        else:
            break
    return n


def mistakes_ranking(lists: Iterable[Iterable[str]], limit: int = 10) -> list[dict]:
    """Errores más repetidos (sin distinguir mayúsculas). Desempata por orden alfabético."""
    count: Counter[str] = Counter()
    label: dict[str, str] = {}
    for items in lists:
        for m in set(x.strip() for x in items if x.strip()):
            k = m.casefold()
            label.setdefault(k, m)
            count[k] += 1
    ranked = sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    return [{"mistake": label[k], "count": c} for k, c in ranked]


def trades_remaining(limit: int, used: int) -> int:
    return max(limit - used, 0)


def day_status(
    stored: str | None,
    paused_until: datetime | None,
    now: datetime,
    remaining: int,
    loss_limit_hit: bool,
    stored_reason: str = "",
) -> tuple[DecisionStatus, list[dict[str, str]]]:
    """Estado del día para el dashboard: lo guardado en day_states (con su motivo real, separado por "; "),
    endurecido por los límites vigentes."""
    reasons: list[dict[str, str]] = []
    status = DecisionStatus.PERMITIDO
    detalle = [m.strip() for m in (stored_reason or "").split(";") if m.strip()]
    if stored == DecisionStatus.BLOQUEADO:
        status = DecisionStatus.BLOQUEADO
        reasons += [{"code": "dia_bloqueado", "message": m} for m in detalle] or [
            {"code": "dia_bloqueado", "message": "Día bloqueado"}
        ]
    elif stored == DecisionStatus.EN_PAUSA and paused_until and paused_until > now:
        status = DecisionStatus.EN_PAUSA
        reasons += [{"code": "pausa", "message": m} for m in detalle] or [
            {"code": "pausa", "message": "Pausa tras pérdida"}
        ]
    if loss_limit_hit:
        status = DecisionStatus.BLOQUEADO
        if not any("érdida diaria" in r["message"] for r in reasons):
            reasons.append({"code": "perdida_diaria", "message": "Límite de pérdida diaria alcanzado"})
    if remaining <= 0:
        status = DecisionStatus.BLOQUEADO
        if not any("operaciones permitidas" in r["message"] for r in reasons):
            reasons.append({"code": "sin_operaciones", "message": "Sin operaciones restantes hoy"})
    return status, reasons


def expectancy_by_strategy(rows: Iterable[tuple[str | None, float, float | None]]) -> dict[str, dict]:
    """rows = (strategy_key | None, pnl, risk_usd | None) por posición cerrada."""
    groups: dict[str, list[tuple[float, float | None]]] = {}
    for key, pnl, risk in rows:
        groups.setdefault(key or NO_STRATEGY, []).append((pnl, risk))
    out = {}
    for key, items in groups.items():
        pnls = [p for p, _ in items]
        rs = [p / r for p, r in items if r and r > 0]
        out[key] = {
            "n_trades": len(items),
            "win_rate": round(sum(p > 0 for p in pnls) / len(pnls), 4),
            "total_pnl": round(sum(pnls), 2),
            "avg_pnl": round(sum(pnls) / len(pnls), 2),
            "expectancy_r": round(sum(rs) / len(rs), 4) if rs else None,
            "n_with_risk": len(rs),
        }
    return out


# ---------------------------------------------------------------- consultas
def position_summaries(db: Session, pairs: Sequence[tuple[int, int]]) -> dict[tuple[int, int], dict]:
    """(account_id, position_id) → símbolo, lado, volumen y precio de apertura, P&L total y cierre, desde los deals."""
    if not pairs:
        return {}
    rows = db.execute(
        select(
            Deal.account_id,
            Deal.position_id,
            Deal.symbol,
            Deal.side,
            Deal.entry,
            Deal.executed_at,
            PNL,
            Deal.volume,
            Deal.price,
        )
        .where(tuple_(Deal.account_id, Deal.position_id).in_(list(pairs)))
        .order_by(Deal.executed_at)
    )
    out: dict[tuple[int, int], dict] = {}
    for acc, pos, symbol, side, entry, at, pnl, volume, price in rows:
        s = out.setdefault(
            (acc, pos),
            {
                "symbol": symbol,
                "side": None,
                "pnl": 0.0,
                "closed_at": None,
                "volume": None,
                "price_open": None,
                "price_close": None,
                "opened_at": None,
            },
        )
        s["pnl"] = round(s["pnl"] + float(pnl), 2)
        if entry in ("in", "inout") and s["side"] is None:
            s["side"] = side
            s["volume"] = float(volume)
            s["price_open"] = float(price)
            s["opened_at"] = at
        if entry in ("out", "inout"):
            s["closed_at"] = at
            s["price_close"] = float(price)
    return out
