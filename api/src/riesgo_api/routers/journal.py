import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from ..deps import CurrentUser, Db
from ..models import Account, JournalEntry
from ..stats import mistakes_ranking, position_summaries

router = APIRouter(prefix="/journal", tags=["diario"])

MAX_UPLOAD = 5 * 1024 * 1024
# firma del archivo → extensión; el tipo declarado también debe ser de esta lista
ALLOWED_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def uploads_dir() -> Path:
    """Carpeta de capturas: UPLOADS_DIR o data/uploads."""
    return Path(os.environ.get("UPLOADS_DIR") or "data/uploads")


def _sniff(head: bytes) -> str | None:
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


class JournalUpdate(BaseModel):
    reason: str | None = Field(default=None, max_length=5000)
    mistakes: list[str] | None = Field(default=None, max_length=20)
    notes: str | None = Field(default=None, max_length=10000)

    @field_validator("mistakes")
    @classmethod
    def _clean(cls, v):
        if v is None:
            return v
        out: dict[str, str] = {}
        for m in v:
            m = m.strip()
            if not m:
                raise ValueError("Una etiqueta de error está vacía")
            if len(m) > 40:
                raise ValueError("Cada error admite hasta 40 caracteres")
            out.setdefault(m.casefold(), m)
        return list(out.values())


class JournalOut(BaseModel):
    id: int
    account_id: int | None
    position_id: int | None
    plan_id: int | None
    symbol: str | None
    side: str | None
    pnl: float | None
    volume: float | None
    price_open: float | None
    price_close: float | None
    opened_at: datetime | None
    closed_at: datetime | None
    reason: str
    mistakes: list[str]
    notes: str
    has_screenshot: bool
    created_at: datetime
    updated_at: datetime


class JournalPage(BaseModel):
    total: int
    items: list[JournalOut]


class MistakeOut(BaseModel):
    mistake: str
    count: int


def _out(e: JournalEntry, summ: dict | None) -> JournalOut:
    s = summ or {}
    return JournalOut(
        id=e.id,
        account_id=e.account_id,
        position_id=e.position_id,
        plan_id=e.plan_id,
        symbol=s.get("symbol"),
        side=s.get("side"),
        pnl=s.get("pnl"),
        volume=s.get("volume"),
        price_open=s.get("price_open"),
        price_close=s.get("price_close"),
        opened_at=s.get("opened_at"),
        closed_at=s.get("closed_at"),
        reason=e.reason,
        mistakes=list(e.mistakes or []),
        notes=e.notes,
        has_screenshot=bool(e.screenshot_path),
        created_at=e.created_at,
        updated_at=e.updated_at,
    )


def _summaries(db: Db, entries: list[JournalEntry]) -> dict:
    return position_summaries(db, [(e.account_id, e.position_id) for e in entries if e.account_id and e.position_id])


def _own(db: Db, user: CurrentUser, entry_id: int) -> JournalEntry:
    e = db.get(JournalEntry, entry_id)
    if e is None or e.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entrada del diario no encontrada")
    return e


@router.get("", response_model=JournalPage)
def list_entries(
    db: Db,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    account_id: int | None = None,
):
    where = [JournalEntry.user_id == user.id]
    if account_id is not None:
        acc = db.get(Account, account_id)
        if acc is None or acc.user_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Cuenta no encontrada")
        where.append(JournalEntry.account_id == account_id)
    total = db.scalar(select(func.count()).select_from(JournalEntry).where(*where)) or 0
    entries = list(
        db.scalars(select(JournalEntry).where(*where).order_by(JournalEntry.id.desc()).limit(limit).offset(offset))
    )
    summ = _summaries(db, entries)
    return JournalPage(total=total, items=[_out(e, summ.get((e.account_id, e.position_id))) for e in entries])


@router.get("/mistakes", response_model=list[MistakeOut])
def mistakes(db: Db, user: CurrentUser, limit: Annotated[int, Query(ge=1, le=50)] = 10):
    rows = db.scalars(select(JournalEntry.mistakes).where(JournalEntry.user_id == user.id))
    return mistakes_ranking(rows, limit)


@router.get("/{entry_id}", response_model=JournalOut)
def get_entry(entry_id: int, db: Db, user: CurrentUser):
    e = _own(db, user, entry_id)
    return _out(e, _summaries(db, [e]).get((e.account_id, e.position_id)))


@router.put("/{entry_id}", response_model=JournalOut)
def update_entry(entry_id: int, body: JournalUpdate, db: Db, user: CurrentUser):
    e = _own(db, user, entry_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(e, k, v)
    db.commit()
    db.refresh(e)
    return _out(e, _summaries(db, [e]).get((e.account_id, e.position_id)))


@router.post("/{entry_id}/screenshot", response_model=JournalOut)
async def upload_screenshot(entry_id: int, file: UploadFile, db: Db, user: CurrentUser):
    e = _own(db, user, entry_id)
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Tipo de archivo no permitido (usa PNG, JPG o WebP)")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "La imagen supera 5 MB")
    ext = _sniff(data[:12])
    if ext is None or ext != ALLOWED_TYPES[file.content_type]:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "El archivo no es una imagen PNG, JPG o WebP válida")
    folder = uploads_dir()
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4()}.{ext}"
    (folder / name).write_bytes(data)
    old, e.screenshot_path = e.screenshot_path, name
    db.commit()
    if old:
        (folder / Path(old).name).unlink(missing_ok=True)
    db.refresh(e)
    return _out(e, _summaries(db, [e]).get((e.account_id, e.position_id)))


@router.get("/{entry_id}/screenshot")
def get_screenshot(entry_id: int, db: Db, user: CurrentUser):
    e = _own(db, user, entry_id)
    path = uploads_dir() / Path(e.screenshot_path or "").name
    if not e.screenshot_path or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sin captura")
    return FileResponse(path)
