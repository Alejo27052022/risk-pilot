// Cliente de la API. Todo va por /api (mismo origen, reescrito por next.config.ts) para que la cookie de sesión
// httpOnly viaje sola. La web no decide nada de riesgo: solo muestra lo que responde la API.
// Tipos generados del OpenAPI: `pnpm gen:api` (con la API levantada) → lib/api-types.ts.
import type { components } from "./api-types";

export type S<K extends keyof components["schemas"]> = components["schemas"][K];
export type Usuario = S<"UserOut">;
export type Setup = S<"SetupOut">;
export type Decision = S<"EvaluateOut">;
export type Estado = "permitido" | "en_pausa" | "bloqueado" | "no_viable";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** 422: mensaje en español por campo (clave = último elemento de `loc`). */
    public campos: Record<string, string> = {},
    /** 422: igual, pero con la ruta completa sin `body` (p. ej. `values.profiles.0.min_balance`). */
    public rutas: Record<string, string> = {},
  ) {
    super(message);
  }
}

type Pyd = { type?: string; msg?: string; loc?: (string | number)[]; ctx?: Record<string, unknown> };
type FastApiDetail = string | Pyd[] | undefined;

/** Traduce los errores comunes de pydantic; lo demás se deja tal cual (la API ya responde en español). */
export function traducirPydantic(e: Pyd): string {
  const c = e.ctx ?? {};
  const t = e.type ?? "";
  if (t === "missing") return "Campo requerido.";
  if (t === "greater_than") return `Debe ser mayor que ${c.gt}.`;
  if (t === "greater_than_equal") return `Debe ser mayor o igual que ${c.ge}.`;
  if (t === "less_than") return `Debe ser menor que ${c.lt}.`;
  if (t === "less_than_equal") return `Debe ser menor o igual que ${c.le}.`;
  if (t === "string_too_short") return `Mínimo ${c.min_length} caracteres.`;
  if (t === "string_too_long") return `Máximo ${c.max_length} caracteres.`;
  if (t === "too_short") return `Mínimo ${c.min_length} elementos.`;
  if (t === "too_long") return `Máximo ${c.max_length} elementos.`;
  if (/^(int|float|decimal)_(parsing|type)/.test(t) || t === "number_parsing") return "Debe ser un número válido.";
  if (t === "bool_parsing" || t === "bool_type") return "Debe ser sí o no.";
  if (t === "value_error") return (e.msg ?? "Valor no válido.").replace(/^Value error, /, "");
  return e.msg ?? "Valor no válido.";
}

function campos(detail: Pyd[]): { campos: Record<string, string>; rutas: Record<string, string> } {
  const out = { campos: {} as Record<string, string>, rutas: {} as Record<string, string> };
  for (const e of detail) {
    const loc = (e.loc ?? []).filter((x) => x !== "body");
    if (!loc.length) continue;
    const m = traducirPydantic(e);
    const k = String(loc[loc.length - 1]);
    out.campos[k] ??= m;
    out.rutas[loc.join(".")] ??= m;
  }
  return out;
}

function mensaje(status: number, detail: FastApiDetail): string {
  if (typeof detail === "string") return detail;
  if (status === 422) {
    const k = Object.keys(Array.isArray(detail) ? campos(detail).campos : {});
    return k.length ? `Revisa: ${k.join(", ")}.` : "Revisa los datos del formulario.";
  }
  if (status === 401) return "Tu sesión terminó. Vuelve a iniciar sesión.";
  if (status >= 500) return "El servidor no responde bien. Inténtalo en un momento.";
  return `Error ${status}`;
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  let r: Response;
  try {
    r = await fetch(`/api${path}`, {
      credentials: "same-origin",
      cache: "no-store",
      ...rest,
      headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
      body: json !== undefined ? JSON.stringify(json) : rest.body,
    });
  } catch {
    throw new ApiError(0, "Sin conexión con el servidor.");
  }
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => undefined);
  if (!r.ok) {
    const d = data?.detail;
    const c = r.status === 422 && Array.isArray(d) ? campos(d) : undefined;
    throw new ApiError(r.status, mensaje(r.status, d), c?.campos, c?.rutas);
  }
  return data as T;
}

/** Construye un query string ignorando valores vacíos. */
export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}
