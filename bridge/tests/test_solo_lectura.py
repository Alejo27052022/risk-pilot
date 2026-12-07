"""El puente jamás debe poder enviar o modificar órdenes (spec 008 §5, §12)."""

import pathlib
import re

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
PROHIBIDAS = ["order_send", "order_check", "position_close", "TRADE_ACTION", "Close("]


def test_sin_funciones_de_ordenes():
    hallazgos = []
    for f in SRC.rglob("*.py"):
        code = f.read_text(encoding="utf-8")
        for p in PROHIBIDAS:
            if re.search(re.escape(p), code):
                hallazgos.append(f"{f.name}: {p}")
    assert not hallazgos, hallazgos
