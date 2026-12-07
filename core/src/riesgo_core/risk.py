"""Motor de riesgo (F1). Función pura y determinista: misma entrada → misma decisión.

Fórmulas (spec 009 §2.1, opción a): E = precio de gráfico, s = spread, c = contrato, L = lote,
k = comisión por lote y lado.
  riesgo_por_lote = (|E−SL| + s)·c + 2k          riesgo = riesgo_por_lote·L
  beneficio_neto  = ((|TP−E| − s)·c − 2k)·L      R:R neto = beneficio_neto / riesgo
  lote_máx = piso(balance·riesgo_máx% / riesgo_por_lote, paso); si < lote mínimo → NO_VIABLE
"""

import math
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from .config import CapitalProfile, RuleConfig
from .enums import DecisionStatus, Side
from .types import AccountState, Decision, Reason, SymbolSpec, TradePlan

_EPS = 1e-9
_PRIORITY = [DecisionStatus.NO_VIABLE, DecisionStatus.BLOQUEADO, DecisionStatus.EN_PAUSA]


# ---------------------------------------------------------------- calculadora
def floor_lot(value: float, step: float) -> float:
    """Redondea hacia abajo al múltiplo de `step`, tolerando el error de coma flotante."""
    if value <= 0:
        return 0.0
    return round(math.floor(value / step + _EPS) * step, 8)


def risk_per_lot(entry: float, sl: float, symbol: SymbolSpec) -> float:
    return (abs(entry - sl) + symbol.spread) * symbol.contract_size + 2 * symbol.commission_per_lot


def reward_per_lot(entry: float, tp: float, symbol: SymbolSpec) -> float:
    return (abs(tp - entry) - symbol.spread) * symbol.contract_size - 2 * symbol.commission_per_lot


def max_lot(balance: float, risk_pct: float, entry: float, sl: float, symbol: SymbolSpec) -> float:
    rpl = risk_per_lot(entry, sl, symbol)
    return floor_lot(balance * risk_pct / 100 / rpl, symbol.lot_step) if rpl > 0 and balance > 0 else 0.0


def max_sl_distance(balance: float, risk_pct: float, symbol: SymbolSpec, lot: float | None = None) -> float:
    """Distancia de SL máxima (en precio) que cabe en el riesgo con `lot` (por defecto el lote mínimo)."""
    lot = lot or symbol.min_lot
    budget = balance * risk_pct / 100 - 2 * symbol.commission_per_lot * lot
    return budget / (symbol.contract_size * lot) - symbol.spread


def is_viable(balance: float, risk_pct: float, symbol: SymbolSpec) -> bool:
    """Viable si con el lote mínimo cabe un SL más amplio que el spread (informe paso 0 §5)."""
    return max_sl_distance(balance, risk_pct, symbol) > symbol.spread + _EPS


# ---------------------------------------------------------------- días
def next_day_start(now: datetime, tz: str) -> datetime:
    """Inicio (00:00) del próximo día de trading en la zona `tz`."""
    zone = ZoneInfo(tz)
    return datetime.combine(now.astimezone(zone).date() + timedelta(days=1), time(0), tzinfo=zone)


# ---------------------------------------------------------------- reglas
def _side_ok(plan: TradePlan) -> bool:
    lo, hi = (plan.sl, plan.tp) if plan.side == Side.BUY else (plan.tp, plan.sl)
    return (lo is None or lo < plan.entry) and (hi is None or plan.entry < hi)


def evaluate(
    plan: TradePlan,
    account: AccountState,
    symbol: SymbolSpec,
    config: RuleConfig,
    now: datetime,
    news_blocked_until: datetime | None = None,
    news_available: bool = True,
) -> Decision:
    found: list[tuple[DecisionStatus, Reason]] = []
    pauses: list[datetime] = []
    B, P = DecisionStatus.BLOQUEADO, DecisionStatus.EN_PAUSA

    def add(status: DecisionStatus, code: str, message: str) -> None:
        found.append((status, Reason(code=code, message=message)))

    profile: CapitalProfile | None = config.profile_for(account.balance) if account.balance > 0 else None
    risk_cap = min(config.max_risk_pct, profile.max_risk_pct) if profile else config.max_risk_pct
    if profile is None:
        add(DecisionStatus.NO_VIABLE, "sin_perfil", "No hay perfil de capital para este balance")

    # --- calculadora
    risk_usd = risk_pct = reward_usd = rr = lot_max = None
    lot = plan.lot
    if plan.sl is None:
        if config.require_sl:
            add(B, "sin_sl", "Toda operación necesita stop loss")
    elif not _side_ok(plan):
        add(B, "lado_equivocado", "SL/TP del lado equivocado")
    else:
        if abs(plan.entry - plan.sl) <= symbol.spread:
            add(B, "sl_dentro_spread", "El stop está dentro del spread: se ejecutaría casi al instante")
        lot_max = max_lot(account.balance, risk_cap, plan.entry, plan.sl, symbol)
        if lot is None:
            lot = lot_max
        if lot_max < symbol.min_lot - _EPS:
            add(DecisionStatus.NO_VIABLE, "no_viable", "No viable con este capital")
        if plan.lot is not None and plan.lot < symbol.min_lot - _EPS:
            add(B, "lote_invalido", f"El lote mínimo es {symbol.min_lot:g}")
        if lot > 0:
            risk_usd = risk_per_lot(plan.entry, plan.sl, symbol) * lot
            risk_pct = risk_usd / account.balance * 100 if account.balance > 0 else None
            if plan.lot is not None and (risk_pct is None or risk_pct > risk_cap + _EPS):
                pct = f"{risk_pct:.2f} %" if risk_pct is not None else "sin balance"
                add(B, "riesgo_excedido", f"Riesgo {pct} supera el máximo de {risk_cap:g} %")
            if plan.tp is not None:
                reward_usd = reward_per_lot(plan.entry, plan.tp, symbol) * lot
                rr = reward_usd / risk_usd
                if rr < config.min_rr - _EPS:
                    add(B, "rr_insuficiente", f"R:R neto {rr:.2f} menor que el mínimo {config.min_rr:g}")

    # --- límites del día
    limit = config.max_trades_day
    if profile:
        limit = min(limit, profile.max_trades_day)
    if plan.short_mode:
        limit = min(limit, config.max_trades_day_short_mode)
    if account.trades_today >= limit:
        add(B, "max_operaciones", f"Ya hiciste {account.trades_today} de {limit} operaciones permitidas hoy")
    if account.realized_pnl_today <= -config.daily_loss_pct / 100 * account.day_start_balance + _EPS:
        add(B, "perdida_diaria", f"Pérdida diaria de {config.daily_loss_pct:g} % alcanzada: vuelve mañana")
    if account.consecutive_losses >= config.stop_day_consecutive_losses:
        add(B, "racha_perdedora", f"{account.consecutive_losses} pérdidas seguidas: se recomienda parar hoy")
    if account.last_loss_at is not None and config.pause_after_loss_min > 0:
        until = account.last_loss_at + timedelta(minutes=config.pause_after_loss_min)
        if now < until:
            pauses.append(until)
            add(P, "pausa_tras_perdida", f"Pausa de {config.pause_after_loss_min} min tras una pérdida")

    # --- contexto y disciplina
    tags = set(plan.emotion_tags) & set(config.stop_day_emotion_tags)
    if tags:
        add(B, "emocion", f"Estado emocional ({', '.join(sorted(tags))}): no operes hoy")
    if not news_available and config.news_fail_closed:
        add(B, "noticias", "Calendario de noticias no disponible: bloqueo por precaución")
    elif news_blocked_until is not None and now < news_blocked_until:
        pauses.append(news_blocked_until)
        add(P, "noticias", "Noticia de alto impacto cercana")
    if config.require_checklist and plan.checklist_ok is not True:
        add(B, "checklist_incompleto", "Completa el checklist antes de operar")
    if profile and plan.strategy_kind is not None and plan.strategy_kind not in profile.allowed_kinds:
        add(
            B,
            "estrategia_no_permitida",
            f"«{plan.strategy_kind.value}» no está permitido en el perfil «{profile.name}»",
        )

    status = next((s for s in _PRIORITY if any(st == s for st, _ in found)), DecisionStatus.PERMITIDO)
    return Decision(
        status=status,
        reasons=[r for _, r in found],
        lot=lot if lot else None,
        risk_usd=_r(risk_usd),
        risk_pct=_r(risk_pct),
        reward_usd=_r(reward_usd),
        rr_net=_r(rr),
        max_lot=lot_max,
        paused_until=max(pauses) if pauses else None,
    )


def _r(x: float | None) -> float | None:
    return round(x, 4) if x is not None else None


# ---------------------------------------------------------------- versionado
_UP = ["max_trades_day", "max_trades_day_short_mode", "daily_loss_pct", "max_risk_pct", "stop_day_consecutive_losses"]
_DOWN = ["min_rr", "pause_after_loss_min", "news_block_min"]
_FLAGS = ["require_sl", "news_fail_closed", "require_checklist", "require_pending_expiration", "loosen_next_day"]
_SETS = ["news_impacts", "stop_day_emotion_tags"]


def loosened_fields(old: RuleConfig, new: RuleConfig) -> list[str]:
    """Campos que el cambio relaja (vacío = solo endurece o no cambia). Ante la duda cuenta como relajar."""
    out = [f for f in _UP if getattr(new, f) > getattr(old, f)]
    out += [f for f in _DOWN if getattr(new, f) < getattr(old, f)]
    out += [f for f in _FLAGS if getattr(old, f) and not getattr(new, f)]
    out += [f for f in _SETS if not set(getattr(old, f)) <= set(getattr(new, f))]
    if new.timezone != old.timezone:
        out.append("timezone")
    key = [(p.name, p.min_balance, p.max_balance) for p in old.profiles]
    if key != [(p.name, p.min_balance, p.max_balance) for p in new.profiles]:
        out.append("profiles")
        return out
    for a, b in zip(old.profiles, new.profiles, strict=True):
        if (
            b.max_trades_day > a.max_trades_day
            or b.max_risk_pct > a.max_risk_pct
            or not set(b.allowed_kinds) <= set(a.allowed_kinds)
        ):
            out.append(f"profiles.{a.name}")
    return out
