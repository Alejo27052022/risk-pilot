"""Tests de la API de F1 (riesgo, reglas, símbolos) contra Postgres real."""

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, func, select

from riesgo_api.models import (
    Account,
    AuditLog,
    BalanceSnapshot,
    ChecklistItem,
    ChecklistResponse,
    DayState,
    NewsEvent,
    RuleSet,
    Symbol,
    TradePlanRow,
    User,
)
from riesgo_api.security import hash_password
from riesgo_api.seed import seed_global, seed_user
from riesgo_core.risk import next_day_start

PW = "clave-segura-123"
TZ = "America/Guayaquil"
PLAN = {"symbol": "XAUUSD", "side": "buy", "entry": 2000, "sl": 1998, "tp": 2005, "lot": 0.01}


def _new_user(db):
    u = User(email=f"{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password(PW))
    db.add(u)
    db.flush()
    seed_global(db)
    seed_user(db, u.id)
    db.commit()
    return u


def _login(client, db):
    u = _new_user(db)
    assert client.post("/auth/login", json={"email": u.email, "password": PW}).status_code == 200
    return u


def _items(db, user):
    return list(db.scalars(select(ChecklistItem.id).where(ChecklistItem.user_id == user.id)))


def _body(db, user, **over):
    body = {
        "plan": PLAN,
        "manual": {"balance": 100},
        "checklist": [{"item_id": i, "checked": True} for i in _items(db, user)],
    }
    return body | over


def _codes(r):
    return [x["code"] for x in r.json()["reasons"]]


def _news(db, **kw):
    now = datetime.now(UTC)
    ev = NewsEvent(
        source=f"test-{uuid.uuid4().hex[:6]}",
        event_at=kw.pop("event_at", now + timedelta(days=3)),
        currency=kw.pop("currency", "USD"),
        impact=kw.pop("impact", "high"),
        title=f"evento {uuid.uuid4().hex[:6]}",
        fetched_at=now,
    )
    db.add(ev)
    db.commit()
    return ev


@pytest.fixture(autouse=True)
def _limpia_noticias(db_url):
    """news_events es global: cada test parte (y termina) sin eventos."""
    from riesgo_api.db import session_factory

    def wipe():
        with session_factory(db_url)() as s:
            s.execute(delete(NewsEvent))
            s.commit()

    wipe()
    yield
    wipe()


# ---------------------------------------------------------------- /risk/evaluate
def test_evaluate_sin_noticias_bloquea_y_con_noticias_permite(client, db):
    u = _login(client, db)
    r = client.post("/risk/evaluate", json=_body(db, u))
    assert r.status_code == 200
    assert r.json()["status"] == "bloqueado" and _codes(r) == ["noticias"]

    _news(db)  # evento lejano, calendario fresco
    r = client.post("/risk/evaluate", json=_body(db, u))
    assert r.json()["status"] == "permitido", r.json()
    assert r.json()["reasons"] == [] and r.json()["lot"] == pytest.approx(0.01)


def test_evaluate_noticia_alto_impacto_en_pausa(client, db):
    u = _login(client, db)
    ev = _news(db, event_at=datetime.now(UTC) + timedelta(minutes=10))
    r = client.post("/risk/evaluate", json=_body(db, u))
    j = r.json()
    assert j["status"] == "en_pausa" and _codes(r) == ["noticias"]
    until = datetime.fromisoformat(j["paused_until"])
    assert until == ev.event_at + timedelta(minutes=60)


def test_evaluate_noticia_de_otra_moneda_o_impacto_no_pausa(client, db):
    u = _login(client, db)
    soon = datetime.now(UTC) + timedelta(minutes=10)
    _news(db, event_at=soon, currency="EUR")
    _news(db, event_at=soon, impact="low")
    assert client.post("/risk/evaluate", json=_body(db, u)).json()["status"] == "permitido"


def test_evaluate_guarda_plan_y_checklist(client, db):
    u = _login(client, db)
    _news(db)
    j = client.post("/risk/evaluate", json=_body(db, u)).json()
    assert j["rule_set_version"] == 1
    db.expire_all()
    row = db.get(TradePlanRow, j["plan_id"])
    rs = db.scalar(select(RuleSet).where(RuleSet.user_id == u.id, RuleSet.version == 1))
    assert row.user_id == u.id and row.rule_set_id == rs.id and row.decision == "permitido"
    n = db.scalar(select(func.count()).select_from(ChecklistResponse).where(ChecklistResponse.plan_id == row.id))
    assert n == 5
    assert all(c.checked for c in db.scalars(select(ChecklistResponse).where(ChecklistResponse.plan_id == row.id)))


def test_evaluate_checklist_incompleto(client, db):
    u = _login(client, db)
    _news(db)
    ans = [{"item_id": i, "checked": k > 0} for k, i in enumerate(_items(db, u))]
    r = client.post("/risk/evaluate", json=_body(db, u, checklist=ans))
    assert r.json()["status"] == "bloqueado" and _codes(r) == ["checklist_incompleto"]


def test_evaluate_validaciones(client, db):
    u = _login(client, db)
    assert client.post("/risk/evaluate", json={"plan": PLAN}).status_code == 422
    both = _body(db, u, account_id=1)
    assert client.post("/risk/evaluate", json=both).status_code == 422
    r = client.post("/risk/evaluate", json=_body(db, u, plan=PLAN | {"symbol": "NOEXISTE"}))
    assert r.status_code == 404
    r = client.post("/risk/evaluate", json=_body(db, u, plan=PLAN | {"strategy_key": "ZZ99"}))
    assert r.status_code == 404


def test_evaluate_strategy_key_rellena_el_tipo(client, db):
    u = _login(client, db)
    _news(db)
    j = client.post("/risk/evaluate", json=_body(db, u, plan=PLAN | {"strategy_key": "H9"})).json()
    db.expire_all()
    assert db.get(TradePlanRow, j["plan_id"]).metrics["plan"]["strategy_kind"] == "intradia"


def _account(db, user, balance=100.0, snapshot=True, trades=None):
    acc = Account(user_id=user.id, login=uuid.uuid4().int % 10**9, server="Demo-Test", is_demo=True)
    db.add(acc)
    db.flush()
    now = datetime.now(UTC)
    if snapshot:
        db.add(BalanceSnapshot(account_id=acc.id, taken_at=now, balance=balance, equity=balance))
    if trades is not None:
        day = now.astimezone(ZoneInfo(TZ)).date()
        db.add(DayState(account_id=acc.id, day=day, start_balance=balance, trades_count=trades, status="permitido"))
    db.commit()
    return acc


def test_evaluate_con_cuenta_y_limite_de_operaciones(client, db):
    u = _login(client, db)
    _news(db)
    acc = _account(db, u, trades=2)
    body = {"plan": PLAN, "account_id": acc.id, "checklist": _body(db, u)["checklist"]}
    r = client.post("/risk/evaluate", json=body)
    assert r.status_code == 200
    assert r.json()["status"] == "bloqueado" and _codes(r) == ["max_operaciones"]
    db.expire_all()
    assert db.get(TradePlanRow, r.json()["plan_id"]).account_id == acc.id


def test_evaluate_cuenta_sin_dia_permite(client, db):
    u = _login(client, db)
    _news(db)
    acc = _account(db, u)
    body = {"plan": PLAN, "account_id": acc.id, "checklist": _body(db, u)["checklist"]}
    assert client.post("/risk/evaluate", json=body).json()["status"] == "permitido"


def test_evaluate_cuenta_ajena_404(client, db):
    u = _login(client, db)
    otro = _new_user(db)
    acc = _account(db, otro, trades=0)
    r = client.post("/risk/evaluate", json={"plan": PLAN, "account_id": acc.id})
    assert r.status_code == 404
    assert client.post("/risk/evaluate", json={"plan": PLAN, "account_id": 999999999}).status_code == 404
    assert u.id != otro.id


def test_evaluate_cuenta_sin_snapshot_409(client, db):
    u = _login(client, db)
    acc = _account(db, u, snapshot=False)
    assert client.post("/risk/evaluate", json={"plan": PLAN, "account_id": acc.id}).status_code == 409


# ---------------------------------------------------------------- /config/rules
def _values(client):
    return client.get("/config/rules").json()["current"]["values"]


def _audit(db, u, entity, action):
    db.expire_all()
    return db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.user_id == u.id, AuditLog.entity == entity, AuditLog.action == action)
    )


def test_get_rules_inicial(client, db):
    _login(client, db)
    j = client.get("/config/rules").json()
    assert j["current"]["version"] == 1 and j["next"] is None
    assert j["current"]["values"]["max_risk_pct"] == 3.0


def test_put_rules_endurecer_es_inmediato(client, db):
    u = _login(client, db)
    r = client.put("/config/rules", json={"values": _values(client) | {"max_risk_pct": 2}, "note": "más prudente"})
    assert r.status_code == 200
    j = r.json()
    assert j["immediate"] is True and j["loosened"] == [] and j["version"] == 2
    cur = client.get("/config/rules").json()
    assert cur["current"]["version"] == 2 and cur["current"]["values"]["max_risk_pct"] == 2
    assert cur["next"] is None
    assert _audit(db, u, "rule_sets", "crear") == 1


def test_put_rules_relajar_se_difiere_al_dia_siguiente(client, db):
    u = _login(client, db)
    before = next_day_start(datetime.now(UTC), TZ)
    r = client.put("/config/rules", json={"values": _values(client) | {"max_risk_pct": 4}})
    after = next_day_start(datetime.now(UTC), TZ)
    j = r.json()
    assert j["immediate"] is False and "max_risk_pct" in j["loosened"]
    assert datetime.fromisoformat(j["effective_from"]) in (before, after)
    cur = client.get("/config/rules").json()
    assert cur["current"]["version"] == 1 and cur["current"]["values"]["max_risk_pct"] == 3.0
    assert cur["next"]["version"] == 2 and cur["next"]["values"]["max_risk_pct"] == 4
    assert _audit(db, u, "rule_sets", "crear") == 1


def test_endurecer_cancela_la_pendiente(client, db):
    u = _login(client, db)
    base = _values(client)
    client.put("/config/rules", json={"values": base | {"max_risk_pct": 4}})
    assert client.get("/config/rules").json()["next"] is not None
    r = client.put("/config/rules", json={"values": base | {"min_rr": 2.0}})
    assert r.json()["immediate"] is True and r.json()["loosened"] == []
    cur = client.get("/config/rules").json()
    assert cur["next"] is None
    assert cur["current"]["values"]["min_rr"] == 2.0 and cur["current"]["values"]["max_risk_pct"] == 3.0
    assert _audit(db, u, "rule_sets", "cancelar") == 1
    assert _audit(db, u, "rule_sets", "crear") == 2


def test_put_rules_valores_invalidos_422(client, db):
    _login(client, db)
    assert client.put("/config/rules", json={"values": _values(client) | {"max_risk_pct": 0}}).status_code == 422


# ---------------------------------------------------------------- /symbols
def test_symbols_get_put_y_auditoria(client, db):
    u = _login(client, db)
    orig = db.scalar(select(Symbol).where(Symbol.code == "XAUUSD"))
    spread0, source0 = float(orig.spread), orig.source
    try:
        j = client.get("/symbols/XAUUSD").json()
        assert j["code"] == "XAUUSD" and float(j["contract_size"]) == 100 and float(j["spread"]) == spread0
        r = client.put("/symbols/XAUUSD", json={"spread": 0.6})
        assert r.status_code == 200 and float(r.json()["spread"]) == pytest.approx(0.6)
        assert float(client.get("/symbols/XAUUSD").json()["spread"]) == pytest.approx(0.6)
        assert _audit(db, u, "symbols", "editar") == 1
        log = db.scalar(select(AuditLog).where(AuditLog.user_id == u.id, AuditLog.entity == "symbols"))
        assert float(log.before["spread"]) == spread0 and float(log.after["spread"]) == pytest.approx(0.6)
    finally:
        client.put("/symbols/XAUUSD", json={"spread": spread0})
        db.expire_all()
        s = db.scalar(select(Symbol).where(Symbol.code == "XAUUSD"))
        s.source = source0
        db.commit()
    assert float(client.get("/symbols/XAUUSD").json()["spread"]) == pytest.approx(spread0)


def test_symbols_inexistente_404(client, db):
    _login(client, db)
    assert client.get("/symbols/NOPE").status_code == 404
    assert client.put("/symbols/NOPE", json={"spread": 1}).status_code == 404


def test_symbols_put_invalido_422(client, db):
    _login(client, db)
    assert client.put("/symbols/XAUUSD", json={"spread": -1}).status_code == 422


# ---------------------------------------------------------------- sin sesión
def test_endpoints_sin_sesion_401(client):
    calls = [
        client.post("/risk/evaluate", json={"plan": PLAN, "manual": {"balance": 100}}),
        client.get("/config/rules"),
        client.put("/config/rules", json={"values": {}}),
        client.get("/symbols"),
        client.get("/symbols/XAUUSD"),
        client.put("/symbols/XAUUSD", json={"spread": 0.6}),
    ]
    assert [c.status_code for c in calls] == [401] * len(calls)
