# F4 · PWA · Opus (base) → Sonnet (pantallas)

Rama `feature/F4-pwa`. La web no calcula riesgo: todo valor sale de la API vía `/api/*` (mismo origen, cookie).

## Base (Opus)
Login/logout y protección de rutas; layout móvil con navegación inferior; sistema de diseño (tokens de color en
Tailwind, estados Permitido = verde, En pausa = ámbar, Bloqueado/No viable = rojo, siempre con texto, no solo color);
cliente API tipado (generado del OpenAPI con `openapi-typescript`); `manifest.webmanifest`, iconos, service worker
propio (caché del shell, página offline, handler de `push` y `notificationclick`); suscripción Web Push → `POST /push/subscribe`.

## Pantallas (Sonnet, con briefs cortos que escribe Opus al cerrar la base)
1. Inicio: estado del día (Permitido/En pausa/Bloqueado + motivo + operaciones restantes).
2. Calculadora: símbolo, lado, entrada, SL, TP, lote opcional → decisión, riesgo USD/%, R:R neto, lote máximo.
3. Recomendaciones: tarjetas con escenarios históricos; las bloqueadas muestran el motivo.
4. Configuración: reglas, perfiles y símbolos; aviso de que relajar entra en vigor mañana.

## Aceptación
Instalable en Android/iOS; Lighthouse PWA sin fallos; `pnpm typecheck` y `pnpm build` verdes; textos en español.
