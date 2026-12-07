import logging

from riesgo_core.backtest import registry
from riesgo_core.backtest.registry import BacktestStrategy
from riesgo_worker import backtests as job
from riesgo_worker.jobs import JOBS


def test_job_registered_daily_cron():
    j = next(j for j in JOBS if j.id == "backtests")
    assert j.cron == {"hour": 3, "minute": 0} and j.func is job.run_backtests


def test_empty_registry_does_not_fail_or_touch_db(caplog, monkeypatch):
    registry.clear()
    monkeypatch.setattr(job, "session_factory", lambda: (_ for _ in ()).throw(AssertionError("sin BD")))
    with caplog.at_level(logging.INFO, logger="riesgo_worker.backtests"):
        job.run_backtests()
    assert "no hay estrategias" in caplog.text


def test_btc_without_partitions_is_skipped_and_logged(caplog, monkeypatch):
    seen = {}

    class FakeSession:
        def __enter__(self):
            return "db"

        def __exit__(self, *a):
            return False

    def fake_run_all(db, strategies, paths, tables, allow_guarded=False, now=None):
        seen.update(paths=paths, tables=tables, guarded=allow_guarded)
        return {"X": ("observacion", "r")}

    monkeypatch.setattr(job, "session_factory", lambda: lambda: FakeSession())
    monkeypatch.setattr(job.svc, "run_all", fake_run_all)
    cfg = job.BacktestSettings(_env_file=None, oro_sqlite_path="a.sqlite3", btc_sqlite_path="b.sqlite3")
    strat = BacktestStrategy("X", ("XAUUSD", "BTCUSD"), "H1", lambda b, f: [])
    with caplog.at_level(logging.INFO, logger="riesgo_worker.backtests"):
        job.run_backtests(cfg, [strat])
    assert seen["tables"]["BTCUSD"] is None and seen["tables"]["XAUUSD"]["validacion"][0].year == 2021
    assert seen["guarded"] is False  # validación y reserva no se abren sin autorización
    assert "BTC se omite" in caplog.text


def test_btc_partitions_configurable():
    raw = (
        '{"exploracion": ["2018-01-01", "2021-01-01"], "validacion": ["2021-01-01", "2023-01-01"],'
        ' "reserva": ["2023-01-01", "2100-01-01"]}'
    )
    seen = {}

    class S:
        def __enter__(self):
            return None

        def __exit__(self, *a):
            return False

    cfg = job.BacktestSettings(_env_file=None, btc_partitions=raw, backtest_open_guarded=True)
    import pytest

    mp = pytest.MonkeyPatch()
    mp.setattr(job, "session_factory", lambda: lambda: S())
    mp.setattr(
        job.svc, "run_all", lambda db, s, p, t, allow_guarded=False, now=None: seen.update(t=t, g=allow_guarded) or {}
    )
    job.run_backtests(cfg, [BacktestStrategy("X", ("BTCUSD",), "H1", lambda b, f: [])])
    mp.undo()
    assert seen["t"]["BTCUSD"]["reserva"][0].year == 2023 and seen["g"] is True
