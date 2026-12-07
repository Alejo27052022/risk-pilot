"""F5: job de alertas y Web Push (pywebpush simulado) contra Postgres real."""

import random
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from pywebpush import WebPushException
from sqlalchemy import select

from riesgo_api.models import Alert, PushSubscription, User
from riesgo_api.security import hash_password
from riesgo_api.seed import seed_global, seed_user
from riesgo_api.settings import Settings
from riesgo_api.sync import apply_snapshot
from riesgo_core.contracts import BrokerSnapshot
from riesgo_worker.alerts import JOBS, run_alerts

VAPID = Settings(vapid_public_key="pub", vapid_private_key="priv", vapid_subject="mailto:a@example.com")
NO_VAPID = Settings(vapid_public_key="", vapid_private_key="")


class Fake:
    """pywebpush simulado: registra envíos; `fail[endpoint]` = código HTTP con el que falla."""

    def __init__(self, fail=None):
        self.calls: list[str] = []
        self.fail = fail or {}

    def __call__(self, subscription_info, data, **kw):
        ep = subscription_info["endpoint"]
        self.calls.append(ep)
        if ep in self.fail:
            raise WebPushException("fallo", response=SimpleNamespace(status_code=self.fail[ep]))


def _setup(db, push=True):
    u = User(email=f"{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password("clave-segura-123"))
    db.add(u)
    db.flush()
    seed_global(db)
    seed_user(db, u.id)
    ep = f"https://push.example/{uuid.uuid4().hex}"
    if push:
        db.add(PushSubscription(user_id=u.id, endpoint=ep, p256dh="P", auth="A"))
    db.commit()
    return u, ep


def _pos(now, ticket=11, sl=1995.0, tp=2010.0, volume=0.01, opened=None):
    return {
        "ticket": ticket,
        "symbol": "XAUUSDm",
        "side": "buy",
        "volume": volume,
        "price_open": 2000.0,
        "sl": sl,
        "tp": tp,
        "opened_at": (opened or now - timedelta(minutes=5)).isoformat(),
        "profit": 0.0,
    }


def _deal(ticket, pos, entry, t, profit=0.0):
    return {
        "ticket": ticket,
        "position_id": pos,
        "symbol": "XAUUSDm",
        "side": "buy",
        "entry": entry,
        "volume": 0.01,
        "price": 2000.0,
        "profit": profit,
        "executed_at": t.isoformat(),
    }


def _sync(db, u, now, balance=100.0, positions=(), orders=(), deals=()):
    snap = BrokerSnapshot.model_validate(
        {
            "login": random.randint(10_000_000, 99_999_999),
            "server": "Exness-MT5Trial",
            "is_demo": True,
            "taken_at": now,
            "balance": balance,
            "equity": balance,
            "positions": list(positions),
            "orders": list(orders),
            "deals": list(deals),
        }
    )
    return apply_snapshot(db, u.id, snap, now)["account_id"]


def _alerts(db, u):
    db.expire_all()
    return list(db.scalars(select(Alert).where(Alert.user_id == u.id).order_by(Alert.id)))


def _kinds(db, u):
    return sorted(a.kind for a in _alerts(db, u))


def test_job_registrado():
    assert [(j.id, j.seconds) for j in JOBS] == [("alerts", 30)]


def test_sin_sl_envia_push_y_deduplica(db):
    u, ep = _setup(db)
    now = datetime.now(UTC)
    _sync(db, u, now, positions=[_pos(now, sl=None, tp=None)])
    fake = Fake()
    run_alerts(db, now, sender=fake, settings=VAPID)
    a = _alerts(db, u)
    assert [x.kind for x in a] == ["sin_sl"] and a[0].sent_at is not None
    assert fake.calls.count(ep) == 1
    run_alerts(db, now + timedelta(seconds=30), sender=fake, settings=VAPID)
    assert len(_alerts(db, u)) == 1 and fake.calls.count(ep) == 1  # no se repite


def test_posicion_correcta_no_alerta(db):
    u, _ = _setup(db)
    now = datetime.now(UTC)
    orders = [
        {
            "ticket": 5,
            "symbol": "XAUUSDm",
            "type": "buy_limit",
            "volume": 0.01,
            "price": 1990.0,
            "sl": 1985.0,
            "tp": None,
            "expiration": (now + timedelta(days=1)).isoformat(),
            "placed_at": now.isoformat(),
        }
    ]
    # riesgo ≈ (5+0.55)*100*0.01 = 5.55 USD de 500 = 1.1 %; R:R neto ≈ 1.8
    _sync(db, u, now, balance=500.0, positions=[_pos(now, tp=2010.0)], orders=orders)
    run_alerts(db, now, sender=Fake(), settings=VAPID)
    assert _alerts(db, u) == []


def test_limite_de_operaciones_superado(db):
    u, _ = _setup(db)
    now = datetime.now(UTC)
    deals = [_deal(i, 100 + i, "in", now - timedelta(minutes=60 - i)) for i in range(3)]  # límite perfil 100 = 2
    _sync(db, u, now, deals=deals)
    run_alerts(db, now, sender=Fake(), settings=VAPID)
    assert _kinds(db, u) == ["limite_operaciones"]
    run_alerts(db, now, sender=Fake(), settings=VAPID)
    assert len(_alerts(db, u)) == 1


def test_igualar_el_limite_no_alerta(db):
    u, _ = _setup(db)
    now = datetime.now(UTC)
    deals = [_deal(i, 100 + i, "in", now - timedelta(minutes=60 - i)) for i in range(2)]
    _sync(db, u, now, deals=deals)
    run_alerts(db, now, sender=Fake(), settings=VAPID)
    assert _alerts(db, u) == []


def test_perdida_diaria(db):
    u, _ = _setup(db)
    now = datetime.now(UTC)
    deals = [_deal(1, 7, "in", now - timedelta(hours=2)), _deal(2, 7, "out", now - timedelta(hours=1), profit=-6.0)]
    _sync(db, u, now, balance=100.0, deals=deals)  # inicio 106; 5 % = 5.3
    run_alerts(db, now, sender=Fake(), settings=VAPID)
    assert _kinds(db, u) == ["perdida_diaria"]


def test_regla_rota_riesgo_y_rr(db):
    u, _ = _setup(db)
    now = datetime.now(UTC)
    pos = [
        _pos(now, ticket=1, sl=1990.0, tp=2020.0, volume=0.1),  # riesgo 105 USD ≫ 3 %
        _pos(now, ticket=2, sl=1995.0, tp=2003.0, volume=0.01),  # R:R neto ≈ 0.44 < 1.5
    ]
    _sync(db, u, now, balance=1000.0, positions=pos)
    run_alerts(db, now, sender=Fake(), settings=VAPID)
    keys = sorted(a.dedupe_key.split(":", 2)[2] for a in _alerts(db, u))
    assert _kinds(db, u) == ["regla_rota", "regla_rota"]
    assert keys == ["1:riesgo", "2:rr"]


def test_regla_rota_abierta_en_pausa(db):
    u, _ = _setup(db)
    now = datetime.now(UTC)
    loss_at = now - timedelta(minutes=20)
    deals = [_deal(1, 7, "in", now - timedelta(minutes=40)), _deal(2, 7, "out", loss_at, profit=-1.0)]
    # abierta 10 min después de una pérdida (pausa de 30 min)
    _sync(db, u, now, balance=1000.0, positions=[_pos(now, opened=now - timedelta(minutes=10))], deals=deals)
    run_alerts(db, now, sender=Fake(), settings=VAPID)
    assert [a.dedupe_key.rsplit(":", 1)[1] for a in _alerts(db, u)] == ["estado"]


def test_posicion_abierta_antes_de_la_perdida_no_es_regla_rota(db):
    u, _ = _setup(db)
    now = datetime.now(UTC)
    deals = [_deal(2, 7, "out", now - timedelta(minutes=20), profit=-1.0)]
    _sync(db, u, now, balance=1000.0, positions=[_pos(now, opened=now - timedelta(minutes=50))], deals=deals)
    run_alerts(db, now, sender=Fake(), settings=VAPID)
    assert _alerts(db, u) == []


def test_pendiente_sin_expiracion(db):
    u, _ = _setup(db)
    now = datetime.now(UTC)
    o = {
        "ticket": 9,
        "symbol": "XAUUSDm",
        "type": "sell_stop",
        "volume": 0.01,
        "price": 1980.0,
        "sl": 1990.0,
        "tp": None,
        "expiration": None,
        "placed_at": now.isoformat(),
    }
    _sync(db, u, now, orders=[o])
    run_alerts(db, now, sender=Fake(), settings=VAPID)
    assert _kinds(db, u) == ["pendiente_sin_expiracion"]


def test_sin_vapid_guarda_y_no_envia_luego_reintenta(db):
    u, ep = _setup(db)
    now = datetime.now(UTC)
    _sync(db, u, now, positions=[_pos(now, sl=None)])
    fake = Fake()
    run_alerts(db, now, sender=fake, settings=NO_VAPID)
    a = _alerts(db, u)
    assert len(a) == 1 and a[0].sent_at is None and fake.calls == []
    run_alerts(db, now + timedelta(seconds=30), sender=fake, settings=VAPID)  # ya hay VAPID
    assert _alerts(db, u)[0].sent_at is not None and fake.calls.count(ep) == 1


def test_suscripcion_caducada_se_borra(db):
    u, ep = _setup(db)
    ep2 = f"https://push.example/{uuid.uuid4().hex}"
    db.add(PushSubscription(user_id=u.id, endpoint=ep2, p256dh="P", auth="A"))
    db.commit()
    now = datetime.now(UTC)
    _sync(db, u, now, positions=[_pos(now, sl=None)])
    fake = Fake(fail={ep: 410, ep2: 500})
    run_alerts(db, now, sender=fake, settings=VAPID)
    db.expire_all()
    eps = set(db.scalars(select(PushSubscription.endpoint).where(PushSubscription.user_id == u.id)))
    assert eps == {ep2}  # 410 borra; 500 se conserva
    assert _alerts(db, u)[0].sent_at is None  # nadie la recibió: se reintentará
