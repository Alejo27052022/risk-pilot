import logging
from datetime import UTC, datetime

from apscheduler.schedulers.blocking import BlockingScheduler

from .jobs import JOBS


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    sched = BlockingScheduler(timezone="UTC")
    for j in JOBS:
        # Los de intervalo corren también al arrancar (p. ej. noticias: sin ellas todo queda bloqueado).
        trigger = (
            ("cron", j.cron)
            if j.cron
            else ("interval", {"seconds": j.seconds or 60, "next_run_time": datetime.now(UTC)})
        )
        sched.add_job(j.func, trigger[0], id=j.id, max_instances=1, coalesce=True, **trigger[1])
    sched.start()


if __name__ == "__main__":
    main()
