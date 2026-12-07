from riesgo_worker.jobs import JOBS


def test_jobs_unicos_y_validos():
    ids = [j.id for j in JOBS]
    assert len(ids) == len(set(ids))
    assert all(callable(j.func) and ((j.seconds or 0) > 0) != bool(j.cron) for j in JOBS)
