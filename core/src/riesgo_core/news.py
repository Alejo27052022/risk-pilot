"""Calendario económico de ForexFactory (JSON público `ff_calendar_thisweek.json`). Portado de iq-option-ai (`news`).

Solo parseo y reglas puras: sin red ni BD. Fechas a UTC, impacto normalizado a high | medium | low.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
IMPACTS = {"high": "high", "medium": "medium", "low": "low"}  # «Holiday» y similares se descartan
USD_LINKED = ("XAU", "BTC")  # el oro y el bitcoin siguen al dólar


@dataclass(frozen=True)
class NewsItem:
    event_at: datetime  # UTC
    currency: str
    impact: str  # high | medium | low
    title: str


def parse_calendar(raw) -> list[NewsItem]:
    """Lista JSON de ForexFactory → eventos. Ignora entradas mal formadas, sin zona horaria o sin impacto conocido."""
    out = []
    for e in raw if isinstance(raw, list) else []:
        try:
            impact = IMPACTS.get(str(e.get("impact", "")).strip().lower())
            currency = str(e.get("country", "")).strip().upper()
            at = datetime.fromisoformat(e["date"])
            if impact is None or len(currency) != 3 or not currency.isalpha() or at.tzinfo is None:
                continue
            out.append(NewsItem(at.astimezone(UTC), currency, impact, str(e.get("title", "")).strip()[:200]))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out


def currencies(symbol: str) -> set[str]:
    """Monedas cuyas noticias afectan al símbolo: XAUUSD → {USD}, BTCUSD → {USD}, EURUSD → {EUR, USD}."""
    code = (symbol or "").upper()[:6]
    if len(code) < 6:
        return set()
    base, quote = code[:3], code[3:6]
    return {quote} if base in USD_LINKED else {base, quote}
