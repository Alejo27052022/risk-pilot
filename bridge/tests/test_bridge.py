"""Puente con un módulo MT5 falso (sin terminal ni red)."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace as NS

import pytest

from riesgo_bridge.main import backoff, run
from riesgo_bridge.reader import Mt5Error, ReadOnlyViolation, connect, read_snapshot, verify_read_only
from riesgo_bridge.settings import BridgeSettings

T = 1_800_000_000  # epoch de ejemplo


class FakeMt5:
    def __init__(self, trade_mode=0, trade_allowed=False, init_ok=True):
        self.trade_mode, self.trade_allowed, self.init_ok = trade_mode, trade_allowed, init_ok
        self.init_kwargs = None
        self.history_args = None
        self.calls: list[str] = []

    def initialize(self, **kw):
        self.init_kwargs = kw
        return self.init_ok

    def last_error(self):
        return (1, "fallo")

    def account_info(self):
        return NS(
            login=123, server="Exness-MT5Trial", trade_mode=self.trade_mode, trade_allowed=self.trade_allowed,
            balance=100.0, equity=99.0, currency="USD",
        )  # fmt: skip

    def positions_get(self):
        return [
            NS(ticket=1, symbol="XAUUSDm", type=0, volume=0.01, price_open=2000.0, sl=0.0, tp=2010.0, time=T,
               profit=-1.0, swap=0.0, magic=0, comment=""),
        ]  # fmt: skip

    def orders_get(self):
        return [
            NS(ticket=2, symbol="XAUUSDm", type=2, volume_current=0.01, price_open=1990.0, sl=1985.0, tp=0.0,
               time_expiration=0, time_setup=T),
            NS(ticket=3, symbol="BTCUSDm", type=5, volume_current=0.01, price_open=90000.0, sl=0.0, tp=0.0,
               time_expiration=T + 3600, time_setup=T),
        ]  # fmt: skip

    def history_deals_get(self, a, b):
        self.history_args = (a, b)
        base = {"symbol": "XAUUSDm", "volume": 0.01, "price": 2000.0, "commission": -0.1, "swap": 0.0, "fee": 0.0,
                "magic": 0, "position_id": 1}  # fmt: skip

        def mk(**kw):
            return NS(**(base | kw))

        return [
            mk(ticket=10, type=0, entry=0, profit=0.0, time=T),
            mk(ticket=11, type=1, entry=1, profit=-1.0, time=T + 60),
            mk(ticket=12, type=2, entry=0, profit=500.0, time=T + 70, symbol="", position_id=0),  # depósito
        ]

    def symbol_select(self, code, flag):
        self.calls.append(f"select:{code}")
        return True

    def symbol_info(self, code):
        if code == "NOEXISTE":
            return None
        return NS(trade_contract_size=100.0, spread=55, point=0.01, volume_min=0.01, volume_step=0.01, digits=3)


def _settings(**kw):
    return BridgeSettings(
        _env_file=None, bridge_token="tok", mt5_login=123, mt5_server="Srv", mt5_password="secreta-inversor",
        bridge_symbols="XAUUSDm,NOEXISTE", interval_seconds=1, state_file=kw.pop("state_file", "x.json"), **kw,
    )  # fmt: skip


def test_mapeo_a_snapshot():
    mt5 = FakeMt5()
    snap = read_snapshot(mt5, _settings(), None, now=datetime(2027, 1, 1, tzinfo=UTC))
    assert snap.login == 123 and snap.is_demo and snap.balance == 100.0
    p = snap.positions[0]
    assert p.side == "buy" and p.sl is None and p.tp == 2010.0 and p.opened_at.tzinfo is not None
    o1, o2 = snap.orders
    assert o1.type == "buy_limit" and o1.expiration is None and o1.tp is None
    assert o2.type == "sell_stop" and o2.expiration is not None
    assert [d.ticket for d in snap.deals] == [10, 11]  # el depósito (tipo 2) se ignora
    assert [d.entry for d in snap.deals] == ["in", "out"] and snap.deals[1].side == "sell"
    (s,) = snap.symbols  # NOEXISTE se omite
    assert s.broker_code == "XAUUSDm" and s.spread == pytest.approx(0.55) and s.contract_size == 100.0


def test_historial_desde_ultima_sincronizacion_con_solape():
    mt5 = FakeMt5()
    since = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
    read_snapshot(mt5, _settings(), since, now=datetime(2027, 1, 1, 13, tzinfo=UTC))
    assert mt5.history_args[0] == datetime(2027, 1, 1, 11, 55, tzinfo=UTC)


def test_connect_usa_credenciales_y_no_las_filtra():
    mt5 = FakeMt5()
    connect(mt5, _settings())
    assert mt5.init_kwargs["login"] == 123 and mt5.init_kwargs["password"] == "secreta-inversor"
    assert "secreta-inversor" not in repr(_settings())


def test_connect_falla_si_no_inicializa():
    with pytest.raises(Mt5Error):
        connect(FakeMt5(init_ok=False), _settings())


def test_rechaza_cuenta_real_con_permiso_de_trading():
    with pytest.raises(ReadOnlyViolation):
        verify_read_only(NS(trade_mode=2, trade_allowed=True))
    verify_read_only(NS(trade_mode=2, trade_allowed=False))  # real con inversor: solo lectura
    verify_read_only(NS(trade_mode=0, trade_allowed=True))  # demo: se tolera con aviso
    with pytest.raises(Mt5Error):
        verify_read_only(None)


def test_bucle_reintenta_y_guarda_ultima_sincronizacion(tmp_path):
    s = _settings(state_file=str(tmp_path / "state.json"))
    mt5 = FakeMt5()
    envios, esperas = [], []

    def push(snap, settings):
        envios.append(snap)
        if len(envios) == 1:
            raise RuntimeError("API caída")

    ok = run(s, mt5, push=push, sleep=esperas.append, max_cycles=3)
    assert ok == 2 and len(envios) == 3
    assert esperas == [2, 1]  # tras el fallo espera exponencial; luego el intervalo normal
    assert "last_sync" in json.loads((tmp_path / "state.json").read_text())


def test_espera_exponencial_con_tope():
    s = _settings()
    assert [backoff(n, s) for n in (1, 2, 3)] == [2, 4, 8]
    assert backoff(20, s) == s.max_backoff_seconds
