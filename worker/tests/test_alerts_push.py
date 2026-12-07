"""Web Push sin BD: con VAPID ausente no se envía nada."""

from riesgo_api.settings import Settings
from riesgo_worker.push import send_push, vapid_configured


def test_vapid_configurado():
    assert not vapid_configured(Settings(vapid_public_key="a", vapid_private_key=""))
    assert vapid_configured(Settings(vapid_public_key="a", vapid_private_key="b"))


def test_sin_vapid_no_toca_la_bd_ni_envia():
    llamadas = []
    n = send_push(None, 1, {"title": "x"}, settings=Settings(), sender=lambda **kw: llamadas.append(kw))
    assert n == 0 and llamadas == []
