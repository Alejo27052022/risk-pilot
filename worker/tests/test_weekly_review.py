from riesgo_worker import weekly_review as wr


def test_job_semanal_registrado_domingo_23_utc():
    (job,) = wr.JOBS
    assert job.id == "weekly_review" and callable(job.func)
    assert job.cron == {"day_of_week": "sun", "hour": 23, "minute": 0}
    assert job.seconds is None


def test_sin_clave_se_omite(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.chdir("/")
    assert wr.weekly_review() == 0
