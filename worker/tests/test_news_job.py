"""Job de noticias: descarga con httpx (transporte simulado, sin red) y tolerancia a fallos."""

import json
import logging
from pathlib import Path

import httpx

from riesgo_worker import news as job
from riesgo_worker.jobs import JOBS

FIXTURE = Path(__file__).resolve().parents[2] / "core" / "tests" / "fixtures" / "ff_calendar.json"


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": job.USER_AGENT})


def test_job_registered_hourly():
    j = next(j for j in JOBS if j.id == "news")
    assert j.seconds == 3600 and j.func is job.run_news


def test_fetch_parses_fixture_and_sends_generic_user_agent():
    seen = {}

    def handler(request):
        seen["ua"], seen["url"] = request.headers["user-agent"], str(request.url)
        return httpx.Response(200, json=json.loads(FIXTURE.read_text(encoding="utf-8")))

    cfg = job.NewsSettings(_env_file=None)
    items = job.fetch_calendar(cfg, _client(handler))
    assert [(i.currency, i.impact) for i in items] == [("USD", "high"), ("USD", "medium"), ("EUR", "low")]
    assert seen["ua"] == "risk-pilot/1.0" and seen["url"].endswith("ff_calendar_thisweek.json")


def test_download_failures_do_not_raise_nor_touch_db(caplog, monkeypatch):
    monkeypatch.setattr(job, "session_factory", lambda: (_ for _ in ()).throw(AssertionError("sin BD")))
    cfg = job.NewsSettings(_env_file=None)
    for handler in (
        lambda r: httpx.Response(429, text="slow down"),
        lambda r: httpx.Response(200, json={"error": "no es lista"}),
        lambda r: httpx.Response(200, text="<html>no json</html>"),
        lambda r: (_ for _ in ()).throw(httpx.ConnectTimeout("timeout")),
    ):
        with caplog.at_level(logging.WARNING, logger="riesgo_worker.news"):
            assert job.run_news(cfg, _client(handler)) == 0
    assert caplog.text.count("no se pudo descargar") == 4
