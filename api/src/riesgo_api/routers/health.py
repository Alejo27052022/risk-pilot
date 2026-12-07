from fastapi import APIRouter
from sqlalchemy import text

from ..deps import Db

router = APIRouter(tags=["salud"])


@router.get("/health")
def health(db: Db) -> dict:
    db.execute(text("select 1"))
    return {"ok": True, "db": True}
