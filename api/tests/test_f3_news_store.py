"""Guardado de noticias en Postgres (upsert) y su efecto en la disponibilidad del calendario."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select

from riesgo_api.models import NewsEvent
from riesgo_api.routers.risk import NEWS_FRESH_HOURS, news_context
from riesgo_core.config import RuleConfig
from riesgo_core.news import parse_calendar
from riesgo_worker.news import store

FIXTURE = Path(__file__).resolve().parents[2] / "core" / "tests" / "fixtures" / "ff_calendar.json"
T1 = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)


def _items():
    return parse_calendar(json.loads(FIXTURE.read_text(encoding="utf-8")))


def test_upsert_is_idempotent_and_marks_fetched_at(db):
    db.execute(delete(NewsEvent))
    db.commit()
    assert store(db, _items(), T1) == 3
    assert store(db, _items(), T1 + timedelta(hours=1)) == 3  # misma semana, una hora después
    rows = list(db.scalars(select(NewsEvent)))
    assert len(rows) == 3 and {r.fetched_at for r in rows} == {T1 + timedelta(hours=1)}
    nfp = next(r for r in rows if r.title.startswith("Non-Farm"))
    assert (
        nfp.event_at == datetime(2026, 12, 4, 13, 30, tzinfo=UTC)
        and nfp.impact == "high"
        and nfp.source == "forexfactory"
    )
    assert store(db, [], T1) == 0
    db.execute(delete(NewsEvent))
    db.commit()


def test_calendar_unavailable_after_six_hours_without_download(db):
    db.execute(delete(NewsEvent))
    db.commit()
    assert NEWS_FRESH_HOURS == 6
    cfg = RuleConfig()
    assert news_context(db, "XAUUSD", cfg, T1)[1] is False  # nunca se descargó
    store(db, _items(), T1)
    assert news_context(db, "XAUUSD", cfg, T1 + timedelta(hours=5, minutes=59))[1] is True
    assert news_context(db, "XAUUSD", cfg, T1 + timedelta(hours=6, minutes=1))[1] is False
    # el NFP (USD, alto) bloquea al oro y al BTC, no a un símbolo sin USD
    at = datetime(2026, 12, 4, 13, 30, tzinfo=UTC)
    for sym in ("XAUUSD", "BTCUSD"):
        assert news_context(db, sym, cfg, at - timedelta(minutes=10))[0] == at + timedelta(minutes=cfg.news_block_min)
    assert db.scalar(select(func.count()).select_from(NewsEvent)) == 3
    db.execute(delete(NewsEvent))
    db.commit()
