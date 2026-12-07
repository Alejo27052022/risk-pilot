"""Registro de tareas. Cada fase llena el JOBS de su módulo: F2 backtests · F3 news, recommendations ·
F5 alerts · F6 journal · F7 weekly_review."""

import logging

from sqlalchemy import text

from riesgo_api.db import session_factory

from . import alerts, backtests, journal, news, recommendations, weekly_review
from .base import Job

log = logging.getLogger("riesgo_worker")


def heartbeat() -> None:
    with session_factory()() as db:
        db.execute(text("select 1"))
    log.info("worker vivo")


JOBS: list[Job] = [
    Job("heartbeat", heartbeat, seconds=60),
    *backtests.JOBS,
    *news.JOBS,
    *recommendations.JOBS,
    *alerts.JOBS,
    *journal.JOBS,
    *weekly_review.JOBS,
]
