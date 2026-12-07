"""Servicio de validación de estrategias (F2): corre backtests, guarda resultados y aplica la regla de habilitación.

Lectura de velas de 1 minuto desde SQLite en modo solo lectura. Validación y reserva son de UNA pasada por
hipótesis y parámetros (oro-ai spec 003): una fila existente en `backtests` con el mismo params_hash cuenta
como apertura ya consumida. Solo se abren si `allow_guarded` (decisión explícita del usuario) y la estrategia
tiene hipótesis preregistrada.
"""

import hashlib
import json
import logging
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from riesgo_core.backtest import CODE_VERSION
from riesgo_core.backtest import montecarlo as mc
from riesgo_core.backtest.metrics import evaluate
from riesgo_core.backtest.partitions import GUARDED, ORDER
from riesgo_core.backtest.registry import BacktestStrategy
from riesgo_core.backtest.rules import DEFAULT_REASON, SymbolEvidence, decide_status
from riesgo_core.backtest.runner import backtest
from riesgo_core.backtest.simulator import trade_risk_usd, trade_usd
from riesgo_core.types import SymbolSpec

from .models import Backtest, MonteCarloRun, Strategy, Symbol

log = logging.getLogger("riesgo_api.backtests")
LOT = 0.01
MC_PARTITIONS = GUARDED  # Monte Carlo solo sobre operaciones fuera de muestra


def params_hash(strat: BacktestStrategy, symbol: str) -> str:
    raw = json.dumps(
        {"key": strat.key, "tf": strat.timeframe, "params": strat.params or {}, "symbol": symbol},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def spec_of(row: Symbol) -> SymbolSpec:
    return SymbolSpec(
        code=row.code,
        broker_code=row.broker_code,
        contract_size=float(row.contract_size),
        spread=float(row.spread),
        commission_per_lot=float(row.commission_per_lot),
        min_lot=float(row.min_lot),
        lot_step=float(row.lot_step),
        digits=row.digits,
    )


def load_minutes(path: str | Path, symbol: str, start: datetime, end: datetime) -> np.ndarray:
    """Velas de 1 minuto [start, end) como array (n, 5). Base SQLite abierta solo para lectura."""
    import sqlite3

    uri = f"{Path(path).resolve().as_uri()}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    try:
        rows = db.execute(
            "SELECT t, open, high, low, close FROM candles WHERE symbol=? AND t>=? AND t<? ORDER BY t",
            (symbol, int(start.timestamp()), int(end.timestamp())),
        ).fetchall()
    finally:
        db.close()
    return np.array(rows, dtype=float).reshape(-1, 5)


def _jsonable(x):
    return json.loads(json.dumps(x, default=float))


def _exists(db: Session, strategy_id: int, symbol: str, part: str, phash: str, guarded: bool) -> bool:
    q = select(Backtest.id).where(
        Backtest.strategy_id == strategy_id,
        Backtest.symbol == symbol,
        Backtest.partition == part,
        Backtest.params_hash == phash,
    )
    if not guarded:
        q = q.where(Backtest.code_version == CODE_VERSION)  # exploración se recalcula si cambia el código
    return db.scalar(q.limit(1)) is not None


def run_strategy(
    db: Session,
    row: Strategy,
    strat: BacktestStrategy,
    paths: Mapping[str, str],
    tables: Mapping[str, dict | None],
    allow_guarded: bool = False,
    now: datetime | None = None,
) -> int:
    """Corre y guarda los backtests pendientes de la estrategia. Devuelve cuántas filas `backtests` creó."""
    now = now or datetime.now(UTC)
    created = 0
    for symbol in strat.symbols:
        sym = db.scalar(select(Symbol).where(Symbol.code == symbol))
        table = tables.get(symbol)
        path = paths.get(symbol)
        if sym is None:
            log.warning("%s: símbolo %s no existe en BD; se omite", strat.key, symbol)
            continue
        if table is None:
            log.warning("%s: particiones de %s no definidas; se omite", strat.key, symbol)
            continue
        if not path or not Path(path).exists():
            log.warning("%s: base de velas de %s no disponible; se omite", strat.key, symbol)
            continue
        phash = params_hash(strat, symbol)
        todo = []
        for part in ORDER:
            guarded = part in GUARDED
            if _exists(db, row.id, symbol, part, phash, guarded):
                continue
            if guarded and not (allow_guarded and row.hypothesis):
                log.info(
                    "%s/%s: %s no se abre (requiere autorización del usuario e hipótesis)", strat.key, symbol, part
                )
                continue
            todo.append(part)
        if not todo:
            continue
        spec = spec_of(sym)
        minutes = load_minutes(path, symbol, table[ORDER[0]][0], min(table[todo[-1]][1], now))
        if len(minutes) == 0:
            log.warning("%s: sin velas de %s en el rango; se omite", strat.key, symbol)
            continue
        results = backtest(minutes, strat, spec, table, todo)
        for (part, scenario), trades in results.items():
            metrics = _jsonable({**evaluate(trades, spec, LOT), "lote": LOT})
            bt = Backtest(
                strategy_id=row.id,
                symbol=symbol,
                partition=part,
                cost_scenario=scenario,
                params_hash=phash,
                n_trades=len(trades),
                expectancy_r=metrics["r"].get("r_medio"),
                metrics=metrics,
                code_version=CODE_VERSION,
            )
            db.add(bt)
            db.flush()
            created += 1
            if scenario == "exness" and part in MC_PARTITIONS and trades:
                _save_montecarlo(db, bt, trades, spec)
        db.commit()
        log.info("%s/%s: %s listo", strat.key, symbol, ",".join(todo))
    return created


def _save_montecarlo(db: Session, bt: Backtest, trades, spec: SymbolSpec) -> None:
    pnl = [trade_usd(t, spec, LOT) for t in trades]
    risk = [trade_risk_usd(t, spec, LOT) for t in trades]
    horizon = mc.trades_per_year(len(trades), trades[0].entry_t, trades[-1].exit_t)
    for res in mc.ruin_table(pnl, risk, horizon):
        db.add(
            MonteCarloRun(
                backtest_id=bt.id,
                capital=Decimal(str(res.capital)),
                lot=Decimal(str(LOT)),
                n_paths=res.n_paths,
                horizon_trades=res.horizon,
                p_ruin=res.p_ruin,
                dd_p95=res.dd_p95,
                ruin_definition=mc.RUIN_DEFINITION,
            )
        )


def evidence_for(db: Session, row: Strategy, strat: BacktestStrategy, symbol: str) -> SymbolEvidence:
    """Métricas guardadas (la fila más reciente con los parámetros vigentes) de validación y reserva."""
    phash = params_hash(strat, symbol)

    def pick(part: str, scenario: str):
        bt = db.scalar(
            select(Backtest)
            .where(
                Backtest.strategy_id == row.id,
                Backtest.symbol == symbol,
                Backtest.partition == part,
                Backtest.cost_scenario == scenario,
                Backtest.params_hash == phash,
            )
            .order_by(Backtest.id.desc())
            .limit(1)
        )
        return bt.metrics["r"] if bt else None

    return SymbolEvidence(pick("validacion", "exness"), pick("validacion", "exness_caro"), pick("reserva", "exness"))


def update_status(
    db: Session, row: Strategy, strat: BacktestStrategy, tables: Mapping[str, dict | None], k: int
) -> tuple[str, str]:
    """Aplica la regla de spec 003. `desactivada` (decisión manual) no se toca."""
    evidence = {s: (evidence_for(db, row, strat, s) if tables.get(s) is not None else None) for s in strat.symbols}
    status, reason = decide_status(evidence, k, row.hypothesis)
    if row.status != "desactivada":
        row.status, row.status_reason = status, (reason or DEFAULT_REASON)[:300]
        db.commit()
    return status, reason


def run_all(
    db: Session,
    strategies: Iterable[BacktestStrategy],
    paths: Mapping[str, str],
    tables: Mapping[str, dict | None],
    allow_guarded: bool = False,
    now: datetime | None = None,
) -> dict[str, tuple[str, str]]:
    """Recorre las estrategias registradas que existen en BD. k = hipótesis preregistradas (Bonferroni)."""
    k = max(1, db.scalar(select(func.count()).select_from(Strategy).where(Strategy.hypothesis != "")) or 0)
    out = {}
    for strat in strategies:
        row = db.scalar(select(Strategy).where(Strategy.key == strat.key))
        if row is None:
            log.warning("estrategia %s no está en BD; se omite", strat.key)
            continue
        try:
            run_strategy(db, row, strat, paths, tables, allow_guarded, now)
            out[strat.key] = update_status(db, row, strat, tables, k)
        except Exception:  # una estrategia con error no detiene a las demás
            db.rollback()
            log.exception("backtest de %s falló", strat.key)
    return out


# ------------------------------------------------------------------ lectura para la API
def overview(db: Session, rows: list[Strategy]) -> list[dict]:
    """Último backtest por (símbolo, partición, escenario) con su prob. de ruina, para cada estrategia."""
    ids = [r.id for r in rows]
    bts = list(db.scalars(select(Backtest).where(Backtest.strategy_id.in_(ids)).order_by(Backtest.id.desc())))
    runs: dict[int, list[MonteCarloRun]] = {}
    for m in db.scalars(select(MonteCarloRun).where(MonteCarloRun.backtest_id.in_([b.id for b in bts]))):
        runs.setdefault(m.backtest_id, []).append(m)
    latest: dict[tuple, Backtest] = {}
    for b in bts:  # orden id desc: el primero es el más reciente
        latest.setdefault((b.strategy_id, b.symbol, b.partition, b.cost_scenario), b)
    out = []
    for r in rows:
        items = []
        for (sid, _, part, _), b in latest.items():
            if sid != r.id:
                continue
            items.append(
                {
                    "symbol": b.symbol,
                    "partition": part,
                    "cost_scenario": b.cost_scenario,
                    "n_trades": b.n_trades,
                    "expectancy_r": b.expectancy_r,
                    "metrics": b.metrics,
                    "code_version": b.code_version,
                    "params_hash": b.params_hash,
                    "created_at": b.created_at,
                    "ruin": sorted(
                        (
                            {
                                "capital": float(m.capital),
                                "lot": float(m.lot),
                                "p_ruin": m.p_ruin,
                                "dd_p95": m.dd_p95,
                                "horizon_trades": m.horizon_trades,
                                "n_paths": m.n_paths,
                                "ruin_definition": m.ruin_definition,
                            }
                            for m in runs.get(b.id, [])
                        ),
                        key=lambda d: d["capital"],
                    ),
                }
            )
        items.sort(key=lambda d: (d["symbol"], ORDER.index(d["partition"]), d["cost_scenario"]))
        out.append({"row": r, "backtests": items})
    return out
