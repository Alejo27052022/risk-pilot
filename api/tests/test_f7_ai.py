"""F7 · Revisor IA con cliente simulado (nunca se llama a la API real de Anthropic)."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from sqlalchemy import select

from riesgo_api.ai_review import SYSTEM_PROMPT, AiSettings, Reviewer, make_reviewer, structure_plan_review
from riesgo_api.models import (
    Account,
    AiReview,
    Backtest,
    ChecklistItem,
    ChecklistResponse,
    Deal,
    EmotionLog,
    JournalEntry,
    RuleSet,
    Strategy,
    Symbol,
    TradePlanRow,
    User,
)
from riesgo_api.routers.ai import get_reviewer
from riesgo_api.security import hash_password
from riesgo_api.seed import seed_global, seed_user

PW = "clave-segura-123"
SECRET = "sk-ant-SECRETO-no-filtrar"
REVIEW_JSON = json.dumps(
    {"veredicto": "alineado", "puntos_a_revisar": ["Revisa el SL"], "recordatorio_reglas": ["Riesgo máx. 1 %"]}
)


class FakeClient:
    def __init__(self, text=REVIEW_JSON, error=None):
        self.calls: list[dict] = []
        self.text, self.error = text, error
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=self.text)],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=100, cache_creation_input_tokens=50, cache_read_input_tokens=10, output_tokens=40
            ),
        )


def _settings(**kw):
    return AiSettings(_env_file=None, **({"anthropic_api_key": "k"} | kw))


@pytest.fixture
def fake(client):
    fc = FakeClient()
    client.app.dependency_overrides[get_reviewer] = lambda: Reviewer(fc, _settings())
    yield fc
    client.app.dependency_overrides.clear()


def _user(db):
    u = User(email=f"{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password(PW))
    db.add(u)
    db.flush()
    seed_global(db)
    seed_user(db, u.id)
    db.commit()
    return u


def _login(client, db):
    u = _user(db)
    assert client.post("/auth/login", json={"email": u.email, "password": PW}).status_code == 200
    return u


def _plan(db, user, decision="OK", **kw):
    rs = db.scalar(select(RuleSet).where(RuleSet.user_id == user.id))
    sym = db.scalar(select(Symbol).where(Symbol.code == "XAUUSD"))
    p = TradePlanRow(
        user_id=user.id,
        symbol_id=sym.id,
        side="buy",
        entry=2000,
        sl=1998,
        tp=2005,
        lot=0.01,
        rule_set_id=rs.id,
        decision=decision,
        reasons=[{"code": "noticias", "message": "Noticia próxima"}],
        metrics={"risk_pct": 0.5},
        **kw,
    )
    db.add(p)
    db.commit()
    return p


# ---------------------------------------------------------------- prompt
def test_prompt_contiene_cada_prohibicion():
    p = SYSTEM_PROMPT.lower()
    for frag in [
        "predecir la dirección del precio",
        "certezas",
        "probabilidades inventadas",
        "aumentar el lote",
        "martingala",
        "cuenta real",
        "no es tu función",
        "bloqueado",
        "en_pausa",
        "no_viable",
        "el motor manda",
    ]:
        assert frag in p, frag


def test_modelos_por_defecto_y_configurables():
    s = AiSettings(_env_file=None)
    assert (s.ai_model_review, s.ai_model_weekly) == ("claude-haiku-5-5", "claude-sonnet-5-5")
    s2 = _settings(ai_model_review="m-a", ai_model_weekly="m-b")
    fc = FakeClient()
    r = Reviewer(fc, s2)
    r.review_plan({"x": 1})
    r.weekly({"x": 1})
    assert [c["model"] for c in fc.calls] == ["m-a", "m-b"]


def test_llamada_con_cache_control_y_sin_parametros_prohibidos():
    fc = FakeClient()
    Reviewer(fc, _settings()).review_plan({"plan": 1})
    call = fc.calls[0]
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert call["system"][0]["text"] == SYSTEM_PROMPT
    for k in ("temperature", "top_p", "top_k"):
        assert k not in call


def test_sin_clave_make_reviewer_falla():
    with pytest.raises(Exception, match="ANTHROPIC_API_KEY"):
        make_reviewer(AiSettings(_env_file=None, anthropic_api_key=""))


def test_el_motor_manda_en_el_veredicto():
    assert structure_plan_review(REVIEW_JSON, "BLOQUEADO")["veredicto"] == "no_alineado"
    assert structure_plan_review(REVIEW_JSON, "OK")["veredicto"] == "alineado"
    assert structure_plan_review("texto libre", "OK")["puntos_a_revisar"] == ["texto libre"]
    assert structure_plan_review("```json\n" + REVIEW_JSON + "\n```", "OK")["veredicto"] == "alineado"


# ---------------------------------------------------------------- /ai/review-plan
def test_review_plan_guarda_y_arma_contexto(client, db, fake):
    u = _login(client, db)
    plan = _plan(db, u, "ADVERTENCIA")
    items = list(db.scalars(select(ChecklistItem).where(ChecklistItem.user_id == u.id)))
    db.add(ChecklistResponse(plan_id=plan.id, item_id=items[0].id, checked=True))
    db.add(EmotionLog(user_id=u.id, plan_id=plan.id, score=2, tags=["ansiedad"]))
    sid = db.scalar(select(Strategy.id).limit(1))
    db.add(
        Backtest(
            strategy_id=sid,
            symbol="XAUUSD",
            partition="test",
            cost_scenario="base",
            params_hash="h",
            n_trades=120,
            expectancy_r=-0.05,
            metrics={"win_rate": 0.4},
            code_version="t",
        )
    )
    db.commit()

    r = client.post("/ai/review-plan", json={"plan_id": plan.id, "note": "me siento seguro"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["veredicto"] == "alineado" and b["decision_motor"] == "ADVERTENCIA"
    assert b["puntos_a_revisar"] == ["Revisa el SL"]
    assert b["input_tokens"] == 160 and b["output_tokens"] == 40

    row = db.get(AiReview, b["id"])
    assert (row.kind, row.ref_type, row.ref_id, row.user_id) == ("plan", "trade_plan", plan.id, u.id)
    assert row.model == "claude-haiku-5-5" and row.input_tokens == 160 and row.output_tokens == 40
    ctx = row.input
    assert ctx["decision_motor"]["estado"] == "ADVERTENCIA"
    assert ctx["nota_usuario"] == "me siento seguro"
    assert ctx["emociones_recientes"][0]["puntaje_1_a_5"] == 2
    assert any(c["marcado"] for c in ctx["checklist"])
    assert ctx["reglas_vigentes"]["version"] >= 1
    assert fake.calls[0]["model"] == "claude-haiku-5-5"
    assert fake.calls[0]["system"][0]["cache_control"]["type"] == "ephemeral"


def test_review_plan_bloqueado_nunca_favorable(client, db, fake):
    u = _login(client, db)
    plan = _plan(db, u, "BLOQUEADO")
    r = client.post("/ai/review-plan", json={"plan_id": plan.id})
    assert r.json()["veredicto"] == "no_alineado"


def test_review_plan_ajeno_404(client, db, fake):
    other = _user(db)
    plan = _plan(db, other)
    _login(client, db)
    assert client.post("/ai/review-plan", json={"plan_id": plan.id}).status_code == 404
    assert client.post("/ai/review-plan", json={"plan_id": 99999999}).status_code == 404
    assert not fake.calls


def test_review_plan_requiere_sesion(client):
    client.cookies.clear()
    assert client.post("/ai/review-plan", json={"plan_id": 1}).status_code == 401


def test_sin_clave_503(client, db, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.chdir("/")  # que no lea un .env
    u = _login(client, db)
    plan = _plan(db, u)
    r = client.post("/ai/review-plan", json={"plan_id": plan.id})
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]
    assert client.post("/ai/weekly").status_code == 503


def _req():
    return httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def _status_error(cls, code):
    return cls(f"detalle interno con {SECRET}", response=httpx.Response(code, request=_req()), body={"k": SECRET})


@pytest.mark.parametrize(
    "err",
    [
        _status_error(anthropic.RateLimitError, 429),
        _status_error(anthropic.InternalServerError, 500),
        anthropic.APIConnectionError(request=_req()),
    ],
)
def test_errores_api_502_sin_filtrar(client, db, err):
    fc = FakeClient(error=err)
    client.app.dependency_overrides[get_reviewer] = lambda: Reviewer(fc, _settings(anthropic_api_key=SECRET))
    try:
        u = _login(client, db)
        plan = _plan(db, u)
        r = client.post("/ai/review-plan", json={"plan_id": plan.id})
        assert r.status_code == 502
        assert SECRET not in r.text and "429" not in r.text and "500" not in r.text
        assert db.scalar(select(AiReview).where(AiReview.user_id == u.id)) is None
    finally:
        client.app.dependency_overrides.clear()


# ---------------------------------------------------------------- semanal y consulta
def _week_data(db, u):
    now = datetime.now(UTC)
    acc = Account(user_id=u.id, login=int(uuid.uuid4().int % 10**9), server=f"s-{uuid.uuid4().hex[:6]}", is_demo=True)
    db.add(acc)
    db.flush()
    plan = _plan(db, u, "BLOQUEADO", position_ticket=777)
    db.add(JournalEntry(user_id=u.id, reason="rompí el límite", mistakes=["sin_sl", "venganza"], notes="entré enojado"))
    db.add(JournalEntry(user_id=u.id, reason="x", mistakes=["venganza"], position_id=5))
    db.add(EmotionLog(user_id=u.id, score=1, tags=["ira"]))
    for i, pr in enumerate([-10, 4]):
        db.add(
            Deal(
                account_id=acc.id,
                ticket=1000 + i + acc.id * 10,
                position_id=777 + i,
                symbol="XAUUSDm",
                side="buy",
                entry="out",
                volume=0.01,
                price=2000,
                profit=pr,
                executed_at=now - timedelta(days=1),
            )
        )
    db.commit()
    return plan


def test_weekly_endpoint_y_consultas(client, db, fake):
    u = _login(client, db)
    assert client.post("/ai/weekly").json()["created"] is False  # sin actividad: no gasta llamada
    assert not fake.calls
    fake.text = json.dumps(
        {"resumen": "Semana con venganza", "patrones": [], "errores_recurrentes": [], "acciones_disciplina": []}
    )
    _week_data(db, u)
    r = client.post("/ai/weekly")
    assert r.status_code == 200 and r.json()["created"] is True
    rev = r.json()["review"]
    assert rev["kind"] == "semanal" and rev["model"] == "claude-sonnet-5-5"
    ctx = rev["input"]
    assert ctx["diario"]["errores_frecuencia"]["venganza"] == 2
    assert ctx["planes"]["bloqueados_que_se_operaron"][0]["decision"] == "BLOQUEADO"
    assert ctx["operaciones"]["pnl_neto"] == -6.0 and ctx["operaciones"]["cierres"] == 2
    assert ctx["emociones"]["promedio"] == 1.0

    lst = client.get("/ai/reviews").json()
    assert [x["id"] for x in lst] == [rev["id"]]
    assert "output" not in lst[0]
    assert client.get("/ai/reviews?kind=plan").json() == []
    assert len(client.get("/ai/reviews?kind=semanal").json()) == 1
    assert client.get("/ai/reviews?kind=otro").status_code == 422
    d = client.get(f"/ai/reviews/{rev['id']}").json()
    assert "venganza" in d["output"]


def test_reviews_de_otro_usuario_404_y_no_listadas(client, db, fake):
    other = _user(db)
    row = AiReview(user_id=other.id, kind="plan", model="m", input={}, output="o")
    db.add(row)
    db.commit()
    _login(client, db)
    assert client.get(f"/ai/reviews/{row.id}").status_code == 404
    assert all(x["id"] != row.id for x in client.get("/ai/reviews").json())


def test_job_semanal_con_cliente_simulado(db):
    from riesgo_worker.weekly_review import weekly_review

    u = _user(db)
    _week_data(db, u)
    fc = FakeClient(text=json.dumps({"resumen": "ok"}))
    n = weekly_review(Reviewer(fc, _settings()))
    assert n >= 1
    row = db.scalar(select(AiReview).where(AiReview.user_id == u.id, AiReview.kind == "semanal"))
    assert row and row.model == "claude-sonnet-5-5" and row.input_tokens == 160


def test_job_semanal_error_api_no_rompe(db):
    from riesgo_worker.weekly_review import weekly_review

    u = _user(db)
    _week_data(db, u)
    fc = FakeClient(error=_status_error(anthropic.RateLimitError, 429))
    weekly_review(Reviewer(fc, _settings()))  # no lanza
    assert db.scalar(select(AiReview).where(AiReview.user_id == u.id)) is None


def test_lista_de_revisiones_incluye_veredicto(client, db, fake):
    u = _login(client, db)
    ok, blocked = _plan(db, u, "permitido"), _plan(db, u, "bloqueado")
    for p in (ok, blocked):
        assert client.post("/ai/review-plan", json={"plan_id": p.id}).status_code == 200
    db.add(AiReview(user_id=u.id, kind="semanal", model="m", input={}, output="{}"))
    db.commit()
    by_kind = {}
    for x in client.get("/ai/reviews").json():
        by_kind.setdefault((x["kind"], x["ref_id"]), x["verdict"])
    assert by_kind[("plan", ok.id)] == "alineado"
    assert by_kind[("plan", blocked.id)] == "no_alineado"  # el motor manda
    assert by_kind[("semanal", None)] is None
