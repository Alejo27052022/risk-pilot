from datetime import UTC, datetime

import numpy as np
import pytest

from riesgo_core.backtest import registry
from riesgo_core.backtest.costs import SCENARIOS
from riesgo_core.backtest.registry import BacktestStrategy, from_source
from riesgo_core.backtest.runner import backtest
from riesgo_core.backtest.simulator import Signal
from riesgo_core.enums import Side, StrategyKind
from riesgo_core.types import Signal as AppSignal
from riesgo_core.types import SymbolSpec

BTC = SymbolSpec(code="BTCUSD", broker_code="BTCUSDm", contract_size=1, spread=40)
T0 = int(datetime(2022, 1, 3, 0, 0, tzinfo=UTC).timestamp())
TABLE = {
    "exploracion": (datetime(2022, 1, 1, tzinfo=UTC), datetime(2022, 1, 5, tzinfo=UTC)),
    "validacion": (datetime(2022, 1, 5, tzinfo=UTC), datetime(2022, 1, 8, tzinfo=UTC)),
}


def test_registry_empty_by_default_and_injectable():
    registry.clear()
    assert registry.registered() == []
    s = BacktestStrategy("T", ("BTCUSD",), "H1", lambda b, f: [])
    registry.register(s)
    assert registry.registered() == [s]
    registry.clear()
    with pytest.raises(ValueError):
        BacktestStrategy("T", ("BTCUSD",), "W1", lambda b, f: [])


def _minutes(days=6):
    n = days * 1440
    close = 40000 + np.cumsum(np.random.default_rng(5).normal(0, 15, n))
    return np.column_stack([T0 + 60 * np.arange(n), close, close + 10, close - 10, close])


def test_backtest_splits_by_partition_and_scenario():
    m = _minutes()

    def sigs(bars, fs):
        return [Signal(int(b[0]) + fs, 1, 100.0, 100.0) for b in bars[::4]]

    out = backtest(m, BacktestStrategy("T", ("BTCUSD",), "H1", sigs), BTC, TABLE, ["exploracion", "validacion"])
    assert set(out) == {(p, s) for p in ("exploracion", "validacion") for s in SCENARIOS}
    for (part, _), trades in out.items():
        a, b = (x.timestamp() for x in TABLE[part])
        assert trades and all(a <= t.signal.t < b for t in trades)
    caro = sum(t.r for t in out[("validacion", "exness_caro")])
    base = sum(t.r for t in out[("validacion", "exness")])
    assert caro < base  # la sensibilidad es más cara


class Fake:
    key, name, kind, symbols, timeframe = "F", "fake", StrategyKind.SWING, ["BTCUSD"], "H1"

    def generate(self, candles, now):
        assert candles["time"].iloc[-1].timestamp() + 3600 <= now.timestamp()  # solo velas cerradas
        if len(candles) % 5:
            return []
        c = float(candles["close"].iloc[-1])
        return [AppSignal(strategy_key="F", symbol="BTCUSD", side=Side.BUY, entry=c, sl=c - 100, tp=c + 200,
                          generated_at=now, context={"max_minutes": 120})]  # fmt: skip


def test_from_source_adapts_signals():
    m = _minutes()
    strat = from_source(Fake(), "BTCUSD", warmup=5)
    out = backtest(m, strat, BTC, TABLE, ["exploracion"], ["exness"])
    trades = out[("exploracion", "exness")]
    assert trades and trades[0].signal.stop == 100 and trades[0].signal.target == 200
    assert trades[0].signal.max_minutes == 120
