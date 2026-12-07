# F7 · Revisor IA · Sonnet

Rama `feature/F7-revisor-ia`. Antes de escribir código, cargar la skill `claude-api` y elegir el modelo
Claude adecuado más reciente (revisión rápida: modelo pequeño; resumen semanal: modelo medio).
- `POST /ai/review-plan`: entrada = plan + decisión del motor + checklist + emoción + métricas históricas de la estrategia.
- Job semanal: resumen de patrones y errores desde `journal_entries`, `trade_plans` y `deals`.
- System prompt: revisar disciplina y riesgo; **prohibido** predecir la dirección del precio, dar certezas o
  sugerir aumentar el lote tras pérdidas. Si el usuario lo pide, responder que no es su función.
- Guardar en `ai_reviews` (modelo, tokens). Clave `ANTHROPIC_API_KEY` en `.env`. Caché de prompt para el system prompt.
Aceptación: tests con cliente simulado; test de que el prompt contiene las prohibiciones.
