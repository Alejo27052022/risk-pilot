# F6 · Psicología y diario · Sonnet

Rama `feature/F6-psicologia`.
- Checklist editable (`checklist_items`); respuestas por plan (`checklist_responses`). `evaluate()` recibe `checklist_ok`.
- Estado emocional 1–5 + etiquetas (`EmotionTag`). "Revancha" o ≥ 2 pérdidas seguidas → la app recomienda parar el día
  (ya es regla en F1; aquí se muestra y se registra).
- Diario automático: al cerrar una posición (deals `out`) se crea `journal_entries` vinculado a `position_id` y al
  `trade_plan` si existe; el usuario completa motivo, errores (lista editable) y captura (archivo en `data/uploads`).
- Dashboard: P&L diario/semanal/mensual, curva de balance, operaciones restantes, expectativa real vs backtest por
  estrategia, errores más repetidos. Gráficos con una librería ligera (Recharts).
Aceptación: tests de agregados con datos de ejemplo; pantallas móviles en español.
