import sqlite3
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from riesgo_bridge import history
from riesgo_bridge.history import HistoryError, HistorySettings, Store

DT = np.dtype([("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8"), ("spread", "i4")])
T0 = datetime(2024, 1, 1, tzinfo=UTC)


class FakeMT5:
    TIMEFRAME_M1, TIMEFRAME_H1 = 1, 16385
    STEP = {1: 60, 16385: 3600}

    def __init__(self, point=0.01, ok=True, known=True):
        self.calls, self.point, self.ok, self.known = [], point, ok, known
        self.shutdown_called = False

    def initialize(self, **kw):
        self.calls.append(("initialize", kw))
        return self.ok

    def login(self, login, password=None, server=None):
        self.calls.append(("login", login, server))
        return self.ok

    def last_error(self):
        return (1, "falso")

    def symbol_info(self, symbol):
        return SimpleNamespace(point=self.point) if self.known else None

    def copy_rates_range(self, symbol, tf, a, b):
        step = self.STEP[tf]
        self.calls.append(("range", symbol, tf, a, b))
        first = int(a.timestamp())
        first += -first % step
        times = range(first, int(b.timestamp()) + 1, step)
        return np.array([(t, 100.0 + (t % 7), 105.0, 95.0, 101.0, 25) for t in times], dtype=DT)

    def shutdown(self):
        self.shutdown_called = True


def test_download_m1_stores_utc_ohlc_and_spread_in_price(tmp_path):
    store, mt5 = Store(tmp_path / "btc.sqlite3"), FakeMT5()
    now = T0 + timedelta(days=1)
    n = history.download(mt5, store, "M1", "BTCUSDm", "BTCUSD", T0, now=now)
    assert n == 1440  # la vela que abre en now − 60 s cierra justo en `now`
    db = sqlite3.connect(store.path)
    t, o, h, low, c, sp, src = db.execute(
        "SELECT t,open,high,low,close,spread,source FROM candles ORDER BY t"
    ).fetchone()
    assert t == int(T0.timestamp()) and (h, low, c) == (105.0, 95.0, 101.0) and sp == pytest.approx(0.25)
    db.close()
    assert src == "mt5"
    assert store.summary("candles_h1", "BTCUSD")["velas"] == 0  # H1 va en su propia tabla


def test_resume_downloads_only_new_candles_without_duplicates(tmp_path):
    store, mt5 = Store(tmp_path / "btc.sqlite3"), FakeMT5()
    first = history.download(mt5, store, "H1", "BTCUSDm", "BTCUSD", T0, now=T0 + timedelta(days=2))
    mt5.calls.clear()
    second = history.download(mt5, store, "H1", "BTCUSDm", "BTCUSD", T0, now=T0 + timedelta(days=3))
    assert first == 48 and second == 24
    assert store.summary("candles_h1", "BTCUSD")["velas"] == 72
    # la segunda petición empieza tras la última vela, no en el inicio
    assert mt5.calls[0][3] >= T0 + timedelta(days=2) - timedelta(hours=1)
    assert history.download(mt5, store, "H1", "BTCUSDm", "BTCUSD", T0, now=T0 + timedelta(days=3)) == 0


def test_server_offset_converted_to_utc(tmp_path):
    # con desfase +3 h la petición y los tiempos devueltos van en hora de servidor; se guardan en UTC
    store, mt5 = Store(tmp_path / "btc.sqlite3"), FakeMT5()
    history.download(mt5, store, "H1", "BTCUSDm", "BTCUSD", T0, now=T0 + timedelta(hours=5), offset_hours=3)
    assert store.summary("candles_h1", "BTCUSD")["desde"] == int(T0.timestamp())


def test_unknown_symbol_and_no_data(tmp_path):
    store = Store(tmp_path / "btc.sqlite3")
    with pytest.raises(HistoryError):
        history.download(FakeMT5(known=False), store, "M1", "BTCUSDm", "BTCUSD", T0, now=T0 + timedelta(days=1))
    mt5 = FakeMT5()
    mt5.copy_rates_range = lambda *a: None
    with pytest.raises(HistoryError):
        history.download(mt5, store, "M1", "BTCUSDm", "BTCUSD", T0, now=T0 + timedelta(days=1))


def test_main_flow_and_missing_credentials(tmp_path):
    cfg = HistorySettings(
        _env_file=None,
        mt5_login=123,
        mt5_server="Exness-Demo",
        mt5_password="inv",
        btc_sqlite_path=str(tmp_path / "b.sqlite3"),
        btc_history_from=(datetime.now(UTC) - timedelta(days=2)).date().isoformat(),
    )
    mt5 = FakeMT5()
    assert history.main(cfg, mt5) == 0 and mt5.shutdown_called
    store = Store(cfg.btc_sqlite_path)
    assert store.summary("candles", "BTCUSD")["velas"] > 1000 and store.summary("candles_h1", "BTCUSD")["velas"] > 24
    names = {c[0] for c in mt5.calls}
    assert names <= {"initialize", "login", "range"}
    bad = HistorySettings(_env_file=None, btc_sqlite_path=str(tmp_path / "x.sqlite3"))
    assert history.main(bad, FakeMT5()) == 2
    failing = FakeMT5(ok=False)
    assert history.main(cfg, failing) == 1 and failing.shutdown_called
