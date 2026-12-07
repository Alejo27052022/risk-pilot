"""F3: generador de recomendaciones y GET /recommendations contra Postgres real (velas y fuentes sintéticas)."""

import uuid
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy import delete, select

from riesgo_api import recommend as svc
from riesgo_api.backtests import params_hash
from riesgo_api.models import (
    Account,
    Backtest,
    BalanceSnapshot,
    NewsEvent,
    Recommendation,
    RuleSet,
    SignalRow,
    Strategy,
    Symbol,
    User,
)
from riesgo_api.routers.risk import news_context
from riesgo_api.security import hash_password
from riesgo_api.seed import seed_global, seed_user
from riesgo_core.backtest import registry
from riesgo_core.config import RuleConfig
from riesgo_core.enums import Side, StrategyKind
from riesgo_core.types import Signal

PW = "clave-segura-123"
NOW = datetime(2026, 12, 2, 10, 5, tzinfo=UTC)  # miércoles
CLOSE = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)  # cierre de la última vela H1


class FakeSource:
    """Fuente H1 de prueba: emite siempre una compra de oro en el cierre de la última vela."""

    kind = StrategyKind.INTRADIA
    symbols = ["XAUUSD"]
    timeframe = "H1"
    name = "Falsa"
    fresh_seconds = 3600
    lookback_bars = 5
    params = {"t": 1}

    def __init__(self, key="H7", expires=timedelta(hours=1), sl=1995.0, tp=2012.0):
        self.key, self.expires, self.sl, self.tp = key, expires, sl, tp
        self.calls = 0

    def generate(self, candles, now):
        self.calls += 1
        return [
            Signal(
                strategy_key=self.key,
                symbol="XAUUSD",
                side=Side.BUY,
                entry=2000.0,
                sl=self.sl,
                tp=self.tp,
                generated_at=CLOSE,
                expires_at=CLOSE + self.expires,
            )
        ]


def minutes(end=CLOSE, n=600, price=2000.0):
    """n velas de 1 minuto que terminan justo antes de `end`."""
    t0 = int(end.timestamp()) - 60 * n
    t = t0 + 60 * np.arange(n)
    return np.column_stack([t, np.full(n, price), np.full(n, price + 0.2), np.full(n, price - 0.2), np.full(n, price)])


def loader(m=None):
    data = minutes() if m is None else m
    return lambda symbol, start, end: data[(data[:, 0] >= start.timestamp()) & (data[:, 0] < end.timestamp())]


def _user(db, balance=None):
    u = User(email=f"{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password(PW))
    db.add(u)
    db.flush()
    seed_global(db)
    seed_user(db, u.id)
    for rs in db.scalars(select(RuleSet).where(RuleSet.user_id == u.id)):
        rs.effective_from = datetime(2020, 1, 1, tzinfo=UTC)  # vigente también en el NOW fijo de los tests
    if balance:
        acc = Account(user_id=u.id, login=int(uuid.uuid4().int % 10**9), server="Demo", is_demo=True)
        db.add(acc)
        db.flush()
        db.add(BalanceSnapshot(account_id=acc.id, taken_at=NOW, balance=balance, equity=balance))
    db.commit()
    return u


def _set_status(db, key, status):
    row = db.scalar(select(Strategy).where(Strategy.key == key))
    row.status = status
    db.commit()
    return row


@pytest.fixture
def clean(db):
    def wipe():
        db.rollback()
        db.execute(delete(Recommendation))
        db.execute(delete(SignalRow))
        db.execute(delete(NewsEvent))
        db.execute(delete(Backtest))
        db.commit()
        seed_global(db)
        for s in db.scalars(select(Strategy)):
            s.status = "observacion"
        db.commit()

    wipe()
    db.add(NewsEvent(event_at=NOW + timedelta(days=2), currency="EUR", impact="low", title="x", fetched_at=NOW))
    db.commit()  # calendario disponible y sin noticias cercanas
    yield db
    wipe()


def _run(db, user, source=None, now=NOW, balance=100.0, load=None):
    return svc.generate_all(
        db, [source or FakeSource()], load or loader(), now, fallback_balance=balance, user_ids=[user.id]
    )


def _recos(db):
    return list(db.scalars(select(Recommendation).order_by(Recommendation.id)))


# ------------------------------------------------------------------ generador
def test_habilitada_with_account_is_permitida_and_dedupes(clean):
    db, u = clean, _user(clean, balance=10_000)
    _set_status(db, "H7", "habilitada")
    out = _run(db, u)
    assert out["senales"] == 1 and out["recomendaciones"] == 1
    [r] = _recos(db)
    assert r.decision == "permitido" and r.account_id is not None
    assert float(r.lot) > 0 and float(r.risk_usd) > 0 and r.risk_pct <= 3.0 and r.rr_net >= 1.5
    assert r.hist_stats["disponible"] is False  # con el registro vacío no hay probabilidad histórica que mostrar
    assert not any(x["code"] == "solo_observacion" for x in r.reasons)
    _run(db, u)  # segunda pasada: sin duplicados
    assert len(_recos(db)) == 1 and len(list(db.scalars(select(SignalRow)))) == 1


def test_observacion_is_never_permitida(clean):
    db, u = clean, _user(clean, balance=10_000)
    _run(db, u)  # H7 en observación y con todo en regla para el motor
    [r] = _recos(db)
    assert r.decision == "bloqueado"
    assert [x["message"] for x in r.reasons if x["code"] == "solo_observacion"] == [svc.SOLO_OBSERVACION]
    # decide() lo garantiza para cualquier estado distinto de habilitada
    strat = db.scalar(select(Strategy).where(Strategy.key == "H7"))
    sym = db.scalar(select(Symbol).where(Symbol.code == "XAUUSD"))
    sig = FakeSource().generate(None, NOW)[0]
    from riesgo_api.backtests import spec_of
    from riesgo_core.types import AccountState

    st = AccountState(balance=10_000, day_start_balance=10_000)
    for status in ("observacion", "desactivada", "otra"):
        strat.status = status
        d = svc.decide(sig, strat, spec_of(sym), st, RuleConfig(), NOW, (None, True))
        assert d.status != "permitido"
    db.rollback()


def test_no_account_uses_reference_balance_and_reason(clean):
    db, u = clean, _user(clean)
    _set_status(db, "H7", "habilitada")
    _run(db, u, balance=100.0)  # 100 USD con stop de 5 USD de oro: no cabe ni el lote mínimo
    [r] = _recos(db)
    assert r.account_id is None and r.decision == "no_viable"
    assert "sin_cuenta" in [x["code"] for x in r.reasons]


def test_expired_signal_creates_nothing(clean):
    db, u = clean, _user(clean, balance=10_000)
    out = _run(db, u, FakeSource(expires=timedelta(minutes=5)))  # vence justo en `now`
    assert out["omitidas_vencidas"] == 1 and out["senales"] == 0
    assert _recos(db) == [] and list(db.scalars(select(SignalRow))) == []


def test_desactivada_is_skipped_and_stale_candles_are_not_evaluated(clean):
    db, u = clean, _user(clean, balance=10_000)
    _set_status(db, "H7", "desactivada")
    src = FakeSource()
    assert _run(db, u, src)["senales"] == 0 and src.calls == 0
    _set_status(db, "H7", "observacion")
    assert _run(db, u, src, now=CLOSE + timedelta(hours=2))["senales"] == 0 and src.calls == 0  # fuera de ventana
    old = minutes(end=CLOSE - timedelta(hours=1))
    assert _run(db, u, src, load=loader(old))["senales"] == 0 and src.calls == 0  # velas atrasadas
    assert _run(db, u, src, load=loader(np.empty((0, 5))))["senales"] == 0  # sin velas


def test_failing_source_does_not_stop_others(clean):
    db, u = clean, _user(clean, balance=10_000)

    class Boom(FakeSource):
        def generate(self, candles, now):
            raise RuntimeError("boom")

    out = svc.generate_all(db, [Boom("H8"), FakeSource("H7")], loader(), NOW, user_ids=[u.id])
    assert out["senales"] == 1 and len(_recos(db)) == 1


def test_news_block_gives_pausa_even_for_habilitada(clean):
    db, u = clean, _user(clean, balance=10_000)
    _set_status(db, "H7", "habilitada")
    db.add(NewsEvent(event_at=NOW + timedelta(minutes=20), currency="USD", impact="high", title="NFP", fetched_at=NOW))
    db.commit()
    _run(db, u)
    assert _recos(db)[0].decision == "en_pausa"


def test_real_h7_source_on_synthetic_breakout(clean):
    """Fuente real H7 de punta a punta: 130 días de rango y un cierre diario por encima del canal."""
    from riesgo_core.strategies import H7

    db, u = clean, _user(clean, balance=10_000)
    _set_status(db, "H7", "habilitada")
    now = datetime(2026, 12, 2, 22, 5, tzinfo=UTC)  # 00:05 Atenas: cierra la vela diaria (día del oro)
    close = datetime(2026, 12, 2, 22, 0, tzinfo=UTC)
    n = 130 * 1440
    t = int(close.timestamp()) - 60 * n + 60 * np.arange(n)
    price = 2000 + 4 * np.sin(np.arange(n) / 700.0)
    price[-1440:] = 2030.0  # el último día cierra muy por encima del máximo de los 20 anteriores
    m = np.column_stack([t, price, price + 0.5, price - 0.5, price])
    db.add(NewsEvent(event_at=now + timedelta(days=2), currency="EUR", impact="low", title="y", fetched_at=now))
    db.commit()  # descarga reciente del calendario
    out = svc.generate_all(db, [H7], loader(m), now, user_ids=[u.id])
    assert out["senales"] == 1
    sig = db.scalar(select(SignalRow))
    assert sig.side == "buy" and float(sig.entry) == pytest.approx(2030.0)
    assert float(sig.tp) - float(sig.entry) == pytest.approx(4 * (float(sig.entry) - float(sig.sl)), rel=1e-6)
    assert _recos(db)[0].decision == "permitido"  # habilitada, calendario al día y riesgo dentro de límites


# ------------------------------------------------------------------ probabilidad histórica
def test_hist_stats_from_out_of_sample_backtests(clean):
    db, u = clean, _user(clean, balance=10_000)
    registry.clear()
    registry.register_defaults()
    try:
        row = db.scalar(select(Strategy).where(Strategy.key == "H7"))
        assert svc.hist_stats(db, row, "XAUUSD")["disponible"] is False
        strat = next(s for s in registry.registered() if s.key == "H7")
        ph = params_hash(strat, "XAUUSD")

        def bt(part, scenario, ph=ph, **r):
            db.add(
                Backtest(
                    strategy_id=row.id, symbol="XAUUSD", partition=part, cost_scenario=scenario, params_hash=ph,
                    n_trades=r.get("operaciones", 0), expectancy_r=r.get("r_medio"), metrics={"r": r}, code_version="t",
                )
            )  # fmt: skip

        bt("exploracion", "exness", operaciones=900, acierto=0.9, r_medio=2.0, ic95=[1, 3])  # en muestra: no cuenta
        bt("validacion", "exness", operaciones=200, acierto=0.41, r_medio=0.12, ic95=[0.01, 0.2])
        bt("reserva", "exness", operaciones=60, acierto=0.38, r_medio=0.05, ic95=[-0.1, 0.2])
        bt("validacion", "exness", ph="otros-params", operaciones=999, acierto=1.0, r_medio=9.0)
        db.commit()
        h = svc.hist_stats(db, row, "XAUUSD")
        assert h["disponible"] and "No es una certeza" in h["aviso"]
        assert [(e["particion"], e["n"], e["win_rate"], e["expectativa_r"]) for e in h["escenarios"]] == [
            ("validacion", 200, 0.41, 0.12),
            ("reserva", 60, 0.38, 0.05),
        ]
        _set_status(db, "H7", "habilitada")
        _run(db, u)
        assert _recos(db)[0].hist_stats["disponible"] is True
    finally:
        registry.clear()


# ------------------------------------------------------------------ noticias
def test_news_context_filters_by_symbol_currencies_and_freshness(clean):
    db, cfg = clean, RuleConfig()
    db.execute(delete(NewsEvent))
    db.add_all(
        [
            NewsEvent(event_at=NOW + timedelta(minutes=10), currency="EUR", impact="high", title="BCE", fetched_at=NOW),
            NewsEvent(event_at=NOW + timedelta(minutes=10), currency="USD", impact="low", title="bajo", fetched_at=NOW),
        ]
    )
    db.commit()
    for symbol in ("XAUUSD", "BTCUSD"):
        blocked, available = news_context(db, symbol, cfg, NOW)
        assert available and blocked is None  # EUR no afecta al oro ni al BTC; USD de bajo impacto tampoco
    db.add(NewsEvent(event_at=NOW + timedelta(minutes=10), currency="USD", impact="high", title="NFP", fetched_at=NOW))
    db.commit()
    for symbol in ("XAUUSD", "BTCUSD"):
        blocked, _ = news_context(db, symbol, cfg, NOW)
        assert blocked == NOW + timedelta(minutes=10) + timedelta(minutes=cfg.news_block_min)
    # descarga correcta de hace 7 h: calendario no disponible; de hace 5 h: disponible
    assert news_context(db, "XAUUSD", cfg, NOW + timedelta(hours=7))[1] is False
    assert news_context(db, "XAUUSD", cfg, NOW + timedelta(hours=5))[1] is True


# ------------------------------------------------------------------ API
def _login(client, u):
    assert client.post("/auth/login", json={"email": u.email, "password": PW}).status_code == 200


def test_api_requires_session(client, db_url):
    assert client.get("/recommendations").status_code == 401


def test_api_lists_only_recommendations_with_decision_and_filters(client, clean):
    db = clean
    u1, u2 = _user(db, balance=10_000), _user(db, balance=10_000)
    _set_status(db, "H7", "habilitada")
    _run(db, u1)
    _run(db, u2, FakeSource("H8"))  # el mismo símbolo, otra estrategia y otra cuenta
    sym = db.scalar(select(Symbol).where(Symbol.code == "BTCUSD"))
    orphan = SignalRow(
        strategy_id=db.scalar(select(Strategy.id).where(Strategy.key == "H9")), symbol_id=sym.id, side="buy",
        entry=1, sl=0.5, tp=3, generated_at=NOW, expires_at=NOW + timedelta(hours=1), context={},
    )  # fmt: skip
    db.add(orphan)
    db.commit()  # una señal SIN recomendación
    _login(client, u1)
    body = client.get("/recommendations").json()
    assert [r["strategy_key"] for r in body] == ["H7"]  # ni la de u2 ni la señal huérfana
    r = body[0]
    assert r["decision"] == "permitido" and r["rule_set_version"] >= 1 and r["strategy_status"] == "habilitada"
    assert r["symbol"] == "XAUUSD" and r["side"] == "buy" and (r["entry"], r["sl"], r["tp"]) == (2000, 1995, 2012)
    assert r["lot"] > 0 and r["risk_usd"] > 0 and r["rr_net"] > 0 and r["vigente"] is False  # NOW es pasado
    assert set(r) >= {"reasons", "hist_stats", "created_at", "generated_at", "risk_pct", "strategy_name"}
    assert all(x["decision"] and x["rule_set_version"] for x in body)
    assert client.get("/recommendations?estado=bloqueado").json() == []
    assert len(client.get("/recommendations?estado=permitido&symbol=xauusd").json()) == 1
    assert client.get("/recommendations?symbol=BTCUSD").json() == []
    assert client.get("/recommendations?estado=inventado").status_code == 422
    assert client.get("/recommendations?limit=0").status_code == 422
    assert client.get(f"/recommendations/{r['id']}").json()["id"] == r["id"]
    other = client.get("/recommendations/999999")
    assert other.status_code == 404


def test_api_hides_other_users_recommendation_and_shows_account_less(client, clean):
    db = clean
    u1, u2 = _user(db, balance=10_000), _user(db)
    _run(db, u1)
    [mine] = _recos(db)
    _login(client, u2)
    assert client.get("/recommendations").json() == []
    assert client.get(f"/recommendations/{mine.id}").status_code == 404
    _run(db, u2, FakeSource("H8"), balance=5_000)  # u2 sin cuenta: fila con account_id NULL
    got = client.get("/recommendations").json()
    assert [(g["strategy_key"], g["account_id"]) for g in got] == [("H8", None)]
    assert "sin_cuenta" in [x["code"] for x in got[0]["reasons"]]


def test_api_never_shows_permitida_for_non_enabled_strategy(client, clean):
    """Defensa en lectura: aunque una fila PERMITIDA exista para una estrategia no habilitada, sale bloqueada."""
    db, u = clean, _user(clean, balance=10_000)
    _set_status(db, "H7", "habilitada")
    _run(db, u)
    _set_status(db, "H7", "observacion")  # perdió la habilitación después de generarse
    _login(client, u)
    [r] = client.get("/recommendations").json()
    assert r["decision"] == "bloqueado" and r["strategy_status"] == "observacion"
    assert "solo_observacion" in [x["code"] for x in r["reasons"]]
    assert client.get("/recommendations?estado=permitido").json() == []  # el filtro usa la decisión efectiva
    assert len(client.get("/recommendations?estado=bloqueado").json()) == 1


def test_every_recommendation_row_has_a_rule_set(clean):
    db, u = clean, _user(clean, balance=10_000)
    _run(db, u)
    for r in _recos(db):
        assert r.decision and r.rule_set_id and db.get(RuleSet, r.rule_set_id) is not None
