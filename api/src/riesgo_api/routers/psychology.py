from datetime import UTC, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from riesgo_core.enums import EmotionTag

from ..deps import CurrentUser, Db
from ..models import Account, AuditLog, ChecklistItem, DayState, Deal, EmotionLog, TradePlanRow
from ..rules import config_of, current_rule_set
from ..stats import PNL, day_start_utc, loss_streak

router = APIRouter(prefix="/psychology", tags=["psicología"])


# ---------------------------------------------------------------- checklist
class ChecklistIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    position: int | None = Field(default=None, ge=0, le=32000)
    required: bool = True
    active: bool = True


class ChecklistPatch(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=300)
    position: int | None = Field(default=None, ge=0, le=32000)
    required: bool | None = None
    active: bool | None = None


class ChecklistOut(BaseModel):
    id: int
    text: str
    position: int
    required: bool
    active: bool


def _item_dict(i: ChecklistItem) -> dict:
    return {"id": i.id, "text": i.text, "position": i.position, "required": i.required, "active": i.active}


def _own_item(db: Db, user: CurrentUser, item_id: int) -> ChecklistItem:
    item = db.get(ChecklistItem, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Elemento del checklist no encontrado")
    return item


def _audit(db: Db, user: CurrentUser, item_id: int, action: str, before: dict | None, after: dict | None) -> None:
    db.add(
        AuditLog(
            user_id=user.id,
            entity="checklist_item",
            entity_id=str(item_id),
            action=action,
            before=before,
            after=after,
        )
    )


@router.get("/checklist", response_model=list[ChecklistOut])
def list_checklist(db: Db, user: CurrentUser, include_inactive: bool = False):
    q = select(ChecklistItem).where(ChecklistItem.user_id == user.id)
    if not include_inactive:
        q = q.where(ChecklistItem.active)
    return [_item_dict(i) for i in db.scalars(q.order_by(ChecklistItem.position, ChecklistItem.id))]


@router.post("/checklist", response_model=ChecklistOut, status_code=status.HTTP_201_CREATED)
def create_item(body: ChecklistIn, db: Db, user: CurrentUser):
    pos = body.position
    if pos is None:
        pos = (db.scalar(select(func.max(ChecklistItem.position)).where(ChecklistItem.user_id == user.id)) or 0) + 1
    item = ChecklistItem(
        user_id=user.id, text=body.text.strip(), position=pos, required=body.required, active=body.active
    )
    db.add(item)
    db.flush()
    _audit(db, user, item.id, "create", None, _item_dict(item))
    db.commit()
    return _item_dict(item)


@router.put("/checklist/{item_id}", response_model=ChecklistOut)
def update_item(item_id: int, body: ChecklistPatch, db: Db, user: CurrentUser):
    item = _own_item(db, user, item_id)
    before = _item_dict(item)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(item, k, v.strip() if k == "text" else v)
    after = _item_dict(item)
    if after != before:
        _audit(db, user, item.id, "update", before, after)
    db.commit()
    return after


@router.delete("/checklist/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, db: Db, user: CurrentUser):
    """Desactiva (no borra) para no romper respuestas de planes anteriores."""
    item = _own_item(db, user, item_id)
    if item.active:
        before = _item_dict(item)
        item.active = False
        _audit(db, user, item.id, "delete", before, _item_dict(item))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- emociones
class EmotionIn(BaseModel):
    score: int = Field(ge=1, le=5)
    tags: list[EmotionTag] = []
    plan_id: int | None = None


class EmotionOut(BaseModel):
    id: int
    score: int
    tags: list[str]
    plan_id: int | None
    created_at: datetime


def _emotion_out(e: EmotionLog) -> EmotionOut:
    return EmotionOut(id=e.id, score=e.score, tags=list(e.tags or []), plan_id=e.plan_id, created_at=e.created_at)


@router.post("/emotions", response_model=EmotionOut, status_code=status.HTTP_201_CREATED)
def log_emotion(body: EmotionIn, db: Db, user: CurrentUser):
    if body.plan_id is not None:
        plan = db.get(TradePlanRow, body.plan_id)
        if plan is None or plan.user_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan no encontrado")
    tags = list(dict.fromkeys(t.value for t in body.tags))
    e = EmotionLog(user_id=user.id, plan_id=body.plan_id, score=body.score, tags=tags)
    db.add(e)
    db.commit()
    db.refresh(e)
    return _emotion_out(e)


@router.get("/emotions", response_model=list[EmotionOut])
def list_emotions(
    db: Db,
    user: CurrentUser,
    desde: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
):
    q = select(EmotionLog).where(EmotionLog.user_id == user.id)
    if desde is not None:
        q = q.where(EmotionLog.created_at >= desde)
    return [
        _emotion_out(e) for e in db.scalars(q.order_by(EmotionLog.created_at.desc(), EmotionLog.id.desc()).limit(limit))
    ]


# ---------------------------------------------------------------- parar el día
class StopReason(BaseModel):
    code: str
    message: str


class StopDayOut(BaseModel):
    stop: bool
    reasons: list[StopReason]
    consecutive_losses: int
    threshold: int


@router.get("/stop-day", response_model=StopDayOut)
def stop_day(db: Db, user: CurrentUser):
    now = datetime.now(UTC)
    rs = current_rule_set(db, user.id, now)
    if rs is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Sin reglas vigentes: ejecuta `riesgo-api seed`")
    cfg = config_of(rs)
    start = day_start_utc(now, cfg.timezone)
    today = now.astimezone(ZoneInfo(cfg.timezone)).date()
    reasons: list[StopReason] = []

    watch = set(cfg.stop_day_emotion_tags)
    seen: list[str] = []
    for tags in db.scalars(
        select(EmotionLog.tags).where(EmotionLog.user_id == user.id, EmotionLog.created_at >= start)
    ):
        seen += [t for t in (tags or []) if t in watch and t not in seen]
    for t in seen:
        reasons.append(StopReason(code="emocion", message=f"Registraste «{t}» hoy: se recomienda parar el día"))

    streak = 0
    for acc in db.scalars(select(Account).where(Account.user_id == user.id)):
        ds = db.scalar(select(DayState).where(DayState.account_id == acc.id, DayState.day == today))
        if ds is not None:
            s = ds.consecutive_losses
        else:
            pnls = [
                float(p)
                for p in db.scalars(
                    select(PNL)
                    .where(Deal.account_id == acc.id, Deal.entry != "in", Deal.executed_at >= start)
                    .order_by(Deal.executed_at, Deal.id)
                )
            ]
            s = loss_streak(pnls)
        streak = max(streak, s)
    if streak >= cfg.stop_day_consecutive_losses:
        reasons.append(
            StopReason(
                code="perdidas_consecutivas",
                message=(
                    f"{streak} pérdidas seguidas (límite {cfg.stop_day_consecutive_losses}): se recomienda parar el día"
                ),
            )
        )
    return StopDayOut(
        stop=bool(reasons), reasons=reasons, consecutive_losses=streak, threshold=cfg.stop_day_consecutive_losses
    )
