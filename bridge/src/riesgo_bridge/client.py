"""Puente MT5 de solo lectura. PROHIBIDO usar funciones que envían o modifican órdenes (ver tests)."""

import httpx

from riesgo_core.contracts import BrokerSnapshot

from .settings import BridgeSettings


def push_snapshot(snap: BrokerSnapshot, s: BridgeSettings, client: httpx.Client | None = None) -> None:
    """POST /bridge/snapshot. Lanza si la API responde con error (el token nunca se registra)."""
    post = client.post if client else httpx.post
    r = post(
        f"{s.api_url}/bridge/snapshot",
        content=snap.model_dump_json(),
        headers={"Authorization": f"Bearer {s.bridge_token}", "Content-Type": "application/json"},
        timeout=20,
    )
    r.raise_for_status()
