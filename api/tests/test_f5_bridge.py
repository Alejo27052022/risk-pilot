"""F5: POST /bridge/snapshot, cuentas y suscripciones push (Postgres real, sin MT5)."""

import random
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from riesgo_api.day_state import DayData, consecutive_losses, evaluate_day
from riesgo_api.models import (
    Account,
    ApiToken,
    BalanceSnapshot,
    DayState,
    Deal,
    Order,
    Position,
    PushSubscription,
    Symbol,
    User,
)
from riesgo_api.security import decrypt_secret, hash_password, new_api_token
from riesgo_api.seed import seed_global, seed_user
from riesgo_core.config import RuleConfig
from riesgo_core.enums import DecisionStatus

PW = "clave-segura-123"
INVESTOR = "inversor-secreta-XYZ"


def _user(db):
    u = User(email=f"{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password(PW))
    db.add(u)
    db.flush()
    seed_global(db)
    seed_user(db, u.id)
    db.commit()
    return u


def _token(db, user, scope="bridge"):
    raw, h = new_api_token()
    db.add(ApiToken(user_id=user.id, name="t", scope=scope, token_hash=h))
    db.commit()
    return {"Authorization": f"Bearer {raw}"}


def _deal(ticket, pos, entry, t, profit=0.0, commission=0.0, side="buy"):
    return {
        "ticket": ticket,
        "position_id": pos,
        "symbol": "XAUUSDm",
        "side": side,
        "entry": entry,
        "volume": 0.01,
        "price": 2000.0,
        "profit": profit,
        "commission": commission,
        "executed_at": t.isoformat(),
    }


def _snap(login, now, **over):
    s = {
        "login": login,
        "server": "Exness-MT5Trial",
        "is_demo": True,
        "taken_at": now.isoformat(),
        "balance": 100.0,
        "equity": 99.5,
        "positions": [
            {
                "ticket": 11,
                "symbol": "XAUUSDm",
                "side": "buy",
                "volume": 0.01,
                "price_open": 2000.0,
                "sl": None,
                "tp": 2010.0,
                "opened_at": (now - timedelta(minutes=5)).isoformat(),
                "profit": -0.5,
            }
        ],
        "orders": [
            {
                "ticket": 21,
                "symbol": "XAUUSDm",
                "type": "buy_limit",
                "volume": 0.01,
                "price": 1990.0,
                "sl": 1985.0,
                "tp": None,
                "expiration": None,
                "placed_at": now.isoformat(),
            }
        ],
        "deals": [],
        "symbols": [
            {
                "broker_code": "BTCUSDm",
                "contract_size": 1,
                "spread": 35.5,
                "min_lot": 0.01,
                "lot_step": 0.01,
                "digits": 2,
            }
        ],
    }
    return s | over


def _login_num():
    return random.randint(10_000_000, 99_999_999)


def test_snapshot_crea_filas(client, db):
    u = _user(db)
    h = _token(db, u)
    login, now = _login_num(), datetime.now(UTC)
    r = client.post("/bridge/snapshot", json=_snap(login, now), headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["positions"] == 1 and r.json()["orders"] == 1
    acc = db.scalar(select(Account).where(Account.login == login))
    assert acc.user_id == u.id and acc.is_demo and acc.last_sync_at is not None
    assert db.scalar(select(func.count()).select_from(BalanceSnapshot).where(BalanceSnapshot.account_id == acc.id)) == 1
    p = db.scalar(select(Position).where(Position.account_id == acc.id))
    assert p.ticket == 11 and p.sl is None and float(p.tp) == 2010.0
    o = db.scalar(select(Order).where(Order.account_id == acc.id))
    assert o.type == "buy_limit" and o.expiration is None
    sym = db.scalar(select(Symbol).where(Symbol.broker_code == "BTCUSDm"))
    db.refresh(sym)
    assert sym.source == "broker" and float(sym.spread) == 35.5
    ds = db.scalar(select(DayState).where(DayState.account_id == acc.id))
    assert ds.status == "permitido" and ds.trades_count == 0 and float(ds.start_balance) == 100.0


def test_snapshot_idempotente_y_espejo(client, db):
    u = _user(db)
    h = _token(db, u)
    login, now = _login_num(), datetime.now(UTC)
    deals = [_deal(1, 7, "in", now - timedelta(minutes=30))]
    body = _snap(login, now, deals=deals)
    assert client.post("/bridge/snapshot", json=body, headers=h).json()["deals_new"] == 1
    r = client.post("/bridge/snapshot", json=body, headers=h)
    assert r.json()["deals_new"] == 0
    acc = db.scalar(select(Account).where(Account.login == login))
    assert db.scalar(select(func.count()).select_from(Deal).where(Deal.account_id == acc.id)) == 1
    assert db.scalar(select(func.count()).select_from(BalanceSnapshot).where(BalanceSnapshot.account_id == acc.id)) == 1
    assert db.scalar(select(func.count()).select_from(Position).where(Position.account_id == acc.id)) == 1
    # la posición y la orden desaparecen del broker → desaparecen de la BD
    client.post(
        "/bridge/snapshot",
        json=_snap(login, now + timedelta(seconds=30), positions=[], orders=[], deals=deals),
        headers=h,
    )
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Position).where(Position.account_id == acc.id)) == 0
    assert db.scalar(select(func.count()).select_from(Order).where(Order.account_id == acc.id)) == 0
    assert db.scalar(select(func.count()).select_from(BalanceSnapshot).where(BalanceSnapshot.account_id == acc.id)) == 2


def test_day_state_bloqueado_por_limite_y_start_balance(client, db):
    u = _user(db)
    h = _token(db, u)
    login, now = _login_num(), datetime.now(UTC)
    deals = [
        _deal(1, 7, "in", now - timedelta(minutes=50), commission=-0.1),
        _deal(2, 7, "out", now - timedelta(minutes=40), profit=-3.0, side="sell"),
        _deal(3, 8, "in", now - timedelta(minutes=10)),
    ]
    r = client.post("/bridge/snapshot", json=_snap(login, now, balance=100.0, deals=deals), headers=h)
    assert r.json()["day_status"] == "bloqueado"
    ds = db.scalar(select(DayState).join(Account).where(Account.login == login))
    assert ds.trades_count == 2
    assert float(ds.realized_pnl) == -3.0  # solo deals de salida
    assert float(ds.start_balance) == 103.0  # balance − lo realizado antes del primer snapshot
    assert ds.consecutive_losses == 1
    assert "operaciones" in ds.reason


def test_day_state_pausa_tras_perdida(client, db):
    u = _user(db)
    h = _token(db, u)
    login, now = _login_num(), datetime.now(UTC)
    t_out = now - timedelta(minutes=10)
    deals = [_deal(1, 7, "in", now - timedelta(minutes=20)), _deal(2, 7, "out", t_out, profit=-1.0, side="sell")]
    client.post("/bridge/snapshot", json=_snap(login, now, deals=deals), headers=h)
    ds = db.scalar(select(DayState).join(Account).where(Account.login == login))
    assert ds.status == "en_pausa"
    assert abs((ds.paused_until - (t_out + timedelta(minutes=30))).total_seconds()) < 1


def test_evaluate_day_puro():
    cfg = RuleConfig()
    t = datetime(2026, 12, 1, 15, tzinfo=UTC)
    # pérdida diaria: -6 de 100 (5 %)
    data = DayData(exits=[(t, -6.0)], closed=[(t, -6.0)], trades=1)
    st, _, why = evaluate_day(data, 94, 100, cfg, t + timedelta(hours=3))
    assert st == DecisionStatus.BLOQUEADO and any("Pérdida diaria" in w for w in why)
    # racha de dos pérdidas
    data = DayData(exits=[(t, -1.0), (t, -1.0)], closed=[(t, -1.0), (t + timedelta(minutes=1), -1.0)], trades=2)
    assert consecutive_losses(data.closed) == 2
    # una ganadora corta la racha; el cero se ignora
    assert consecutive_losses([(t, -1.0), (t, 2.0), (t, -1.0), (t, 0.0), (t, -2.0)]) == 2
    st, _, _ = evaluate_day(DayData([], [], 0), 100, 100, cfg, t)
    assert st == DecisionStatus.PERMITIDO


def test_token_invalido_y_alcance(client, db):
    u = _user(db)
    body = _snap(_login_num(), datetime.now(UTC))
    assert client.post("/bridge/snapshot", json=body).status_code == 401
    assert client.post("/bridge/snapshot", json=body, headers={"Authorization": "Bearer rk_falso"}).status_code == 401
    assert client.post("/bridge/snapshot", json=body, headers=_token(db, u, scope="otro")).status_code == 401


def test_cuenta_de_otro_usuario_se_rechaza(client, db):
    a, b = _user(db), _user(db)
    login, now = _login_num(), datetime.now(UTC)
    assert client.post("/bridge/snapshot", json=_snap(login, now), headers=_token(db, a)).status_code == 200
    assert client.post("/bridge/snapshot", json=_snap(login, now), headers=_token(db, b)).status_code == 403


# ---------------------------------------------------------------- cuentas
def _session(client, db):
    u = _user(db)
    assert client.post("/auth/login", json={"email": u.email, "password": PW}).status_code == 200
    return u


def test_cuentas_contrasena_cifrada_y_nunca_devuelta(client, db):
    u = _session(client, db)
    login = _login_num()
    body = {"login": login, "server": "Exness-MT5Trial", "is_demo": True, "investor_password": INVESTOR}
    r = client.post("/accounts", json=body)
    assert r.status_code == 201 and INVESTOR not in r.text
    assert r.json()["has_password"] is True and "investor_password" not in r.json()
    lst = client.get("/accounts")
    assert INVESTOR not in lst.text and any(a["login"] == login for a in lst.json())
    acc = db.scalar(select(Account).where(Account.login == login))
    assert INVESTOR.encode() not in acc.investor_password_enc
    assert decrypt_secret(acc.investor_password_enc) == INVESTOR
    assert acc.user_id == u.id
    assert client.post("/accounts", json=body).status_code == 409
    assert client.delete(f"/accounts/{acc.id}").status_code == 204
    assert client.delete(f"/accounts/{acc.id}").status_code == 404


def test_cuenta_creada_por_puente_se_completa_con_contrasena(client, db):
    u = _session(client, db)
    login = _login_num()
    client.post("/bridge/snapshot", json=_snap(login, datetime.now(UTC)), headers=_token(db, u))
    body = {"login": login, "server": "Exness-MT5Trial", "is_demo": True, "investor_password": INVESTOR}
    r = client.post("/accounts", json=body)
    assert r.status_code == 201 and r.json()["has_password"]


def test_cuentas_requieren_sesion(client):
    assert client.get("/accounts").status_code == 401
    assert client.post("/accounts", json={}).status_code in (401, 422)


def test_cuenta_ajena_no_se_borra(client, db):
    other = _user(db)
    acc = Account(user_id=other.id, login=_login_num(), server="s", is_demo=True)
    db.add(acc)
    db.commit()
    _session(client, db)
    assert client.delete(f"/accounts/{acc.id}").status_code == 404


# ---------------------------------------------------------------- push
def test_push_suscribir_y_borrar(client, db, monkeypatch):
    u = _session(client, db)
    ep = f"https://push.example/{uuid.uuid4().hex}"
    sub = {"endpoint": ep, "keys": {"p256dh": "P", "auth": "A"}}
    assert client.post("/push/subscribe", json=sub).status_code == 204
    assert client.post("/push/subscribe", json=sub).status_code == 204  # idempotente
    assert db.scalar(select(func.count()).select_from(PushSubscription).where(PushSubscription.endpoint == ep)) == 1
    assert db.scalar(select(PushSubscription.user_id).where(PushSubscription.endpoint == ep)) == u.id
    assert client.request("DELETE", "/push/subscribe", json={"endpoint": ep}).status_code == 204
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(PushSubscription).where(PushSubscription.endpoint == ep)) == 0


def test_push_vapid_public_key(client, db, monkeypatch):
    _session(client, db)
    from riesgo_api.settings import get_settings

    monkeypatch.setenv("VAPID_PUBLIC_KEY", "")
    get_settings.cache_clear()
    assert client.get("/push/vapid-public-key").status_code == 503
    monkeypatch.setenv("VAPID_PUBLIC_KEY", "BClavePublica")
    get_settings.cache_clear()
    assert client.get("/push/vapid-public-key").json() == {"key": "BClavePublica"}
    monkeypatch.delenv("VAPID_PUBLIC_KEY")
    get_settings.cache_clear()


def test_cuentas_incluyen_balance_y_equity_del_ultimo_snapshot(client, db):
    u = _session(client, db)
    login = _login_num()
    body = {"login": login, "server": "Exness-MT5Trial", "is_demo": True, "investor_password": INVESTOR}
    assert client.post("/accounts", json=body).json()["balance"] is None
    acc = db.scalar(select(Account).where(Account.login == login))
    now = datetime.now(UTC)
    db.add_all(
        [
            BalanceSnapshot(account_id=acc.id, taken_at=now - timedelta(hours=2), balance=90, equity=91),
            BalanceSnapshot(account_id=acc.id, taken_at=now - timedelta(hours=1), balance=98.6, equity=99.1),
        ]
    )
    db.commit()
    mine = next(a for a in client.get("/accounts").json() if a["login"] == login)
    assert mine["balance"] == 98.6 and mine["equity"] == 99.1 and "last_sync_at" in mine
    assert u.id == acc.user_id
