"""Agregados puros de F6 (sin BD)."""

from datetime import UTC, datetime

from riesgo_api.stats import (
    NO_STRATEGY,
    day_status,
    expectancy_by_strategy,
    loss_streak,
    mistakes_ranking,
    period_starts,
    pnl_by_period,
    trades_remaining,
)

TZ = "America/Guayaquil"  # UTC-5, sin horario de verano
NOW = datetime(2026, 12, 9, 3, 0, tzinfo=UTC)  # martes 8-dic 22:00 en Guayaquil (ya es miércoles en UTC)


def test_inicios_de_periodo_en_zona_local():
    s = period_starts(NOW, TZ)
    assert s["day"] == datetime(2026, 12, 8, 5, 0, tzinfo=UTC)
    assert s["week"] == datetime(2026, 12, 7, 5, 0, tzinfo=UTC)  # lunes
    assert s["month"] == datetime(2026, 12, 1, 5, 0, tzinfo=UTC)


def test_pnl_por_periodo_cruzando_medianoche_utc():
    rows = [
        (datetime(2026, 12, 9, 2, 0, tzinfo=UTC), -10.0),  # 21:00 local del 8: hoy aunque en UTC sea 9
        (datetime(2026, 12, 8, 6, 0, tzinfo=UTC), 30.0),  # 01:00 local del 8: hoy
        (datetime(2026, 12, 8, 4, 0, tzinfo=UTC), 7.0),  # 23:00 local del 7 (lunes): semana, no hoy
        (datetime(2026, 12, 1, 6, 0, tzinfo=UTC), 100.0),  # 1-dic local: mes, no semana
        (datetime(2026, 12, 1, 3, 0, tzinfo=UTC), 1000.0),  # 30-nov local: fuera del mes
        (datetime(2026, 12, 9, 4, 0, tzinfo=UTC), 999.0),  # futuro: se ignora
    ]
    r = pnl_by_period(rows, NOW, TZ)
    assert (r["day"], r["week"], r["month"]) == (20.0, 27.0, 127.0)
    days = {d["day"]: d["pnl"] for d in r["by_day"]}
    assert days["2026-12-08"] == 20.0 and days["2026-12-07"] == 7.0 and days["2026-11-30"] == 1000.0


def test_racha_de_perdidas():
    assert loss_streak([]) == 0
    assert loss_streak([-1, 5, -2, -3]) == 2
    assert loss_streak([-1, -2, 0.0]) == 0
    assert loss_streak([3, -1, -1, -1]) == 3


def test_errores_mas_repetidos():
    r = mistakes_ranking([["FOMO", "sin SL"], ["fomo"], ["Sin sl", "moví el SL"], ["fomo", "fomo"], []])
    assert r[0] == {"mistake": "FOMO", "count": 3}
    assert r[1] == {"mistake": "sin SL", "count": 2}
    assert r[2] == {"mistake": "moví el SL", "count": 1}
    assert len(mistakes_ranking([["a"], ["b"], ["c"]], limit=2)) == 2


def test_operaciones_restantes():
    assert trades_remaining(2, 1) == 1
    assert trades_remaining(2, 5) == 0


def test_estado_del_dia():
    paused = datetime(2026, 12, 9, 4, 0, tzinfo=UTC)
    assert day_status(None, None, NOW, 2, False)[0] == "permitido"
    assert day_status("en_pausa", paused, NOW, 2, False)[0] == "en_pausa"
    assert day_status("en_pausa", datetime(2026, 12, 9, 2, 0, tzinfo=UTC), NOW, 2, False)[0] == "permitido"
    assert day_status("permitido", None, NOW, 0, False)[0] == "bloqueado"
    assert day_status("permitido", None, NOW, 1, True)[0] == "bloqueado"
    assert day_status("bloqueado", None, NOW, 1, False)[0] == "bloqueado"


def test_expectativa_por_estrategia():
    r = expectancy_by_strategy([("H7", 20.0, 10.0), ("H7", -10.0, 10.0), ("H7", 5.0, None), (None, -4.0, None)])
    assert r["H7"]["n_trades"] == 3 and r["H7"]["total_pnl"] == 15.0
    assert r["H7"]["expectancy_r"] == 0.5 and r["H7"]["n_with_risk"] == 2
    assert round(r["H7"]["win_rate"], 4) == round(2 / 3, 4)
    assert r[NO_STRATEGY]["n_trades"] == 1 and r[NO_STRATEGY]["expectancy_r"] is None


def test_motivos_del_dia_con_codigos_estables():
    codes = lambda *a: [r["code"] for r in day_status(*a)[1]]  # noqa: E731
    assert codes(None, None, NOW, 2, False) == []
    assert codes("bloqueado", None, NOW, 1, False) == ["dia_bloqueado"]
    assert codes("en_pausa", datetime(2026, 12, 9, 4, 0, tzinfo=UTC), NOW, 1, False) == ["pausa"]
    assert codes("permitido", None, NOW, 0, True) == ["perdida_diaria", "sin_operaciones"]
    assert all(set(r) == {"code", "message"} for r in day_status("bloqueado", None, NOW, 0, True)[1])


def test_day_status_usa_motivo_guardado():
    from datetime import UTC, datetime

    from riesgo_api.stats import day_status

    st, why = day_status("bloqueado", None, datetime.now(UTC), 0, False, "2 pérdidas seguidas")
    assert st == "bloqueado"
    assert [r["message"] for r in why] == ["2 pérdidas seguidas", "Sin operaciones restantes hoy"]
    _, why = day_status("bloqueado", None, datetime.now(UTC), 0, False, "Ya hiciste 2 de 2 operaciones permitidas hoy")
    assert [r["message"] for r in why] == ["Ya hiciste 2 de 2 operaciones permitidas hoy"]
