"""Contraseñas (argon2), sesión (JWT en cookie httpOnly), cifrado de contraseñas de inversor (Fernet), tokens de API."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet

from .settings import get_settings

_ph = PasswordHasher()
COOKIE = "riesgo_session"


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(hashed: str, pw: str) -> bool:
    try:
        return _ph.verify(hashed, pw)
    except VerifyMismatchError:
        return False


def _secret() -> str:
    key = get_settings().secret_key
    if len(key) < 32:
        raise RuntimeError("SECRET_KEY ausente o corta (≥ 32 caracteres) en .env")
    return key


def create_session_token(user_id: int) -> str:
    now = datetime.now(UTC)
    exp = now + timedelta(hours=get_settings().session_hours)
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": exp}, _secret(), algorithm="HS256")


def decode_session_token(token: str) -> int | None:
    try:
        return int(jwt.decode(token, _secret(), algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def _fernet() -> Fernet:
    key = get_settings().fernet_key
    if not key:
        raise RuntimeError("FERNET_KEY ausente en .env")
    return Fernet(key.encode())


def encrypt_secret(plain: str) -> bytes:
    return _fernet().encrypt(plain.encode())


def decrypt_secret(token: bytes) -> str:
    return _fernet().decrypt(token).decode()


def new_api_token() -> tuple[str, str]:
    """Devuelve (token en claro para mostrar una vez, hash sha256 para guardar)."""
    raw = "rk_" + secrets.token_urlsafe(32)
    return raw, hash_api_token(raw)


def hash_api_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()
