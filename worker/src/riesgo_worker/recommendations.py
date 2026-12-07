"""F3: generador de recomendaciones cada 5 min. Cada fuente solo se evalúa mientras su última vela cerrada sigue
vigente (D1: 6 h, M15: 15 min, H1: 1 h); fuera de esa ventana no lee velas. Solo lectura de SQLite; sin órdenes."""

import logging

from pydantic_settings import BaseSettings, SettingsConfigDict

from riesgo_api import recommend
from riesgo_api.db import session_factory
from riesgo_core.strategies import all_sources

from .base import Job

log = logging.getLogger("riesgo_worker.recommendations")


class RecoSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    oro_sqlite_path: str = ""
    btc_sqlite_path: str = ""
    h9_model_path: str = ""  # joblib del modelo H9 (lote nocturno de oro-ai); sin archivo H9 no emite
    reco_fallback_balance: float = 100.0  # balance de referencia si el usuario no tiene cuenta


_sources: list | None = None  # las fuentes se crean una vez: H9 recuerda su modelo cargado


def run_recommendations(settings: RecoSettings | None = None, sources=None, load=None, now=None) -> dict:
    global _sources
    cfg = settings or RecoSettings()
    if sources is None:
        if _sources is None:
            _sources = all_sources(cfg.h9_model_path or None)
        sources = _sources
    load = load or recommend.sqlite_loader({"XAUUSD": cfg.oro_sqlite_path, "BTCUSD": cfg.btc_sqlite_path})
    with session_factory()() as db:
        out = recommend.generate_all(db, sources, load, now=now, fallback_balance=cfg.reco_fallback_balance)
    if out["senales"] or out["recomendaciones"]:
        log.info("recommendations: %s", out)
    return out


JOBS: list[Job] = [Job("recommendations", run_recommendations, seconds=300)]
