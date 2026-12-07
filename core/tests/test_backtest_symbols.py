"""Simulador generalizado: XAUUSD y BTCUSD con spread, contrato, comisión y swap por símbolo; USD con lote fijo."""

from datetime import UTC, datetime

import numpy as np
import pytest

from riesgo_core.backtest import bars, metrics
from riesgo_core.backtest import simulator as sim
from riesgo_core.backtest.costs import costs_for
from riesgo_core.backtest.simulator import Costs, Signal
from riesgo_core.types import SymbolSpec

XAU = SymbolSpec(code="XAUUSD", broker_code="XAUUSDm", contract_size=100, spread=0.24)
BTC = SymbolSpec(code="BTCUSD", broker_code="BTCUSDm", contract_size=1, spread=40)
T0 = int(datetime(2024, 1, 9, 10, 0, tzinfo=UTC).timestamp())


def minutes(rows, t0=T0):
    return np.array([[t0 + 60 * i, *r] for i, r in enumerate(rows)], dtype=float)


def test_costs_per_symbol():
    cx, cb = costs_for(XAU), costs_for(BTC)
    assert (cx.spread, cx.contract, cx.nights, cx.swap_short) == (0.24, 100, "fx", 0.0)
    assert (cb.spread, cb.contract, cb.nights) == (40, 1, "diario")
    assert costs_for(XAU, "exness_caro").spread > cx.spread
    assert costs_for(SymbolSpec(**{**XAU.model_dump(), "commission_per_lot": 3.5})).commission == 7.0
    with pytest.raises(ValueError):
        costs_for(XAU, "inventado")


def test_xauusd_long_target_with_spread_and_slippage():
    m = minutes([(2000, 2000, 2000, 2000), (2000, 2004, 1999.5, 2003)])
    costs = Costs(spread=0.24, slippage=0.0, swap=0.0)
    trade = sim.run(m, [Signal(T0, 1, 2.0, 2.0)], costs)[0]
    # entra al ask 2000,24, objetivo 2002,24 → +2 USD/oz brutos = 1 R exacto (el spread ya está en la entrada)
    assert trade.entry == pytest.approx(2000.24) and trade.reason == "objetivo" and trade.r == pytest.approx(1.0)
    # 0,01 lote × 100 oz × 2 USD = 2 USD
    assert sim.trade_usd(trade, XAU, 0.01) == pytest.approx(2.0)
    assert sim.trade_risk_usd(trade, XAU, 0.01) == pytest.approx(2.0)


def test_btcusd_stop_with_spread_loses_more_than_1r():
    m = minutes([(60000, 60000, 60000, 60000), (60000, 60010, 59000, 59500)])
    costs = costs_for(BTC)  # spread 40, slippage 5
    trade = sim.run(m, [Signal(T0, 1, 500.0, 1000.0)], costs)[0]
    assert trade.reason == "stop"
    # entrada 60045; stop 59545; salida 59545 − 5 = 59540 → pérdida 505 = −1,01 R
    assert trade.r == pytest.approx(-505 / 500)
    assert sim.trade_usd(trade, BTC, 0.01) == pytest.approx(-5.05)  # 1 BTC/lote × 0,01 × 505


def test_btc_short_pays_ask_on_stop():
    m = minutes([(60000, 60000, 60000, 60000), (60000, 60500, 59990, 60400)])
    costs = Costs(spread=40, slippage=0.0, swap=0.0, contract=1)
    trade = sim.run(m, [Signal(T0, -1, 500.0, 2000.0)], costs)[0]
    # corto entra a 60000, stop 60500 se activa con ask = high + 40 ≥ 60500 → sale a 60500 (sin hueco)
    assert trade.reason == "stop" and trade.r == pytest.approx(-1.0)


def test_commission_scales_with_contract():
    m = minutes([(100, 100, 100, 100)] * 3)
    xau = Costs(spread=0, slippage=0, swap=0, commission=7.0, contract=100)
    btc = Costs(spread=0, slippage=0, swap=0, commission=7.0, contract=1)
    rx = sim.run(m, [Signal(T0, 1, 1.0, 5.0)], xau)[0].r
    rb = sim.run(m, [Signal(T0, 1, 1.0, 5.0)], btc)[0].r
    assert rx == pytest.approx(-0.07) and rb == pytest.approx(-7.0)


def test_crypto_pays_swap_every_night_fx_skips_weekend():
    def t(*a):
        return int(datetime(*a, tzinfo=UTC).timestamp())

    fri, mon = t(2024, 1, 12, 12), t(2024, 1, 15, 12)
    assert sim.rollovers(fri, mon, "fx") == 1
    assert sim.rollovers(fri, mon, "diario") == 3


def test_round_lot_floors_to_step_and_respects_minimum():
    assert sim.round_lot(0.019, XAU) == 0.01
    assert sim.round_lot(0.0, XAU) == 0.01
    assert sim.round_lot(0.07, XAU) == 0.07
    big = SymbolSpec(code="X", broker_code="X", contract_size=1, spread=0, lot_step=0.1, min_lot=0.1)
    assert sim.round_lot(0.25, big) == 0.2


def test_usd_summary_metrics():
    m = minutes([(100, 100, 100, 100), (100, 103, 99.5, 102)] * 1)
    costs = Costs(spread=0, slippage=0, swap=0, contract=1)
    wins = sim.run(m, [Signal(T0, 1, 1.0, 2.0)], costs)
    assert metrics.usd_summary([], XAU)["operaciones"] == 0
    s = metrics.usd_summary(wins, SymbolSpec(code="B", broker_code="B", contract_size=1, spread=0), 0.01)
    assert s["win_rate"] == 1.0 and s["neto_usd"] == pytest.approx(0.02) and s["racha_perdedora"] == 0
    assert s["factor_beneficio"] is None and s["lote"] == 0.01


def test_summary_has_spec_008_fields():
    rng = np.random.default_rng(3)
    close = 60000 + np.cumsum(rng.normal(0, 20, 20_000))
    m = np.column_stack([T0 + 60 * np.arange(len(close)), close, close + 10, close - 10, close])
    from riesgo_core.backtest.strategies import random_entries

    frame = bars.resample(m, "15min")
    trades = sim.run(m, random_entries(frame, 900, every=6), costs_for(BTC))
    ev = metrics.evaluate(trades, BTC)
    for key in ("operaciones", "acierto", "r_medio", "factor_beneficio", "max_caida_r", "racha_perdedora"):
        assert key in ev["r"]
    for key in ("win_rate", "expectativa_usd", "factor_beneficio", "max_caida_usd", "racha_perdedora"):
        assert key in ev["usd"]
    assert ev["r"]["operaciones"] == ev["usd"]["operaciones"] == len(trades) > 10


def test_daily_bars_utc_for_crypto():
    from zoneinfo import ZoneInfo

    data = np.array(
        [[datetime(2024, 1, 9, 23, 59, tzinfo=UTC).timestamp(), 1, 1, 1, 1],
         [datetime(2024, 1, 10, 0, 0, tzinfo=UTC).timestamp(), 2, 2, 2, 2]]
    )  # fmt: skip
    out = bars.resample(data, "1d", ZoneInfo("UTC"))
    assert out[:, 0].tolist() == [
        datetime(2024, 1, 9, tzinfo=UTC).timestamp(),
        datetime(2024, 1, 10, tzinfo=UTC).timestamp(),
    ]
