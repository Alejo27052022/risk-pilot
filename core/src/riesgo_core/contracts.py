"""Contrato bridge → API (F5). El puente envía instantáneas de solo lectura; la API las concilia."""

from datetime import datetime

from pydantic import BaseModel

from .enums import Side


class PositionIn(BaseModel):
    ticket: int
    symbol: str
    side: Side
    volume: float
    price_open: float
    sl: float | None
    tp: float | None
    opened_at: datetime
    profit: float
    swap: float = 0
    magic: int = 0
    comment: str = ""


class OrderIn(BaseModel):
    ticket: int
    symbol: str
    type: str  # buy_limit, sell_stop...
    volume: float
    price: float
    sl: float | None
    tp: float | None
    expiration: datetime | None
    placed_at: datetime


class DealIn(BaseModel):
    ticket: int
    position_id: int
    symbol: str
    side: Side
    entry: str  # in | out | inout
    volume: float
    price: float
    profit: float
    commission: float = 0
    swap: float = 0
    fee: float = 0
    magic: int = 0
    executed_at: datetime


class SymbolSpecIn(BaseModel):
    broker_code: str
    contract_size: float
    spread: float
    min_lot: float
    lot_step: float
    digits: int


class BrokerSnapshot(BaseModel):
    login: int
    server: str
    is_demo: bool
    taken_at: datetime
    balance: float
    equity: float
    currency: str = "USD"
    positions: list[PositionIn] = []
    orders: list[OrderIn] = []
    deals: list[DealIn] = []  # desde la última sincronización
    symbols: list[SymbolSpecIn] = []
