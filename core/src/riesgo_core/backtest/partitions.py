"""Particiones fijas (oro-ai spec 001) y registro de aperturas de validación y reserva (spec 003).

Exploración se usa libremente. Validación y reserva se abren UNA vez por hipótesis. En la app el registro de
aperturas son las filas de `backtests` (ver riesgo_api.backtests); `open_partition` con archivo JSONL se
conserva de oro-ai para uso independiente. Las particiones de BTC las decide el usuario: sin valor por defecto.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

PARTITIONS = {
    "exploracion": (datetime(2009, 1, 1, tzinfo=UTC), datetime(2021, 1, 1, tzinfo=UTC)),
    "validacion": (datetime(2021, 1, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)),
    "reserva": (datetime(2024, 1, 1, tzinfo=UTC), datetime(2100, 1, 1, tzinfo=UTC)),
}
GUARDED = ("validacion", "reserva")
ORDER = ("exploracion", "validacion", "reserva")


class PartitionError(Exception):
    pass


def parse_partitions(raw: str | dict | None):
    """JSON {"exploracion": ["2018-01-01", "2021-01-01"], "validacion": [...], "reserva": [...]} → tabla.
    Devuelve None si no está definida (BTC: el job omite el símbolo)."""
    if not raw:
        return None
    data = json.loads(raw) if isinstance(raw, str) else raw
    if set(data) != set(ORDER):
        raise PartitionError(f"se requieren las tres particiones: {', '.join(ORDER)}")
    table = {}
    for name in ORDER:
        a, b = (datetime.fromisoformat(x).replace(tzinfo=UTC) for x in data[name])
        if a >= b:
            raise PartitionError(f"{name}: inicio debe ser anterior al fin")
        table[name] = (a, b)
    if not (table["exploracion"][1] <= table["validacion"][0] and table["validacion"][1] <= table["reserva"][0]):
        raise PartitionError("las particiones no pueden solaparse y deben ir en orden")
    return table


def opened(log_path):
    path = Path(log_path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def open_partition(name, hypothesis=None, log_path="data/aperturas.jsonl", table=None):
    """(inicio, fin) de la partición; registra y limita las aperturas protegidas."""
    table = table or PARTITIONS
    if name not in table:
        raise PartitionError(f"Partición desconocida: {name}")
    if name in GUARDED:
        if not hypothesis:
            raise PartitionError(f"{name} requiere el id de una hipótesis preregistrada (spec 003)")
        if any(x["particion"] == name and x["hipotesis"] == hypothesis for x in opened(log_path)):
            raise PartitionError(f"{hypothesis} ya abrió {name}: una sola pasada por hipótesis")
        path = Path(log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps({"particion": name, "hipotesis": hypothesis, "hora_utc": datetime.now(UTC).isoformat()})
                + "\n"
            )
    return table[name]
