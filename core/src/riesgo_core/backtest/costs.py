"""Costos por símbolo a partir de SymbolSpec (contrato, spread, comisión) más un perfil de swap y deslizamiento."""

from dataclasses import dataclass

from ..types import SymbolSpec
from .simulator import Costs


@dataclass(frozen=True)
class CostProfile:
    slippage: float  # unidades de precio por lado
    swap_long: float  # fracción del nominal por noche
    swap_short: float
    nights: str  # "fx" | "diario"
    day_tz: str  # zona de la vela diaria


# XAUUSD: medido en demo Exness (oro-ai 26-10-2026). BTCUSD: valores PROVISIONALES (el swap real de BTCUSDm debe
# leerse del broker y confirmarse con el usuario); ver informe de F2.
PROFILES = {
    "XAUUSD": CostProfile(0.05, 0.000118, 0.0, "fx", "Europe/Athens"),
    "BTCUSD": CostProfile(5.0, 0.0002, 0.0002, "diario", "UTC"),
}
SCENARIOS = ("exness", "exness_caro")


def profile_for(spec: SymbolSpec) -> CostProfile:
    return PROFILES.get(spec.code, CostProfile(spec.spread / 2, 0.0002, 0.0002, "fx", "UTC"))


def costs_for(spec: SymbolSpec, scenario: str = "exness") -> Costs:
    """exness = costos del broker; exness_caro = sensibilidad (spread ×5/3, deslizamiento ×3, swap ×2)."""
    if scenario not in SCENARIOS:
        raise ValueError(f"escenario desconocido: {scenario}")
    p = profile_for(spec)
    caro = scenario == "exness_caro"
    return Costs(
        spread=spec.spread * (5 / 3 if caro else 1),
        slippage=p.slippage * (3 if caro else 1),
        swap=p.swap_long * (2 if caro else 1),
        swap_short=p.swap_short * (2 if caro else 1),
        commission=2 * spec.commission_per_lot,  # el campo es por lado
        contract=spec.contract_size,
        nights=p.nights,
    )
