"""F7 · Revisor IA: revisión de plan, resumen semanal e historial. Solo revisa disciplina y riesgo."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..ai_review import (
    AiCallError,
    AiUnavailableError,
    Reviewer,
    build_plan_context,
    make_reviewer,
    save_review,
    structure_plan_review,
    weekly_review_for_user,
)
from ..deps import CurrentUser, Db
from ..models import AiReview, TradePlanRow

router = APIRouter(prefix="/ai", tags=["revisor IA"])


def get_reviewer() -> Reviewer:
    """Dependencia sustituible en tests. Sin ANTHROPIC_API_KEY → 503."""
    try:
        return make_reviewer()
    except AiUnavailableError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from None


ReviewerDep = Annotated[Reviewer, Depends(get_reviewer)]


def _bad_gateway(e: AiCallError) -> HTTPException:
    return HTTPException(status.HTTP_502_BAD_GATEWAY, str(e))


class ReviewPlanIn(BaseModel):
    plan_id: int
    note: str | None = Field(default=None, max_length=1000)


class ReviewSummary(BaseModel):
    id: int
    kind: str
    ref_type: str | None
    ref_id: int | None
    model: str
    input_tokens: int | None
    output_tokens: int | None
    created_at: datetime
    verdict: str | None = None  # solo revisiones de plan; None en semanales


class ReviewDetail(ReviewSummary):
    input: dict
    output: str


class PlanReviewOut(BaseModel):
    id: int
    plan_id: int
    veredicto: str
    puntos_a_revisar: list[str]
    recordatorio_reglas: list[str]
    decision_motor: str
    model: str
    input_tokens: int | None
    output_tokens: int | None


class WeeklyOut(BaseModel):
    created: bool
    message: str
    review: ReviewDetail | None = None


@router.post("/review-plan", response_model=PlanReviewOut)
def review_plan(body: ReviewPlanIn, user: CurrentUser, db: Db, reviewer: ReviewerDep) -> PlanReviewOut:
    plan = db.get(TradePlanRow, body.plan_id)
    if not plan or plan.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan no encontrado")
    ctx = build_plan_context(db, user, plan, body.note)
    try:
        result = reviewer.review_plan(ctx)
    except AiCallError as e:
        raise _bad_gateway(e) from None
    row = save_review(db, user.id, "plan", result, ctx, ("trade_plan", plan.id))
    db.commit()
    out = structure_plan_review(result.text, plan.decision)
    return PlanReviewOut(
        id=row.id,
        plan_id=plan.id,
        decision_motor=plan.decision,
        model=row.model,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        **out,
    )


@router.post("/weekly", response_model=WeeklyOut)
def weekly(user: CurrentUser, db: Db, reviewer: ReviewerDep) -> WeeklyOut:
    try:
        row = weekly_review_for_user(db, reviewer, user.id)
    except AiCallError as e:
        raise _bad_gateway(e) from None
    if row is None:
        return WeeklyOut(created=False, message="No hay actividad en los últimos 7 días para resumir.")
    return WeeklyOut(
        created=True, message="Resumen semanal generado.", review=ReviewDetail.model_validate(row, from_attributes=True)
    )


@router.get("/reviews", response_model=list[ReviewSummary])
def list_reviews(
    user: CurrentUser,
    db: Db,
    kind: Literal["plan", "semanal"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ReviewSummary]:
    q = select(AiReview).where(AiReview.user_id == user.id)
    if kind:
        q = q.where(AiReview.kind == kind)
    rows = list(db.scalars(q.order_by(AiReview.created_at.desc(), AiReview.id.desc()).limit(limit)))
    plan_ids = {r.ref_id for r in rows if r.kind == "plan" and r.ref_type == "trade_plan" and r.ref_id}
    decisions = {
        i: d for i, d in db.execute(select(TradePlanRow.id, TradePlanRow.decision).where(TradePlanRow.id.in_(plan_ids)))
    }
    out = []
    for r in rows:
        item = ReviewSummary.model_validate(r, from_attributes=True)
        if r.kind == "plan":
            item.verdict = structure_plan_review(r.output, decisions.get(r.ref_id, ""))["veredicto"]
        out.append(item)
    return out


@router.get("/reviews/{review_id}", response_model=ReviewDetail)
def get_review(review_id: int, user: CurrentUser, db: Db) -> AiReview:
    row = db.get(AiReview, review_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Revisión no encontrada")
    return row
