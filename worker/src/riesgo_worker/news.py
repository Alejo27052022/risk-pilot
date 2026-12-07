"""F3: calendario económico de ForexFactory cada hora → `news_events` (upsert, `fetched_at` = última descarga correcta).
Si la descarga falla no se toca la tabla: pasadas 6 h sin éxito el motor trata el calendario como no disponible."""

import logging
from datetime import UTC, datetime

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.dialects.postgresql import insert

from riesgo_api.db import session_factory
from riesgo_api.models import NewsEvent
from riesgo_core.news import URL, NewsItem, parse_calendar

from .base import Job

log = logging.getLogger("riesgo_worker.news")
SOURCE = "forexfactory"
USER_AGENT = "risk-pilot/1.0"


class NewsSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    news_url: str = URL
    news_timeout_seconds: float = 10.0


def fetch_calendar(cfg: NewsSettings, client: httpx.Client | None = None) -> list[NewsItem]:
    """Descarga y parsea el calendario de la semana. Lanza si la respuesta no es un JSON de lista."""
    own = client is None
    client = client or httpx.Client(timeout=cfg.news_timeout_seconds, headers={"User-Agent": USER_AGENT})
    try:
        resp = client.get(cfg.news_url)
        resp.raise_for_status()
        raw = resp.json()
    finally:
        if own:
            client.close()
    if not isinstance(raw, list):
        raise ValueError("el calendario no es una lista")
    return parse_calendar(raw)


def store(db, items: list[NewsItem], now: datetime) -> int:
    """Upsert por (fuente, hora, moneda, título); marca `fetched_at` = ahora en todos los eventos recibidos."""
    if not items:
        return 0
    rows = [
        {"source": SOURCE, "event_at": i.event_at, "currency": i.currency, "impact": i.impact, "title": i.title}
        | {"fetched_at": now}
        for i in items
    ]
    stmt = insert(NewsEvent).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["source", "event_at", "currency", "title"],
        set_={"impact": stmt.excluded.impact, "fetched_at": now},
    )
    db.execute(stmt)
    db.commit()
    return len(rows)


def run_news(settings: NewsSettings | None = None, client: httpx.Client | None = None) -> int:
    cfg = settings or NewsSettings()
    try:
        items = fetch_calendar(cfg, client)
    except Exception as e:  # sin red o formato inesperado: se reintenta en la próxima hora
        log.warning("news: no se pudo descargar el calendario (%s)", type(e).__name__)
        return 0
    with session_factory()() as db:
        n = store(db, list({(i.event_at, i.currency, i.title): i for i in items}.values()), datetime.now(UTC))
    log.info("news: %d eventos actualizados", n)
    return n


JOBS: list[Job] = [Job("news", run_news, seconds=3600)]
