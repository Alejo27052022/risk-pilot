import numpy as np
import pytest

from riesgo_core.backtest import montecarlo as mc
from riesgo_core.backtest import partitions
from riesgo_core.backtest.rules import SymbolEvidence, check_symbol, decide_status


def test_all_winners_never_ruined():
    r = mc.ruin_simulation([1.0] * 5, [2.0] * 5, capital=20, horizon=50, n_paths=500)
    assert r.p_ruin == 0 and r.dd_p95 == 0


def test_all_losers_always_ruined():
    r = mc.ruin_simulation([-1.0] * 5, [2.0] * 5, capital=20, horizon=50, n_paths=500)
    assert r.p_ruin == 1
    # se detiene al caer por debajo de 2 USD de riesgo: pierde de 20 a 1 → caída 19
    assert r.dd_p95 == pytest.approx(19.0)


def test_short_horizon_all_losers_not_ruined_yet():
    # 3 pérdidas de 1: balance 17 siempre cubre el riesgo de 2
    assert mc.ruin_simulation([-1.0], [2.0], 20, 3, n_paths=100).p_ruin == 0


def test_capital_below_trade_risk_is_ruin_at_start():
    assert mc.ruin_simulation([5.0], [30.0], 20, 10, n_paths=100).p_ruin == 1


def test_deterministic_with_seed_and_monotonic_in_capital():
    rng = np.random.default_rng(1)
    pnl = rng.normal(0.0, 1.5, 200)
    risk = np.full(200, 2.0)
    a = mc.ruin_table(pnl, risk, 120, n_paths=2000)
    b = mc.ruin_table(pnl, risk, 120, n_paths=2000)
    assert a == b
    assert a[0].p_ruin >= a[1].p_ruin >= a[2].p_ruin
    assert [x.capital for x in a] == [20, 50, 100]
    assert mc.ruin_simulation(pnl, risk, 20, 120, n_paths=2000, seed=99) != a[0]


def test_invalid_inputs():
    with pytest.raises(ValueError):
        mc.ruin_simulation([], [], 20, 10)
    with pytest.raises(ValueError):
        mc.ruin_simulation([1], [1], 20, 0)


def test_trades_per_year():
    year = int(365.25 * 86400)
    assert mc.trades_per_year(300, 0, 3 * year) == 100
    assert mc.trades_per_year(1, 0, 0) == 4  # muestra mínima = 3 meses
    assert mc.trades_per_year(0, 0, 0) == 1


# ---- regla de habilitación (spec 003)
OK_V = {"operaciones": 200, "r_medio": 0.1, "p": 0.001, "neto_r": 20, "max_caida_r": 10}
OK_VC = {"operaciones": 200, "neto_r": 5}
OK_R = {"operaciones": 50, "r_medio": 0.05, "neto_r": 2.5}


def ev(**kw):
    base = {"validacion": OK_V, "validacion_caro": OK_VC, "reserva": OK_R}
    return SymbolEvidence(**(base | kw))


def test_rule_passes_with_all_criteria():
    assert check_symbol(ev(), k=3) is None
    assert decide_status({"XAUUSD": ev()}, 3)[0] == "habilitada"


@pytest.mark.parametrize(
    ("override", "fragment"),
    [
        ({"validacion": OK_V | {"operaciones": 149}}, "149 operaciones"),
        ({"validacion": OK_V | {"r_medio": 0.0}}, "R medio"),
        ({"validacion": OK_V | {"p": 0.02}}, "p 0.0200"),  # 0,05/3 = 0,0167
        ({"validacion_caro": OK_VC | {"neto_r": -1}}, "más caros"),
        ({"validacion": OK_V | {"max_caida_r": 20.5}}, "caída máxima"),
        ({"reserva": OK_R | {"r_medio": -0.01}}, "reserva"),
        ({"reserva": OK_R | {"neto_r": 0}}, "reserva"),
        ({"reserva": None}, "pendientes"),
    ],
)
def test_rule_failures(override, fragment):
    reason = check_symbol(ev(**override), k=3)
    assert reason and fragment in reason


def test_decide_defaults_to_observacion():
    assert decide_status({}, 1)[0] == "observacion"
    assert decide_status({"XAUUSD": ev()}, 1, hypothesis="")[0] == "observacion"
    status, reason = decide_status({"XAUUSD": ev(), "BTCUSD": None}, 1)
    assert status == "observacion" and reason.startswith("BTCUSD")
    assert decide_status({"XAUUSD": SymbolEvidence()}, 1)[0] == "observacion"


def test_parse_partitions_btc_unset_and_validation():
    assert partitions.parse_partitions(None) is None
    assert partitions.parse_partitions("") is None
    ok = {"exploracion": ["2018-01-01", "2021-01-01"], "validacion": ["2021-01-01", "2023-01-01"],
          "reserva": ["2023-01-01", "2100-01-01"]}  # fmt: skip
    assert partitions.parse_partitions(ok)["validacion"][0].year == 2021
    with pytest.raises(partitions.PartitionError):
        partitions.parse_partitions({"exploracion": ["2018-01-01", "2021-01-01"]})
    with pytest.raises(partitions.PartitionError):
        partitions.parse_partitions(ok | {"validacion": ["2020-06-01", "2023-01-01"]})
