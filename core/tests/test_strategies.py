"""Fuentes de señal de F3: H7, H8, H9 y clásicas MT5. Velas sintéticas, sin red ni BD."""

import logging
from datetime import UTC, datetime, timedelta

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyClassifier

from riesgo_core import strategies
from riesgo_core.backtest import registry
from riesgo_core.backtest.registry import from_source
from riesgo_core.backtest.simulator import Signal as BtSignal
from riesgo_core.enums import Side
from riesgo_core.sources import SignalSource
from riesgo_core.strategies import classics, h9
from riesgo_core.strategies.channel import FRESH, H7, H8
from riesgo_core.strategies.h9 import H9Source

D0 = datetime(2025, 1, 6, tzinfo=UTC)  # lunes


def candles(n, step, start=D0, base=2000.0, vol=2.0, seed=3, symbol=None):
    """Caminata aleatoria OHLC con `n` velas de `step` segundos (inicio UTC en `time`)."""
    rng = np.random.default_rng(seed)
    close = base + np.cumsum(rng.normal(0, vol, n))
    open_ = np.r_[base, close[:-1]]
    high = np.maximum(open_, close) + rng.uniform(0, vol, n)
    low = np.minimum(open_, close) - rng.uniform(0, vol, n)
    df = pd.DataFrame(
        {
            "time": [start + timedelta(seconds=step * i) for i in range(n)],
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
        }
    )
    if symbol:
        df.attrs["symbol"] = symbol
    return df


def close_of(df, i, step):
    return df["time"].iloc[i] + timedelta(seconds=step)


def breakout_daily(n_flat, up=True, symbol="XAUUSD"):
    """n_flat velas diarias en rango 1995–2005 y una última que cierra fuera del canal."""
    df = candles(n_flat, 86400, vol=0.0)
    df["high"], df["low"] = 2005.0, 1995.0
    df["open"] = df["close"] = 2000.0
    last = {
        "time": df["time"].iloc[-1] + timedelta(days=1),
        "open": 2000.0,
        "high": 2012.0 if up else 2001.0,
        "low": 1999.0 if up else 1988.0,
        "close": 2010.0 if up else 1990.0,
    }
    df = pd.concat([df, pd.DataFrame([last])], ignore_index=True)
    df.attrs["symbol"] = symbol
    return df


# ------------------------------------------------------------------ protocolo
def test_all_sources_follow_protocol_and_declare_params():
    srcs = strategies.all_sources()
    assert all(isinstance(s, SignalSource) for s in srcs)
    keys = [s.key for s in srcs]
    assert len(keys) == len(set(keys)) and {"H7", "H8", "H9"} <= set(keys)
    assert len(keys) == 3 + 24 and all(len(k) <= 30 for k in keys)
    assert all(s.params for s in srcs)
    assert H7.symbols == H8.symbols == H9Source().symbols == ["XAUUSD"]
    assert set(classics.CLASSICS[0].symbols) == {"XAUUSD", "BTCUSD"}


# ------------------------------------------------------------------ H7 / H8
@pytest.mark.parametrize(("src", "n", "stop_atr", "hold"), [(H7, 20, 2.0, 20), (H8, 55, 3.0, 40)])
@pytest.mark.parametrize("up", [True, False])
def test_channel_breakout_signal(src, n, stop_atr, hold, up):
    df = breakout_daily(n + 30, up)
    now = close_of(df, len(df) - 1, 86400) + timedelta(minutes=5)
    [s] = src.generate(df, now)
    assert s.side == (Side.BUY if up else Side.SELL) and s.symbol == "XAUUSD" and s.strategy_key == src.key
    entry = 2010.0 if up else 1990.0
    assert s.entry == entry
    stop = abs(s.entry - s.sl)
    assert stop > 0 and abs(abs(s.tp - s.entry) - 4 * stop) < 1e-9  # objetivo 4 R
    assert (s.sl < s.entry < s.tp) if up else (s.tp < s.entry < s.sl)
    assert s.generated_at == close_of(df, len(df) - 1, 86400)
    assert s.expires_at == s.generated_at + timedelta(seconds=FRESH)
    assert s.context["max_minutes"] == hold * 1440
    assert stop == pytest.approx(stop_atr * _atr20(df))


def _atr20(df):
    from riesgo_core.backtest.strategies import atr

    b = np.column_stack([np.arange(len(df)), df[["open", "high", "low", "close"]].to_numpy()])
    return atr(b, 20)[-1]


def test_channel_stale_or_open_bar_or_inside_channel_emits_nothing():
    df = breakout_daily(50)
    last_close = close_of(df, len(df) - 1, 86400)
    assert H7.generate(df, last_close + timedelta(hours=7)) == []  # vencida (> 6 h)
    assert H7.generate(df, last_close - timedelta(hours=1)) == []  # la última vela aún no cierra: no entra
    flat = breakout_daily(50).iloc[:-1]
    assert H7.generate(flat, close_of(flat, len(flat) - 1, 86400) + timedelta(minutes=1)) == []
    assert H7.generate(df.iloc[:10], last_close) == []  # historia insuficiente


def test_channel_is_causal():
    df = breakout_daily(60)
    extra = candles(5, 86400, start=df["time"].iloc[-1] + timedelta(days=1), base=3000)
    now = close_of(df, len(df) - 1, 86400) + timedelta(minutes=1)
    ref = H7.generate(df, now)
    assert ref and H7.generate(pd.concat([df, extra], ignore_index=True), now) == ref  # el futuro no cuenta


def test_channel_backtest_signals_match_replay_of_source():
    df = candles(300, 86400, vol=12.0, seed=11)
    bars = np.column_stack([[int(t.timestamp()) for t in df["time"]], df[["open", "high", "low", "close"]].to_numpy()])
    native = H7.backtest_signals(bars, 86400)
    replay = from_source(H7, "XAUUSD", warmup=21, window=None).signals(bars, 86400)
    assert native and [(s.t, s.side) for s in native if s.t >= replay[0].t] == [(s.t, s.side) for s in replay]
    assert all(isinstance(s, BtSignal) and s.target == pytest.approx(4 * s.stop) for s in native)


# ------------------------------------------------------------------ H9
def _bundle(tmp_path, const, version="H9-v1"):
    x = np.random.default_rng(1).normal(size=(40, 18))
    model = DummyClassifier(strategy="constant", constant=const).fit(x, np.r_[np.zeros(20), np.ones(20)])
    path = tmp_path / "h9.joblib"
    joblib.dump({"model": model, "version": version}, path)
    return path


def _m15():
    return candles(400, 900, base=2500.0, vol=1.5, seed=9, symbol="XAUUSD")


def test_h9_buy_and_sell_from_probability(tmp_path):
    df = _m15()
    now = close_of(df, len(df) - 1, 900) + timedelta(seconds=30)
    for const, side in ((1, Side.BUY), (0, Side.SELL)):
        [s] = H9Source(_bundle(tmp_path, const)).generate(df, now)
        assert s.side == side and s.symbol == "XAUUSD" and s.strategy_key == "H9"
        stop, target = abs(s.entry - s.sl), abs(s.tp - s.entry)
        assert stop == pytest.approx(target) and stop > 0  # SL = TP = 1,5 ATR14
        assert s.expires_at == s.generated_at + timedelta(minutes=15)
        assert s.context["max_minutes"] == 60 and s.context["model_version"] == "H9-v1"
        assert s.entry == pytest.approx(df["close"].iloc[-1])


def test_h9_neutral_probability_emits_nothing(tmp_path):
    x = np.random.default_rng(1).normal(size=(40, 18))
    model = DummyClassifier(strategy="prior").fit(x, np.r_[np.zeros(20), np.ones(20)])
    path = tmp_path / "h9.joblib"
    joblib.dump({"model": model, "version": "H9-v1"}, path)
    df = _m15()
    assert H9Source(path).generate(df, close_of(df, len(df) - 1, 900)) == []  # p = 0,5: entre 0,45 y 0,55


def test_h9_without_model_does_not_fail_and_logs(tmp_path, caplog):
    df = _m15()
    now = close_of(df, len(df) - 1, 900)
    with caplog.at_level(logging.WARNING, logger="riesgo_core.strategies.h9"):
        assert H9Source(tmp_path / "no_existe.joblib").generate(df, now) == []
        assert H9Source(None).generate(df, now) == []
    assert "no hay modelo" in caplog.text


def test_h9_wrong_version_or_corrupt_file_emits_nothing(tmp_path, caplog):
    df = _m15()
    now = close_of(df, len(df) - 1, 900)
    with caplog.at_level(logging.WARNING, logger="riesgo_core.strategies.h9"):
        assert H9Source(_bundle(tmp_path, 1, version="H9-v2")).generate(df, now) == []
        bad = tmp_path / "malo.joblib"
        bad.write_bytes(b"no es joblib")
        assert H9Source(bad).generate(df, now) == []
    assert "H9-v2" in caplog.text and "no se pudo leer" in caplog.text


def test_h9_stale_candle_and_causality(tmp_path):
    src = H9Source(_bundle(tmp_path, 1))
    df = _m15()
    last_close = close_of(df, len(df) - 1, 900)
    assert src.generate(df, last_close + timedelta(minutes=20)) == []  # vela vieja
    k = 300
    now = close_of(df, k, 900)
    assert src.generate(df.iloc[: k + 1], now) == src.generate(df, now)  # velas futuras no cambian nada


def test_h9_features_are_causal():
    df = _m15()
    b = np.column_stack([[int(t.timestamp()) for t in df["time"]], df[["open", "high", "low", "close"]].to_numpy()])
    full, part = h9.build_features(b), h9.build_features(b[:250])
    assert np.allclose(full[:250], part, equal_nan=True)
    assert full.shape[1] == len(h9.NAMES) == 18


# ------------------------------------------------------------------ clásicas
@pytest.mark.parametrize(("symbol", "base", "vol"), [("XAUUSD", 2000.0, 3.0), ("BTCUSD", 60000.0, 250.0)])
def test_classics_signals_are_valid_and_causal(symbol, base, vol):
    df = candles(700, 3600, base=base, vol=vol, seed=21, symbol=symbol)
    emitted = {}
    for k in range(300, 700, 13):
        now = close_of(df, k, 3600) + timedelta(minutes=1)
        for src in classics.CLASSICS:
            sigs = src.generate(df.iloc[: k + 1], now)
            for s in sigs:
                emitted.setdefault(src.key, []).append(s)
                stop, target = abs(s.entry - s.sl), abs(s.tp - s.entry)
                assert s.symbol == symbol and s.strategy_key == src.key
                assert target == pytest.approx(stop * (1 if src.exit == "1R" else 2))
                assert (s.sl < s.entry < s.tp) if s.side == Side.BUY else (s.tp < s.entry < s.sl)
                assert s.expires_at == s.generated_at + timedelta(hours=1)
                # causal: añadir velas futuras al DataFrame no cambia lo emitido en `now`
                assert src.generate(df, now) == sigs
    assert len(emitted) >= 8  # la mayoría de los indicadores dispara alguna vez en 700 velas aleatorias


def test_classic_donchian_breakout_exact_prices():
    df = candles(300, 3600, vol=1.0, seed=2, symbol="XAUUSD")
    top = df["high"].iloc[-20:].max()
    df.loc[df.index[-1], ["high", "close"]] = top + 15
    now = close_of(df, len(df) - 1, 3600) + timedelta(minutes=2)
    a = classics.atr_series(df).iloc[-1]
    for exit_, mult in (("1R", 1.5), ("2R", 3.0)):
        [s] = next(c for c in classics.CLASSICS if c.key == f"CL_donchian_{exit_}").generate(df, now)
        assert s.side == Side.BUY and s.entry == pytest.approx(top + 15)
        assert s.sl == pytest.approx(s.entry - 1.5 * a) and s.tp == pytest.approx(s.entry + mult * a)


def test_classics_warmup_and_stale():
    df = candles(150, 3600, symbol="XAUUSD")
    now = close_of(df, 149, 3600)
    assert all(c.generate(df, now) == [] for c in classics.CLASSICS)  # < 210 velas: calentamiento
    long = candles(400, 3600, symbol="XAUUSD")
    assert all(c.generate(long, close_of(long, 399, 3600) + timedelta(hours=3)) == [] for c in classics.CLASSICS)


def test_classics_backtest_signals_match_replay_of_source():
    df = candles(420, 3600, base=2000.0, vol=3.0, seed=5)
    bars = np.column_stack([[int(t.timestamp()) for t in df["time"]], df[["open", "high", "low", "close"]].to_numpy()])
    src = next(c for c in classics.CLASSICS if c.key == "CL_donchian_2R")
    native = src.backtest_signals(bars, 3600)
    replay = from_source(src, "XAUUSD", warmup=215, window=None).signals(bars, 3600)
    assert replay and [(s.t, s.side) for s in native if s.t >= replay[0].t] == [(s.t, s.side) for s in replay]


# ------------------------------------------------------------------ registro de backtest
def test_registry_registers_real_sources_with_params_and_stays_injectable():
    registry.clear()
    registry.register_defaults()
    got = {s.key: s for s in registry.registered()}
    assert {"H7", "H8"} <= set(got) and "H9" not in got and len(got) == 26
    assert got["H7"].symbols == ("XAUUSD",) and got["H7"].timeframe == "D1"
    assert got["CL_rsi_1R"].symbols == ("XAUUSD", "BTCUSD") and got["CL_rsi_1R"].timeframe == "H1"
    assert all(s.params for s in got.values())
    assert got["CL_rsi_1R"].params != got["CL_rsi_2R"].params  # params_hash distinto por salida
    registry.clear()
    assert registry.registered() == []
