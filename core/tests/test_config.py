import pytest
from pydantic import ValidationError

from riesgo_core.config import CapitalProfile, RuleConfig
from riesgo_core.contracts import BrokerSnapshot
from riesgo_core.enums import StrategyKind


def test_defaults_spec_008():
    c = RuleConfig()
    assert (c.max_trades_day, c.daily_loss_pct, c.max_risk_pct, c.min_rr) == (2, 5.0, 3.0, 1.5)
    assert c.require_sl and c.pause_after_loss_min == 30 and c.news_block_min == 60


def test_profile_for_balance():
    c = RuleConfig()
    assert c.profile_for(20).max_trades_day == 1
    assert StrategyKind.SCALPING not in c.profile_for(49.99).allowed_kinds
    assert c.profile_for(50).name == "50 a 200"
    assert c.profile_for(10_000).name == "Más de 200"


def test_config_roundtrip_json():
    c = RuleConfig()
    assert RuleConfig.model_validate(c.model_dump(mode="json")) == c


def test_profile_rango_invalido():
    with pytest.raises(ValidationError):
        CapitalProfile(name="x", min_balance=100, max_balance=50, max_trades_day=1, max_risk_pct=1, allowed_kinds=[])


def test_riesgo_negativo_rechazado():
    with pytest.raises(ValidationError):
        RuleConfig(max_risk_pct=0)


def test_snapshot_minimo():
    s = BrokerSnapshot(
        login=1, server="Exness-MT5Trial11", is_demo=True, taken_at="2026-12-07T00:00:00Z", balance=100, equity=100
    )
    assert s.positions == [] and s.deals == []
