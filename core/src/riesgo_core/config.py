"""Esquema de configuración de reglas (se guarda en rule_sets.values). Defaults de spec 008 §3.2, todos editables."""

from pydantic import BaseModel, Field, model_validator

from .enums import StrategyKind


class CapitalProfile(BaseModel):
    name: str
    min_balance: float = Field(ge=0)
    max_balance: float | None = None  # None = sin tope
    max_trades_day: int = Field(ge=0)
    max_risk_pct: float = Field(gt=0, le=100)
    allowed_kinds: list[StrategyKind]

    @model_validator(mode="after")
    def _rango(self):
        if self.max_balance is not None and self.max_balance <= self.min_balance:
            raise ValueError("max_balance debe ser mayor que min_balance")
        return self


class RuleConfig(BaseModel):
    max_trades_day: int = Field(default=2, ge=0)
    max_trades_day_short_mode: int = Field(default=1, ge=0)
    daily_loss_pct: float = Field(default=5.0, gt=0, le=100)
    max_risk_pct: float = Field(default=3.0, gt=0, le=100)
    min_rr: float = Field(default=1.5, ge=0)
    require_sl: bool = True
    pause_after_loss_min: int = Field(default=30, ge=0)
    news_block_min: int = Field(default=60, ge=0)
    news_impacts: list[str] = ["high"]
    news_fail_closed: bool = True  # sin calendario → bloquear por precaución (spec 009 §1 P7)
    stop_day_consecutive_losses: int = Field(default=2, ge=1)
    stop_day_emotion_tags: list[str] = ["revancha"]
    require_checklist: bool = True
    require_pending_expiration: bool = True
    loosen_next_day: bool = True  # relajar entra en vigor al día siguiente (spec 009 §2.1, aprobado 07-12)
    timezone: str = "America/Guayaquil"  # define el "día" de trading
    profiles: list[CapitalProfile] = Field(
        default_factory=lambda: [
            CapitalProfile(
                name="Menos de 50",
                min_balance=0,
                max_balance=50,
                max_trades_day=1,
                max_risk_pct=3.0,
                allowed_kinds=[StrategyKind.SWING, StrategyKind.INTRADIA],
            ),
            CapitalProfile(
                name="50 a 200",
                min_balance=50,
                max_balance=200,
                max_trades_day=2,
                max_risk_pct=3.0,
                allowed_kinds=list(StrategyKind),
            ),
            CapitalProfile(
                name="Más de 200",
                min_balance=200,
                max_balance=None,
                max_trades_day=2,
                max_risk_pct=3.0,
                allowed_kinds=list(StrategyKind),
            ),
        ]
    )

    def profile_for(self, balance: float) -> CapitalProfile | None:
        for p in self.profiles:
            if balance >= p.min_balance and (p.max_balance is None or balance < p.max_balance):
                return p
        return None


DEFAULT_SYMBOLS = [
    {"code": "XAUUSD", "broker_code": "XAUUSDm", "contract_size": 100, "spread": 0.55, "digits": 3},
    {"code": "BTCUSD", "broker_code": "BTCUSDm", "contract_size": 1, "spread": 40, "digits": 2},
]

DEFAULT_CHECKLIST = [
    "Tendencia confirmada en M15 y H1",
    "Nivel marcado en el gráfico",
    "Cierre de vela M5 confirmado (no basta la mecha)",
    "Entrada en retest, sin perseguir el precio",
    "Sin noticias de alto impacto cercanas",
]
