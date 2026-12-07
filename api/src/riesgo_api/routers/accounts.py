"""Cuentas MT5 del usuario. La contraseña es la de INVERSOR (solo lectura), se cifra con Fernet y nunca se devuelve."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..deps import CurrentUser, Db
from ..models import Account
from ..security import encrypt_secret

router = APIRouter(prefix="/accounts", tags=["cuentas"])


class AccountIn(BaseModel):
    login: int = Field(gt=0)
    server: str = Field(min_length=1, max_length=100)
    is_demo: bool
    investor_password: str = Field(min_length=1, max_length=200, repr=False)  # contraseña de INVERSOR
    broker: str = "exness"
    currency: str = "USD"


class AccountOut(BaseModel):
    id: int
    broker: str
    login: int
    server: str
    is_demo: bool
    currency: str
    sync_source: str
    last_sync_at: datetime | None
    has_password: bool


def _out(a: Account) -> AccountOut:
    return AccountOut(
        id=a.id,
        broker=a.broker,
        login=a.login,
        server=a.server,
        is_demo=a.is_demo,
        currency=a.currency,
        sync_source=a.sync_source,
        last_sync_at=a.last_sync_at,
        has_password=a.investor_password_enc is not None,
    )


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(body: AccountIn, db: Db, user: CurrentUser) -> AccountOut:
    acc = db.scalar(
        select(Account).where(Account.broker == body.broker, Account.server == body.server, Account.login == body.login)
    )
    if acc is not None and (acc.user_id != user.id or acc.investor_password_enc is not None):
        raise HTTPException(status.HTTP_409_CONFLICT, "Esa cuenta ya está registrada")
    if acc is None:  # si el puente ya la creó sin contraseña, solo se completa
        acc = Account(user_id=user.id, broker=body.broker, login=body.login, server=body.server)
        db.add(acc)
    acc.is_demo = body.is_demo
    acc.currency = body.currency
    acc.investor_password_enc = encrypt_secret(body.investor_password)
    db.commit()
    return _out(acc)


@router.get("", response_model=list[AccountOut])
def list_accounts(db: Db, user: CurrentUser) -> list[AccountOut]:
    rows = db.scalars(select(Account).where(Account.user_id == user.id).order_by(Account.id))
    return [_out(a) for a in rows]


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: int, db: Db, user: CurrentUser) -> Response:
    acc = db.get(Account, account_id)
    if acc is None or acc.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cuenta no encontrada")
    db.delete(acc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
