"""F2: servicio de backtests (guardas de partición, Monte Carlo, regla de habilitación) y GET /strategies."""

import sqlite3
import uuid
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy import delete, select

from riesgo_api import backtests as svc
from riesgo_api.models import Backtest, MonteCarloRun, Strategy, User
from riesgo_api.security import hash_password
from riesgo_api.seed import seed_global, seed_user
from riesgo_core.backtest import rules
from riesgo_core.backtest.registry import BacktestStrategy
from riesgo_core.backtest.simulator import Signal

PW = "clave-segura-123"
D0 = datetime(2022, 1, 3, tzinfo=UTC)  # lunes
TABLE = {
    "exploracion": (D0, D0 + timedelta(days=3)),
    "validacion": (D0 + timedelta(days=3), D0 + timedelta(days=6)),
    "reserva": (D0 + timedelta(days=6), D0 + timedelta(days=9)),
}


def _login(client, db):
    u = User(email=f"{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password(PW))
    db.add(u)
    db.flush()
    seed_global(db)
    seed_user(db, u.id)
    db.commit()
    assert client.post("/auth/login", json={"email": u.email, "password": PW}).status_code == 200


def _reset(db):
    db.rollback()
    db.execute(delete(Backtest))  # cascada borra montecarlo_runs
    for s in db.scalars(select(Strategy)):
        s.status, s.status_reason = "observacion", "Sin validación fuera de muestra"
    db.commit()


@pytest.fixture
def clean(db):
    seed_global(db)
    db.commit()
    _reset(db)
    yield db
    _reset(db)  # no dejar filas que contaminen otros tests de la misma BD


def _sqlite(tmp_path, symbol="XAUUSD", drift=0.05):
    """9 días de minutos con tendencia alcista sostenida (toda compra con objetivo corto gana)."""
    n = 9 * 1440
    close = 2000 + drift * np.arange(n)
    path = tmp_path / f"{uuid.uuid4().hex[:6]}.sqlite3"
    with sqlite3.connect(path) as c:
        c.execute(
            "CREATE TABLE candles (symbol TEXT, t INTEGER, open REAL, high REAL, low REAL, close REAL, source TEXT)"
        )
        t0 = int(D0.timestamp())
        rows = [(symbol, t0 + 60 * i, close[i], close[i] + 0.1, close[i] - 0.1, close[i], "t") for i in range(n)]
        c.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    return str(path)


def _always_long(key="H7", symbols=("XAUUSD",), stop=10.0, target=3.0):
    return BacktestStrategy(
        key,
        symbols,
        "M15",
        lambda bars, fs: [Signal(int(b[0]) + fs, 1, stop, target) for b in bars[20:]],
        {"stop": stop, "target": target},
    )


def test_exploracion_only_without_authorization(clean, tmp_path):
    db = clean
    row = db.scalar(select(Strategy).where(Strategy.key == "H7"))
    path = _sqlite(tmp_path)
    out = svc.run_all(db, [_always_long()], {"XAUUSD": path}, {"XAUUSD": TABLE})
    rows = list(db.scalars(select(Backtest).where(Backtest.strategy_id == row.id)))
    assert {(b.partition, b.cost_scenario) for b in rows} == {("exploracion", "exness"), ("exploracion", "exness_caro")}
    assert not list(db.scalars(select(MonteCarloRun)))
    assert out["H7"][0] == "observacion" and "pendientes" in out["H7"][1]
    # segunda corrida: no duplica
    assert svc.run_strategy(db, row, _always_long(), {"XAUUSD": path}, {"XAUUSD": TABLE}) == 0


def test_guarded_partitions_single_pass_and_montecarlo(clean, tmp_path, monkeypatch):
    db = clean
    monkeypatch.setattr(rules, "MIN_TRADES", 20)
    row = db.scalar(select(Strategy).where(Strategy.key == "H7"))
    strat, paths, tables = _always_long(), {"XAUUSD": _sqlite(tmp_path)}, {"XAUUSD": TABLE}
    out = svc.run_all(db, [strat], paths, tables, allow_guarded=True)
    assert out["H7"][0] == "habilitada"
    db.refresh(row)
    assert row.status == "habilitada" and "spec 003" in row.status_reason
    bts = list(db.scalars(select(Backtest).where(Backtest.strategy_id == row.id)))
    assert len(bts) == 6 and all(b.params_hash and b.code_version for b in bts)
    runs = list(db.scalars(select(MonteCarloRun)))
    assert len(runs) == 6  # validación y reserva × capital 20/50/100
    assert {float(r.capital) for r in runs} == {20.0, 50.0, 100.0}
    assert all(r.n_paths == 10_000 and float(r.lot) == 0.01 and "riesgo" in r.ruin_definition for r in runs)
    assert all(r.p_ruin == 0 for r in runs)  # todo ganador
    # una sola pasada: otra corrida no crea nada aunque esté autorizada
    assert svc.run_strategy(db, row, strat, paths, tables, allow_guarded=True) == 0
    # parámetros nuevos = hipótesis nueva
    assert svc.run_strategy(db, row, _always_long(target=2.5), paths, tables, allow_guarded=True) == 6


def test_losing_strategy_stays_in_observation_with_reason(clean, tmp_path, monkeypatch):
    db = clean
    monkeypatch.setattr(rules, "MIN_TRADES", 20)
    paths = {"XAUUSD": _sqlite(tmp_path, drift=-0.05)}  # mercado a la baja: las compras pierden
    out = svc.run_all(db, [_always_long(stop=3.0, target=10.0)], paths, {"XAUUSD": TABLE}, allow_guarded=True)
    assert out["H7"][0] == "observacion" and "R medio" in out["H7"][1]
    row = db.scalar(select(Strategy).where(Strategy.key == "H7"))
    assert row.status == "observacion" and "R medio" in row.status_reason
    runs = list(db.scalars(select(MonteCarloRun)))
    assert runs and max(r.p_ruin for r in runs) == 1


def test_symbol_without_partitions_is_skipped_and_blocks_enabling(clean, tmp_path, monkeypatch):
    db = clean
    monkeypatch.setattr(rules, "MIN_TRADES", 20)
    strat = _always_long(symbols=("XAUUSD", "BTCUSD"))
    paths = {"XAUUSD": _sqlite(tmp_path), "BTCUSD": _sqlite(tmp_path, "BTCUSD")}
    out = svc.run_all(db, [strat], paths, {"XAUUSD": TABLE, "BTCUSD": None}, allow_guarded=True)
    assert out["H7"][0] == "observacion" and out["H7"][1].startswith("BTCUSD")
    assert {b.symbol for b in db.scalars(select(Backtest))} == {"XAUUSD"}


def test_hypothesis_required_and_unknown_or_failing_strategies_skipped(clean, tmp_path):
    db = clean
    row = db.scalar(select(Strategy).where(Strategy.key == "H8"))
    row.hypothesis = ""
    db.commit()
    paths, tables = {"XAUUSD": _sqlite(tmp_path)}, {"XAUUSD": TABLE}
    assert svc.run_strategy(db, row, _always_long("H8"), paths, tables, allow_guarded=True) == 2  # solo exploración
    row.hypothesis = "oro-ai spec 003 H8"
    db.commit()

    def boom(bars, fs):
        raise RuntimeError("x")

    out = svc.run_all(
        db,
        [_always_long("NOEXISTE"), BacktestStrategy("H9", ("XAUUSD",), "M15", boom), _always_long("H7")],
        paths,
        tables,
    )
    assert set(out) == {"H7"}  # la desconocida y la que falla no detienen al resto


def test_desactivada_is_never_touched(clean, tmp_path):
    db = clean
    row = db.scalar(select(Strategy).where(Strategy.key == "H7"))
    row.status = "desactivada"
    db.commit()
    svc.run_all(db, [_always_long()], {"XAUUSD": _sqlite(tmp_path)}, {"XAUUSD": TABLE})
    db.refresh(row)
    assert row.status == "desactivada"


def test_load_minutes_read_only(tmp_path):
    path = _sqlite(tmp_path)
    m = svc.load_minutes(path, "XAUUSD", D0, D0 + timedelta(minutes=10))
    assert m.shape == (10, 5)
    assert svc.load_minutes(path, "NADA", D0, D0 + timedelta(days=1)).shape == (0, 5)
    ro = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        ro.execute("DELETE FROM candles")


# ---------------------------------------------------------------- API
def test_strategies_requires_session(client):
    assert client.get("/strategies").status_code == 401
    assert client.get("/strategies/H7").status_code == 401


def test_strategies_api_lists_status_metrics_and_ruin(client, clean, tmp_path, monkeypatch):
    db = clean
    _login(client, db)
    r = client.get("/strategies")
    assert r.status_code == 200
    by_key = {s["key"]: s for s in r.json()}
    assert {"H7", "H8", "H9"} <= set(by_key)
    assert by_key["H7"]["status"] == "observacion" and by_key["H7"]["backtests"] == []
    assert by_key["H7"]["status_reason"]

    monkeypatch.setattr(rules, "MIN_TRADES", 20)
    svc.run_all(db, [_always_long()], {"XAUUSD": _sqlite(tmp_path)}, {"XAUUSD": TABLE}, allow_guarded=True)
    s = client.get("/strategies/H7").json()
    assert s["status"] == "habilitada"
    assert len(s["backtests"]) == 6
    val = next(b for b in s["backtests"] if b["partition"] == "validacion" and b["cost_scenario"] == "exness")
    assert val["n_trades"] >= 20 and val["expectancy_r"] > 0
    for k in ("operaciones", "acierto", "factor_beneficio", "max_caida_r", "racha_perdedora"):
        assert k in val["metrics"]["r"]
    assert [x["capital"] for x in val["ruin"]] == [20, 50, 100]
    assert val["ruin"][0]["p_ruin"] == 0 and val["ruin"][0]["dd_p95"] is not None
    expl = next(b for b in s["backtests"] if b["partition"] == "exploracion" and b["cost_scenario"] == "exness")
    assert expl["ruin"] == []  # Monte Carlo solo fuera de muestra
    assert client.get("/strategies/NOPE").status_code == 404
