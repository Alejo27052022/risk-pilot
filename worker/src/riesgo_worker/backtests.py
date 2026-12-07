"""F2: validación diaria de estrategias. Recorre el registro de estrategias backtesteables (las fuentes reales
llegan en F3; vacío = no hace nada). Velas de ORO_SQLITE_PATH / BTC_SQLITE_PATH en solo lectura."""

import logging

from pydantic_settings import BaseSettings, SettingsConfigDict

from riesgo_api import backtests as svc
from riesgo_api.db import session_factory
from riesgo_core.backtest import registry
from riesgo_core.backtest.partitions import PARTITIONS, PartitionError, parse_partitions

from .base import Job

log = logging.getLogger("riesgo_worker.backtests")


class BacktestSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    oro_sqlite_path: str = ""
    btc_sqlite_path: str = ""
    btc_partitions: str = ""  # JSON; sin valor por defecto: las decide el usuario
    backtest_open_guarded: bool = False  # abrir validación/reserva (una sola pasada) requiere autorización


def run_backtests(settings: BacktestSettings | None = None, strategies=None) -> None:
    strategies = registry.registered() if strategies is None else strategies
    if not strategies:
        log.info("backtests: no hay estrategias registradas")
        return
    cfg = settings or BacktestSettings()
    try:
        btc = parse_partitions(cfg.btc_partitions)
    except (PartitionError, ValueError, KeyError) as e:
        log.error("BTC_PARTITIONS inválido (%s); BTC se omite", e)
        btc = None
    if btc is None:
        log.info("backtests: particiones de BTC no definidas; BTC se omite")
    paths = {"XAUUSD": cfg.oro_sqlite_path, "BTCUSD": cfg.btc_sqlite_path}
    tables = {"XAUUSD": PARTITIONS, "BTCUSD": btc}
    with session_factory()() as db:
        out = svc.run_all(db, strategies, paths, tables, allow_guarded=cfg.backtest_open_guarded)
    for key, (status, reason) in out.items():
        log.info("backtests %s: %s (%s)", key, status, reason)


JOBS: list[Job] = [Job("backtests", run_backtests, cron={"hour": 3, "minute": 0})]
