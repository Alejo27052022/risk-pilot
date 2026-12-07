# risk-pilot · convenciones para agentes

Leer primero `docs/context.md` y después solo el brief de la fase (`specs/F*.md`) y los archivos que nombra.
Lecturas por rangos con `rg`. No leer `data/`, `.env`, `web/node_modules`, `.venv`.

## Reglas de seguridad (no negociables)
- La app **solo lee** cuentas (contraseña de INVERSOR, cifrada con Fernet). Nunca enviar órdenes.
  `bridge/tests/test_solo_lectura.py` prohíbe `order_send`, `order_check`, etc.
- No conectar bots de `oro-ai` ni de `iq-option-ai` a la app ni a cuentas reales sin aprobación del usuario.
- Sin martingala. No prometer ganancias. Recomendaciones = escenarios con probabilidad histórica, nunca certezas.
- No declarar ventaja de una estrategia fuera de la regla preregistrada (oro-ai spec 003). Por defecto: observación.
- Nunca imprimir `.env`, contraseñas, tokens ni cookies. Twelve Data no se usa aquí.

## Arquitectura (resumen; detalle en specs/F0_base.md)
- Toda regla de riesgo vive en `core/src/riesgo_core/` (funciones puras). API, worker y web la **llaman**, no la copian.
- Configuración en BD y versionada (`rule_sets`); nada hardcodeado salvo defaults de `riesgo_core.config`.
- Precios en precio de gráfico (Bid); spread aparte (spec 008 §9 P4 a).
- Enums como VARCHAR validados con `riesgo_core.enums`. Tiempos UTC timestamptz.
- Cambios de esquema: editar `api/src/riesgo_api/models.py` + `alembic revision --autogenerate`; CI corre `alembic check`.
- Texto de UI y mensajes de error al usuario: **español**. Código e identificadores: inglés o español consistentes con el módulo.

## Calidad
- Tests obligatorios para todo cambio de `core` (casos XAUUSD y BTCUSD con spread). `uv run pytest` verde.
- `ruff check` y `ruff format`; web `pnpm typecheck` y `pnpm build`.
- Dependencias npm: respetar la política de antigüedad de pnpm (no forzar versiones publicadas hace < 1 día).

## Ramas y commits
- `main` estable; `release` candidata; `develop` integración. Trabajo en `feature/<fase>-<tema>` desde `develop`.
- PR `feature/*` → `develop` (CI verde). `develop` → `release` al cerrar una fase. `release` → `main` con aprobación del usuario.
- Hotfix: `hotfix/*` desde `main`, se fusiona en `main` y `develop`.
- Commits pequeños en español: `F1: calculadora de riesgo con spread`.

## Agentes y modelos (decisión del usuario 2026-12-07)
- **Opus**: base y piezas críticas (F0, núcleo de F1, base de la web en F4, revisión de cierre de fase).
- **Sonnet**: el resto, a partir del brief de su fase. El brief es el contexto completo: no explorar el repo de más.
- Al terminar: actualizar `docs/plan.md` (checklist) y `docs/context.md` (< 350 palabras, reemplazar lo obsoleto).
