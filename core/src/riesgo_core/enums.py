from enum import StrEnum


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


class DecisionStatus(StrEnum):
    PERMITIDO = "permitido"
    EN_PAUSA = "en_pausa"
    BLOQUEADO = "bloqueado"
    NO_VIABLE = "no_viable"


class StrategyKind(StrEnum):
    SWING = "swing"
    INTRADIA = "intradia"
    SCALPING = "scalping"


class StrategyStatus(StrEnum):
    HABILITADA = "habilitada"
    OBSERVACION = "observacion"
    DESACTIVADA = "desactivada"


class Partition(StrEnum):
    """Particiones fijas heredadas de oro-ai (spec 001/003)."""

    EXPLORACION = "exploracion"
    VALIDACION = "validacion"
    RESERVA = "reserva"


class AlertKind(StrEnum):
    SIN_SL = "sin_sl"
    LIMITE_OPERACIONES = "limite_operaciones"
    PERDIDA_DIARIA = "perdida_diaria"
    REGLA_ROTA = "regla_rota"
    PENDIENTE_SIN_EXPIRACION = "pendiente_sin_expiracion"


class EmotionTag(StrEnum):
    REVANCHA = "revancha"
    FOMO = "fomo"
    ABURRIMIENTO = "aburrimiento"
    EXCESO_CONFIANZA = "exceso_confianza"
