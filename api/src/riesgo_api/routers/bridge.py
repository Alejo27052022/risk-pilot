"""POST /bridge/snapshot: recibe la instantánea de solo lectura del puente MT5 (token de ámbito `bridge`)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from riesgo_core.contracts import BrokerSnapshot

from ..deps import Db, bridge_token
from ..models import ApiToken
from ..sync import apply_snapshot

router = APIRouter(prefix="/bridge", tags=["puente MT5"])


class SnapshotOut(BaseModel):
    account_id: int
    positions: int
    orders: int
    deals_new: int
    day_status: str


@router.post("/snapshot", response_model=SnapshotOut)
def post_snapshot(body: BrokerSnapshot, db: Db, token: Annotated[ApiToken, Depends(bridge_token)]) -> dict:
    return apply_snapshot(db, token.user_id, body)
