import json
from datetime import UTC, datetime
from pathlib import Path

from riesgo_core.news import currencies, parse_calendar

FIXTURE = Path(__file__).parent / "fixtures" / "ff_calendar.json"


def _items():
    return parse_calendar(json.loads(FIXTURE.read_text(encoding="utf-8")))


def test_parse_normalizes_utc_and_impact_and_skips_garbage():
    items = _items()
    assert [(i.currency, i.impact) for i in items] == [("USD", "high"), ("USD", "medium"), ("EUR", "low")]
    assert items[0].event_at == datetime(2026, 12, 4, 13, 30, tzinfo=UTC)  # 08:30 NY (UTC-5)
    assert items[0].title == "Non-Farm Employment Change"


def test_parse_not_a_list_is_empty():
    assert parse_calendar({"error": "rate limit"}) == []
    assert parse_calendar(None) == []


def test_currencies_gold_and_bitcoin_follow_usd():
    assert currencies("XAUUSD") == {"USD"}
    assert currencies("BTCUSD") == {"USD"}
    assert currencies("btcusdm") == {"USD"}
    assert currencies("EURUSD") == {"EUR", "USD"}
    assert currencies("") == set()
