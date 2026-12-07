"""F6 (psicología, diario, dashboard) contra Postgres real."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from riesgo_api.main import create_app
from riesgo_api.models import (
    Account,
    AuditLog,
    Backtest,
    BalanceSnapshot,
    ChecklistItem,
    DayState,
    Deal,
    EmotionLog,
    JournalEntry,
    Position,
    Strategy,
    Symbol,
    TradePlanRow,
    User,
)
from riesgo_api.rules import current_rule_set
from riesgo_api.security import hash_password
from riesgo_api.seed import seed_global, seed_user
from riesgo_worker.journal import sync_entries

PW = "clave-segura-123"
TZ = ZoneInfo("America/Guayaquil")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _user(db):
    u = User(email=f"{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password(PW))
    db.add(u)
    db.flush()
    seed_global(db)
    seed_user(db, u.id)
    db.commit()
    return u


def _client_for(db_url, user):
    c = TestClient(create_app())
    assert c.post("/auth/login", json={"email": user.email, "password": PW}).status_code == 200
    return c


@pytest.fixture
def ctx(db, db_url):
    u = _user(db)
    return u, _client_for(db_url, u)


def _account(db, user):
    a = Account(user_id=user.id, login=uuid.uuid4().int % 10**9, server="Exness-Test", is_demo=True)
    db.add(a)
    db.commit()
    return a


_ticket = iter(range(10**6, 10**9))


def _deal(db, acc, pos, entry, profit, at, side="buy", commission=0):
    db.add(
        Deal(
            account_id=acc.id,
            ticket=next(_ticket),
            position_id=pos,
            symbol="XAUUSDm",
            side=side,
            entry=entry,
            volume=Decimal("0.01"),
            price=Decimal("2000"),
            profit=Decimal(str(profit)),
            commission=Decimal(str(commission)),
            executed_at=at,
        )
    )


def _trade(db, acc, pos, pnl, closed_at, opened_at=None):
    _deal(db, acc, pos, "in", 0, opened_at or closed_at - timedelta(minutes=30), commission=-0.5)
    _deal(db, acc, pos, "out", pnl, closed_at, side="sell", commission=-0.5)


def _pos_id():
    return next(_ticket)


# ---------------------------------------------------------------- checklist
def test_checklist_crud_audit_y_desactivar(db, ctx):
    u, c = ctx
    base = c.get("/psychology/checklist").json()
    assert len(base) >= 5 and [i["position"] for i in base] == sorted(i["position"] for i in base)

    r = c.post("/psychology/checklist", json={"text": " Revisé el spread ", "required": False})
    assert r.status_code == 201
    item = r.json()
    assert item["text"] == "Revisé el spread" and item["position"] > max(i["position"] for i in base)

    r = c.put(f"/psychology/checklist/{item['id']}", json={"text": "Revisé spread y noticias", "position": 0})
    assert r.status_code == 200 and r.json()["position"] == 0
    lst = c.get("/psychology/checklist").json()
    assert [(i["position"], i["id"]) for i in lst] == sorted((i["position"], i["id"]) for i in lst)

    assert c.delete(f"/psychology/checklist/{item['id']}").status_code == 204
    assert item["id"] not in [i["id"] for i in c.get("/psychology/checklist").json()]
    inactive = c.get("/psychology/checklist", params={"include_inactive": True}).json()
    assert next(i for i in inactive if i["id"] == item["id"])["active"] is False
    assert db.get(ChecklistItem, item["id"]) is not None  # no se borra

    acts = list(
        db.scalars(
            select(AuditLog.action).where(
                AuditLog.user_id == u.id, AuditLog.entity == "checklist_item", AuditLog.entity_id == str(item["id"])
            )
        )
    )
    assert sorted(acts) == ["create", "delete", "update"]
    assert c.post("/psychology/checklist", json={"text": ""}).status_code == 422


def test_checklist_aislamiento(db, db_url, ctx):
    u, c = ctx
    other = _client_for(db_url, _user(db))
    mine = c.get("/psychology/checklist").json()[0]["id"]
    assert other.put(f"/psychology/checklist/{mine}", json={"text": "x"}).status_code == 404
    assert other.delete(f"/psychology/checklist/{mine}").status_code == 404
    assert mine not in [i["id"] for i in other.get("/psychology/checklist").json()]


# ---------------------------------------------------------------- emociones y parar el día
def test_emociones_validacion_y_listado(db, db_url, ctx):
    u, c = ctx
    assert c.post("/psychology/emotions", json={"score": 3, "tags": ["tristeza"]}).status_code == 422
    assert c.post("/psychology/emotions", json={"score": 6}).status_code == 422
    assert c.post("/psychology/emotions", json={"score": 3, "plan_id": 99999999}).status_code == 404
    r = c.post("/psychology/emotions", json={"score": 2, "tags": ["fomo", "fomo", "aburrimiento"]})
    assert r.status_code == 201 and r.json()["tags"] == ["fomo", "aburrimiento"]
    old = EmotionLog(user_id=u.id, score=4, tags=[], created_at=datetime.now(UTC) - timedelta(days=5))
    db.add(old)
    db.commit()
    assert len(c.get("/psychology/emotions").json()) == 2
    desde = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert len(c.get("/psychology/emotions", params={"desde": desde}).json()) == 1
    # el plan de otro usuario no se puede enlazar
    other = _user(db)
    acc = _account(db, other)
    sym_id = db.scalar(select(func.min(Symbol.id)))
    rs = current_rule_set(db, other.id, datetime.now(UTC))
    plan = TradePlanRow(
        user_id=other.id,
        account_id=acc.id,
        symbol_id=sym_id,
        side="buy",
        entry=1,
        rule_set_id=rs.id,
        decision="permitido",
    )
    db.add(plan)
    db.commit()
    assert c.post("/psychology/emotions", json={"score": 3, "plan_id": plan.id}).status_code == 404


def test_stop_day_por_etiqueta_y_por_perdidas(db, ctx):
    u, c = ctx
    r = c.get("/psychology/stop-day").json()
    assert r["stop"] is False and r["reasons"] == [] and r["threshold"] == 2

    c.post("/psychology/emotions", json={"score": 2, "tags": ["fomo"]})  # no está en stop_day_emotion_tags
    assert c.get("/psychology/stop-day").json()["stop"] is False
    c.post("/psychology/emotions", json={"score": 1, "tags": ["revancha"]})
    r = c.get("/psychology/stop-day").json()
    assert r["stop"] is True and [x["code"] for x in r["reasons"]] == ["emocion"]

    # una "revancha" de ayer no cuenta
    u2 = _user(db)
    db.add(EmotionLog(user_id=u2.id, score=1, tags=["revancha"], created_at=datetime.now(UTC) - timedelta(days=2)))
    db.commit()


def test_stop_day_perdidas_desde_day_state_y_desde_deals(db, db_url):
    now = datetime.now(UTC)
    today = now.astimezone(TZ).date()
    # a) desde day_states
    u = _user(db)
    c = _client_for(db_url, u)
    acc = _account(db, u)
    db.add(DayState(account_id=acc.id, day=today, start_balance=100, consecutive_losses=2, status="en_pausa"))
    db.commit()
    r = c.get("/psychology/stop-day").json()
    assert r["stop"] and r["consecutive_losses"] == 2 and r["reasons"][0]["code"] == "perdidas_consecutivas"

    # b) sin day_state: se calcula desde deals (2 pérdidas seguidas hoy)
    u = _user(db)
    c = _client_for(db_url, u)
    acc = _account(db, u)
    start = datetime.combine(today, datetime.min.time(), tzinfo=TZ).astimezone(UTC)
    t0 = max(start, now - timedelta(minutes=10))
    for i, pnl in enumerate([5, -3, -4]):
        _trade(db, acc, _pos_id(), pnl, t0 + timedelta(seconds=i + 1), opened_at=t0)
    db.commit()
    r = c.get("/psychology/stop-day").json()
    assert r["stop"] and r["consecutive_losses"] == 2

    # c) una ganancia al final rompe la racha
    _trade(db, acc, _pos_id(), 9, t0 + timedelta(seconds=30), opened_at=t0)
    db.commit()
    assert c.get("/psychology/stop-day").json()["stop"] is False


# ---------------------------------------------------------------- job del diario
def test_job_diario_idempotente_y_vinculo_con_plan(db, ctx):
    u, c = ctx
    acc = _account(db, u)
    now = datetime.now(UTC)
    closed, open_, only_in, other_open = _pos_id(), _pos_id(), _pos_id(), _pos_id()
    _trade(db, acc, closed, 12.5, now - timedelta(minutes=5))
    _trade(db, acc, open_, 3, now - timedelta(minutes=4))  # cierre parcial: la posición sigue abierta
    db.add(
        Position(
            account_id=acc.id, ticket=open_, symbol="XAUUSDm", side="buy", volume=Decimal("0.01"),
            price_open=2000, opened_at=now, profit=0,
        )
    )  # fmt: skip
    _deal(db, acc, only_in, "in", 0, now - timedelta(minutes=3))
    _deal(db, acc, other_open, "inout", 4, now - timedelta(minutes=2), side="sell")  # cierra y revierte
    sym_id = db.scalar(select(func.min(Symbol.id)))
    rs = current_rule_set(db, u.id, now)
    plan = TradePlanRow(
        user_id=u.id, account_id=acc.id, symbol_id=sym_id, side="buy", entry=2000, rule_set_id=rs.id,
        decision="permitido", position_ticket=closed,
    )  # fmt: skip
    db.add(plan)
    db.commit()

    def entries():
        db.expire_all()
        return {e.position_id: e for e in db.scalars(select(JournalEntry).where(JournalEntry.account_id == acc.id))}

    sync_entries(db)
    got = entries()
    assert set(got) == {closed, other_open}
    assert got[closed].plan_id == plan.id and got[closed].user_id == u.id and got[other_open].plan_id is None

    got[closed].reason = "retest"
    db.commit()
    assert sync_entries(db) == 0  # idempotente: no duplica ni pisa
    assert len(entries()) == 2 and entries()[closed].reason == "retest"

    # al cerrarse del todo, la posición pendiente aparece
    db.query(Position).filter(Position.account_id == acc.id).delete()
    db.commit()
    sync_entries(db)
    assert set(entries()) == {closed, open_, other_open}


# ---------------------------------------------------------------- diario (API)
def _entry(db, user, acc, pos, **kw):
    e = JournalEntry(user_id=user.id, account_id=acc.id, position_id=pos, **kw)
    db.add(e)
    db.commit()
    return e


def test_diario_listado_con_pnl_edicion_y_errores(db, ctx):
    u, c = ctx
    acc = _account(db, u)
    now = datetime.now(UTC)
    p1, p2, p3 = _pos_id(), _pos_id(), _pos_id()
    _trade(db, acc, p1, 10, now - timedelta(hours=3))  # pnl total 10 - 0.5 - 0.5 = 9
    _trade(db, acc, p2, -6, now - timedelta(hours=2))  # -7
    _trade(db, acc, p3, -2, now - timedelta(hours=1))
    e1 = _entry(db, u, acc, p1, mistakes=["FOMO", "sin SL"])
    e2 = _entry(db, u, acc, p2, mistakes=["fomo"])
    _entry(db, u, acc, p3)

    page = c.get("/journal", params={"limit": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    top = page["items"][0]
    assert top["position_id"] == p3 and top["pnl"] == -3.0 and top["symbol"] == "XAUUSDm" and top["side"] == "buy"
    assert top["volume"] == 0.01 and top["price_open"] == 2000.0 and top["price_close"] == 2000.0
    assert top["opened_at"] is not None and top["closed_at"] is not None
    assert len(c.get("/journal", params={"limit": 2, "offset": 2}).json()["items"]) == 1
    assert c.get(f"/journal/{e1.id}").json()["pnl"] == 9.0
    assert c.get("/journal", params={"limit": 0}).status_code == 422

    r = c.put(
        f"/journal/{e2.id}",
        json={"reason": "Ruptura del canal", "mistakes": ["Sin SL", " sin sl ", "perseguí el precio"], "notes": "ok"},
    )
    assert r.status_code == 200 and r.json()["mistakes"] == ["Sin SL", "perseguí el precio"]
    assert r.json()["reason"] == "Ruptura del canal"
    assert c.put(f"/journal/{e2.id}", json={"mistakes": [""]}).status_code == 422
    assert c.put(f"/journal/{e2.id}", json={"mistakes": ["x" * 41]}).status_code == 422
    # PUT parcial: no borra lo no enviado
    assert c.put(f"/journal/{e2.id}", json={"notes": "n"}).json()["reason"] == "Ruptura del canal"


def test_diario_ranking_exacto(db, ctx):
    u, c = ctx
    acc = _account(db, u)
    _entry(db, u, acc, _pos_id(), mistakes=["FOMO", "sin SL"])
    _entry(db, u, acc, _pos_id(), mistakes=["fomo"])
    _entry(db, u, acc, _pos_id(), mistakes=["Sin sl", "fomo", "tarde"])
    assert c.get("/journal/mistakes").json() == [
        {"mistake": "FOMO", "count": 3},
        {"mistake": "sin SL", "count": 2},
        {"mistake": "tarde", "count": 1},
    ]


def test_diario_aislamiento(db, db_url, ctx):
    u, c = ctx
    acc = _account(db, u)
    e = _entry(db, u, acc, _pos_id())
    other = _client_for(db_url, _user(db))
    assert other.get(f"/journal/{e.id}").status_code == 404
    assert other.put(f"/journal/{e.id}", json={"notes": "x"}).status_code == 404
    assert other.post(f"/journal/{e.id}/screenshot", files={"file": ("a.png", PNG, "image/png")}).status_code == 404
    assert other.get(f"/journal/{e.id}/screenshot").status_code == 404
    assert other.get("/journal").json() == {"total": 0, "items": []}


def test_captura(db, ctx, tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path))
    u, c = ctx
    e = _entry(db, u, _account(db, u), _pos_id())
    url = f"/journal/{e.id}/screenshot"

    r = c.post(url, files={"file": ("a.png", PNG, "image/png")})
    assert r.status_code == 200 and r.json()["has_screenshot"] is True
    db.refresh(e)
    first = tmp_path / e.screenshot_path
    assert first.suffix == ".png" and first.read_bytes() == PNG
    assert c.get(url).content == PNG

    # reemplazo: borra la anterior
    assert c.post(url, files={"file": ("b.jpg", b"\xff\xd8\xff\xe0" + b"0" * 20, "image/jpeg")}).status_code == 200
    db.refresh(e)
    assert not first.exists() and e.screenshot_path.endswith(".jpg")

    # tipo inválido, contenido que no coincide, tamaño
    assert c.post(url, files={"file": ("a.gif", b"GIF89a....", "image/gif")}).status_code == 422
    assert c.post(url, files={"file": ("a.txt", b"hola", "text/plain")}).status_code == 422
    assert c.post(url, files={"file": ("a.png", b"no soy png", "image/png")}).status_code == 422
    assert c.post(url, files={"file": ("a.jpg", PNG, "image/jpeg")}).status_code == 422
    big = PNG + b"\x00" * (5 * 1024 * 1024)
    assert c.post(url, files={"file": ("a.png", big, "image/png")}).status_code == 413
    assert len(list(tmp_path.iterdir())) == 1  # los rechazos no dejan archivos


# ---------------------------------------------------------------- dashboard
def test_dashboard_completo(db, db_url, ctx):
    u, c = ctx
    acc = _account(db, u)
    now = datetime.now(UTC)
    today = now.astimezone(TZ).date()
    day0 = datetime.combine(today, datetime.min.time(), tzinfo=TZ).astimezone(UTC)
    t = max(day0 + timedelta(seconds=5), now - timedelta(minutes=20))

    # estrategias: H7 con plan (riesgo 10), una sin plan, y backtest fuera de muestra
    st = db.scalar(select(Strategy).where(Strategy.key == "H7"))
    db.add_all(
        [
            Backtest(strategy_id=st.id, symbol="XAUUSD", partition="exploracion", cost_scenario="base",
                     params_hash="a", n_trades=500, expectancy_r=0.9, metrics={}, code_version="t"),
            Backtest(strategy_id=st.id, symbol="XAUUSD", partition="validacion", cost_scenario="base",
                     params_hash="b", n_trades=120, expectancy_r=0.05, metrics={}, code_version="t"),
        ]
    )  # fmt: skip
    p_h7, p_free = _pos_id(), _pos_id()
    _trade(db, acc, p_h7, 21, t, opened_at=t - timedelta(seconds=2))  # neto 20
    _trade(db, acc, p_free, -9, t + timedelta(seconds=1), opened_at=t - timedelta(seconds=2))  # neto -10
    rs = current_rule_set(db, u.id, now)
    db.add(
        TradePlanRow(
            user_id=u.id, account_id=acc.id, symbol_id=db.scalar(select(func.min(Symbol.id))), side="buy",
            entry=2000, rule_set_id=rs.id, decision="permitido", position_ticket=p_h7,
            metrics={"risk_usd": 10.0, "plan": {"strategy_key": "H7"}},
        )
    )  # fmt: skip
    # historial: un cierre de hace 3 días (semana/mes según calendario), balance y estado del día
    db.add_all(
        [
            BalanceSnapshot(account_id=acc.id, taken_at=now - timedelta(days=2), balance=90, equity=90),
            BalanceSnapshot(account_id=acc.id, taken_at=now - timedelta(hours=1), balance=100, equity=101),
            DayState(account_id=acc.id, day=today, start_balance=100, trades_count=1, consecutive_losses=0,
                     realized_pnl=10, status="permitido"),
        ]
    )  # fmt: skip
    _entry(db, u, acc, p_free, mistakes=["sin SL"])
    db.commit()

    d = c.get("/dashboard", params={"account_id": acc.id}).json()
    assert d["balance"] == 100.0
    assert d["pnl"]["day"] == 10.0 and d["pnl"]["week"] == 10.0 and d["pnl"]["month"] == 10.0
    assert [p["balance"] for p in d["balance_curve"]] == [90.0, 100.0]
    assert d["day"]["status"] == "permitido"
    assert d["day"]["trades_limit"] == 2 and d["day"]["trades_remaining"] == 1 and d["day"]["profile"] == "50 a 200"
    assert d["mistakes"] == [{"mistake": "sin SL", "count": 1}]
    s = {x["strategy"]: x for x in d["strategies"]}
    assert s["H7"]["n_trades"] == 1 and s["H7"]["expectancy_r"] == 2.0
    assert [(b["partition"], b["expectancy_r"]) for b in s["H7"]["backtest"]] == [("validacion", 0.05)]
    assert s["sin estrategia"]["total_pnl"] == -10.0 and s["sin estrategia"]["backtest"] == []

    # alcanzar el límite de operaciones → bloqueado y 0 restantes
    ds = db.scalar(select(DayState).where(DayState.account_id == acc.id))
    ds.trades_count = 2
    db.commit()
    d = c.get("/dashboard", params={"account_id": acc.id}).json()
    assert d["day"]["status"] == "bloqueado" and d["day"]["trades_remaining"] == 0
    assert [r["code"] for r in d["day"]["reasons"]] == ["sin_operaciones"]
    assert d["day"]["reasons"][0]["message"] == "Sin operaciones restantes hoy"

    # pérdida diaria ≥ 5 % → bloqueado aunque queden operaciones; pausa vigente → en_pausa
    ds.trades_count, ds.realized_pnl = 0, -6
    db.commit()
    day = c.get("/dashboard", params={"account_id": acc.id}).json()["day"]
    assert day["status"] == "bloqueado" and [r["code"] for r in day["reasons"]] == ["perdida_diaria"]
    ds.realized_pnl, ds.status, ds.paused_until = -1, "en_pausa", now + timedelta(minutes=20)
    db.commit()
    day = c.get("/dashboard", params={"account_id": acc.id}).json()["day"]
    assert day["status"] == "en_pausa" and day["trades_remaining"] == 2 and day["paused_until"] is not None
    assert [r["code"] for r in day["reasons"]] == ["pausa"]


def test_dashboard_cuenta_vacia_y_aislamiento(db, db_url, ctx):
    u, c = ctx
    acc = _account(db, u)
    d = c.get("/dashboard", params={"account_id": acc.id}).json()
    assert d["balance"] is None and d["pnl"]["day"] == 0 and d["strategies"] == [] and d["day"]["trades_remaining"] >= 0
    other = _client_for(db_url, _user(db))
    assert other.get("/dashboard", params={"account_id": acc.id}).status_code == 404
    assert c.get("/dashboard", params={"account_id": 99999999}).status_code == 404
    assert TestClient(create_app()).get("/dashboard", params={"account_id": acc.id}).status_code == 401


def test_diario_filtra_por_cuenta(db, db_url, ctx):
    u, c = ctx
    a1, a2 = _account(db, u), _account(db, u)
    now = datetime.now(UTC)
    p1, p2 = _pos_id(), _pos_id()
    _trade(db, a1, p1, 5, now - timedelta(hours=2))
    _trade(db, a2, p2, 5, now - timedelta(hours=1))
    _entry(db, u, a1, p1)
    _entry(db, u, a2, p2)
    assert c.get("/journal").json()["total"] == 2
    r = c.get("/journal", params={"account_id": a1.id}).json()
    assert r["total"] == 1 and [x["position_id"] for x in r["items"]] == [p1]
    other = _client_for(db_url, _user(db))
    assert other.get("/journal", params={"account_id": a1.id}).status_code == 404
    assert c.get("/journal", params={"account_id": 99999999}).status_code == 404
