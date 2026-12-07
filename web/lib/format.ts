// Formato en español (Ecuador). La zona por defecto es la de las reglas del usuario.
const TZ_DEFECTO = "America/Guayaquil";

export function usd(v: number | string | null | undefined, signo = false): string {
  if (v === null || v === undefined || v === "") return "—";
  const n = Number(v);
  // "-$4,10" (no "$-4,10"): el signo va delante del símbolo.
  const s = new Intl.NumberFormat("es-EC", { style: "currency", currency: "USD", minimumFractionDigits: 2 }).format(
    Math.abs(n),
  );
  return n < 0 ? `-${s}` : signo && n > 0 ? `+${s}` : s;
}

export function pct(v: number | null | undefined, dec = 2): string {
  if (v === null || v === undefined) return "—";
  return `${new Intl.NumberFormat("es-EC", { maximumFractionDigits: dec }).format(v)} %`;
}

export function num(v: number | string | null | undefined, dec = 2): string {
  if (v === null || v === undefined || v === "") return "—";
  return new Intl.NumberFormat("es-EC", { maximumFractionDigits: dec }).format(Number(v));
}

export function fecha(v: string | Date | null | undefined, tz = TZ_DEFECTO, conHora = true): string {
  if (!v) return "—";
  return new Intl.DateTimeFormat("es-EC", {
    timeZone: tz,
    day: "2-digit",
    month: "short",
    ...(conHora ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(new Date(v));
}

export function hora(v: string | Date | null | undefined, tz = TZ_DEFECTO): string {
  if (!v) return "—";
  return new Intl.DateTimeFormat("es-EC", { timeZone: tz, hour: "2-digit", minute: "2-digit" }).format(new Date(v));
}
