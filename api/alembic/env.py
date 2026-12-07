from alembic import context
from sqlalchemy import create_engine

from riesgo_api import models  # noqa: F401  registra las tablas
from riesgo_api.db import Base
from riesgo_api.settings import get_settings

url = context.config.attributes.get("url") or get_settings().database_url

with create_engine(url).connect() as conn:
    context.configure(connection=conn, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
