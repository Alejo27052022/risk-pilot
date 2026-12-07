"""Suscripciones Web Push del navegador y clave pública VAPID."""

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, select

from ..deps import CurrentUser, Db
from ..models import PushSubscription
from ..settings import get_settings

router = APIRouter(prefix="/push", tags=["web push"])


class Keys(BaseModel):
    p256dh: str
    auth: str


class SubscribeIn(BaseModel):
    """Forma de `PushSubscription.toJSON()` del navegador."""

    endpoint: str
    keys: Keys


class UnsubscribeIn(BaseModel):
    endpoint: str


@router.get("/vapid-public-key")
def vapid_public_key(user: CurrentUser) -> dict[str, str]:
    key = get_settings().vapid_public_key
    if not key:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Web Push sin configurar (VAPID_PUBLIC_KEY)")
    return {"key": key}


@router.post("/subscribe", status_code=status.HTTP_204_NO_CONTENT)
def subscribe(body: SubscribeIn, db: Db, user: CurrentUser) -> Response:
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub is None:
        sub = PushSubscription(endpoint=body.endpoint)
        db.add(sub)
    sub.user_id = user.id
    sub.p256dh = body.keys.p256dh
    sub.auth = body.keys.auth
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/subscribe", status_code=status.HTTP_204_NO_CONTENT)
def unsubscribe(body: UnsubscribeIn, db: Db, user: CurrentUser) -> Response:
    db.execute(
        delete(PushSubscription).where(PushSubscription.user_id == user.id, PushSubscription.endpoint == body.endpoint)
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
