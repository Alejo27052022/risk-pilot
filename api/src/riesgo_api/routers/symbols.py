from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..deps import CurrentUser, Db
from ..models import AuditLog, Symbol

router = APIRouter(prefix="/symbols", tags=["símbolos"])


class SymbolOut(BaseModel):
    code: str
    broker_code: str
    contract_size: Decimal
    spread: Decimal
    commission_per_lot: Decimal
    min_lot: Decimal
    lot_step: Decimal
    digits: int
    source: str


class SymbolIn(BaseModel):
    broker_code: str | None = None
    contract_size: Decimal | None = Field(default=None, gt=0)
    spread: Decimal | None = Field(default=None, ge=0)
    commission_per_lot: Decimal | None = Field(default=None, ge=0)
    min_lot: Decimal | None = Field(default=None, gt=0)
    lot_step: Decimal | None = Field(default=None, gt=0)
    digits: int | None = Field(default=None, ge=0, le=8)


def get_symbol_row(db: Db, code: str) -> Symbol:
    sym = db.scalar(select(Symbol).where(Symbol.code == code.upper()))
    if not sym:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Símbolo {code} no existe")
    return sym


@router.get("", response_model=list[SymbolOut])
def list_symbols(db: Db, _: CurrentUser) -> list[Symbol]:
    return list(db.scalars(select(Symbol).order_by(Symbol.code)))


@router.get("/{code}", response_model=SymbolOut)
def get_symbol(code: str, db: Db, _: CurrentUser) -> Symbol:
    return get_symbol_row(db, code)


@router.put("/{code}", response_model=SymbolOut)
def put_symbol(code: str, body: SymbolIn, db: Db, user: CurrentUser) -> Symbol:
    sym = get_symbol_row(db, code)
    before = SymbolOut.model_validate(sym, from_attributes=True).model_dump(mode="json")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(sym, k, v)
    sym.source = "manual"
    db.flush()
    after = SymbolOut.model_validate(sym, from_attributes=True).model_dump(mode="json")
    db.add(AuditLog(user_id=user.id, entity="symbols", entity_id=sym.code, action="editar", before=before, after=after))
    db.commit()
    return sym
