"""Tests del motor de riesgo (F1): calculadora, reglas, prioridades y versionado. Puro, sin BD."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from riesgo_core.config import CapitalProfile, RuleConfig
from riesgo_core.enums import DecisionStatus as S
from riesgo_core.enums import Side, StrategyKind
from riesgo_core.risk import (
    evaluate,
    floor_lot,
    is_viable,
    loosened_fields,
    max_lot,
    max_sl_distance,
    next_day_start,
    reward_per_lot,
    risk_per_lot,
)
from riesgo_core.types import AccountState, SymbolSpec, TradePlan

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)

XAU = SymbolSpec(code="XAUUSD", broker_code="XAUUSDm", contract_size=100, spread=0.55)
BTC = SymbolSpec(code="BTCUSD", broker_code="BTCUSDm", contract_size=1, spread=40)

# Escenario "bueno" por símbolo: balance 1000 (perfil "Más de 200", tope 3 % = 30 USD).
SCENARIOS = {
    "XAUUSD": SimpleNamespace(sym=XAU, entry=2000.0, sl_dist=2.0, tp_dist=5.0, lot=0.1),
    "BTCUSD": SimpleNamespace(sym=BTC, entry=60000.0, sl_dist=100.0, tp_dist=300.0, lot=0.2),
}


@pytest.fixture(params=list(SCENARIOS))
def sc(request):
    return SCENARIOS[request.param]


def mk_plan(sc, side=Side.BUY, **kw) -> TradePlan:
    sign = 1 if side == Side.BUY else -1
    base = {
        "symbol": sc.sym.code,
        "side": side,
        "entry": sc.entry,
        "sl": sc.entry - sign * sc.sl_dist,
        "tp": sc.entry + sign * sc.tp_dist,
        "lot": sc.lot,
        "checklist_ok": True,
    }
    return TradePlan(**(base | kw))


def mk_acct(balance=1000.0, **kw) -> AccountState:
    return AccountState(**({"balance": balance, "day_start_balance": balance} | kw))


def codes(d) -> list[str]:
    return [r.code for r in d.reasons]


def run(sc, plan=None, acct=None, cfg=None, **kw):
    return evaluate(plan or mk_plan(sc), acct or mk_acct(), sc.sym, cfg or RuleConfig(), NOW, **kw)


# ---------------------------------------------------------------- calculadora
def test_plan_bueno_permitido(sc):
    d = run(sc)
    assert d.status == S.PERMITIDO and d.reasons == []
    assert d.risk_pct <= 3 and d.rr_net >= 1.5


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_plan_bueno_ambos_lados(sc, side):
    assert run(sc, mk_plan(sc, side)).status == S.PERMITIDO


def test_formulas(sc):
    s = sc.sym
    assert risk_per_lot(sc.entry, sc.entry - sc.sl_dist, s) == pytest.approx((sc.sl_dist + s.spread) * s.contract_size)
    assert reward_per_lot(sc.entry, sc.entry + sc.tp_dist, s) == pytest.approx(
        (sc.tp_dist - s.spread) * s.contract_size
    )
    d = run(sc)
    rpl = (sc.sl_dist + s.spread) * s.contract_size
    assert d.risk_usd == pytest.approx(rpl * sc.lot, abs=1e-3)
    assert d.risk_pct == pytest.approx(rpl * sc.lot / 10, abs=1e-3)
    assert d.reward_usd == pytest.approx((sc.tp_dist - s.spread) * s.contract_size * sc.lot, abs=1e-3)
    assert d.rr_net == pytest.approx(d.reward_usd / d.risk_usd, abs=1e-3)


def test_formulas_con_comision(sc):
    s = sc.sym.model_copy(update={"commission_per_lot": 3.5})
    rpl = (sc.sl_dist + s.spread) * s.contract_size + 7
    rwl = (sc.tp_dist - s.spread) * s.contract_size - 7
    assert risk_per_lot(sc.entry, sc.entry - sc.sl_dist, s) == pytest.approx(rpl)
    assert reward_per_lot(sc.entry, sc.entry + sc.tp_dist, s) == pytest.approx(rwl)
    d = evaluate(mk_plan(sc), mk_acct(), s, RuleConfig(), NOW)
    assert d.risk_usd == pytest.approx(rpl * sc.lot, abs=1e-3)
    assert d.reward_usd == pytest.approx(rwl * sc.lot, abs=1e-3)
    assert d.rr_net == pytest.approx(rwl / rpl, abs=1e-3)
    # la comisión aumenta el riesgo y baja el lote máximo
    assert max_lot(1000, 3, sc.entry, sc.entry - sc.sl_dist, s) <= max_lot(
        1000, 3, sc.entry, sc.entry - sc.sl_dist, sc.sym
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0.29999, 0.29), (0.3, 0.3), (0.07, 0.07), (0.29, 0.29), (0.0099, 0.0), (0, 0.0), (-1, 0.0), (1.2345, 1.23)],
)
def test_floor_lot(value, expected):
    assert floor_lot(value, 0.01) == pytest.approx(expected, abs=1e-9)


def test_floor_lot_paso_distinto():
    assert floor_lot(0.34, 0.05) == pytest.approx(0.30)
    assert floor_lot(0.35, 0.05) == pytest.approx(0.35)


def test_lote_max_piso_al_paso(sc):
    d = run(sc, mk_plan(sc, lot=None))
    rpl = (sc.sl_dist + sc.sym.spread) * sc.sym.contract_size
    assert d.max_lot == pytest.approx(floor_lot(30 / rpl, 0.01))
    assert d.max_lot * rpl <= 30 + 1e-9 < (d.max_lot + 0.01) * rpl


def test_lot_none_usa_lote_max(sc):
    d = run(sc, mk_plan(sc, lot=None))
    assert d.lot == d.max_lot and d.lot > 0
    assert d.status == S.PERMITIDO and d.risk_pct <= 3 + 1e-9


def test_determinismo(sc):
    a = run(sc, mk_plan(sc, lot=None, checklist_ok=None))
    b = run(sc, mk_plan(sc, lot=None, checklist_ok=None))
    assert a == b


# ---------------------------------------------------------------- tabla del informe (§5)
@pytest.mark.parametrize("sym", [XAU, BTC])
def test_tabla_20_usd_no_viable(sym):
    assert not is_viable(20, 3, sym)
    assert is_viable(100, 3, sym)  # 100 USD sí es viable


def test_tabla_100_usd_distancia_maxima():
    assert max_sl_distance(100, 3, XAU) == pytest.approx(2.45)
    assert max_sl_distance(100, 3, BTC) == pytest.approx(260)
    assert is_viable(100, 3, XAU) and is_viable(100, 3, BTC)


def test_max_sl_distance_con_comision():
    s = XAU.model_copy(update={"commission_per_lot": 3.5})
    assert max_sl_distance(100, 3, s) == pytest.approx((3 - 0.07) / 1 - 0.55)


@pytest.mark.parametrize("sc_key", list(SCENARIOS))
def test_evaluate_20_usd_no_viable(sc_key):
    sc = SCENARIOS[sc_key]
    d = run(sc, mk_plan(sc, lot=None), mk_acct(20))
    assert d.status == S.NO_VIABLE
    assert "no_viable" in codes(d)
    assert d.lot is None


# ---------------------------------------------------------------- lado y SL
def test_compra_con_sl_arriba(sc):
    d = run(sc, mk_plan(sc, sl=sc.entry + sc.sl_dist))
    assert d.status == S.BLOQUEADO and "lado_equivocado" in codes(d)


def test_venta_con_sl_abajo(sc):
    d = run(sc, mk_plan(sc, Side.SELL, sl=sc.entry - sc.sl_dist))
    assert d.status == S.BLOQUEADO and "lado_equivocado" in codes(d)


def test_tp_del_lado_equivocado(sc):
    d = run(sc, mk_plan(sc, tp=sc.entry - sc.tp_dist))
    assert d.status == S.BLOQUEADO and "lado_equivocado" in codes(d)


def test_sl_dentro_del_spread(sc):
    d = run(sc, mk_plan(sc, sl=sc.entry - sc.sym.spread / 2))
    assert d.status == S.BLOQUEADO and "sl_dentro_spread" in codes(d)


# ---------------------------------------------------------------- reglas, una a una
def test_sin_sl(sc):
    d = run(sc, mk_plan(sc, sl=None))
    assert d.status == S.BLOQUEADO and "sin_sl" in codes(d)


def test_sin_sl_permitido_si_no_se_exige(sc):
    d = run(sc, mk_plan(sc, sl=None), cfg=RuleConfig(require_sl=False))
    assert "sin_sl" not in codes(d)


def test_riesgo_excedido_por_lote_grande(sc):
    d = run(sc, mk_plan(sc, lot=sc.lot * 2))
    assert d.status == S.BLOQUEADO and "riesgo_excedido" in codes(d)
    assert d.risk_pct > 3


def test_riesgo_excedido_por_tope_del_perfil(sc):
    prof = CapitalProfile(
        name="Prudente", min_balance=0, max_trades_day=2, max_risk_pct=1.0, allowed_kinds=list(StrategyKind)
    )
    cfg = RuleConfig(profiles=[prof])
    d = run(sc, cfg=cfg)  # ~2,5 % > 1 %
    assert "riesgo_excedido" in codes(d)
    assert run(sc, cfg=RuleConfig()).status == S.PERMITIDO


def test_riesgo_justo_en_el_tope_no_excede(sc):
    d = run(sc, mk_plan(sc, lot=None))
    assert "riesgo_excedido" not in codes(d)


def test_rr_insuficiente(sc):
    d = run(sc, mk_plan(sc, tp=sc.entry + sc.sl_dist))  # beneficio < riesgo
    assert d.status == S.BLOQUEADO and "rr_insuficiente" in codes(d)
    assert d.rr_net < 1.5


def test_max_operaciones_normal(sc):
    assert "max_operaciones" in codes(run(sc, acct=mk_acct(trades_today=2)))
    assert "max_operaciones" not in codes(run(sc, acct=mk_acct(trades_today=1)))


def test_max_operaciones_perfil_menos_de_50(sc):
    acct = mk_acct(40, trades_today=1)
    assert "max_operaciones" in codes(run(sc, mk_plan(sc, lot=None), acct))
    assert "max_operaciones" not in codes(run(sc, mk_plan(sc, lot=None), mk_acct(40, trades_today=0)))


def test_max_operaciones_short_mode(sc):
    acct = mk_acct(trades_today=1)
    assert "max_operaciones" in codes(run(sc, mk_plan(sc, short_mode=True), acct))
    assert "max_operaciones" not in codes(run(sc, mk_plan(sc, short_mode=False), acct))


def test_perdida_diaria_en_el_limite(sc):
    d = run(sc, acct=mk_acct(realized_pnl_today=-50.0))  # -5 % de 1000
    assert d.status == S.BLOQUEADO and "perdida_diaria" in codes(d)


def test_perdida_diaria_sin_alcanzar(sc):
    assert "perdida_diaria" not in codes(run(sc, acct=mk_acct(realized_pnl_today=-49.99)))


def test_perdida_diaria_usa_balance_inicial_del_dia(sc):
    acct = AccountState(balance=950, day_start_balance=1000, realized_pnl_today=-50)
    assert "perdida_diaria" in codes(run(sc, acct=acct))


def test_pausa_tras_perdida(sc):
    last = NOW - timedelta(minutes=10)
    d = run(sc, acct=mk_acct(last_loss_at=last))
    assert d.status == S.EN_PAUSA and "pausa_tras_perdida" in codes(d)
    assert d.paused_until == last + timedelta(minutes=30)


def test_pausa_terminada(sc):
    d = run(sc, acct=mk_acct(last_loss_at=NOW - timedelta(minutes=31)))
    assert "pausa_tras_perdida" not in codes(d)
    assert d.status == S.PERMITIDO and d.paused_until is None


def test_racha_perdedora(sc):
    assert "racha_perdedora" in codes(run(sc, acct=mk_acct(consecutive_losses=2)))
    assert "racha_perdedora" not in codes(run(sc, acct=mk_acct(consecutive_losses=1)))


def test_emocion_revancha_bloquea(sc):
    d = run(sc, mk_plan(sc, emotion_tags=["revancha"]))
    assert d.status == S.BLOQUEADO and "emocion" in codes(d)


def test_emocion_fomo_no_bloquea_por_defecto(sc):
    d = run(sc, mk_plan(sc, emotion_tags=["fomo"]))
    assert "emocion" not in codes(d) and d.status == S.PERMITIDO


def test_emocion_configurable(sc):
    cfg = RuleConfig(stop_day_emotion_tags=["revancha", "fomo"])
    assert "emocion" in codes(run(sc, mk_plan(sc, emotion_tags=["fomo"]), cfg=cfg))


def test_noticia_futura_en_pausa(sc):
    until = NOW + timedelta(minutes=45)
    d = run(sc, news_blocked_until=until)
    assert d.status == S.EN_PAUSA and "noticias" in codes(d)
    assert d.paused_until == until


def test_noticia_pasada_no_bloquea(sc):
    d = run(sc, news_blocked_until=NOW - timedelta(minutes=1))
    assert "noticias" not in codes(d) and d.status == S.PERMITIDO


def test_calendario_no_disponible_bloquea(sc):
    d = run(sc, news_available=False)
    assert d.status == S.BLOQUEADO and "noticias" in codes(d)
    assert d.paused_until is None


def test_calendario_no_disponible_sin_fail_closed(sc):
    d = run(sc, cfg=RuleConfig(news_fail_closed=False), news_available=False)
    assert "noticias" not in codes(d) and d.status == S.PERMITIDO


@pytest.mark.parametrize("ok", [None, False])
def test_checklist_incompleto(sc, ok):
    d = run(sc, mk_plan(sc, checklist_ok=ok))
    assert d.status == S.BLOQUEADO and "checklist_incompleto" in codes(d)


def test_checklist_no_exigido(sc):
    d = run(sc, mk_plan(sc, checklist_ok=None), cfg=RuleConfig(require_checklist=False))
    assert d.status == S.PERMITIDO


def test_estrategia_no_permitida_scalping_con_poco_capital(sc):
    d = run(sc, mk_plan(sc, lot=None, strategy_kind=StrategyKind.SCALPING), mk_acct(40))
    assert "estrategia_no_permitida" in codes(d)
    ok = run(sc, mk_plan(sc, lot=None, strategy_kind=StrategyKind.SCALPING), mk_acct(1000))
    assert "estrategia_no_permitida" not in codes(ok)


def test_lote_invalido(sc):
    d = run(sc, mk_plan(sc, lot=0.001))
    assert d.status == S.BLOQUEADO and "lote_invalido" in codes(d)


def test_sin_perfil(sc):
    d = run(sc, mk_plan(sc, lot=None), mk_acct(0))
    assert d.status == S.NO_VIABLE and "sin_perfil" in codes(d)


# ---------------------------------------------------------------- combinaciones y prioridad
def test_motivos_se_acumulan(sc):
    plan = mk_plan(sc, sl=None, checklist_ok=False, emotion_tags=["revancha"])
    acct = mk_acct(trades_today=2, consecutive_losses=2, realized_pnl_today=-60)
    d = run(sc, plan, acct)
    assert d.status == S.BLOQUEADO
    assert set(codes(d)) >= {
        "sin_sl",
        "checklist_incompleto",
        "emocion",
        "max_operaciones",
        "racha_perdedora",
        "perdida_diaria",
    }


def test_bloqueado_gana_a_en_pausa(sc):
    d = run(sc, mk_plan(sc, checklist_ok=False), mk_acct(last_loss_at=NOW - timedelta(minutes=5)))
    assert d.status == S.BLOQUEADO
    assert {"checklist_incompleto", "pausa_tras_perdida"} <= set(codes(d))
    assert d.paused_until is not None


def test_no_viable_gana_a_bloqueado(sc):
    d = run(sc, mk_plan(sc, lot=None, checklist_ok=False), mk_acct(20, last_loss_at=NOW - timedelta(minutes=5)))
    assert d.status == S.NO_VIABLE
    assert {"no_viable", "checklist_incompleto", "pausa_tras_perdida"} <= set(codes(d))


def test_paused_until_es_el_maximo_noticia_mayor(sc):
    loss = NOW - timedelta(minutes=20)  # hasta +10
    news = NOW + timedelta(minutes=50)
    d = run(sc, acct=mk_acct(last_loss_at=loss), news_blocked_until=news)
    assert d.status == S.EN_PAUSA and d.paused_until == news


def test_paused_until_es_el_maximo_perdida_mayor(sc):
    loss = NOW - timedelta(minutes=5)  # hasta +25
    news = NOW + timedelta(minutes=10)
    d = run(sc, acct=mk_acct(last_loss_at=loss), news_blocked_until=news)
    assert d.status == S.EN_PAUSA and d.paused_until == loss + timedelta(minutes=30)


# ---------------------------------------------------------------- loosened_fields
BASE = RuleConfig()


def prof(cfg: RuleConfig, idx: int, **kw) -> RuleConfig:
    ps = [p.model_copy(update=kw) if i == idx else p for i, p in enumerate(cfg.profiles)]
    return cfg.model_copy(update={"profiles": ps})


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (BASE, BASE),
        (BASE, BASE.model_copy(update={"max_risk_pct": 2.0})),
        (BASE, BASE.model_copy(update={"min_rr": 2.0})),
        (BASE, BASE.model_copy(update={"max_trades_day": 1})),
        (BASE, BASE.model_copy(update={"daily_loss_pct": 3.0})),
        (BASE.model_copy(update={"require_checklist": False}), BASE),
        (BASE.model_copy(update={"require_sl": False}), BASE),
        (BASE, BASE.model_copy(update={"pause_after_loss_min": 60})),
        (BASE, BASE.model_copy(update={"stop_day_emotion_tags": ["revancha", "fomo"]})),
        (BASE, BASE.model_copy(update={"news_impacts": ["high", "medium"]})),
        (BASE, prof(BASE, 1, max_risk_pct=2.0)),
        (BASE, prof(BASE, 2, max_trades_day=1)),
        (BASE, prof(BASE, 1, allowed_kinds=[StrategyKind.SWING])),
    ],
)
def test_endurecer_no_relaja(old, new):
    assert loosened_fields(old, new) == []


@pytest.mark.parametrize(
    ("new", "field"),
    [
        (BASE.model_copy(update={"max_trades_day": 3}), "max_trades_day"),
        (BASE.model_copy(update={"max_risk_pct": 4.0}), "max_risk_pct"),
        (BASE.model_copy(update={"daily_loss_pct": 8.0}), "daily_loss_pct"),
        (BASE.model_copy(update={"min_rr": 1.0}), "min_rr"),
        (BASE.model_copy(update={"require_sl": False}), "require_sl"),
        (BASE.model_copy(update={"require_checklist": False}), "require_checklist"),
        (BASE.model_copy(update={"news_fail_closed": False}), "news_fail_closed"),
        (BASE.model_copy(update={"loosen_next_day": False}), "loosen_next_day"),
        (BASE.model_copy(update={"pause_after_loss_min": 10}), "pause_after_loss_min"),
        (BASE.model_copy(update={"news_block_min": 30}), "news_block_min"),
        (BASE.model_copy(update={"stop_day_emotion_tags": []}), "stop_day_emotion_tags"),
        (BASE.model_copy(update={"news_impacts": []}), "news_impacts"),
        (BASE.model_copy(update={"timezone": "UTC"}), "timezone"),
        (prof(BASE, 0, max_risk_pct=5.0), "profiles.Menos de 50"),
        (prof(BASE, 0, max_trades_day=2), "profiles.Menos de 50"),
        (prof(BASE, 0, allowed_kinds=list(StrategyKind)), "profiles.Menos de 50"),
    ],
)
def test_relajar_incluye_el_campo(new, field):
    assert field in loosened_fields(BASE, new)


def test_cambiar_limites_de_perfiles_cuenta_como_relajar():
    ps = [p.model_copy(update={"name": p.name + " bis"}) for p in BASE.profiles]
    assert "profiles" in loosened_fields(BASE, BASE.model_copy(update={"profiles": ps}))
    ps2 = [BASE.profiles[0].model_copy(update={"max_balance": 60}), *BASE.profiles[1:]]
    assert "profiles" in loosened_fields(BASE, BASE.model_copy(update={"profiles": ps2}))


# ---------------------------------------------------------------- días
def test_next_day_start_guayaquil():
    got = next_day_start(datetime(2026, 12, 7, 23, 30, tzinfo=UTC), "America/Guayaquil")
    assert got == datetime(2026, 12, 8, 5, 0, tzinfo=UTC)


def test_next_day_start_antes_de_medianoche_local():
    got = next_day_start(datetime(2026, 12, 8, 4, 0, tzinfo=UTC), "America/Guayaquil")  # 23:00 local del 7
    assert got == datetime(2026, 12, 8, 5, 0, tzinfo=UTC)


def test_next_day_start_justo_en_medianoche_local():
    got = next_day_start(datetime(2026, 12, 8, 5, 0, tzinfo=UTC), "America/Guayaquil")
    assert got == datetime(2026, 12, 9, 5, 0, tzinfo=UTC)
