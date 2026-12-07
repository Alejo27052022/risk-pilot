"""Autenticación de un solo usuario (spec 009 P7): el registro solo se abre mientras no exista ninguna cuenta."""

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, text

from ..deps import CurrentUser, Db
from ..models import User
from ..security import COOKIE, create_session_token, hash_password, verify_password
from ..seed import seed_global, seed_user
from ..settings import get_settings

router = APIRouter(prefix="/auth", tags=["auth"])

MIN_PASSWORD = 12


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=MIN_PASSWORD, max_length=128)


class UserOut(BaseModel):
    id: int
    email: str


class SetupOut(BaseModel):
    registration_open: bool
    min_password: int = MIN_PASSWORD


def _set_session(response: Response, user: User) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE,
        create_session_token(user.id),
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        max_age=s.session_hours * 3600,
        path="/",
    )


def _registration_open(db: Db) -> bool:
    return not db.scalar(select(func.count()).select_from(User))


@router.get("/setup", response_model=SetupOut)
def setup(db: Db) -> SetupOut:
    return SetupOut(registration_open=_registration_open(db))


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, db: Db, response: Response) -> UserOut:
    # Candado de transacción: dos registros simultáneos no pueden crear dos usuarios.
    db.execute(text("select pg_advisory_xact_lock(4242001)"))
    if not _registration_open(db):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Ya existe una cuenta: la app es de un solo usuario. Inicia sesión."
        )
    user = User(email=body.email.lower(), password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    seed_global(db)
    seed_user(db, user.id)
    db.commit()
    _set_session(response, user)
    return UserOut(id=user.id, email=user.email)


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, db: Db, response: Response) -> UserOut:
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.is_active or not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Correo o contraseña incorrectos")
    _set_session(response, user)
    return UserOut(id=user.id, email=user.email)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut(id=user.id, email=user.email)
