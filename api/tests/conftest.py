"""Tests de API contra Postgres real (TEST_DATABASE_URL). Sin BD disponible se omiten."""

import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

URL = os.environ.get("TEST_DATABASE_URL")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ensure_db(url: str) -> bool:
    u = make_url(url)
    try:
        with create_engine(u.set(database="postgres"), isolation_level="AUTOCOMMIT").connect() as c:
            if not c.scalar(text("select 1 from pg_database where datname=:d"), {"d": u.database}):
                c.execute(text(f'create database "{u.database}"'))
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def db_url():
    if not URL or not _ensure_db(URL):
        pytest.skip("TEST_DATABASE_URL no disponible (docker compose up -d db)")
    os.environ["DATABASE_URL"] = URL
    os.environ.setdefault("SECRET_KEY", "x" * 40)
    os.environ.setdefault("FERNET_KEY", "ZmDfcTF7_60GrrY167zsiPd67pEvs0aGOv2oasOM1Pg=")
    from riesgo_api.db import get_engine
    from riesgo_api.settings import get_settings

    get_settings.cache_clear()
    get_engine.cache_clear()
    cfg = Config(os.path.join(HERE, "alembic.ini"))
    cfg.attributes["url"] = URL
    with create_engine(URL).begin() as c:
        c.execute(text("drop schema public cascade; create schema public"))
    command.upgrade(cfg, "head")
    return URL


@pytest.fixture
def db(db_url):
    from riesgo_api.db import session_factory

    with session_factory(db_url)() as s:
        yield s
        s.rollback()


@pytest.fixture
def client(db_url):
    from fastapi.testclient import TestClient

    from riesgo_api.main import create_app

    return TestClient(create_app())
