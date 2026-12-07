"""Tests portados de oro-ai (test_simulator.py, test_bars.py) para el código copiado."""

from datetime import UTC, datetime

import numpy as np
import pytest

from riesgo_core.backtest import bars, metrics, partitions, strategies
from riesgo_core.backtest import simulator as sim
from riesgo_core.backtest.simulator import Costs, Signal

FREE = Costs(spread=0.0, slippage=0.0, swap=0.0)
T0 = int(datetime(2024, 1, 9, 10, 0, tzinfo=UTC).timestamp())  # martes


def minutes(rows, t0=T0):
    return np.array([[t0 + 60 * i, *r] for i, r in enumerate(rows)], dtype=float)


def ts(*a):
    return datetime(*a, tzinfo=UTC).timestamp()


def test_long_hits_target_and_r_is_exact_without_costs():
    m = minutes([(100, 100.5, 99.5, 100), (100, 101, 99.8, 100.9), (101, 102.5, 100.5, 102)])
    trade = sim.run(m, [Signal(T0, 1, 1.0, 2.0)], FREE)[0]
    assert trade.reason == "objetivo" and trade.r == pytest.approx(2.0) and trade.entry_t == T0


def test_stop_wins_when_both_touched_in_same_minute():
    m = minutes([(100, 100, 100, 100), (100, 103, 98, 100)])
    trade = sim.run(m, [Signal(T0, 1, 1.0, 1.0)], FREE)[0]
    assert trade.reason == "stop" and trade.r == pytest.approx(-1.0)


def test_gap_through_stop_exits_at_open():
    m = minutes([(100, 100, 100, 100), (97, 97.5, 96.5, 97)])
    trade = sim.run(m, [Signal(T0, 1, 1.0, 5.0)], FREE)[0]
    assert trade.exit == pytest.approx(97) and trade.r == pytest.approx(-3.0)


def test_short_uses_ask_and_costs_reduce_r():
    m = minutes([(100, 100, 100, 100), (100, 100.2, 99.0, 99.2)])
    costs = Costs(spread=0.3, slippage=0.0, swap=0.0)
    trade = sim.run(m, [Signal(T0, -1, 1.0, 1.0)], costs)[0]
    assert trade.reason == "fin" and trade.exit == pytest.approx(99.5) and trade.r == pytest.approx(0.5)


def test_one_position_at_a_time_and_time_exit():
    m = minutes([(100, 100, 100, 100)] * 10)
    trades = sim.run(
        m,
        [Signal(T0, 1, 1.0, 1.0, max_minutes=3), Signal(T0 + 60, 1, 1.0, 1.0), Signal(T0 + 300, -1, 1.0, 1.0)],
        FREE,
    )
    assert [x.reason for x in trades] == ["tiempo", "fin"] and trades[0].exit_t == T0 + 120


def test_rollovers_wednesday_triple_and_weekend_free():
    def t(*a):
        return int(datetime(*a, tzinfo=UTC).timestamp())

    assert sim.rollovers(t(2024, 1, 9, 12), t(2024, 1, 10, 12)) == 1
    assert sim.rollovers(t(2024, 1, 10, 12), t(2024, 1, 11, 12)) == 3
    assert sim.rollovers(t(2024, 1, 12, 12), t(2024, 1, 15, 12)) == 1


def test_random_strategy_loses_about_the_costs():
    rng = np.random.default_rng(0)
    close = 2000 + np.cumsum(rng.normal(0, 0.3, 200_000))
    m = np.column_stack([T0 + 60 * np.arange(len(close)), close, close + 0.2, close - 0.2, close])
    frame = bars.resample(m, "15min")
    signals = strategies.random_entries(frame, 900, every=4)
    free = metrics.summary(sim.run(m, signals, FREE))
    paid = metrics.summary(sim.run(m, signals, Costs(spread=0.3, slippage=0.05, swap=0.0)))
    assert abs(free["r_medio"]) < 0.1
    assert paid["r_medio"] < free["r_medio"] - 0.05


def test_strategy_causality_check_detects_lookahead():
    data = minutes([(100 + i, 101 + i, 99 + i, 100 + i) for i in range(60)])
    strategies.assert_causal(strategies.random_entries, data, 40, frame_seconds=60, every=5)

    def cheat(b):
        return [Signal(int(b[i, 0]), 1 if b[min(i + 1, len(b) - 1), 4] > b[i, 4] else -1, 1, 1) for i in range(len(b))]

    with pytest.raises(AssertionError):
        strategies.assert_causal(cheat, data, 40)


def test_partitions_open_once(tmp_path):
    log = tmp_path / "aperturas.jsonl"
    assert partitions.open_partition("exploracion", log_path=log)[0].year == 2009
    with pytest.raises(partitions.PartitionError):
        partitions.open_partition("validacion", log_path=log)
    partitions.open_partition("validacion", "H1", log_path=log)
    with pytest.raises(partitions.PartitionError):
        partitions.open_partition("validacion", "H1", log_path=log)


def test_futures_carry_charges_longs_credits_shorts_and_rolls():
    flat = minutes([(100, 100, 100, 100)] * 2, t0=T0)
    later = minutes([(100, 100, 100, 100)], t0=T0 + 61 * 86400)
    m = np.vstack([flat, later])
    fut = Costs(spread=0.0, slippage=0.0, swap=0.01, swap_short=-0.01, roll=0.5)
    long_ = sim.run(m, [Signal(T0, 1, 10.0, np.inf)], fut)[0]
    short = sim.run(m, [Signal(T0, -1, 10.0, np.inf)], fut)[0]
    assert long_.nights == short.nights > 0
    assert long_.r == pytest.approx((-long_.nights * 0.01 * 100 - 0.5) / 10)
    assert short.r == pytest.approx((short.nights * 0.01 * 100 - 0.5) / 10)


def test_resample_15min_ohlc():
    data = np.array([[ts(2024, 1, 9, 10, m), 100 + m, 101 + m, 99 + m, 100.5 + m] for m in range(20)])
    out = bars.resample(data, "15min")
    assert out.shape == (2, 5)
    assert out[0].tolist() == [ts(2024, 1, 9, 10, 0), 100, 115, 99, 114.5]
    assert out[1].tolist() == [ts(2024, 1, 9, 10, 15), 115, 120, 114, 119.5]


def test_daily_bar_closes_at_new_york_17h():
    winter = np.array([[ts(2024, 1, 9, 21, 59), 1, 1, 1, 1], [ts(2024, 1, 9, 22, 0), 2, 2, 2, 2]])
    assert bars.resample(winter, "1d")[:, 0].tolist() == [ts(2024, 1, 8, 22), ts(2024, 1, 9, 22)]
    summer = np.array([[ts(2024, 7, 9, 20, 59), 1, 1, 1, 1], [ts(2024, 7, 9, 21, 0), 2, 2, 2, 2]])
    assert bars.resample(summer, "1d")[:, 0].tolist() == [ts(2024, 7, 8, 21), ts(2024, 7, 9, 21)]
