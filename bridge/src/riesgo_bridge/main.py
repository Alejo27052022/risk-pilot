"""Bucle del puente: MT5 (inversor, solo lectura) → BrokerSnapshot → POST /bridge/snapshot.

Reintentos con espera exponencial; el log nunca incluye contraseñas ni el token.
"""

import json
import logging
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .client import push_snapshot
from .reader import connect, read_snapshot
from .settings import BridgeSettings

log = logging.getLogger("riesgo_bridge")


def load_since(path: str) -> datetime | None:
    try:
        return datetime.fromisoformat(json.loads(Path(path).read_text(encoding="utf-8"))["last_sync"])
    except (OSError, ValueError, KeyError):
        return None


def save_since(path: str, when: datetime) -> None:
    Path(path).write_text(json.dumps({"last_sync": when.isoformat()}), encoding="utf-8")


def backoff(failures: int, s: BridgeSettings) -> float:
    return min(s.interval_seconds * 2 ** max(failures, 0), s.max_backoff_seconds)


def run(
    s: BridgeSettings,
    mt5,
    push: Callable = push_snapshot,
    sleep: Callable[[float], None] = time.sleep,
    max_cycles: int | None = None,
) -> int:
    """Devuelve las sincronizaciones correctas. `max_cycles` limita el bucle (tests)."""
    failures = ok = cycles = 0
    connected = False
    while max_cycles is None or cycles < max_cycles:
        cycles += 1
        try:
            if not connected:
                connect(mt5, s)
                connected = True
            snap = read_snapshot(mt5, s, load_since(s.state_file))
            push(snap, s)
            save_since(s.state_file, snap.taken_at)
            log.info(
                "sincronizado: %d posiciones, %d órdenes, %d deals",
                len(snap.positions),
                len(snap.orders),
                len(snap.deals),
            )
            failures, ok = 0, ok + 1
            wait = s.interval_seconds
        except Exception as e:
            failures += 1
            connected = False  # reiniciar la conexión en el próximo intento
            wait = backoff(failures, s)
            log.warning("ciclo fallido (%s: %s); reintento en %.0f s", type(e).__name__, e, wait)
        if max_cycles is None or cycles < max_cycles:
            sleep(wait)
    return ok


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    s = BridgeSettings()
    if not s.bridge_token:
        raise SystemExit("Falta BRIDGE_TOKEN en .env (riesgo-api create-token bridge)")
    try:
        import MetaTrader5 as mt5  # noqa: PLC0415 (solo existe en Windows)
    except ImportError:
        raise SystemExit("MetaTrader5 no está instalado (solo Windows)") from None
    try:
        run(s, mt5)
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
