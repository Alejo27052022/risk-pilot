from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Job:
    id: str
    func: Callable[[], None]
    seconds: int | None = None  # intervalo
    cron: dict | None = None  # p. ej. {"day_of_week": "sun", "hour": 23} (UTC)
