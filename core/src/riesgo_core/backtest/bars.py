"""Agregados de velas desde 1 minuto. Se calculan al vuelo; no se guardan.

Las velas de 1 día cierran a las 17:00 de Nueva York (00:00 del servidor de HistData) para el oro; para otros
mercados se pasa su zona horaria (BTC: UTC). Las intradía se alinean a múltiplos del periodo en UTC.
"""

from datetime import tzinfo
from zoneinfo import ZoneInfo

import numpy as np

SERVER = ZoneInfo("Europe/Athens")  # GMT+2/+3, servidor de HistData (día del oro)
FRAMES = {"5min": 300, "15min": 900, "1h": 3600, "1d": 86400}
TIMEFRAMES = {"M5": "5min", "M15": "15min", "H1": "1h", "D1": "1d"}


def bucket(t, frame: str, tz: tzinfo = SERVER):
    """Inicio (segundos UTC) del periodo de cada minuto."""
    t = np.asarray(t, dtype="int64")
    if frame != "1d":
        return t - t % FRAMES[frame]
    from datetime import UTC, datetime

    hours = t // 3600  # el desfase solo cambia en horas enteras: se calcula una vez por hora distinta
    uniq, inv = np.unique(hours, return_inverse=True)
    offs = np.array(
        [int(datetime.fromtimestamp(int(h) * 3600, UTC).astimezone(tz).utcoffset().total_seconds()) for h in uniq],
        dtype="int64",
    )
    offset = offs[inv]
    local = t + offset
    return local - local % 86400 - offset


def resample(data, frame: str, tz: tzinfo = SERVER):
    """data: array (n, 5) [t, open, high, low, close] ascendente → mismo formato por periodo."""
    if len(data) == 0:
        return data
    keys = bucket(data[:, 0], frame, tz)
    starts = np.flatnonzero(np.r_[True, keys[1:] != keys[:-1]])
    ends = np.r_[starts[1:], len(data)] - 1
    return np.column_stack(
        [
            keys[starts],
            data[starts, 1],
            np.maximum.reduceat(data[:, 2], starts),
            np.minimum.reduceat(data[:, 3], starts),
            data[ends, 4],
        ]
    )
