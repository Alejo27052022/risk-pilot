# F4 · Pantallas (Sonnet) · brief común

La base (Opus) ya existe. Next.js 16 (App Router, Turbopack) + React 19 + Tailwind 4 + Recharts 3. Antes de usar una API
de Next, mira `web/node_modules/next/dist/docs/` (esta versión cambia cosas: p. ej. `middleware` → `proxy.ts`,
`params` y `searchParams` son Promesas en páginas de servidor; en client components usa `useParams()`/`useSearchParams()`).

## Reglas
- Español, mobile-first (ancho ~390 px, max-w-md ya lo da el layout), tema oscuro. Todas las páginas: `"use client"`.
- **La web no calcula riesgo**: todo valor (estado, riesgo, R:R, lote…) sale de la API. Solo formateas.
- Estados de riesgo con `EstadoBadge` (icono + texto, nunca solo color). Motivos con `<Motivos>`.
- Recomendaciones = escenarios con probabilidad histórica, nunca "va a subir". Sin promesas de ganancia.
- Nada de `alert()`, `confirm()` ni `prompt()`: confirmaciones en línea (p. ej. botón que pasa a "¿Seguro? Sí / No").
- Accesible: labels, `aria-*`, foco visible, objetivos táctiles ≥ 44 px.
- Estados de carga (`<Cargando>`), vacío (`<Vacio>`) y error (`<ErrorCaja reintentar>`) en toda pantalla con datos.

## Base disponible (NO editar; si falta algo, créalo en tu carpeta `web/components/<area>/`)
- `@/lib/api`: `api<T>(path, {method, json, body})` (prefija `/api`, cookie, lanza `ApiError{status,message}` con mensaje
  en español), `qs({...})`, tipos `S<"NombreSchema">` del OpenAPI (`web/lib/api-types.ts`, generado; consúltalo por rangos
  con grep), `Decision`, `Estado`.
- `@/lib/use-api`: `useApi<T>(path|null)` → `{data, error, cargando, recargar, setData}` (401 → login).
- `@/lib/format`: `usd(v, signo?)`, `pct(v)`, `num(v, dec)`, `fecha(v, tz?, conHora?)`, `hora(v)`.
- `@/components/ui`: `Encabezado{titulo, subtitulo, atras, accion}`, `Tarjeta{titulo, accion}`, `Dato{etiqueta, valor, tono, pie}`,
  `EstadoBadge{estado, grande}`, `estadoTexto`, `Motivos`, `Aviso{tipo: info|ok|pausa|bloq}`, `Vacio`, `Cargando`, `ErrorCaja`,
  `Boton{variante: primario|secundario|peligro|fantasma, cargando, bloque}`, `CampoNumero` + `aNumero`, `Campo` (texto/email/
  password), `Selector`, `Segmentos`, `Interruptor`, `FilaEnlace`, `Alerta`.
- Tokens Tailwind: `bg-fondo bg-panel bg-panel-2 border-borde text-tenue text-acento bg-acento`, estados
  `text-ok bg-ok-bg`, `text-pausa bg-pausa-bg`, `text-bloq bg-bloq-bg`, `text-info bg-info-bg`; clase `num` = cifras tabulares.
- Layout `(app)` con navegación inferior: Inicio `/`, Calcular `/calculadora`, Ideas `/recomendaciones`, Diario `/diario`,
  Más `/mas` (menú hecho; enlaza a `/configuracion`, `/configuracion/simbolos`, `/psicologia`, `/estrategias`, `/cuentas`,
  `/revisiones`). Tus páginas van en `web/app/(app)/<ruta>/page.tsx`.
- Gráficos: `recharts` (ya instalado), colores con los tokens (p. ej. `var(--color-ok)`), `ResponsiveContainer`.

## Verificación
- Solo `cd web && pnpm exec tsc --noEmit` (NO ejecutes `pnpm build`, `pnpm dev` ni `pnpm install`: otros agentes
  trabajan en paralelo y comparten `.next`). Si tsc se queja de `.next/types` por rutas ajenas, ignora esos errores
  concretos y menciónalo; los de tus archivos deben estar a cero.
- No leas `.env`, `data/`, `node_modules` (salvo los docs de Next), `.venv`. No toques `api/`, `core/`, `worker/`.
- Para entender un endpoint: `api/src/riesgo_api/routers/<area>.py` y el schema en `web/lib/api-types.ts`.
