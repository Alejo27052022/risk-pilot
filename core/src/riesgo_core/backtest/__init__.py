"""Backtest y validación de estrategias (F2). Copiado y generalizado desde oro-ai (simulator, metrics, partitions,
bars). Sin BD ni red: trabaja con arrays de velas de 1 minuto (n, 5) = [t UTC s, open, high, low, close] en Bid."""

CODE_VERSION = "f2-1"  # súbelo al cambiar simulador, costos o métricas: invalida resultados guardados
