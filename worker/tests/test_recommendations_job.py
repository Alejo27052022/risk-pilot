"""Job de recomendaciones: registro y ajustes (la lógica se prueba en api/tests/test_f3_recommendations.py)."""

from riesgo_worker import recommendations as job
from riesgo_worker.jobs import JOBS


class _Session:
    def __enter__(self):
        return "db"

    def __exit__(self, *a):
        return False


def test_job_registered_every_five_minutes():
    j = next(j for j in JOBS if j.id == "recommendations")
    assert j.seconds == 300 and j.func is job.run_recommendations


def test_settings_defaults_and_wiring(monkeypatch):
    cfg = job.RecoSettings(_env_file=None, oro_sqlite_path="oro.sqlite3", reco_fallback_balance=250)
    assert job.RecoSettings(_env_file=None).reco_fallback_balance == 100
    seen = {}

    def fake_generate(db, sources, load, now=None, fallback_balance=None, user_ids=None):
        seen.update(db=db, sources=sources, fallback=fallback_balance)
        return {"senales": 0, "recomendaciones": 0, "omitidas_vencidas": 0}

    monkeypatch.setattr(job, "session_factory", lambda: lambda: _Session())
    monkeypatch.setattr(job.recommend, "generate_all", fake_generate)
    monkeypatch.setattr(job, "_sources", None)
    job.run_recommendations(cfg)
    keys = [s.key for s in seen["sources"]]
    assert seen["db"] == "db" and seen["fallback"] == 250 and {"H7", "H8", "H9"} <= set(keys) and len(keys) == 27


def test_loader_without_files_returns_no_candles(tmp_path):
    from datetime import UTC, datetime

    load = job.recommend.sqlite_loader({"XAUUSD": str(tmp_path / "no_existe.sqlite3"), "BTCUSD": ""})
    t = datetime(2026, 12, 2, tzinfo=UTC)
    assert len(load("XAUUSD", t, t)) == 0 and len(load("BTCUSD", t, t)) == 0
