"""Historia de BTCUSDm desde MT5 hacia SQLite (F2). SOLO LECTURA: nunca envía ni modifica órdenes.

Descarga velas H1 y M1 (Bid; spread en precio) a `BTC_SQLITE_PATH`. Tablas `candles` (M1, mismo esquema que oro-ai
más la columna `spread`) y `candles_h1`; tiempo en segundos UTC. Reanudable: continúa tras la última vela guardada.
Solo velas cerradas. Ejecución en Windows con el terminal MT5 abierto: `python -m riesgo_bridge.history`.
Credenciales por MT5_LOGIN, MT5_SERVER, MT5_PASSWORD (contraseña de INVERSOR) y MT5_PATH opcional.
Solo usa initialize, login, symbol_info, copy_rates_range y shutdown de MetaTrader5.
"""

import logging
import sqlite3
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger("riesgo_bridge.history")

# nombre de marco -> (constante de MT5, tabla, segundos por vela, días por petición)
FRAMES = {
    "M1": ("TIMEFRAME_M1", "candles", 60, 10),
    "H1": ("TIMEFRAME_H1", "candles_h1", 3600, 180),
}


class HistoryError(Exception):
    pass


class HistorySettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mt5_login: int = 0
    mt5_server: str = ""
    mt5_password: str = ""
    mt5_path: str = ""
    btc_sqlite_path: str = "./data/btc.sqlite3"
    btc_history_from: str = "2017-01-01"  # primer día a pedir; el broker devuelve lo que tenga
    btc_broker_symbol: str = "BTCUSDm"
    btc_symbol: str = "BTCUSD"  # nombre canónico en la base
    mt5_server_utc_offset_hours: int = 0  # desfase de la hora de servidor respecto de UTC (Exness: 0)


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            for _, table, _, _ in FRAMES.values():
                db.execute(
                    f"CREATE TABLE IF NOT EXISTS {table} (symbol TEXT, t INTEGER, open REAL, high REAL, low REAL,"
                    " close REAL, spread REAL, source TEXT, PRIMARY KEY (symbol, t)) WITHOUT ROWID"
                )

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def last_t(self, table: str, symbol: str) -> int | None:
        db = self.connect()
        try:
            return db.execute(f"SELECT MAX(t) FROM {table} WHERE symbol=?", (symbol,)).fetchone()[0]
        finally:
            db.close()

    def add_rows(self, table: str, symbol: str, rows: list[tuple]) -> int:
        with self.connect() as db:  # commit al salir del bloque
            before = db.total_changes
            db.executemany(f"INSERT OR IGNORE INTO {table} VALUES (?,?,?,?,?,?,?,'mt5')", [(symbol, *r) for r in rows])
            return db.total_changes - before

    def summary(self, table: str, symbol: str) -> dict:
        db = self.connect()
        try:
            n, a, b = db.execute(f"SELECT COUNT(*), MIN(t), MAX(t) FROM {table} WHERE symbol=?", (symbol,)).fetchone()
        finally:
            db.close()
        return {"velas": n, "desde": a, "hasta": b}


def download(
    mt5,
    store: Store,
    frame: str,
    broker_symbol: str,
    symbol: str,
    start: datetime,
    now: datetime | None = None,
    offset_hours: int = 0,
    pause: float = 0.0,
) -> int:
    """Descarga el marco `frame` (M1 | H1) desde `start` o desde la última vela guardada. Devuelve velas nuevas."""
    const, table, step, span_days = FRAMES[frame]
    now = now or datetime.now(UTC)
    info = mt5.symbol_info(broker_symbol)
    if info is None:
        raise HistoryError(f"{broker_symbol}: símbolo no disponible (muéstralo en Observación del mercado)")
    point = float(info.point)
    shift = timedelta(hours=offset_hours)
    last = store.last_t(table, symbol)
    cursor = datetime.fromtimestamp(last + step, UTC) if last is not None else start
    limit = int(now.timestamp()) - step  # solo velas cerradas: abren a más tardar hace una vela
    total = 0
    while cursor.timestamp() <= limit:
        end = min(cursor + timedelta(days=span_days), now)
        rates = mt5.copy_rates_range(broker_symbol, getattr(mt5, const), cursor + shift, end + shift)
        if rates is None:
            raise HistoryError(f"{broker_symbol} {frame}: MT5 no devolvió datos ({mt5.last_error()})")
        rows = []
        for r in rates:
            t = int(r["time"]) - offset_hours * 3600
            if t <= limit and (last is None or t > last):
                rows.append(
                    (
                        t,
                        float(r["open"]),
                        float(r["high"]),
                        float(r["low"]),
                        float(r["close"]),
                        float(r["spread"]) * point,
                    )
                )
        if rows:
            total += store.add_rows(table, symbol, rows)
            last = max(last or 0, rows[-1][0])
        log.info("%s %s: hasta %s (%d velas nuevas)", symbol, frame, end.date(), len(rows))
        cursor = end + timedelta(seconds=1)
        if pause:
            time.sleep(pause)
    return total


def main(settings: HistorySettings | None = None, mt5=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    s = settings or HistorySettings()
    if not (s.mt5_login and s.mt5_server and s.mt5_password):
        log.error("Faltan MT5_LOGIN, MT5_SERVER o MT5_PASSWORD (contraseña de inversor)")
        return 2
    if mt5 is None:
        import MetaTrader5 as mt5  # noqa: PLC0415  (solo Windows)
    kwargs = {"path": s.mt5_path} if s.mt5_path else {}
    try:
        if not mt5.initialize(**kwargs):
            log.error("No se pudo iniciar MT5: %s", mt5.last_error())
            return 1
        if not mt5.login(s.mt5_login, password=s.mt5_password, server=s.mt5_server):
            log.error("Login MT5 rechazado: %s", mt5.last_error())
            return 1
        store = Store(s.btc_sqlite_path)
        start = datetime.fromisoformat(s.btc_history_from).replace(tzinfo=UTC)
        for frame in ("H1", "M1"):
            new = download(
                mt5, store, frame, s.btc_broker_symbol, s.btc_symbol, start, offset_hours=s.mt5_server_utc_offset_hours
            )
            log.info("%s: %d velas nuevas · %s", frame, new, store.summary(FRAMES[frame][1], s.btc_symbol))
        return 0
    except HistoryError as e:
        log.error("%s", e)
        return 1
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    sys.exit(main())
