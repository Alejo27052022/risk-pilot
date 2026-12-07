# Plan · checklist

Orden obligatorio (spec 008 §11). Cada fase: brief en `specs/`, rama `feature/Fn-*`, PR a `develop`, aprobación del usuario.

## F0 · Base (Opus) ✅
- [x] Monorepo uv + pnpm, docker-compose, CI, README, CLAUDE.md, .env.example.
- [x] Esquema de 26 tablas + Alembic; auth de un usuario; CLI; seed.
- [x] Interfaces `SignalSource`, `BrokerSnapshot`; worker y puente esqueleto; test de solo lectura.
- [x] Briefs F1–F7.

## F1 · Motor de riesgo (Opus núcleo, Sonnet casos de test) · `specs/F1_motor_riesgo.md`
- [x] Calculadora, reglas, perfiles, estados, versionado con vigencia diferida, endpoints (171 tests, 07-12).
- [ ] Revisión y aprobación del usuario (implícita al pedir el backend completo, 07-12).

## F2 · Validación de estrategias (Sonnet) · `specs/F2_validacion.md`
- [x] Simulador por símbolo, métricas, Monte Carlo de ruina, historia BTCUSDm, job de backtests.
- [ ] Usuario: particiones BTC, costos BTCUSD reales, autorizar validación/reserva (`BACKTEST_OPEN_GUARDED`).

## F3 · Recomendaciones (Sonnet) · `specs/F3_recomendaciones.md`
- [x] Fuentes H7/H8/H9 + clásicas, noticias ForexFactory, worker → motor → recomendaciones.

## F4 · PWA (Opus base → Sonnet pantallas) · `specs/F4_pwa.md`
- [x] Shell, diseño, auth, SW/manifest; pantallas inicio, calculadora, ideas, diario, reglas, símbolos, psicología,
  estrategias, cuentas, revisiones IA (07-12; revisadas en navegador con datos de demo).
- [ ] Instalar en el móvil (requiere HTTPS o túnel) y Lighthouse PWA.

## F5 · MT5 y alertas (Sonnet) · `specs/F5_mt5_alertas.md`
- [x] Puente de solo lectura, sync, estado diario, alertas y Web Push (backend).
- [ ] Prueba con la demo Exness: posición sin SL → push < 1 min.

## F6 · Psicología y diario (Sonnet) · `specs/F6_psicologia.md`
- [x] Backend: checklist, emociones, diario automático, dashboard.
- [x] Pantallas (con F4).

## F7 · Revisor IA (Sonnet) · `specs/F7_revisor_ia.md`
- [x] Backend: revisión de plan y resumen semanal con Claude API.
- [ ] Prueba real con `ANTHROPIC_API_KEY`.

## Producción autoalojada
- [x] Imágenes prod, `docker-compose.prod.yml` con Caddy (HTTPS), backups, job CI `docker`.
- [ ] Dominio/DNS y puertos 80/443 del usuario; instalar la PWA en el móvil.

## F8 · Nube (después, Sonnet)
- [ ] MetaApi, AWS ECS Fargate, despliegue con GitHub Actions.
