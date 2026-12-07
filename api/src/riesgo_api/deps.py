from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import ApiToken, User
from .security import COOKIE, decode_session_token, hash_api_token

Db = Annotated[Session, Depends(get_db)]


def current_user(db: Db, token: Annotated[str | None, Cookie(alias=COOKIE)] = None) -> User:
    uid = decode_session_token(token) if token else None
    user = db.get(User, uid) if uid else None
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesión no válida")
    return user


def bridge_token(db: Db, authorization: Annotated[str | None, Header()] = None) -> ApiToken:
    raw = (authorization or "").removeprefix("Bearer ").strip()
    tok = db.scalar(select(ApiToken).where(ApiToken.token_hash == hash_api_token(raw))) if raw else None
    if not tok or tok.revoked_at or tok.scope != "bridge":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token no válido")
    tok.last_used_at = datetime.now(UTC)
    db.commit()
    return tok


CurrentUser = Annotated[User, Depends(current_user)]
