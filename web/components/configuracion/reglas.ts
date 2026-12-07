import { aNumero } from "@/components/ui";
import type { S } from "@/lib/api";

export type Reglas = S<"RuleConfig">;
export type Perfil = S<"CapitalProfile">;
export type Tipo = "swing" | "intradia" | "scalping";

export const TIPOS: { valor: Tipo; texto: string }[] = [
  { valor: "swing", texto: "Swing" },
  { valor: "intradia", texto: "Intradía" },
  { valor: "scalping", texto: "Scalping" },
];

export const IMPACTOS = [
  { valor: "high", texto: "Alto" },
  { valor: "medium", texto: "Medio" },
  { valor: "low", texto: "Bajo" },
];

export const EMOCIONES = [
  { valor: "revancha", texto: "Revancha" },
  { valor: "fomo", texto: "FOMO" },
  { valor: "aburrimiento", texto: "Aburrimiento" },
  { valor: "exceso_confianza", texto: "Exceso de confianza" },
];

export const ZONAS = [
  { valor: "America/Guayaquil", texto: "Ecuador (America/Guayaquil)" },
  { valor: "America/Bogota", texto: "Colombia (America/Bogota)" },
  { valor: "America/Lima", texto: "Perú (America/Lima)" },
  { valor: "America/Mexico_City", texto: "México (America/Mexico_City)" },
  { valor: "America/New_York", texto: "Nueva York (America/New_York)" },
  { valor: "Europe/Madrid", texto: "Madrid (Europe/Madrid)" },
  { valor: "UTC", texto: "UTC" },
];

export const ETIQUETAS: Record<string, string> = {
  max_trades_day: "Operaciones por día",
  max_trades_day_short_mode: "Operaciones por día (TP/SL corto)",
  daily_loss_pct: "Pérdida diaria máxima",
  max_risk_pct: "Riesgo máximo por operación",
  min_rr: "R:R mínimo",
  require_sl: "SL obligatorio",
  pause_after_loss_min: "Pausa tras pérdida",
  news_block_min: "Bloqueo por noticias",
  news_impacts: "Impactos de noticias",
  news_fail_closed: "Bloquear sin calendario",
  stop_day_consecutive_losses: "Pérdidas seguidas para parar",
  stop_day_emotion_tags: "Emociones que paran el día",
  require_checklist: "Checklist obligatorio",
  require_pending_expiration: "Expiración obligatoria en pendientes",
  loosen_next_day: "Relajar al día siguiente",
  timezone: "Zona horaria",
  profiles: "Perfiles por capital",
};

function txt(v: unknown): string {
  if (Array.isArray(v)) return v.length ? v.map((x) => (typeof x === "object" ? (x as Perfil).name : String(x))).join(", ") : "ninguno";
  if (typeof v === "boolean") return v ? "sí" : "no";
  return String(v);
}

/** Diferencias legibles entre dos conjuntos de valores (solo presentación). */
export function diferencias(a: Record<string, unknown>, b: Record<string, unknown>): string[] {
  const out: string[] = [];
  for (const k of Object.keys(b)) {
    if (JSON.stringify(a[k]) === JSON.stringify(b[k])) continue;
    out.push(
      k === "profiles"
        ? `${ETIQUETAS[k] ?? k}: modificados`
        : `${ETIQUETAS[k] ?? k}: ${txt(a[k])} → ${txt(b[k])}`,
    );
  }
  return out;
}

export const nEnt = (s: string) => {
  const n = aNumero(s);
  return n === null ? null : Math.trunc(n);
};
