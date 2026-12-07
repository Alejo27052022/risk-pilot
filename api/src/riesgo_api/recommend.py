"""Generador de recomendaciones (F3): fuentes de señal → `signals` → motor de riesgo → `recommendations`.

Solo lee velas (SQLite en modo solo lectura) y escribe señales y decisiones. Nunca envía órdenes.
Reglas de seguridad de este módulo:
 - una estrategia que no está `habilitada` nunca guarda una recomendación PERMITIDA (se guarda `bloqueado` con el
   motivo `solo_observacion`); las `desactivada` no se evalúan;
 - una señal vencida no genera recomendación;
 - `hist_stats` son escenarios con probabilidad histórica fuera de muestra (F2), nunca certezas.
"""

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from riesgo_core.backtest import registry
from riesgo_core.backtest.bars import FRAMES, TIMEFRAMES, bucket, resample
from riesgo_core.backtest.costs import profile_for
from riesgo_core.backtest.partitions import GUARDED
from riesgo_core.config import RuleConfig
from riesgo_core.enums import DecisionStatus, StrategyKind, StrategyStatus
from riesgo_core.risk import evaluate
from riesgo_core.types import AccountState, Decision, Reason, SymbolSpec, TradePlan
from riesgo_core.types import Signal as AppSignal

from .backtests import load_minutes, params_hash, spec_of
from .models import Account, Backtest, Recommendation, SignalRow, Strategy, Symbol, User
from .routers.risk import account_state, news_context
from .rules import config_of, current_rule_set

log = logging.getLogger("riesgo_api.recommend")

FALLBACK_BALANCE = 100.0
SOLO_OBSERVACION = "Estrategia sin ventaja demostrada fuera de muestra: solo observación"
HIST_NOTE = "Probabilidad histórica fuera de muestra con costos del broker. No es una certeza ni una promesa."
MAX_STALE_SECONDS = 600  # las velas de 1 minuto no pueden ir más de 10 min atrasadas respecto al cierre

Loader = Callable[[str, datetime, datetime], np.ndarray]


def sqlite_loader(paths: Mapping[str, str]) -> Loader:
    """Lector de velas de 1 minuto por símbolo (ORO_SQLITE_PATH / BTC_SQLITE_PATH). Sin archivo → array vacío."""

    def load(symbol: str, start: datetime, end: datetime) -> np.ndarray:
        path = paths.get(symbol)
        if not path or not Path(path).exists():
            return np.empty((0, 5))
        return load_minutes(path, symbol, start, end)

    return load


# ------------------------------------------------------------------ velas
def candles_for(source, symbol: str, spec: SymbolSpec, load: Loader, now: datetime) -> pd.DataFrame | None:
    """Velas CERRADAS del marco de la fuente hasta `now`, o None si no hay una vela recién cerrada que evaluar."""
    frame = TIMEFRAMES[source.timeframe]
    tz = ZoneInfo(profile_for(spec).day_tz)
    now_ts = int(now.timestamp())
    last_close = int(bucket([now_ts], frame, tz)[0])  # inicio del periodo en curso = cierre de la última vela
    if now_ts - last_close > getattr(source, "fresh_seconds", FRAMES[frame]):
        return None  # ninguna señal de esta fuente puede seguir vigente: no se leen velas
    span = int(getattr(source, "lookback_bars", 300) * FRAMES[frame] * 1.6)  # margen por fines de semana
    minutes = load(symbol, datetime.fromtimestamp(last_close - span, UTC), datetime.fromtimestamp(last_close, UTC))
    if len(minutes) == 0 or minutes[-1, 0] < last_close - MAX_STALE_SECONDS:
        log.info("%s/%s: velas desactualizadas o ausentes; se omite", source.key, symbol)
        return None
    bars = resample(minutes, frame, tz)
    if int(bars[-1, 0]) != int(bucket([last_close - 1], frame, tz)[0]):
        return None  # la vela que acaba de cerrar no existe (mercado cerrado)
    df = pd.DataFrame(bars, columns=["time", "open", "high", "low", "close"])
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df.attrs["symbol"] = symbol
    return df


# ------------------------------------------------------------------ probabilidad histórica
def hist_stats(db: Session, row: Strategy, symbol: str) -> dict:
    """Escenarios fuera de muestra (validación y reserva, costos del broker) de los parámetros vigentes."""
    strat = next((s for s in registry.registered() if s.key == row.key), None)
    if strat is None or symbol not in strat.symbols:
        return {"disponible": False, "motivo": "Sin backtest propio de esta estrategia"}
    phash = params_hash(strat, symbol)
    escenarios = []
    for part in GUARDED:
        bt = db.scalar(
            select(Backtest)
            .where(
                Backtest.strategy_id == row.id,
                Backtest.symbol == symbol,
                Backtest.partition == part,
                Backtest.cost_scenario == "exness",
                Backtest.params_hash == phash,
            )
            .order_by(Backtest.id.desc())
            .limit(1)
        )
        r = (bt.metrics or {}).get("r") if bt else None
        if r and r.get("operaciones"):
            escenarios.append(
                {
                    "particion": part,
                    "n": r["operaciones"],
                    "win_rate": r["acierto"],
                    "expectativa_r": r["r_medio"],
                    "ic95_r": r.get("ic95"),
                }
            )
    if not escenarios:
        return {"disponible": False, "motivo": "Sin resultados fuera de muestra todavía"}
    return {"disponible": True, "costos": "exness", "escenarios": escenarios, "aviso": HIST_NOTE}


# ------------------------------------------------------------------ decisión
def decide(
    sig: AppSignal,
    strategy: Strategy,
    spec: SymbolSpec,
    state: AccountState,
    cfg: RuleConfig,
    now: datetime,
    news: tuple[datetime | None, bool],
    no_account: bool = False,
) -> Decision:
    """Evalúa la señal con el motor de F1. El checklist lo completa el usuario al planear la operación
    (`POST /risk/evaluate`), por eso no cuenta aquí. Garantiza: sin `habilitada`, jamás PERMITIDO."""
    plan = TradePlan(
        symbol=sig.symbol,
        side=sig.side,
        entry=sig.entry,
        sl=sig.sl,
        tp=sig.tp,
        strategy_key=strategy.key,
        strategy_kind=StrategyKind(strategy.kind),
    )
    d = evaluate(plan, state, spec, cfg.model_copy(update={"require_checklist": False}), now, *news)
    reasons = list(d.reasons)
    if no_account:
        reasons.append(
            Reason(code="sin_cuenta", message=f"Sin cuenta sincronizada: balance de referencia {state.balance:g}")
        )
    if strategy.status != StrategyStatus.HABILITADA:
        reasons.append(Reason(code="solo_observacion", message=SOLO_OBSERVACION))
        if d.status == DecisionStatus.PERMITIDO:
            d = d.model_copy(update={"status": DecisionStatus.BLOQUEADO})
    return d.model_copy(update={"reasons": reasons})


# ------------------------------------------------------------------ generador
def _store_signal(db: Session, strategy: Strategy, sym: Symbol, sig: AppSignal) -> SignalRow:
    row = db.scalar(
        select(SignalRow).where(
            SignalRow.strategy_id == strategy.id,
            SignalRow.symbol_id == sym.id,
            SignalRow.generated_at == sig.generated_at,
        )
    )
    if row is None:
        row = SignalRow(
            strategy_id=strategy.id,
            symbol_id=sym.id,
            side=sig.side.value,
            entry=sig.entry,
            sl=sig.sl,
            tp=sig.tp,
            generated_at=sig.generated_at,
            expires_at=sig.expires_at,
            context=sig.context,
        )
        db.add(row)
        db.flush()
    return row


def _has_reco(db: Session, signal_id: int, account_id: int | None) -> bool:
    q = select(Recommendation.id).where(Recommendation.signal_id == signal_id)
    q = q.where(Recommendation.account_id.is_(None) if account_id is None else Recommendation.account_id == account_id)
    return db.scalar(q.limit(1)) is not None


def generate_all(
    db: Session,
    sources: Iterable,
    load: Loader,
    now: datetime | None = None,
    fallback_balance: float = FALLBACK_BALANCE,
    user_ids: Sequence[int] | None = None,
) -> dict[str, int]:
    """Recorre fuentes y símbolos; guarda señales nuevas y una recomendación por cuenta de cada usuario (o una sola
    sin cuenta, con balance de referencia). Un error en una fuente no detiene a las demás."""
    now = now or datetime.now(UTC)
    out = {"senales": 0, "recomendaciones": 0, "omitidas_vencidas": 0}
    q = select(User).where(User.is_active)
    if user_ids is not None:
        q = q.where(User.id.in_(user_ids))
    users = list(db.scalars(q))
    ctx = []  # (usuario, reglas vigentes, cuentas)
    for u in users:
        rs = current_rule_set(db, u.id, now)
        if rs is not None:
            ctx.append((u, rs, list(db.scalars(select(Account).where(Account.user_id == u.id).order_by(Account.id)))))
    if not ctx:
        log.info("recommendations: no hay usuarios con reglas vigentes")
        return out
    strategies = {s.key: s for s in db.scalars(select(Strategy))}
    for source in sources:
        strategy = strategies.get(source.key)
        if strategy is None or strategy.status == StrategyStatus.DESACTIVADA:
            continue
        try:
            for symbol in source.symbols:
                sym = db.scalar(select(Symbol).where(Symbol.code == symbol))
                if sym is None:
                    continue
                spec = spec_of(sym)
                df = candles_for(source, symbol, spec, load, now)
                if df is None:
                    continue
                for sig in source.generate(df, now):
                    if sig.symbol != symbol:
                        continue
                    if sig.expires_at is not None and sig.expires_at <= now:
                        out["omitidas_vencidas"] += 1
                        continue
                    row = _store_signal(db, strategy, sym, sig)
                    out["senales"] += 1
                    stats = hist_stats(db, strategy, symbol)
                    for user, rs, accounts in ctx:
                        out["recomendaciones"] += _recommend(
                            db, sig, row, strategy, spec, user, rs, accounts, now, stats, fallback_balance
                        )
                    db.commit()
        except Exception:  # una fuente con error no detiene a las demás
            db.rollback()
            log.exception("recommendations: la fuente %s falló", source.key)
    return out


def _recommend(db, sig, row, strategy, spec, user, rs, accounts, now, stats, fallback_balance) -> int:
    cfg = config_of(rs)
    news = news_context(db, sig.symbol, cfg, now)
    targets: list[tuple[int | None, AccountState, bool]] = []
    for acc in accounts:
        try:
            targets.append((acc.id, account_state(db, acc, cfg, now), False))
        except HTTPException:
            log.info("cuenta %s sin balance sincronizado; se omite", acc.id)
    if not targets:
        targets.append((None, AccountState(balance=fallback_balance, day_start_balance=fallback_balance), True))
    n = 0
    for account_id, state, no_account in targets:
        if _has_reco(db, row.id, account_id):
            continue
        d = decide(sig, strategy, spec, state, cfg, now, news, no_account)
        db.add(
            Recommendation(
                signal_id=row.id,
                account_id=account_id,
                rule_set_id=rs.id,
                decision=d.status.value,
                reasons=[r.model_dump() for r in d.reasons],
                lot=d.lot,
                risk_usd=d.risk_usd,
                risk_pct=d.risk_pct,
                rr_net=d.rr_net,
                hist_stats=stats,
            )
        )
        n += 1
    return n
