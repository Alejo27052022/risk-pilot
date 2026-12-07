"""CLI de administración: riesgo-api create-user | seed | create-token."""

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from .db import session_factory
from .models import ApiToken, User
from .security import hash_password, new_api_token
from .seed import seed_global, seed_user


def _user(db, email: str) -> User:
    u = db.scalar(select(User).where(User.email == email.lower()))
    if not u:
        sys.exit(f"No existe el usuario {email}")
    return u


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="riesgo-api")
    sub = p.add_subparsers(dest="cmd", required=True)
    cu = sub.add_parser("create-user", help="Crea el usuario (contraseña por teclado o RIESGO_PASSWORD)")
    cu.add_argument("--email", required=True)
    sd = sub.add_parser("seed", help="Datos iniciales idempotentes")
    sd.add_argument("--email")
    ct = sub.add_parser("create-token", help="Token para el puente MT5 (se muestra una sola vez)")
    ct.add_argument("--email", required=True)
    ct.add_argument("--name", default="bridge")
    a = p.parse_args(argv)

    with session_factory()() as db:
        if a.cmd == "create-user":
            if db.scalar(select(User).where(User.email == a.email.lower())):
                sys.exit("El usuario ya existe")
            pw = os.environ.get("RIESGO_PASSWORD") or getpass.getpass("Contraseña (≥ 12): ")
            if len(pw) < 12:
                sys.exit("La contraseña debe tener al menos 12 caracteres")
            u = User(email=a.email.lower(), password_hash=hash_password(pw))
            db.add(u)
            db.flush()
            seed_global(db)
            seed_user(db, u.id)
            print(f"Usuario {u.email} creado con reglas v1 y checklist por defecto")
        elif a.cmd == "seed":
            seed_global(db)
            if a.email:
                seed_user(db, _user(db, a.email).id)
            print("Datos iniciales OK")
        elif a.cmd == "create-token":
            raw, h = new_api_token()
            db.add(ApiToken(user_id=_user(db, a.email).id, name=a.name, scope="bridge", token_hash=h))
            print("Guárdalo en .env como BRIDGE_TOKEN (no se volverá a mostrar):")
            print(raw)
        db.commit()


if __name__ == "__main__":
    main()
