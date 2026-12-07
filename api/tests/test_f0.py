import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from riesgo_api.models import ChecklistItem, RuleSet, Strategy, Symbol, User
from riesgo_api.rules import current_rule_set
from riesgo_api.security import decrypt_secret, encrypt_secret, hash_password
from riesgo_api.seed import seed_global, seed_user
from riesgo_core.config import RuleConfig


def _new_user(db, pw="clave-segura-123"):
    u = User(email=f"{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password(pw))
    db.add(u)
    db.flush()
    seed_global(db)
    seed_user(db, u.id)
    db.commit()
    return u


def test_seed_idempotente(db):
    u = _new_user(db)
    seed_global(db)
    seed_user(db, u.id)
    db.commit()
    assert {s.code for s in db.scalars(select(Symbol))} >= {"XAUUSD", "BTCUSD"}
    assert db.scalar(select(Symbol).where(Symbol.code == "XAUUSD")).contract_size == 100
    assert len(db.scalars(select(RuleSet).where(RuleSet.user_id == u.id)).all()) == 1
    assert len(db.scalars(select(ChecklistItem).where(ChecklistItem.user_id == u.id)).all()) == 5
    assert all(s.status == "observacion" for s in db.scalars(select(Strategy)))


def test_reglas_v1_validas_y_vigentes(db):
    u = _new_user(db)
    rs = current_rule_set(db, u.id, datetime.now(UTC) + timedelta(seconds=1))
    assert rs.version == 1 and len(rs.profiles) == 3
    assert RuleConfig.model_validate(rs.values) == RuleConfig()


def test_cifrado_inversor():
    tok = encrypt_secret("inversor-123")
    assert b"inversor" not in tok and decrypt_secret(tok) == "inversor-123"


def test_login_me_logout(client, db):
    u = _new_user(db)
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/login", json={"email": u.email, "password": "mala"}).status_code == 401
    r = client.post("/auth/login", json={"email": u.email, "password": "clave-segura-123"})
    assert r.status_code == 200
    assert client.get("/auth/me").json()["email"] == u.email
    assert client.get("/symbols").status_code == 200
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401


def test_health(client):
    assert client.get("/health").json() == {"ok": True, "db": True}
