"""Tipos de dominio compartidos por api, worker y bridge."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from .enums import DecisionStatus, Side, StrategyKind


class SymbolSpec(BaseModel):
    code: str  # símbolo canónico: XAUUSD, BTCUSD
    broker_code: str  # en el broker: XAUUSDm
    contract_size: float = Field(gt=0)
    spread: float = Field(ge=0)  # en unidades de precio
    commission_per_lot: float = Field(default=0, ge=0)  # USD por lote y lado
    min_lot: float = Field(default=0.01, gt=0)
    lot_step: float = Field(default=0.01, gt=0)
    digits: int = 2


class Signal(BaseModel):
    """Salida de una SignalSource. Precios absolutos en precio de gráfico (Bid), spec 008 §9 P4 (a)."""

    strategy_key: str
    symbol: str
    side: Side
    entry: float
    sl: float
    tp: float
    generated_at: datetime
    expires_at: datetime | None = None
    context: dict[str, Any] = {}


class TradePlan(BaseModel):
    """Operación que se quiere evaluar (manual o desde una señal). lot=None → el motor sugiere el máximo."""

    symbol: str
    side: Side
    entry: float
    sl: float | None
    tp: float | None
    lot: float | None = None
    strategy_key: str | None = None
    strategy_kind: StrategyKind | None = None
    short_mode: bool = False  # modo "TP/SL corto" (spec 008 §3.2)
    checklist_ok: bool | None = None
    emotion_tags: list[str] = []


class AccountState(BaseModel):
    balance: float
    day_start_balance: float
    trades_today: int = 0
    realized_pnl_today: float = 0
    consecutive_losses: int = 0
    last_loss_at: datetime | None = None
    open_positions: int = 0


class Reason(BaseModel):
    code: str  # estable, p. ej. "riesgo_excedido"
    message: str  # en español, para el usuario


class Decision(BaseModel):
    status: DecisionStatus
    reasons: list[Reason] = []
    lot: float | None = None  # lote evaluado (el del plan o, si no lo trae, lote_máx)
    risk_usd: float | None = None
    risk_pct: float | None = None
    reward_usd: float | None = None
    rr_net: float | None = None
    max_lot: float | None = None
    paused_until: datetime | None = None
    rule_set_version: int | None = None
