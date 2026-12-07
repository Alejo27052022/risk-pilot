from riesgo_worker import journal
from riesgo_worker.jobs import JOBS


def test_job_diario_registrado_cada_60s():
    job = next(j for j in JOBS if j.id == "journal")
    assert job.seconds == 60 and job.func is journal.run
