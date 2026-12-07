"""Registro desde la pantalla: abierto solo mientras no exista ningún usuario (app de un solo usuario)."""

import pytest
from sqlalchemy import delete, func, select

from riesgo_api.models import ChecklistItem, RuleSet, User


@pytest.fixture
def sin_usuarios(db):
    db.execute(delete(User))  # en cascada: reglas, checklist, planes… de tests anteriores
    db.commit()
    yield
    db.execute(delete(User))
    db.commit()


def test_registro_crea_usuario_con_reglas_y_sesion(client, db, sin_usuarios):
    assert client.get("/auth/setup").json() == {"registration_open": True, "min_password": 12}
    r = client.post("/auth/register", json={"email": "Yo@Example.com", "password": "clave-segura-123"})
    assert r.status_code == 201 and r.json()["email"] == "yo@example.com"
    assert client.get("/auth/me").json()["email"] == "yo@example.com"  # sesión iniciada
    uid = r.json()["id"]
    assert db.scalar(select(func.count()).select_from(RuleSet).where(RuleSet.user_id == uid)) == 1
    assert db.scalar(select(func.count()).select_from(ChecklistItem).where(ChecklistItem.user_id == uid)) == 5
    assert "password" not in r.text and "hash" not in r.text


def test_registro_cerrado_si_ya_hay_usuario(client, sin_usuarios):
    assert (
        client.post("/auth/register", json={"email": "a@example.com", "password": "clave-segura-123"}).status_code
        == 201
    )
    assert client.get("/auth/setup").json()["registration_open"] is False
    r = client.post("/auth/register", json={"email": "b@example.com", "password": "clave-segura-123"})
    assert r.status_code == 403 and "un solo usuario" in r.json()["detail"]


def test_registro_valida_datos(client, sin_usuarios):
    assert client.post("/auth/register", json={"email": "a@example.com", "password": "corta"}).status_code == 422
    assert (
        client.post("/auth/register", json={"email": "no-es-correo", "password": "clave-segura-123"}).status_code == 422
    )
    assert client.get("/auth/setup").json()["registration_open"] is True


def test_login_tras_registro(client, sin_usuarios):
    client.post("/auth/register", json={"email": "a@example.com", "password": "clave-segura-123"})
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/login", json={"email": "a@example.com", "password": "mala-clave-000"}).status_code == 401
    assert (
        client.post("/auth/login", json={"email": "A@example.com", "password": "clave-segura-123"}).status_code == 200
    )
