"""Modelo de datos (spec 009 §3 en oro-ai; copia en specs/F0_base.md). Postgres.

Convenciones: ids BIGINT, tiempos timestamptz UTC, precios Numeric(20,8), dinero Numeric(18,4),
enums como VARCHAR validado en Python (riesgo_core.enums) para migrar sin ALTER TYPE.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

Price = Numeric(20, 8)
Money = Numeric(18, 4)
Pk = BigInteger


def _now():
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _user_fk():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


# ---------------------------------------------------------------- usuarios y acceso
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _now()


class ApiToken(Base):
    """Tokens de máquina (puente MT5). Se guarda solo el hash."""

    __tablename__ = "api_tokens"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    name: Mapped[str] = mapped_column(String(100))
    scope: Mapped[str] = mapped_column(String(30))  # bridge
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = _now()
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- configuración
class Symbol(Base):
    __tablename__ = "symbols"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # XAUUSD
    broker_code: Mapped[str] = mapped_column(String(30))  # XAUUSDm
    contract_size: Mapped[Decimal] = mapped_column(Price)
    spread: Mapped[Decimal] = mapped_column(Price)
    commission_per_lot: Mapped[Decimal] = mapped_column(Money, default=0)
    min_lot: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal("0.01"))
    lot_step: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal("0.01"))
    digits: Mapped[int] = mapped_column(SmallInteger, default=2)
    source: Mapped[str] = mapped_column(String(10), default="manual")  # manual | broker
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (CheckConstraint("contract_size > 0", name="contract_pos"),)


class RuleSet(Base):
    """Versión inmutable de la configuración de reglas (values = riesgo_core.config.RuleConfig en JSON).
    Cambiar reglas = insertar versión nueva; la vigente es la de mayor effective_from <= ahora."""

    __tablename__ = "rule_sets"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    version: Mapped[int] = mapped_column(Integer)
    values: Mapped[dict[str, Any]] = mapped_column(JSONB)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    note: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = _now()
    profiles: Mapped[list["CapitalProfileRow"]] = relationship(
        back_populates="rule_set", cascade="all, delete-orphan", order_by="CapitalProfileRow.min_balance"
    )
    __table_args__ = (UniqueConstraint("user_id", "version"),)


class CapitalProfileRow(Base):
    """Perfiles por capital de cada versión de reglas (copia materializada de values.profiles, para consultas)."""

    __tablename__ = "capital_profiles"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    rule_set_id: Mapped[int] = mapped_column(ForeignKey("rule_sets.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    min_balance: Mapped[Decimal] = mapped_column(Money)
    max_balance: Mapped[Decimal | None] = mapped_column(Money)
    max_trades_day: Mapped[int] = mapped_column(SmallInteger)
    max_risk_pct: Mapped[float] = mapped_column(Float)
    allowed_kinds: Mapped[list[str]] = mapped_column(ARRAY(String(20)))
    rule_set: Mapped[RuleSet] = relationship(back_populates="profiles")


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(20))
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()


# ---------------------------------------------------------------- cuentas y sincronización
class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    broker: Mapped[str] = mapped_column(String(30), default="exness")
    login: Mapped[int] = mapped_column(BigInteger)
    server: Mapped[str] = mapped_column(String(100))
    is_demo: Mapped[bool] = mapped_column(Boolean)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    investor_password_enc: Mapped[bytes | None] = mapped_column(LargeBinary)  # Fernet; solo lectura
    sync_source: Mapped[str] = mapped_column(String(20), default="bridge")  # bridge | metaapi
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now()
    __table_args__ = (UniqueConstraint("broker", "server", "login"),)


class BalanceSnapshot(Base):
    __tablename__ = "balance_snapshots"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    balance: Mapped[Decimal] = mapped_column(Money)
    equity: Mapped[Decimal] = mapped_column(Money)
    __table_args__ = (UniqueConstraint("account_id", "taken_at"),)


class Position(Base):
    """Posiciones abiertas: espejo de la última instantánea (se borran las que ya no vienen)."""

    __tablename__ = "positions"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    ticket: Mapped[int] = mapped_column(BigInteger)
    symbol: Mapped[str] = mapped_column(String(30))
    side: Mapped[str] = mapped_column(String(4))
    volume: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    price_open: Mapped[Decimal] = mapped_column(Price)
    sl: Mapped[Decimal | None] = mapped_column(Price)
    tp: Mapped[Decimal | None] = mapped_column(Price)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    profit: Mapped[Decimal] = mapped_column(Money)
    swap: Mapped[Decimal] = mapped_column(Money, default=0)
    magic: Mapped[int] = mapped_column(BigInteger, default=0)
    comment: Mapped[str] = mapped_column(String(100), default="")
    updated_at: Mapped[datetime] = _now()
    __table_args__ = (UniqueConstraint("account_id", "ticket"),)


class Order(Base):
    """Órdenes pendientes: espejo de la última instantánea."""

    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    ticket: Mapped[int] = mapped_column(BigInteger)
    symbol: Mapped[str] = mapped_column(String(30))
    type: Mapped[str] = mapped_column(String(20))
    volume: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    price: Mapped[Decimal] = mapped_column(Price)
    sl: Mapped[Decimal | None] = mapped_column(Price)
    tp: Mapped[Decimal | None] = mapped_column(Price)
    expiration: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("account_id", "ticket"),)


class Deal(Base):
    """Historial de ejecuciones (solo se añade). Base del diario y del estado diario."""

    __tablename__ = "deals"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    ticket: Mapped[int] = mapped_column(BigInteger)
    position_id: Mapped[int] = mapped_column(BigInteger, index=True)
    symbol: Mapped[str] = mapped_column(String(30))
    side: Mapped[str] = mapped_column(String(4))
    entry: Mapped[str] = mapped_column(String(5))  # in | out | inout
    volume: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    price: Mapped[Decimal] = mapped_column(Price)
    profit: Mapped[Decimal] = mapped_column(Money)
    commission: Mapped[Decimal] = mapped_column(Money, default=0)
    swap: Mapped[Decimal] = mapped_column(Money, default=0)
    fee: Mapped[Decimal] = mapped_column(Money, default=0)
    magic: Mapped[int] = mapped_column(BigInteger, default=0)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    __table_args__ = (UniqueConstraint("account_id", "ticket"),)


class DayState(Base):
    """Caché recalculable desde deals: estado del día de trading (zona de RuleConfig.timezone)."""

    __tablename__ = "day_states"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    start_balance: Mapped[Decimal] = mapped_column(Money)
    trades_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    consecutive_losses: Mapped[int] = mapped_column(SmallInteger, default=0)
    realized_pnl: Mapped[Decimal] = mapped_column(Money, default=0)
    status: Mapped[str] = mapped_column(String(12))  # DecisionStatus
    paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(300), default="")
    updated_at: Mapped[datetime] = _now()
    __table_args__ = (UniqueConstraint("account_id", "day"),)


# ---------------------------------------------------------------- estrategias y validación
class Strategy(Base):
    __tablename__ = "strategies"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    key: Mapped[str] = mapped_column(String(30), unique=True)  # H7, H8, H9, CL_MACD...
    name: Mapped[str] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(30))  # oro-ai | iq-option-ai (portada)
    kind: Mapped[str] = mapped_column(String(10))  # StrategyKind
    symbols: Mapped[list[str]] = mapped_column(ARRAY(String(20)))
    timeframe: Mapped[str] = mapped_column(String(5))
    status: Mapped[str] = mapped_column(String(12), default="observacion")  # StrategyStatus
    status_reason: Mapped[str] = mapped_column(String(300), default="Sin validación fuera de muestra")
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    hypothesis: Mapped[str] = mapped_column(String(100), default="")  # referencia al preregistro
    created_at: Mapped[datetime] = _now()


class Backtest(Base):
    __tablename__ = "backtests"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    strategy_id: Mapped[int] = mapped_column(ForeignKey("strategies.id", ondelete="CASCADE"), index=True)
    symbol: Mapped[str] = mapped_column(String(20))
    partition: Mapped[str] = mapped_column(String(12))  # Partition
    cost_scenario: Mapped[str] = mapped_column(String(20))
    params_hash: Mapped[str] = mapped_column(String(64))
    n_trades: Mapped[int] = mapped_column(Integer)
    expectancy_r: Mapped[float | None] = mapped_column(Float)
    metrics: Mapped[dict] = mapped_column(JSONB)  # win rate, PF, DD, racha, bootstrap...
    code_version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = _now()


class MonteCarloRun(Base):
    __tablename__ = "montecarlo_runs"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    backtest_id: Mapped[int] = mapped_column(ForeignKey("backtests.id", ondelete="CASCADE"), index=True)
    capital: Mapped[Decimal] = mapped_column(Money)
    lot: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    n_paths: Mapped[int] = mapped_column(Integer)
    horizon_trades: Mapped[int] = mapped_column(Integer)
    p_ruin: Mapped[float] = mapped_column(Float)
    dd_p95: Mapped[float | None] = mapped_column(Float)
    ruin_definition: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _now()


# ---------------------------------------------------------------- señales y decisiones
class SignalRow(Base):
    __tablename__ = "signals"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    strategy_id: Mapped[int] = mapped_column(ForeignKey("strategies.id", ondelete="CASCADE"))
    symbol_id: Mapped[int] = mapped_column(ForeignKey("symbols.id"))
    side: Mapped[str] = mapped_column(String(4))
    entry: Mapped[Decimal] = mapped_column(Price)
    sl: Mapped[Decimal] = mapped_column(Price)
    tp: Mapped[Decimal] = mapped_column(Price)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    context: Mapped[dict] = mapped_column(JSONB, default=dict)
    __table_args__ = (UniqueConstraint("strategy_id", "symbol_id", "generated_at"),)


class Recommendation(Base):
    """Señal + decisión del motor. La web solo lee esta tabla, nunca signals directamente."""

    __tablename__ = "recommendations"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("signals.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    rule_set_id: Mapped[int] = mapped_column(ForeignKey("rule_sets.id"))
    decision: Mapped[str] = mapped_column(String(12))  # DecisionStatus
    reasons: Mapped[list] = mapped_column(JSONB, default=list)
    lot: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    risk_usd: Mapped[Decimal | None] = mapped_column(Money)
    risk_pct: Mapped[float | None] = mapped_column(Float)
    rr_net: Mapped[float | None] = mapped_column(Float)
    hist_stats: Mapped[dict] = mapped_column(JSONB, default=dict)  # escenarios con probabilidad histórica
    created_at: Mapped[datetime] = _now()


class TradePlanRow(Base):
    """Plan manual evaluado por el motor (calculadora + checklist + emoción) antes de operar."""

    __tablename__ = "trade_plans"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    symbol_id: Mapped[int] = mapped_column(ForeignKey("symbols.id"))
    recommendation_id: Mapped[int | None] = mapped_column(ForeignKey("recommendations.id", ondelete="SET NULL"))
    side: Mapped[str] = mapped_column(String(4))
    entry: Mapped[Decimal] = mapped_column(Price)
    sl: Mapped[Decimal | None] = mapped_column(Price)
    tp: Mapped[Decimal | None] = mapped_column(Price)
    lot: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    rule_set_id: Mapped[int] = mapped_column(ForeignKey("rule_sets.id"))
    decision: Mapped[str] = mapped_column(String(12))
    reasons: Mapped[list] = mapped_column(JSONB, default=list)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    position_ticket: Mapped[int | None] = mapped_column(BigInteger)  # vínculo con la operación real
    created_at: Mapped[datetime] = _now()


# ---------------------------------------------------------------- psicología y diario
class ChecklistItem(Base):
    __tablename__ = "checklist_items"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    text: Mapped[str] = mapped_column(String(300))
    position: Mapped[int] = mapped_column(SmallInteger)
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ChecklistResponse(Base):
    __tablename__ = "checklist_responses"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("trade_plans.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("checklist_items.id", ondelete="CASCADE"))
    checked: Mapped[bool] = mapped_column(Boolean)
    __table_args__ = (UniqueConstraint("plan_id", "item_id"),)


class EmotionLog(Base):
    __tablename__ = "emotion_logs"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("trade_plans.id", ondelete="SET NULL"))
    score: Mapped[int] = mapped_column(SmallInteger)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (CheckConstraint("score BETWEEN 1 AND 5", name="score_1_5"),)


class JournalEntry(Base):
    __tablename__ = "journal_entries"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    position_id: Mapped[int | None] = mapped_column(BigInteger)  # id de posición del broker (agrupa deals)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("trade_plans.id", ondelete="SET NULL"))
    reason: Mapped[str] = mapped_column(Text, default="")
    mistakes: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    screenshot_path: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (UniqueConstraint("account_id", "position_id"),)


# ---------------------------------------------------------------- noticias, alertas, IA
class NewsEvent(Base):
    __tablename__ = "news_events"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    source: Mapped[str] = mapped_column(String(20), default="forexfactory")
    event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    currency: Mapped[str] = mapped_column(String(5))
    impact: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(200))
    fetched_at: Mapped[datetime] = _now()
    __table_args__ = (UniqueConstraint("source", "event_at", "currency", "title"),)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))  # AlertKind
    severity: Mapped[str] = mapped_column(String(10), default="alta")
    dedupe_key: Mapped[str] = mapped_column(String(120), unique=True)  # evita repetir la misma alerta
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = _now()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ack_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = _now()


class AiReview(Base):
    __tablename__ = "ai_reviews"
    id: Mapped[int] = mapped_column(Pk, primary_key=True)
    user_id: Mapped[int] = _user_fk()
    kind: Mapped[str] = mapped_column(String(10))  # plan | semanal
    ref_type: Mapped[str | None] = mapped_column(String(30))
    ref_id: Mapped[int | None] = mapped_column(BigInteger)
    model: Mapped[str] = mapped_column(String(60))
    input: Mapped[dict] = mapped_column(JSONB)
    output: Mapped[str] = mapped_column(Text)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = _now()
