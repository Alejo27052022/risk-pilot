"""F7 · Resumen semanal con IA: domingo 23:00 UTC, un resumen por usuario activo."""

import logging

from sqlalchemy import select

from riesgo_api.ai_review import AiCallError, AiUnavailableError, Reviewer, make_reviewer, weekly_review_for_user
from riesgo_api.db import session_factory
from riesgo_api.models import User

from .base import Job

log = logging.getLogger("riesgo_worker.weekly_review")


def weekly_review(reviewer: Reviewer | None = None) -> int:
    """Genera el resumen semanal de cada usuario activo. Devuelve cuántos se crearon. `reviewer` se inyecta en tests."""
    if reviewer is None:
        try:
            reviewer = make_reviewer()
        except AiUnavailableError:
            log.warning("Resumen semanal omitido: falta ANTHROPIC_API_KEY")
            return 0
    created = 0
    with session_factory()() as db:
        for uid in db.scalars(select(User.id).where(User.is_active.is_(True))).all():
            try:
                if weekly_review_for_user(db, reviewer, uid):
                    created += 1
            except AiCallError as e:
                db.rollback()
                log.warning("Resumen semanal falló para el usuario %s: %s", uid, e)
            except Exception:
                db.rollback()
                log.exception("Resumen semanal falló para el usuario %s", uid)
    log.info("Resúmenes semanales creados: %s", created)
    return created


JOBS: list[Job] = [
    Job("weekly_review", lambda: weekly_review(), cron={"day_of_week": "sun", "hour": 23, "minute": 0}),
]
