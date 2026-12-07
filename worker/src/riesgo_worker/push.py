"""Envío de Web Push con pywebpush (VAPID). Nunca imprime claves ni datos de suscripción."""

import json
import logging
from collections.abc import Callable

from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.orm import Session

from riesgo_api.models import PushSubscription
from riesgo_api.settings import Settings, get_settings

log = logging.getLogger("riesgo_worker.push")

GONE = (404, 410)  # el navegador ya no reconoce la suscripción


def vapid_configured(s: Settings) -> bool:
    return bool(s.vapid_private_key and s.vapid_public_key)


def send_push(
    db: Session,
    user_id: int,
    payload: dict,
    settings: Settings | None = None,
    sender: Callable[..., object] | None = None,
) -> int:
    """Envía `payload` a todas las suscripciones del usuario. Borra las que responden 404/410.
    Devuelve cuántas se entregaron. Sin VAPID no envía nada."""
    s = settings or get_settings()
    if not vapid_configured(s):
        log.warning("VAPID sin configurar: alerta guardada, push no enviado")
        return 0
    send = sender or webpush
    data = json.dumps(payload, ensure_ascii=False)
    ok = 0
    for sub in list(db.scalars(select(PushSubscription).where(PushSubscription.user_id == user_id))):
        try:
            send(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=data,
                vapid_private_key=s.vapid_private_key,
                vapid_claims={"sub": s.vapid_subject},
            )
            ok += 1
        except WebPushException as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code in GONE:
                db.delete(sub)
                log.info("suscripción caducada (%s) eliminada", code)
            else:
                log.warning("push fallido (estado %s)", code)
        except Exception as e:  # red caída, clave mal formada...
            log.warning("push fallido: %s", type(e).__name__)
    db.commit()
    return ok
